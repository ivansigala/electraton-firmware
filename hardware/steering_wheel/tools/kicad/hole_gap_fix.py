"""Open up hole-to-track gaps that are below the fab's limit by nudging tracks.

    /usr/bin/python3 hole_gap_fix.py board.kicad_pcb [--limit 0.2] [--min-width 0.1]
                                     [--apply OUT.kicad_pcb] [--region REF] [--bga REF]

For every (hole, track) pair of different nets whose hole-wall-to-track-edge gap is below
--limit (default JLC's 0.2 mm for via hole to track), try in this order:

  1. translate the track segment perpendicular to itself, away from the hole, by the
     smallest step that clears every hole it is close to; ends that sit in a pad or a via
     just slide inside it, ends that meet other tracks pull those track ends along;
  2. the same, with the segment narrowed to --min-width first (gains half the width
     difference on each side);

  3. (pass 2) rip the whole run of segments the track belongs to, between its two anchors,
     and re-route it on the BGA's ball lattice (--bga, default U201): straight and diagonal
     moves between lattice points, each move checked exactly, shortest clean path wins;

and keep the first candidate whose exact geometry (SHAPE::Collide) keeps net-class copper
clearance to every other track, via and pad on the layer, keeps --limit to every other
hole, and leaves both ends connected. Pairs that no candidate fixes are reported as
"pinned", with what is on each side, so a person can decide between re-routing and a
smaller drill.

Without --apply nothing is written. Needs KiCad's own Python (import pcbnew).
"""
import math
import sys
from collections import defaultdict

import pcbnew

V = pcbnew.VECTOR2I
MM = pcbnew.FromMM
EPS_NM = 2000          # 2 um margin on top of the limit, against rounding at the fab
CELL = MM(1.0)


def tomm(nm):
    return nm / 1e6


def _pt_seg_dist(p, a, b):
    ax, ay, bx, by, px, py = a.x, a.y, b.x, b.y, p.x, p.y
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - ax, py - ay)
    u = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + u * dx), py - (ay + u * dy))


def _line_intersect(p, d, q, e):
    """point where line p + s*d meets line q + u*e (floats), or None when parallel"""
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9:
        return None
    s = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + s * d[0], p[1] + s * d[1])


def inflated(bb, d):
    return pcbnew.BOX2I(V(bb.GetLeft() - d, bb.GetTop() - d), V(bb.GetWidth() + 2 * d, bb.GetHeight() + 2 * d))


