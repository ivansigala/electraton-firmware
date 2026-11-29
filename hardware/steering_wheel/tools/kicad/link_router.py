"""Close open connections with a 45-degree maze router that works on KiCad's own geometry
(KiCad's Python).

    /usr/bin/python3 tools/kicad/link_router.py BOARD DRC.json OUT [--region X0,Y0,X1,Y1] [--only NET,..]
                                                [--skip NET,..] [--max N] [--rr] [--order short|long]
                                                [--first NET,..]

DRC.json is `kicad-cli pcb drc --format json` of BOARD: its unconnected_items are the connections
to make (KiCad's notion of connected, pours included, so nothing is "repaired" that is not open).
For each one, shortest first:
  * the two copper islands are collected from KiCad's connectivity;
  * every track end, via and pad of an island inside the region is a place to start from; a track
    that ends in the open (the FRDM exits cut at the box edge, the stubs of the old routing cut at
    the moat) may first be prolonged straight on, at its own width, as far as the exact check
    allows, so that tracks leave a 0.2 mm-pitch bundle in line before they turn;
  * A* on a 0.05 mm grid, 8 directions, F.Cu and B.Cu, vias 0.4 / 0.2, a cost for every bend, over
    clearance maps: a cell is free for a net when no copper of another net lies within
    clearance + half the track width (+ the grid error); via cells need the same on all layers
    (inner-layer tracks included) plus hole-to-hole distance;
  * the path is checked segment by segment with the exact shapes (SHAPE::Collide, net-class
    clearance, hole clearance) before it is added; a failing spot is blocked and the search
    repeated.
The copper that was on the board at the start stays where it is. With --rr, a connection that
finds no way round the links made earlier in the same run is routed through them: the links in
its way are taken out again and go back on the queue (each at most 3 times). What cannot be
closed is listed.
"""
import heapq
import json
import math
import os
import re
import sys

import numpy as np
import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hole_gap_fix import Fixer, V  # noqa: E402
from board_rules import NETCLASSES, netclass_of  # noqa: E402

NM = 1e6
RES = 0.05
MARGIN = 0.036            # half the diagonal of a cell
VIA_D, VIA_DRILL = 0.4, 0.2
VIA_COST, BEND_COST, SOFT_COST = 50.0, 1.5, 60.0     # in cells; SOFT: per cell through a link of this run (rip-up search)
RAY_MAX = 4.2
MAX_RIP = int(os.environ.get("LR_MAX_RIP", 4))   # a connection may take out at most this many earlier links (more just churns)
SEARCH_LIMIT = 6_000_000    # states taken off the queue before a search gives up (the region has ~1.8 M)
HWEIGHT = 2.0             # weighted A*: the distance to go counts double, so long links are found in
                          # a few hundred thousand steps instead of exhausting the step limit
WIDTHS = {"Power": 0.4, "CorePower": 0.15}       # by net class; everything else 0.127
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
COST = [1.0, 1.4142] * 4


class Maps:
    """clearance maps for one (track half-width, clearance) pair"""

    def __init__(self, shape):
        self.first = [np.zeros(shape, np.int32) for _ in range(2)]      # tracks: F, B
        self.multi = [np.zeros(shape, bool) for _ in range(2)]
        self.vfirst = np.zeros(shape, np.int32)                          # vias (all layers)
        self.vmulti = np.zeros(shape, bool)


