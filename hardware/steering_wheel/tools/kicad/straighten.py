"""Straighten routed copper: fewer bends, 0 / 45 / 90 degree segments only (KiCad's Python).

    /usr/bin/python3 tools/kicad/straighten.py BOARD OUT [--ref OLD_BOARD] [--passes 4]

Works on the tracks that are not in --ref (without --ref: every unlocked track), so copper that
was routed by hand stays untouched. A chain is a run of segments of one net, layer and width that
meet two by two at plain vertices (no via, no pad, no third track). In every chain:

  1. collinear neighbours are merged;
  2. a run of short (< 0.3 mm) or off-angle segments between two octilinear segments that are
     not parallel is replaced by extending those two to their intersection: a rounded or
     stair-stepped corner becomes one corner;
  3. an off-angle segment that is left gets a dogleg (one straight + one 45 degree piece)
     between its unchanged end points.

Every replacement is checked with the exact geometry (SHAPE::Collide): net-class clearance to all
other copper on the layer, the board's hole clearance to every foreign hole, and it is dropped if
either fails. Nothing is moved off a pad or via, and no net changes.
"""
import math
import os
import sys
from collections import defaultdict

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hole_gap_fix import Fixer, MM, V, inflated  # noqa: E402

SHORT = MM(0.3)
TOL = 0.5          # degrees


def octi(dx, dy):
    if dx == 0 and dy == 0:
        return False
    d = math.degrees(math.atan2(dy, dx)) % 45
    return min(d, 45 - d) < TOL


def key(p):
    return (p.x, p.y)


def C(p):
    """a copy: GetStart() / GetEnd() hand out references into the track, which change with it"""
    return V(p.x, p.y)


def uid(t):
    """identity that survives pcbnew handing out a new Python wrapper for the same item"""
    return t.m_Uuid.AsString()