class Index:
    """coarse grid of items by bbox, per layer id (-1 = through hole objects)"""

    def __init__(self):
        self.cells = defaultdict(list)

    @staticmethod
    def _range(bb):
        return (bb.GetLeft() // CELL, bb.GetRight() // CELL + 1, bb.GetTop() // CELL, bb.GetBottom() // CELL + 1)

    def add(self, key, bb, item):
        x0, x1, y0, y1 = self._range(bb)
        for i in range(x0, x1):
            for j in range(y0, y1):
                self.cells[(key, i, j)].append(item)

    def near(self, key, bb):
        x0, x1, y0, y1 = self._range(bb)
        out, seen = [], set()
        for i in range(x0, x1):
            for j in range(y0, y1):
                for it in self.cells.get((key, i, j), ()):
                    if id(it) not in seen:
                        seen.add(id(it))
                        out.append(it)
        return out


class Fixer:
    def __init__(self, board, limit_mm, min_width_mm, region=None):
        self.b = board
        self.limit = MM(limit_mm)
        self.min_w = MM(min_width_mm)
        self.cu = list(pcbnew.LSET.AllCuMask(board.GetCopperLayerCount()).CuStack())
        self.tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
        self.arcs = [t for t in board.GetTracks() if t.GetClass() == "PCB_ARC"]
        self.vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
        self.pads = [p for fp in board.Footprints() for p in fp.Pads()]
        self.region = None
        if region:
            fp = board.FindFootprintByReference(region)
            bb = fp.GetBoundingBox(False, False)
            bb.Inflate(MM(2.0))
            self.region = bb
        self.rebuild()

    # ---- geometry helpers -------------------------------------------------------------
    @staticmethod
    def seg_shape(a, bpt, w):
        return pcbnew.SHAPE_SEGMENT(a, bpt, w)

    def holes(self):
        """(hole shape, bbox, net, item) of every through hole; pad slots keep their real shape"""
        out = []
        for v in self.vias:
            r = v.GetDrillValue() // 2
            c = v.GetPosition()
            out.append((pcbnew.SHAPE_CIRCLE(c, r), pcbnew.BOX2I(V(c.x - r, c.y - r), V(2 * r, 2 * r)), v.GetNetCode(), v))
        for p in self.pads:
            if p.GetDrillSize().x > 0 and p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                hs = p.GetEffectiveHoleShape()
                out.append((hs, hs.BBox(), p.GetNetCode(), p))
        return out

    def rebuild(self):
        self.idx = Index()
        for t in self.tracks + self.arcs:
            self.idx.add(t.GetLayer(), t.GetBoundingBox(), t)
        for v in self.vias:
            self.idx.add(-1, v.GetBoundingBox(), v)
        for p in self.pads:
            self.idx.add(-2, p.GetBoundingBox(), p)
        self.hole_list = self.holes()
        self.hidx = Index()
        for h in self.hole_list:
            self.hidx.add(-3, h[1], h)

    def hole_gap(self, shape, hole):
        """actual gap between a shape and a hole circle (nm), may be negative"""
        probe = hole[0]
        # SHAPE::Collide with actual distance is not exposed; bisect on clearance
        if not shape.Collide(probe, self.limit + MM(0.3)):
            return self.limit + MM(0.3)
        lo, hi = -MM(1.0), self.limit + MM(0.3)
        for _ in range(22):
            mid = (lo + hi) // 2
            if shape.Collide(probe, mid):
                hi = mid
            else:
                lo = mid
        return lo

    # ---- the check -------------------------------------------------------------------
    def offenders(self):
        """[(track, [hole...])] below the limit, different nets, within region"""
        out = []
        for t in self.tracks:
            if self.region and not self.region.Intersects(t.GetBoundingBox()):
                continue
            bad = self.bad_holes(t.GetEffectiveShape(), t.GetNetCode(), t.GetBoundingBox(), exclude=None)
            if bad:
                out.append((t, bad))
        return out

    def bad_holes(self, shape, net, bb, exclude, margin=0):
        bb = inflated(bb, self.limit + MM(0.05))
        bad = []
        for h in self.hidx.near(-3, bb):
            hs, _, hnet, it = h
            if hnet == net or it is exclude:
                continue
            if shape.Collide(hs, self.limit + margin - 1):
                bad.append(h)
        return bad

    def copper_conflicts(self, shape, net, layer, bb, own_cl, skip):
        """other-net copper items on layer within class clearance of shape"""
        bb = inflated(bb, MM(0.4))
        out = []
        for t in self.idx.near(layer, bb):
            if t.GetNetCode() == net or id(t) in skip:
                continue
            cl = max(own_cl, t.GetOwnClearance(layer))
            if shape.Collide(t.GetEffectiveShape(), cl - 1):
                out.append(t)
        for v in self.idx.near(-1, bb):
            if v.GetNetCode() == net:
                continue
            cl = max(own_cl, v.GetOwnClearance(layer))
            if shape.Collide(pcbnew.SHAPE_CIRCLE(v.GetPosition(), v.GetWidth(layer) // 2), cl - 1):
                out.append(v)
        for p in self.idx.near(-2, bb):
            if p.GetNetCode() == net or not p.IsOnLayer(layer):
                continue
            cl = max(own_cl, p.GetOwnClearance(layer))
            if shape.Collide(p.GetEffectiveShape(layer), cl - 1):
                out.append(p)
        return out

    def copper_conflict(self, *a):
        c = self.copper_conflicts(*a)
        return c[0] if c else None

    # ---- junctions -------------------------------------------------------------------
    def anchors_at(self, pt, net, layer, t, slack=0):
        """(anchored, neighbours): anchored when pt lies in a same-net via, pad, or inside the
        body of a same-net track (an overlap join); neighbours are the same-net tracks that
        end exactly at pt, other than t. slack shrinks the anchor shapes, so a point that is
        anchored with slack stays anchored after a move of up to slack."""
        box = pcbnew.BOX2I(V(pt.x - 10, pt.y - 10), V(20, 20))
        anchored = False
        for v in self.idx.near(-1, box):
            if v.GetNetCode() == net and (v.GetPosition() - pt).EuclideanNorm() <= v.GetWidth(layer) // 2 - slack:
                anchored = True
        for p in self.idx.near(-2, box):
            if p.GetNetCode() == net and p.IsOnLayer(layer) and \
                    p.GetEffectiveShape(layer).Collide(pcbnew.SHAPE_CIRCLE(pt, 0), -slack):
                anchored = True
        nbrs = []
        for o in self.idx.near(layer, box):
            if o is t or o.GetNetCode() != net or o.GetClass() != "PCB_TRACK":
                continue
            if (o.GetStart() - pt).EuclideanNorm() <= 10:
                nbrs.append((o, "start"))
            elif (o.GetEnd() - pt).EuclideanNorm() <= 10:
                nbrs.append((o, "end"))
            elif _pt_seg_dist(pt, o.GetStart(), o.GetEnd()) <= o.GetWidth() // 2 - slack:
                anchored = True          # overlap join: pt sits inside o's copper
        return anchored, nbrs

    def via_centred(self, pt, net, layer):
        """True when pt is the centre of a same-net via (KiCad warns about track ends that sit
        in a via off its centre, so such an end is kept where it is)"""
        box = pcbnew.BOX2I(V(pt.x - 10, pt.y - 10), V(20, 20))
        return any(v.GetNetCode() == net and (v.GetPosition() - pt).EuclideanNorm() <= 10
                   for v in self.idx.near(-1, box))

    def point_connected(self, pt, net, layer, t):
        anchored, nbrs = self.anchors_at(pt, net, layer, t)
        return anchored or bool(nbrs)

    # ---- one segment -----------------------------------------------------------------
    def try_fix(self, t, holes):
        a, e = t.GetStart(), t.GetEnd()
        net, layer, w0 = t.GetNetCode(), t.GetLayer(), t.GetWidth()
        own_cl = t.GetOwnClearance(layer)
        L = (e - a).EuclideanNorm()
        if L < 1000:
            return None, "zero-length segment"
        ux, uy = (e.x - a.x) / L, (e.y - a.y) / L
        nx, ny = -uy, ux
        # side of each offending hole
        sides = set()
        for hs, hb, _, _ in holes:
            c = hb.GetCenter()
            s = (c.x - a.x) * nx + (c.y - a.y) * ny
            sides.add(1 if s > 0 else -1)
        if len(sides) == 2:
            dirs = [0]            # pinned both sides: only narrowing can help
        else:
            dirs = [-sides.pop()]
        anch_a, nbr_a = self.anchors_at(a, net, layer, t)
        anch_e, nbr_e = self.anchors_at(e, net, layer, t)
        fix_a, fix_e = self.via_centred(a, net, layer), self.via_centred(e, net, layer)
        if fix_a and fix_e:
            dirs = [0]            # both ends on via centres: the segment cannot move
        widths = [w0] + ([self.min_w] if w0 > self.min_w else [])
        for w in widths:
            for d in dirs:
                steps = [0] if d == 0 else list(range(int(MM(0.005)), int(MM(0.12)) + 1, int(MM(0.0025))))
                for s in steps:
                    sa, se = (0 if fix_a else s), (0 if fix_e else s)
                    na = V(int(a.x + d * nx * sa), int(a.y + d * ny * sa))
                    ne = V(int(e.x + d * nx * se), int(e.y + d * ny * se))
                    res, plan = self.candidate_ok(t, na, ne, w, net, layer, own_cl, anch_a, nbr_a, anch_e, nbr_e,
                                                  (ux, uy))
                    if res == "ok":
                        return plan, None
                    if res == "blocked":
                        break         # further out in the same direction only gets worse
        return None, "pinned"

    def candidate_ok(self, t, na, ne, w, net, layer, own_cl, anch_a, nbr_a, anch_e, nbr_e, u):
        """-> ("ok", plan) | ("short", None) | ("blocked", None)
        A junction with a single non-parallel neighbour slides along that neighbour's line
        (the neighbour keeps its direction and only changes length); any other junction is
        pulled, which puts a small jog in the neighbour."""
        ends = []
        for pt, anchored, nbrs, orig in ((na, anch_a, nbr_a, t.GetStart()), (ne, anch_e, nbr_e, t.GetEnd())):
            if not anchored and len(nbrs) == 1 and pt != orig:
                o, which = nbrs[0]
                far = o.GetEnd() if which == "start" else o.GetStart()
                near = o.GetStart() if which == "start" else o.GetEnd()
                e = (near.x - far.x, near.y - far.y)
                other = ne if pt is na else na
                u2 = (pt.x - other.x, pt.y - other.y)
                x = _line_intersect((pt.x, pt.y), u2, (far.x, far.y), e)
                if x is not None:
                    # the junction must stay on o's side of its far end
                    if (x[0] - far.x) * e[0] + (x[1] - far.y) * e[1] > 0:
                        pt = V(int(round(x[0])), int(round(x[1])))
                    else:
                        return "blocked", None
            ends.append(pt)
        na, ne = ends
        shape = self.seg_shape(na, ne, w)
        bb = shape.BBox()
        skip = {id(t)} | {id(o) for o, _ in nbr_a} | {id(o) for o, _ in nbr_e}
        # hole gaps of the moved segment itself (aim EPS beyond the limit)
        if self.bad_holes(shape, net, bb, None, EPS_NM):
            return "short", None      # not far enough yet
        if self.copper_conflict(shape, net, layer, bb, own_cl, skip):
            return "blocked", None
        # ends still connected
        if anch_a:
            if not self.anchor_holds(na, net, layer, t):
                return "blocked", None
        elif not nbr_a:
            return "blocked", None
        if anch_e:
            if not self.anchor_holds(ne, net, layer, t):
                return "blocked", None
        elif not nbr_e:
            return "blocked", None
        # pulled neighbour ends
        for pt, anchored, nbrs in ((na, anch_a, nbr_a), (ne, anch_e, nbr_e)):
            if anchored:
                continue
            for o, which in nbrs:
                oa, oe = o.GetStart(), o.GetEnd()
                if which == "start":
                    oa = pt
                else:
                    oe = pt
                if (oe - oa).EuclideanNorm() < 1000:
                    return "blocked", None
                oshape = self.seg_shape(oa, oe, o.GetWidth())
                obb = oshape.BBox()
                ocl = o.GetOwnClearance(layer)
                # a pulled neighbour may keep the violations it already had (it gets its
                # own turn) but must not acquire new ones
                old = o.GetEffectiveShape()
                had_h = {id(h[3]) for h in self.bad_holes(old, net, old.BBox(), None)}
                if any(id(h[3]) not in had_h for h in self.bad_holes(oshape, net, obb, None)):
                    return "blocked", None
                had_c = {id(c) for c in self.copper_conflicts(old, net, layer, old.BBox(), ocl, skip)}
                if any(id(c) not in had_c for c in self.copper_conflicts(oshape, net, layer, obb, ocl, skip)):
                    return "blocked", None
        return "ok", (na, ne, w, nbr_a if not anch_a else [], nbr_e if not anch_e else [])

    def anchor_holds(self, pt, net, layer, t):
        anchored, _ = self.anchors_at(pt, net, layer, t)
        return anchored

    def apply(self, t, plan):
        na, ne, w, nbr_a, nbr_e = plan
        for o, which in nbr_a:
            (o.SetStart if which == "start" else o.SetEnd)(na)
        for o, which in nbr_e:
            (o.SetStart if which == "start" else o.SetEnd)(ne)
        t.SetStart(na)
        t.SetEnd(ne)
        t.SetWidth(w)
        self.rebuild()

    # ---- chains: re-thread a run of segments on the ball lattice ---------------------
    def chain_of(self, t):
        """maximal run of same-net, same-layer segments joined end to end through plain
        junctions (no via/pad, exactly two tracks), with t in it -> (segments, A, B)"""
        net, layer = t.GetNetCode(), t.GetLayer()
        chain = [t]
        ends = []
        for first_pt, first_seg in ((t.GetStart(), t), (t.GetEnd(), t)):
            pt, seg = first_pt, first_seg
            while True:
                anchored, nbrs = self.anchors_at(pt, net, layer, seg)
                if anchored or len(nbrs) != 1:
                    break
                o, which = nbrs[0]
                if any(o is c for c in chain) or (self.region and not self.region.Intersects(o.GetBoundingBox())):
                    break
                if first_pt is t.GetStart():
                    chain.insert(0, o)
                else:
                    chain.append(o)
                pt = o.GetEnd() if which == "start" else o.GetStart()
                seg = o
            ends.append(pt)
        return chain, ends[0], ends[1]

    def lattice(self, ref):
        fp = self.b.FindFootprintByReference(ref)
        pads = [p.GetPosition() for p in fp.Pads() if p.GetNumber()]
        xs = sorted({p.x for p in pads})
        pitch = min(b - a for a, b in zip(xs, xs[1:]) if b - a > MM(0.05))
        c = fp.GetPosition()
        bb = fp.GetBoundingBox(False, False)
        n = int((bb.GetWidth() // 2 + MM(1.5)) // pitch) + 1
        # the ball grid is centred on the footprint origin for an even or odd count alike:
        # take the pad nearest the origin as the lattice origin
        o = min(pads, key=lambda p: (p - c).EuclideanNorm())
        return o, pitch, n

    def edge_ok(self, p, q, w, net, layer, skip):
        shape = self.seg_shape(p, q, w)
        bb = shape.BBox()
        if self.bad_holes(shape, net, bb, None, EPS_NM):
            return False
        return not self.copper_conflicts(shape, net, layer, bb, self.cl_of(net, layer), skip)

    def cl_of(self, net, layer):
        return self.b.GetDesignSettings().m_NetSettings.GetEffectiveNetClass(
            self.b.FindNet(net).GetNetname()).GetClearance()

    def rethread(self, chain, A, B, ref):
        """shortest lattice path from A to B that is clean; -> (points, width) or None"""
        net, layer = chain[0].GetNetCode(), chain[0].GetLayer()
        skip = {id(c) for c in chain}
        o, pitch, n = self.lattice(ref)
        nodes = {}
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                nodes[(i, j)] = V(o.x + i * pitch, o.y + j * pitch)
        nodes["A"], nodes["B"] = A, B
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
        reach = MM(0.8)
        import heapq
        for w in sorted({chain[0].GetWidth(), self.min_w}, reverse=True):
            okcache = {}

            def ok(a, b):
                k = (str(a), str(b)) if str(a) <= str(b) else (str(b), str(a))
                if k not in okcache:
                    okcache[k] = self.edge_ok(nodes[a], nodes[b], w, net, layer, skip)
                return okcache[k]

            def nbrs(k):
                if k in ("A", "B"):
                    for kk, pt in nodes.items():
                        if kk not in ("A", "B") and (pt - nodes[k]).EuclideanNorm() <= reach:
                            yield kk
                    yield "B" if k == "A" else "A"
                else:
                    i, j = k
                    for di, dj in dirs:
                        kk = (i + di, j + dj)
                        if kk in nodes:
                            yield kk
                    for e in ("A", "B"):
                        if (nodes[e] - nodes[k]).EuclideanNorm() <= reach:
                            yield e

            def length(a, b):
                return (nodes[a] - nodes[b]).EuclideanNorm()

            best = {"A": 0}
            prev = {}
            heap = [(0, 0, "A", None)]
            cnt = 0
            while heap:
                d, _, k, dvec = heapq.heappop(heap)
                if k == "B":
                    break
                if d > best.get(k, 1 << 62):
                    continue
                for kk in nbrs(k):
                    if not ok(k, kk):
                        continue
                    nd = d + length(k, kk)
                    v = (nodes[kk] - nodes[k])
                    if dvec is not None and (v.x * dvec[0] + v.y * dvec[1]) < 0.99 * (v.EuclideanNorm() * math.hypot(*dvec)):
                        nd += MM(0.05)                    # bend penalty
                    if nd < best.get(kk, 1 << 62):
                        best[kk] = nd
                        prev[kk] = k
                        cnt += 1
                        heapq.heappush(heap, (nd, cnt, kk, (v.x, v.y)))
            if "B" in prev:
                path, k = ["B"], "B"
                while k != "A":
                    k = prev[k]
                    path.append(k)
                pts = [nodes[k] for k in reversed(path)]
                return self.merge_collinear(pts), w
        return None

    @staticmethod
    def merge_collinear(pts):
        out = [pts[0]]
        for p in pts[1:]:
            if len(out) >= 2:
                a, b = out[-2], out[-1]
                if (b.x - a.x) * (p.y - b.y) - (b.y - a.y) * (p.x - b.x) == 0 and \
                        (b.x - a.x) * (p.x - b.x) + (b.y - a.y) * (p.y - b.y) > 0:
                    out[-1] = p
                    continue
            out.append(p)
        return out

    def replace_chain(self, chain, pts, w):
        net, layer = chain[0].GetNetCode(), chain[0].GetLayer()
        for c in chain:
            self.b.Remove(c)
            self.tracks = [t for t in self.tracks if t is not c]
        for a, bpt in zip(pts, pts[1:]):
            nt = pcbnew.PCB_TRACK(self.b)
            nt.SetStart(a)
            nt.SetEnd(bpt)
            nt.SetWidth(w)
            nt.SetLayer(layer)
            nt.SetNetCode(net)
            nt.thisown = 0
            self.b.Add(nt)
            self.tracks.append(nt)
        self.rebuild()

    @staticmethod
    def describe(t):
        return (f"{t.GetNetname()} {t.GetLayerName()} w{tomm(t.GetWidth()):.3f} "
                f"({tomm(t.GetStart().x):.3f},{tomm(t.GetStart().y):.3f})-({tomm(t.GetEnd().x):.3f},{tomm(t.GetEnd().y):.3f})")


def main(argv):
    path = argv[0]
    opt = {"--limit": "0.2", "--min-width": "0.1", "--apply": None, "--region": None, "--bga": "U201"}
    for k in list(opt):
        if k in argv:
            opt[k] = argv[argv.index(k) + 1]
    board = pcbnew.LoadBoard(path)
    fx = Fixer(board, float(opt["--limit"]), float(opt["--min-width"]), opt["--region"])
    off = fx.offenders()
    pairs = sum(len(h) for _, h in off)
    print(f"below {opt['--limit']} mm hole-to-track: {len(off)} segments, {pairs} (segment, hole) pairs")
    moved, pinned = [], []
    for t, _ in off:
        holes = fx.bad_holes(t.GetEffectiveShape(), t.GetNetCode(), t.GetBoundingBox(), None)
        if not holes:
            continue                                   # fixed as a side effect of an earlier move
        before = fx.describe(t)
        plan, why = fx.try_fix(t, holes)
        if plan is None:
            sides = []
            for h in holes:
                g = fx.hole_gap(t.GetEffectiveShape(), h)
                c = h[1].GetCenter()
                sides.append(f"{board.FindNet(h[2]).GetNetname()} {h[3].GetClass()[4:].lower()} ({tomm(c.x):.3f},{tomm(c.y):.3f}) gap {tomm(g):.4f}")
            pinned.append((before, sides))
            continue
        na, ne, w, _, _ = plan
        shift = tomm(((na - t.GetStart())).EuclideanNorm())
        fx.apply(t, plan)
        moved.append((before, shift, tomm(w)))
    print(f"\nmoved: {len(moved)}")
    for before, shift, w in moved:
        print(f"  {before}  -> shift {shift:.4f} mm, width {w:.3f}")
    print(f"\npinned after pass 1: {len(pinned)}")
    for before, sides in pinned:
        print(f"  {before}")
        for s in sides:
            print(f"      {s}")
    # pass 2: re-thread whole chains on the ball lattice
    rethreaded, still = [], []
    done = set()
    for t, _ in fx.offenders():
        if id(t) in done:
            continue
        chain, A, B = fx.chain_of(t)
        done |= {id(c) for c in chain}
        res = fx.rethread(chain, A, B, opt["--bga"])
        desc = f"{t.GetNetname()} {t.GetLayerName()} chain of {len(chain)} ({tomm(A.x):.3f},{tomm(A.y):.3f})-({tomm(B.x):.3f},{tomm(B.y):.3f})"
        if res is None:
            still.append(desc)
            continue
        pts, w = res
        fx.replace_chain(chain, pts, w)
        rethreaded.append(f"{desc} -> {len(pts) - 1} segments, width {tomm(w):.3f}")
    print(f"\nre-threaded: {len(rethreaded)}")
    for r in rethreaded:
        print(f"  {r}")
    print(f"\nno lattice path: {len(still)}")
    for r in still:
        print(f"  {r}")
    rest = fx.offenders()
    print(f"\nremaining: {len(rest)} segments, {sum(len(h) for _, h in rest)} pairs")
    for t, holes in rest:
        print(f"  {fx.describe(t)}")
        for h in holes:
            c = h[1].GetCenter()
            print(f"      {board.FindNet(h[2]).GetNetname()} ({tomm(c.x):.3f},{tomm(c.y):.3f}) gap {tomm(fx.hole_gap(t.GetEffectiveShape(), h)):.4f}")
    if opt["--apply"]:
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        board.Save(opt["--apply"])
        print(f"saved {opt['--apply']}")
    return 0 if not rest else 1


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    sys.exit(main(args))