class Router:
    def __init__(self, board, region):
        self.b = board
        self.c = board.FindFootprintByReference("U201").GetPosition()
        self.x0, self.y0, self.x1, self.y1 = region
        self.nx = int(round((self.x1 - self.x0) / RES)) + 1
        self.ny = int(round((self.y1 - self.y0) / RES)) + 1
        self.fx = Fixer(board, 0.2, 0.1)
        self.maps = {}
        self.holes = np.zeros((self.nx, self.ny), bool)
        self.items = []            # (kind, layers, geometry, clearance, net, hole radius)
        self.collect()
        self.items0 = list(self.items)                 # the board as it came in
        self.holes0 = self.holes.copy()
        self.maps0 = {}
        self.links = []                                # links made in this run: net, board items, map items
        self._best = self._came = None
        self.limit_hit = False
        self.added = []

    # ---------------------------------------------------------------- geometry
    def mm(self, p):
        return ((p.x - self.c.x) / NM, (p.y - self.c.y) / NM)

    def pt(self, x, y):
        return V(int(round(x * NM)) + self.c.x, int(round(y * NM)) + self.c.y)

    def cell(self, x, y):
        return (int(round((x - self.x0) / RES)), int(round((y - self.y0) / RES)))

    def xy(self, i, j):
        return (self.x0 + i * RES, self.y0 + j * RES)

    def inside(self, x, y, m=0.3):
        return self.x0 + m <= x <= self.x1 - m and self.y0 + m <= y <= self.y1 - m

    def collect(self):
        F, B = pcbnew.F_Cu, pcbnew.B_Cu
        for t in self.b.GetTracks():
            net = t.GetNetCode() or -1
            if t.Type() == pcbnew.PCB_VIA_T:
                x, y = self.mm(t.GetPosition())
                self.items.append(("c", (0, 1, 2), (x, y, t.GetWidth(F) / NM / 2), t.GetOwnClearance(F) / NM, net, t.GetDrillValue() / NM / 2))
            elif t.GetClass() == "PCB_TRACK":
                lay = {F: (0,), B: (1,)}.get(t.GetLayer(), (2,))       # 2 = inner: matters to vias only
                a, e = self.mm(t.GetStart()), self.mm(t.GetEnd())
                self.items.append(("s", lay, (a[0], a[1], e[0], e[1], t.GetWidth() / NM / 2), t.GetOwnClearance(t.GetLayer()) / NM, net, 0))
        for fp in self.b.GetFootprints():
            for p in fp.Pads():
                lays = tuple(k for k, L in ((0, F), (1, B)) if p.IsOnLayer(L))
                if not lays:
                    continue
                bb = p.GetBoundingBox()
                g = ((bb.GetLeft() - self.c.x) / NM, (bb.GetTop() - self.c.y) / NM, (bb.GetRight() - self.c.x) / NM, (bb.GetBottom() - self.c.y) / NM)
                th = p.GetDrillSize().x > 0 and p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD
                self.items.append(("r", lays + ((2,) if th else ()), g, p.GetOwnClearance(F if 0 in lays else B) / NM, p.GetNetCode() or -1,
                                   p.GetDrillSize().x / NM / 2 if th else 0))
        for z in self.b.Zones():
            if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
                bb = z.GetBoundingBox()
                g = ((bb.GetLeft() - self.c.x) / NM, (bb.GetTop() - self.c.y) / NM, (bb.GetRight() - self.c.x) / NM, (bb.GetBottom() - self.c.y) / NM)
                lays = tuple(k for k, L in ((0, F), (1, B)) if z.IsOnLayer(L))
                self.items.append(("r", lays, g, 0.0, -1, 0))
        for it in self.items:
            self.stamp_hole(it)

    def window(self, xa, ya, xb, yb, r):
        i0 = max(0, int(math.floor((min(xa, xb) - r - self.x0) / RES)))
        i1 = min(self.nx - 1, int(math.ceil((max(xa, xb) + r - self.x0) / RES)))
        j0 = max(0, int(math.floor((min(ya, yb) - r - self.y0) / RES)))
        j1 = min(self.ny - 1, int(math.ceil((max(ya, yb) + r - self.y0) / RES)))
        if i0 > i1 or j0 > j1:
            return None
        X = (self.x0 + np.arange(i0, i1 + 1) * RES)[:, None]
        Y = (self.y0 + np.arange(j0, j1 + 1) * RES)[None, :]
        return i0, i1, j0, j1, X, Y

    def mask(self, kind, g, r):
        if kind == "s":
            ax, ay, bx, by, hw = g
            w = self.window(ax, ay, bx, by, r + hw)
            if not w:
                return None
            i0, i1, j0, j1, X, Y = w
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            u = np.clip(((X - ax) * dx + (Y - ay) * dy) / L2, 0, 1) if L2 > 0 else 0
            d2 = (X - (ax + u * dx)) ** 2 + (Y - (ay + u * dy)) ** 2
            return i0, i1, j0, j1, d2 <= (r + hw) ** 2
        if kind == "c":
            x, y, rad = g
            w = self.window(x, y, x, y, r + rad)
            if not w:
                return None
            i0, i1, j0, j1, X, Y = w
            return i0, i1, j0, j1, (X - x) ** 2 + (Y - y) ** 2 <= (r + rad) ** 2
        xa, ya, xb, yb = g
        w = self.window(xa, ya, xb, yb, r)
        if not w:
            return None
        i0, i1, j0, j1, X, Y = w
        ddx = np.maximum(np.maximum(xa - X, X - xb), 0)
        ddy = np.maximum(np.maximum(ya - Y, Y - yb), 0)
        return i0, i1, j0, j1, ddx ** 2 + ddy ** 2 <= r * r

    @staticmethod
    def put(first, multi, m, net):
        i0, i1, j0, j1, mask = m
        f = first[i0:i1 + 1, j0:j1 + 1]
        mu = multi[i0:i1 + 1, j0:j1 + 1]
        mu |= mask & (f != 0) & (f != net)
        f[mask & (f == 0)] = net

    def stamp(self, mp, hw, cl, it):
        kind, lays, g, icl, net, hole = it
        c = max(cl, icl)
        for k in (0, 1):
            if k in lays:
                m = self.mask(kind, g, c + hw + MARGIN)
                if m:
                    self.put(mp.first[k], mp.multi[k], m, net)
        # a via touches every layer; a pad on an outer layer blocks it whatever its net (no via in pad)
        m = self.mask(kind, g, c + VIA_D / 2 + MARGIN)
        if m:
            self.put(mp.vfirst, mp.vmulti, m, -1 if kind == "r" else net)

    def stamp_hole(self, it):
        kind, lays, g, icl, net, hole = it
        if hole > 0:
            x, y = (g[0], g[1]) if kind == "c" else ((g[0] + g[2]) / 2, (g[1] + g[3]) / 2)
            m = self.mask("c", (x, y, hole), VIA_DRILL / 2 + 0.25 + MARGIN)
            if m:
                i0, i1, j0, j1, mask = m
                self.holes[i0:i1 + 1, j0:j1 + 1] |= mask

    def get_maps(self, hw, cl):
        k = (round(hw, 4), round(cl, 4))
        if k not in self.maps:
            mp = Maps((self.nx, self.ny))
            for it in self.items:
                self.stamp(mp, hw, cl, it)
            self.maps[k] = mp
        return self.maps[k]

    def get_maps0(self, hw, cl):
        k = (round(hw, 4), round(cl, 4))
        if k not in self.maps0:
            mp = Maps((self.nx, self.ny))
            for it in self.items0:
                self.stamp(mp, hw, cl, it)
            self.maps0[k] = mp
        return self.maps0[k]

    def rip(self, links):
        for ln in links:
            for it in ln["board"]:
                self.b.Remove(it)
                it.thisown = 0
                (self.fx.vias if it.Type() == pcbnew.PCB_VIA_T else self.fx.tracks).remove(it)
            self.links.remove(ln)
        self.items = list(self.items0) + [g for ln in self.links for g in ln["geo"]]
        self.maps = {}
        self.holes = self.holes0.copy()
        for ln in self.links:
            for g in ln["geo"]:
                self.stamp_hole(g)
        self.fx.rebuild()

    def links_at(self, cells, hw, cl):
        """links whose copper is within reach of any of the path cells (layer 2 = a via cell)"""
        hit = []
        for ln in self.links:
            found = False
            for (kind, lays, g, icl, net, hole) in ln["geo"]:
                for (k, i, j) in cells:
                    if k != 2 and k not in lays:
                        continue
                    x, y = self.xy(i, j)
                    r = max(cl, icl) + (VIA_D / 2 if k == 2 else hw) + MARGIN + RES
                    if kind == "s":
                        ax, ay, bx, by, w2 = g
                        dx, dy = bx - ax, by - ay
                        L2 = dx * dx + dy * dy
                        u = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L2)) if L2 > 0 else 0.0
                        d = math.hypot(x - (ax + u * dx), y - (ay + u * dy)) - w2
                    else:
                        d = math.hypot(x - g[0], y - g[1]) - g[2]
                    if d <= r:
                        found = True
                        break
                if found:
                    break
            if found:
                hit.append(ln)
        return hit

    def add_item(self, it):
        self.items.append(it)
        for (hw, cl), mp in self.maps.items():
            self.stamp(mp, hw, cl, it)
        self.stamp_hole(it)

    # ---------------------------------------------------------------- exact checks
    def seg_ok(self, a, e, w, lay, net, cl):
        A, E = self.pt(*a), self.pt(*e)
        if A == E:
            return True
        sh = pcbnew.SHAPE_SEGMENT(A, E, int(round(w * NM)))
        bb = sh.BBox()
        return not self.fx.copper_conflicts(sh, net, lay, bb, int(round(cl * NM)), set()) and not self.fx.bad_holes(sh, net, bb, None)

    def via_ok(self, p, net, cl):
        P = self.pt(*p)
        r = int(round(VIA_D / 2 * NM))
        sh = pcbnew.SHAPE_SEGMENT(P, P, 2 * r)          # (SHAPE_CIRCLE.Collide only takes a SEG in Python)
        bb = pcbnew.BOX2I(V(P.x - r, P.y - r), V(2 * r, 2 * r))
        for lay in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
            if self.fx.copper_conflicts(sh, net, lay, bb, int(round(cl * NM)), set()):
                return False
        hole = pcbnew.SHAPE_SEGMENT(P, P, int(round(VIA_DRILL * NM)))
        if self.fx.copper_conflicts(hole, net, pcbnew.F_Cu, bb, int(0.2 * NM), set()) or self.fx.copper_conflicts(hole, net, pcbnew.B_Cu, bb, int(0.2 * NM), set()):
            return False
        for hs, hb, hnet, hit in self.fx.hole_list:                    # hole to hole, any net
            if hole.Collide(hs, int(0.25 * NM)):
                return False
        return True

    # ---------------------------------------------------------------- islands
    def island(self, item):
        conn = self.b.GetConnectivity()
        seen, todo, out = {item.m_Uuid.AsString()}, [item], []
        while todo:
            x = todo.pop()
            if x.Type() != pcbnew.PCB_ZONE_T:
                out.append(x)
            for y in conn.GetConnectedItems(x, 0):
                k = y.m_Uuid.AsString()
                if k not in seen:
                    seen.add(k)
                    todo.append(y)
        return out

    def anchors(self, isl, net, cl):
        """[(layer index, x, y, ray)] ; ray = (dx, dy, length, width) for a track end in the open"""
        F, B = pcbnew.F_Cu, pcbnew.B_Cu
        fixed = set()
        ends = {}
        for it in isl:
            if it.Type() == pcbnew.PCB_VIA_T:
                fixed.add(self.mm(it.GetPosition()))
            elif it.Type() == pcbnew.PCB_PAD_T:
                fixed.add(self.mm(it.GetPosition()))
            elif it.GetClass() == "PCB_TRACK" and it.GetLayer() in (F, B):
                for p, q in ((it.GetStart(), it.GetEnd()), (it.GetEnd(), it.GetStart())):
                    ends.setdefault((it.GetLayer(), p.x, p.y), []).append((it, self.mm(p), self.mm(q)))
        out = []
        for it in isl:
            if it.Type() == pcbnew.PCB_VIA_T:
                x, y = self.mm(it.GetPosition())
                out += [(0, x, y, None), (1, x, y, None)]
            elif it.Type() == pcbnew.PCB_PAD_T:
                x, y = self.mm(it.GetPosition())
                out += [(k, x, y, None) for k, L in ((0, F), (1, B)) if it.IsOnLayer(L)]
        for (lay, _, _), lst in ends.items():
            t, p, q = lst[0]
            k = 0 if lay == F else 1
            ray = None
            free = len(lst) == 1 and not any(abs(p[0] - f[0]) < 0.15 and abs(p[1] - f[1]) < 0.15 for f in fixed)
            L = math.dist(p, q)
            if free and L > 1e-6:
                dx, dy = (p[0] - q[0]) / L, (p[1] - q[1]) / L
                w = min(t.GetWidth() / NM, 0.203)
                n = 0
                while (n + 1) * RES <= RAY_MAX and self.inside(p[0] + dx * (n + 1) * RES, p[1] + dy * (n + 1) * RES):
                    n += 1
                # the longest prolongation that the exact check accepts
                lo, hi = 0, n
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if self.seg_ok(p, (p[0] + dx * mid * RES, p[1] + dy * mid * RES), w, lay, net, cl):
                        lo = mid
                    else:
                        hi = mid - 1
                if lo > 0:
                    ray = (dx, dy, lo, w)
            out.append((k, p[0], p[1], ray))
        return [a for a in out if self.inside(a[1], a[2])]

    def cells(self, anchors):
        """{(layer, i, j): (cost, anchor, ray steps)}"""
        out = {}
        for a in anchors:
            k, x, y, ray = a
            i, j = self.cell(x, y)
            out.setdefault((k, i, j), (0.0, a, 0))
            if ray:
                dx, dy, n, w = ray
                for s in range(1, n + 1):
                    c = (k,) + self.cell(x + dx * s * RES, y + dy * s * RES)
                    if c not in out or out[c][0] > s * 0.3:
                        out[c] = (s * 0.3, a, s)
        return out

    # ---------------------------------------------------------------- search
    def search(self, net, mp, src, dst, extra, mp0=None):
        """mp0 (the maps of the board without this run's links): cells that only the links block
        become passable at SOFT_COST each, to find which links are in the way"""
        blk = [mp.multi[k] | ((mp.first[k] != 0) & (mp.first[k] != net)) for k in (0, 1)]
        vblk = mp.vmulti | ((mp.vfirst != 0) & (mp.vfirst != net)) | self.holes
        soft = svia = None
        if mp0 is not None:
            hard = [mp0.multi[k] | ((mp0.first[k] != 0) & (mp0.first[k] != net)) for k in (0, 1)]
            soft = [blk[k] & ~hard[k] for k in (0, 1)]
            vhard = mp0.vmulti | ((mp0.vfirst != 0) & (mp0.vfirst != net)) | self.holes0
            svia = vblk & ~vhard
            blk, vblk = hard, vhard
        for (k, i, j) in extra:
            if k == 2:
                vblk[i, j] = True
            else:
                blk[k][i, j] = True
        ti = [c[1] for c in dst]
        tj = [c[2] for c in dst]
        bi0, bi1, bj0, bj1 = min(ti), max(ti), min(tj), max(tj)

        def h(i, j):
            di = max(bi0 - i, 0, i - bi1)
            dj = max(bj0 - j, 0, j - bj1)
            return max(di, dj) + 0.4142 * min(di, dj)

        # one state per cell and layer, in flat arrays: best cost, predecessor, and the direction the
        # best path arrived from (used for the bend cost; with the direction as part of the state the
        # search has nine times as many states and does not finish across the board in Python)
        nx, ny = self.nx, self.ny
        if self._best is None:
            self._best = np.empty(2 * nx * ny, np.float32)
            self._came = np.empty(2 * nx * ny, np.int32)
            self._dir = np.empty(2 * nx * ny, np.int8)
        best, came, dirs = self._best, self._came, self._dir
        best.fill(np.inf)

        def idx(k, i, j):
            return (k * nx + i) * ny + j

        pq = []
        for (k, i, j), (c0, a, s) in src.items():
            st = idx(k, i, j)
            if c0 < best[st]:
                best[st] = c0
                came[st] = -1
                dirs[st] = 8
                heapq.heappush(pq, (c0 + HWEIGHT * h(i, j), c0, k, i, j))
        n = 0
        while pq:
            f, g, k, i, j = heapq.heappop(pq)
            st = idx(k, i, j)
            if best[st] < g - 1e-4:
                continue
            if (k, i, j) in dst:
                path = []
                while st >= 0:
                    path.append((st // (nx * ny), (st // ny) % nx, st % ny))
                    st = int(came[st])
                return path[::-1]
            n += 1
            if n > SEARCH_LIMIT:
                self.limit_hit = True
                return None
            d = int(dirs[st])
            for m, (di, dj) in enumerate(DIRS):
                ni, nj = i + di, j + dj
                if not (0 <= ni < nx and 0 <= nj < ny):
                    continue
                if blk[k][ni, nj] and (k, ni, nj) not in dst and (k, ni, nj) not in src:
                    continue
                turn = 0 if d == 8 else min((m - d) % 8, (d - m) % 8)
                if turn > 2:
                    continue                                   # no bend sharper than 90 degrees
                ng = g + COST[m] + BEND_COST * turn
                if soft is not None and soft[k][ni, nj]:
                    ng += SOFT_COST
                ns = idx(k, ni, nj)
                if ng < best[ns] - 1e-4:
                    best[ns] = ng
                    came[ns] = st
                    dirs[ns] = m
                    heapq.heappush(pq, (ng + HWEIGHT * h(ni, nj), ng, k, ni, nj))
            if not vblk[i, j] and (k, i, j) not in src and not blk[1 - k][i, j]:
                ns = idx(1 - k, i, j)
                ng = g + VIA_COST + (10 * SOFT_COST if svia is not None and svia[i, j] else 0)
                if ng < best[ns] - 1e-4:
                    best[ns] = ng
                    came[ns] = st
                    dirs[ns] = 8
                    heapq.heappush(pq, (ng + HWEIGHT * h(i, j), ng, 1 - k, i, j))
        return None

    def blockers(self, net_name, isl_a, isl_b):
        """the links of this run that the cheapest way through them crosses, or None"""
        ni = self.b.FindNet(net_name)
        net = ni.GetNetCode()
        cls = netclass_of(net_name)
        w = WIDTHS.get(cls, 0.127)
        cl = max(0.1, NETCLASSES[cls][0])
        src = self.cells(self.anchors(isl_a, net, cl))
        dst = self.cells(self.anchors(isl_b, net, cl))
        if not src or not dst:
            return None
        path = self.search(net, self.get_maps(w / 2, cl), src, dst, set(), self.get_maps0(w / 2, cl))
        if not path:
            return None
        cells = [st[:3] for st in path]
        cells += [(2, b[1], b[2]) for a, b in zip(path, path[1:]) if a[0] != b[0]]
        return self.links_at(cells, w / 2, cl)

    def route(self, net_name, isl_a, isl_b):
        ni = self.b.FindNet(net_name)
        net = ni.GetNetCode()
        cls = netclass_of(net_name)
        w = WIDTHS.get(cls, 0.127)
        cl = max(0.1, NETCLASSES[cls][0])
        mp = self.get_maps(w / 2, cl)
        src = self.cells(self.anchors(isl_a, net, cl))
        dst = self.cells(self.anchors(isl_b, net, cl))
        if not src or not dst:
            return "an island has no place to start from inside the region"
        extra = set()
        LAY = (pcbnew.F_Cu, pcbnew.B_Cu)
        for attempt in range(6):
            self.limit_hit = False
            path = self.search(net, mp, src, dst, extra)
            if not path:
                if self.limit_hit:
                    return "no path within the search limit"
                return "no path" if attempt == 0 else "no path that passes the exact check"
            # ---- to geometry
            segs, vias = [], []                    # (layer index, a, e, width), (x, y)
            c0, a0, s0 = src[path[0][:3]]
            cN, aN, sN = dst[path[-1][:3]]

            def lead(a, s):
                k, x, y, ray = a
                if s and ray:
                    q = (x + ray[0] * s * RES, y + ray[1] * s * RES)
                    return [(k, (x, y), q, ray[3])], q
                return [], (x, y)
            l0, p0 = lead(a0, s0)
            lN, pN = lead(aN, sN)
            pts = [(st[0], self.xy(st[1], st[2])) for st in path]
            pts[0] = (pts[0][0], p0)
            pts[-1] = (pts[-1][0], pN)
            segs += l0
            run = [pts[0]]
            for q in pts[1:]:
                if q[0] != run[-1][0]:
                    vias.append(run[-1][1])
                    for u, v in zip(run, run[1:]):
                        segs.append((u[0], u[1], v[1], w))
                    run = [(q[0], run[-1][1])]
                else:
                    run.append(q)
            for u, v in zip(run, run[1:]):
                segs.append((u[0], u[1], v[1], w))
            segs += lN
            # merge collinear
            merged = []
            for s in segs:
                if math.dist(s[1], s[2]) < 1e-9:
                    continue
                if merged and merged[-1][0] == s[0] and abs(merged[-1][3] - s[3]) < 1e-9 and math.dist(merged[-1][2], s[1]) < 1e-9:
                    a, m, e = merged[-1][1], merged[-1][2], s[2]
                    cross = (m[0] - a[0]) * (e[1] - m[1]) - (m[1] - a[1]) * (e[0] - m[0])
                    dot = (m[0] - a[0]) * (e[0] - m[0]) + (m[1] - a[1]) * (e[1] - m[1])
                    if abs(cross) < 1e-7 and dot > 0:
                        merged[-1] = (s[0], a, e, s[3])
                        continue
                merged.append(s)
            # ---- exact check
            bad = False
            for (k, a, e, ww) in merged:
                if not self.seg_ok(a, e, ww, LAY[k], net, cl):
                    bad = True
                    n = max(1, int(math.dist(a, e) / RES))
                    for t in range(n + 1):
                        c = (k,) + self.cell(a[0] + (e[0] - a[0]) * t / n, a[1] + (e[1] - a[1]) * t / n)
                        if c not in src and c not in dst:
                            extra.add(c)
            for p in vias:
                if not self.via_ok(p, net, cl):
                    bad = True
                    i, j = self.cell(*p)
                    for di in (-1, 0, 1):
                        for dj in (-1, 0, 1):
                            extra.add((2, i + di, j + dj))
            if bad:
                continue
            # ---- add
            link = dict(net=net_name, board=[], geo=[])
            self.links.append(link)
            for (k, a, e, ww) in merged:
                t = pcbnew.PCB_TRACK(self.b)
                t.SetStart(self.pt(*a)); t.SetEnd(self.pt(*e)); t.SetWidth(int(round(ww * NM))); t.SetLayer(LAY[k]); t.SetNet(ni)
                self.b.Add(t)
                self.fx.tracks.append(t)
                self.added.append(t)
                link["board"].append(t)
                link["geo"].append(("s", (k,), (a[0], a[1], e[0], e[1], ww / 2), cl, net, 0))
                self.add_item(link["geo"][-1])
            for p in vias:
                v = pcbnew.PCB_VIA(self.b)
                v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                v.SetPosition(self.pt(*p)); v.SetWidth(pcbnew.F_Cu, int(VIA_D * NM)); v.SetDrill(int(VIA_DRILL * NM))
                v.SetNet(ni); v.SetIsFree(True)
                self.b.Add(v)
                self.fx.vias.append(v)
                self.added.append(v)
                link["board"].append(v)
                link["geo"].append(("c", (0, 1, 2), (p[0], p[1], VIA_D / 2), cl, net, VIA_DRILL / 2))
                self.add_item(link["geo"][-1])
            self.fx.rebuild()
            return (sum(math.dist(s[1], s[2]) for s in merged), len(vias))
        return "no path that passes the exact check"


def main(src, drc, dst, region, only, skip, limit, rr=False, order="short", first=()):
    b = pcbnew.LoadBoard(src)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    R = Router(b, region)
    jobs = []
    for u in json.load(open(drc))["unconnected_items"]:
        its = u["items"]
        net = re.search(r"\[([^\]]+)\]", its[0]["description"]).group(1)
        if (only and net not in only) or net in skip:
            continue
        ps = [V(int(round(i["pos"]["x"] * NM)), int(round(i["pos"]["y"] * NM))) for i in its]
        jobs.append((math.hypot(ps[0].x - ps[1].x, ps[0].y - ps[1].y), net, ps))
    # shortest first packs the short radial links in and leaves no way round for the nets that leave
    # the block on the wrong side; --order long routes those first, while the moat is still empty
    jobs.sort(key=lambda j: j[0], reverse=(order == "long"))
    # --first: nets that leave the copied block on the far side from where they are needed go first,
    # while the moat is empty; the short radial links that follow can hop over them with vias
    jobs = [j for j in jobs if j[1] in first] + [j for j in jobs if j[1] not in first]
    by_net = {}
    for t in b.GetTracks():
        by_net.setdefault(t.GetNetname(), []).append(t)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            by_net.setdefault(p.GetNetname(), []).append(p)

    def find(net, p):
        best, bd = None, 1e18
        for it in by_net.get(net, []):
            if it.Type() == pcbnew.PCB_VIA_T or it.Type() == pcbnew.PCB_PAD_T:
                d = (it.GetPosition() - p).EuclideanNorm()
            else:
                d = min((it.GetStart() - p).EuclideanNorm(), (it.GetEnd() - p).EuclideanNorm(), (it.GetPosition() - p).EuclideanNorm())
                if it.HitTest(p):
                    d = 0
            if d < bd:
                best, bd = it, d
        return best

    done = 0
    queue = list(jobs[:limit or None])
    failed, rips, ripped_n = [], 0, {}
    job_of = {}                                                # id(link) -> the job that made it
    while queue:
        dist, net, ps = queue.pop(0)
        ia, ib = find(net, ps[0]), find(net, ps[1])
        if ia is None or ib is None:
            print("   %-26s items not found" % net)
            failed.append((dist, net, ps, "items not found"))
            continue
        A, Bi = R.island(ia), R.island(ib)
        if any(x.m_Uuid == ib.m_Uuid for x in A):
            continue                                            # joined by an earlier link
        res = R.route(net, A, Bi)
        if not isinstance(res, tuple) and rr and res.startswith("no path") and rips < 80:
            blk = R.blockers(net, A, Bi)
            # (keeping the --first links out of rip-up was tried: 21 connections left instead of 7)
            if blk and len(blk) <= MAX_RIP:
                names = [ln["net"] for ln in blk]
                back = [job_of[id(ln)] for ln in blk]
                R.rip(blk)
                b.BuildConnectivity()
                rips += len(blk)
                A, Bi = R.island(find(net, ps[0])), R.island(find(net, ps[1]))
                res = R.route(net, A, Bi)
                print("   %-26s took out %s" % (net, ", ".join(names)))
                for j in back:
                    ripped_n[j[1]] = ripped_n.get(j[1], 0) + 1
                    if ripped_n[j[1]] <= 3:
                        queue.append(j)
                    else:
                        failed.append(j + ("taken out three times",))
        if isinstance(res, tuple):
            done += 1
            job_of[id(R.links[-1])] = (dist, net, ps)
            b.BuildConnectivity()
            print("   %-26s %5.1f mm, %d vias" % (net, res[0], res[1]))
        else:
            failed.append((dist, net, ps, res))
            print("   %-26s NOT ROUTED (%s; %.1f mm apart)" % (net, res, dist / NM))
        sys.stdout.flush()
    fail = len(failed)
    for z in b.Zones():
        z.UnFill()
    b.Save(dst)
    print(f"link_router: {done} connections made, {fail} left -> {dst}")


if __name__ == "__main__":
    a = sys.argv[1:]
    rr = "--rr" in a
    a = [x for x in a if x != "--rr"]
    opt, pos = {}, []
    i = 0
    while i < len(a):
        if a[i].startswith("--"):
            opt[a[i]] = a[i + 1]; i += 2
        else:
            pos.append(a[i]); i += 1
    reg = tuple(float(v) for v in opt.get("--region", "-21,-20,19,24").split(","))
    main(pos[0], pos[1], pos[2], reg, set(opt.get("--only", "").split(",")) - {""}, set(opt.get("--skip", "").split(",")) - {""},
         int(opt.get("--max", 0)), rr, opt.get("--order", "short"), set(opt.get("--first", "").split(",")) - {""})
    sys.stdout.flush()
    os._exit(0)