class Straightener:
    def __init__(self, board, eligible, hole_limit=0.2):
        self.b = board
        self.fx = Fixer(board, hole_limit, 0.1)
        self.ok = eligible                         # uuids of the tracks we may change
        self.removed = []
        self.stats = defaultdict(int)
        self.index()

    def index(self):
        self.at = defaultdict(list)                # (net, layer, x, y) -> tracks ending there
        self.fx.tracks = [t for t in self.b.GetTracks() if t.GetClass() == "PCB_TRACK"]
        for t in self.fx.tracks:
            for p in (t.GetStart(), t.GetEnd()):
                self.at[(t.GetNetCode(), t.GetLayer()) + key(p)].append(t)
        self.fx.rebuild()
        self.fixed_pts = set()
        for v in self.fx.vias:
            self.fixed_pts.add(key(v.GetPosition()))

    def plain(self, t, p):
        """the other track at vertex p if p is a plain two-track vertex we may edit, else None"""
        lst = self.at[(t.GetNetCode(), t.GetLayer()) + key(p)]
        if len(lst) != 2 or key(p) in self.fixed_pts:
            return None
        o = lst[0] if lst[1] is t else lst[1]
        if uid(o) not in self.ok or o.GetWidth() != t.GetWidth():
            return None
        box = pcbnew.BOX2I(V(p.x - 10, p.y - 10), V(20, 20))
        for pad in self.fx.idx.near(-2, box):
            if pad.IsOnLayer(t.GetLayer()) and pad.HitTest(p):
                return None
        for v in self.fx.idx.near(-1, box):       # a via the track ends inside without being centred
            if v.HitTest(p):
                return None
        # a T junction where a third track merely overlaps p
        for o2 in self.fx.idx.near(t.GetLayer(), box):
            if o2 is not t and o2 is not o and o2.GetNetCode() == t.GetNetCode() and o2.HitTest(p):
                return None
        return o

    def legal(self, segs, net, layer, width, skip):
        own = None
        for a, e in segs:
            if a == e:
                continue
            sh = pcbnew.SHAPE_SEGMENT(a, e, width)
            bb = sh.BBox()
            if own is None:
                probe = pcbnew.PCB_TRACK(self.b)
                probe.SetStart(a); probe.SetEnd(e); probe.SetWidth(width); probe.SetLayer(layer); probe.SetNetCode(net)
                own = probe.GetOwnClearance(layer)
            if self.fx.copper_conflicts(sh, net, layer, bb, own, skip):
                return False
            if self.fx.bad_holes(sh, net, bb, exclude=None):
                return False
        return True

    def chain_from(self, t):
        """ordered [(track, start, end)] of the chain through t"""
        def walk(tr, p):
            out = []
            while True:
                o = self.plain(tr, p)
                if o is None or o is t or any(o is x[0] for x in out):
                    return out
                q = C(o.GetEnd() if key(o.GetStart()) == key(p) else o.GetStart())
                out.append((o, C(p), C(q)))
                tr, p = o, q
        back = walk(t, C(t.GetStart()))
        fwd = walk(t, C(t.GetEnd()))
        chain = [(o, e, s) for (o, s, e) in reversed(back)] + [(t, C(t.GetStart()), C(t.GetEnd()))] + fwd
        return chain

    def chains(self):
        seen = set()
        for t in list(self.fx.tracks):
            if id(t) in seen or uid(t) not in self.ok:
                continue
            ch = self.chain_from(t)
            for o, _, _ in ch:
                seen.add(id(o))
            yield ch

    def set_seg(self, t, a, e):
        a, e = C(a), C(e)
        t.SetStart(a); t.SetEnd(e)

    def drop(self, t):
        self.b.Remove(t)
        t.thisown = 0
        self.removed.append(t)
        self.ok.discard(uid(t))

    # ---------------------------------------------------------------- passes
    def merge_collinear(self):
        n = 0
        for ch in list(self.chains()):
            i = 0
            while i + 1 < len(ch):
                (t1, a, b1), (t2, b2, c) = ch[i], ch[i + 1]
                d1 = (b1.x - a.x, b1.y - a.y); d2 = (c.x - b2.x, c.y - b2.y)
                cross = d1[0] * d2[1] - d1[1] * d2[0]
                dot = d1[0] * d2[0] + d1[1] * d2[1]
                if dot > 0 and abs(cross) <= 1e-4 * math.hypot(*d1) * math.hypot(*d2) + 4:
                    self.set_seg(t1, a, c)
                    self.drop(t2)
                    ch[i] = (t1, a, c)
                    del ch[i + 1]
                    n += 1
                else:
                    i += 1
        self.stats["collinear merged"] += n
        self.index()
        return n

    def corners(self):
        n = 0
        for ch in list(self.chains()):
            if len(ch) < 3:
                continue
            good = [octi(e.x - s.x, e.y - s.y) and math.hypot(e.x - s.x, e.y - s.y) >= SHORT for (_, s, e) in ch]
            i = 0
            while i < len(ch):
                if good[i]:
                    i += 1
                    continue
                j = i
                while j < len(ch) and not good[j]:
                    j += 1
                if i == 0 or j == len(ch):          # run touches the chain end: nothing to extend
                    i = j
                    continue
                (t1, a, b), (t2, c, d) = ch[i - 1], ch[j]
                d1 = (b.x - a.x, b.y - a.y); d2 = (d.x - c.x, d.y - c.y)
                den = d1[0] * d2[1] - d1[1] * d2[0]
                if abs(den) < 1e-6 * math.hypot(*d1) * math.hypot(*d2):
                    i = j
                    continue                         # parallel: a jog, not a corner
                s = ((c.x - a.x) * d2[1] - (c.y - a.y) * d2[0]) / den
                u = ((c.x - a.x) * d1[1] - (c.y - a.y) * d1[0]) / den
                x = V(int(round(a.x + s * d1[0])), int(round(a.y + s * d1[1])))
                run = sum(math.hypot(e.x - st.x, e.y - st.y) for (_, st, e) in ch[i:j])
                # the corner must lie ahead of the first segment and before the second one, near the run
                if s <= 0.05 or u >= 0.95 or math.hypot(x.x - b.x, x.y - b.y) > 2 * run + MM(0.2) or math.hypot(x.x - c.x, x.y - c.y) > 2 * run + MM(0.2):
                    i = j
                    continue
                skip = {id(t) for (t, _, _) in ch[i - 1:j + 1]}
                if self.legal([(a, x), (x, d)], t1.GetNetCode(), t1.GetLayer(), t1.GetWidth(), skip):
                    self.set_seg(t1, a, x)
                    self.set_seg(t2, x, d)
                    for (t, _, _) in ch[i:j]:
                        self.drop(t)
                    ch[i - 1] = (t1, a, x)
                    ch[j] = (t2, x, d)
                    del ch[i:j]
                    del good[i:j]
                    n += 1
                else:
                    self.stats["corner kept as drawn (clearance)"] += 1
                    i = j
        self.stats["corners squared"] += n
        self.index()
        return n

    def doglegs(self):
        n = 0
        for t in list(self.fx.tracks):
            if uid(t) not in self.ok:
                continue
            a, e = C(t.GetStart()), C(t.GetEnd())
            dx, dy = e.x - a.x, e.y - a.y
            if octi(dx, dy) or math.hypot(dx, dy) < MM(0.05):
                continue
            sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
            m = min(abs(dx), abs(dy))
            if abs(dx) >= abs(dy):
                cands = [V(a.x + sx * (abs(dx) - m), a.y), V(a.x + sx * m, e.y)]
            else:
                cands = [V(a.x, a.y + sy * (abs(dy) - m)), V(e.x, a.y + sy * m)]
            done = False
            for mid in cands:
                if self.legal([(a, mid), (mid, e)], t.GetNetCode(), t.GetLayer(), t.GetWidth(), {id(t)}):
                    t2 = t.Duplicate()
                    self.set_seg(t, a, mid)
                    self.set_seg(t2, mid, e)
                    self.b.Add(t2)
                    self.ok.add(uid(t2))
                    n += 1
                    done = True
                    break
            if not done:
                self.stats["off-angle kept as drawn (clearance)"] += 1
        self.stats["doglegs"] += n
        self.index()
        return n


def seg_key(t):
    a = (round(t.GetStart().x, -3), round(t.GetStart().y, -3))
    e = (round(t.GetEnd().x, -3), round(t.GetEnd().y, -3))
    return (t.GetLayer(),) + min(a, e) + max(a, e)


def main(src, dst, ref=None, passes=4):
    b = pcbnew.LoadBoard(src)
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    if ref:
        old = {seg_key(t) for t in pcbnew.LoadBoard(ref).GetTracks() if t.GetClass() == "PCB_TRACK"}
        ok = {uid(t) for t in tracks if seg_key(t) not in old}
    else:
        ok = {uid(t) for t in tracks if not t.IsLocked()}
    print(f"straighten: {len(ok)} of {len(tracks)} track segments may change")
    st = Straightener(b, ok)
    for k in range(passes):
        n = st.merge_collinear() + st.corners()
        if k == passes - 1 or n == 0:
            n += st.doglegs()
            st.merge_collinear()
        if n == 0:
            break
    for z in b.Zones():
        z.UnFill()
    b.Save(dst)
    print("   " + ", ".join("%s: %d" % kv for kv in sorted(st.stats.items())))
    print(f"   {len([t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK'])} track segments -> {dst}")


if __name__ == "__main__":
    a = sys.argv[1:]
    opt, pos = {}, []
    i = 0
    while i < len(a):
        if a[i].startswith("--"):
            opt[a[i]] = a[i + 1]; i += 2
        else:
            pos.append(a[i]); i += 1
    main(pos[0], pos[1], opt.get("--ref"), int(opt.get("--passes", 4)))
    sys.stdout.flush()
    os._exit(0)
