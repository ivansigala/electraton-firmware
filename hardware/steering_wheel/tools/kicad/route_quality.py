"""Route-quality numbers of a board (KiCad's Python): how straight and how 45-degree it is.

    /usr/bin/python3 tools/kicad/route_quality.py BOARD [--box X0,Y0,X1,Y1] [--ref BOARD] [--max-off MM] [--list N]

Per region (inside / outside --box, given in mm from U201; the box is the block copied from the
FRDM-RW612, whose own copper has rounded corners):
  * track length at 0/90 degrees, at 45 degrees and at any other angle (0.5 degree tolerance)
  * segments shorter than 0.3 mm (jogs)
  * bends between consecutive segments of a net on a layer: 45, 90 and other
  * vias
--ref BOARD   only tracks that are NOT in the reference board are counted as "new"
--max-off MM  exit 1 if the off-angle length of new tracks outside the box exceeds MM
--list N      print the N longest off-angle segments outside the box
Segments that only leave a pad of a part mounted at an odd angle are listed like any other.
"""
import collections
import math
import sys

import pcbnew

MM = 1e6


def seg_key(t):
    a = (round(t.GetStart().x, -3), round(t.GetStart().y, -3))
    e = (round(t.GetEnd().x, -3), round(t.GetEnd().y, -3))
    return (t.GetLayer(),) + min(a, e) + max(a, e)


def angle_class(dx, dy):
    d = math.degrees(math.atan2(dy, dx)) % 90
    d = min(d, 90 - d)
    if d < 0.5:
        return "0/90"
    if abs(d - 45) < 0.5:
        return "45"
    return "other"


def main(path, box=None, ref=None, max_off=None, nlist=0):
    b = pcbnew.LoadBoard(path)
    c = b.FindFootprintByReference("U201").GetPosition()
    old = set()
    if ref:
        old = {seg_key(t) for t in pcbnew.LoadBoard(ref).GetTracks() if t.Type() != pcbnew.PCB_VIA_T}

    def region(t):
        if not box:
            return "board"
        m = ((t.GetStart().x + t.GetEnd().x) / 2 - c.x) / MM, ((t.GetStart().y + t.GetEnd().y) / 2 - c.y) / MM
        return "block" if box[0] <= m[0] <= box[2] and box[1] <= m[1] <= box[3] else "rest"

    S = collections.defaultdict(lambda: collections.defaultdict(float))
    ends = collections.defaultdict(list)
    off = []
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            p = t.GetPosition()
            r = "board" if not box else ("block" if box[0] <= (p.x - c.x) / MM <= box[2] and box[1] <= (p.y - c.y) / MM <= box[3] else "rest")
            S[r]["vias"] += 1
            continue
        dx, dy = t.GetEnd().x - t.GetStart().x, t.GetEnd().y - t.GetStart().y
        L = math.hypot(dx, dy) / MM
        if L < 1e-6:
            continue
        r = region(t)
        new = ref is not None and seg_key(t) not in old
        k = angle_class(dx, dy)
        for reg in ([r] + ([r + " new"] if new else [])):
            S[reg]["len " + k] += L
            S[reg]["segs"] += 1
            S[reg]["len"] += L
            S[reg]["short"] += L < 0.3
        if k == "other" and r != "block":
            off.append((L, t.GetNetname(), b.GetLayerName(t.GetLayer()), (t.GetStart().x - c.x) / MM, (t.GetStart().y - c.y) / MM, new))
        for p in (t.GetStart(), t.GetEnd()):
            ends[(t.GetNetCode(), t.GetLayer(), p.x, p.y)].append((r, dx, dy, new))
    for lst in ends.values():
        if len(lst) != 2:
            continue
        (r, ax, ay, n1), (_, bx, by, n2) = lst
        d = abs(math.degrees(math.atan2(ax * by - ay * bx, ax * bx + ay * by)))
        d = min(d, 180 - d)
        k = "straight" if d < 0.5 else "45" if abs(d - 45) < 0.5 else "90" if abs(d - 90) < 0.5 else "other"
        if k != "straight":
            S[r]["bend " + k] += 1
            if n1 or n2:
                S[r + " new"]["bend " + k] += 1
    print("route quality of", path)
    for reg in sorted(S):
        s = S[reg]
        tot = s["len"] or 1
        print("  %-10s %5d segs %7.0f mm | 0/90 %5.1f %% | 45 %5.1f %% | other %5.1f %% (%.1f mm) | < 0.3 mm: %d | bends 45: %d, 90: %d, other: %d | vias %d" % (
            reg, s["segs"], s["len"], 100 * s["len 0/90"] / tot, 100 * s["len 45"] / tot, 100 * s["len other"] / tot, s["len other"],
            s["short"], s["bend 45"], s["bend 90"], s["bend other"], s["vias"]))
    for L, n, lay, x, y, new in sorted(off, reverse=True)[:nlist]:
        print("     off-angle %.2f mm %-24s %s at (%.2f, %.2f)%s" % (L, n, lay, x, y, " new" if new else ""))
    if max_off is not None:
        key = "rest new" if ref else ("rest" if box else "board")
        bad = S[key]["len other"]
        print("  gate: off-angle length of %s tracks %.2f mm (limit %.2f): %s" % (key, bad, max_off, "PASS" if bad <= max_off else "FAIL"))
        return 0 if bad <= max_off else 1
    return 0


if __name__ == "__main__":
    import os
    a = sys.argv[1:]
    opt = {}
    pos = []
    i = 0
    while i < len(a):
        if a[i].startswith("--"):
            opt[a[i]] = a[i + 1]; i += 2
        else:
            pos.append(a[i]); i += 1
    rc = main(pos[0], tuple(float(v) for v in opt["--box"].split(",")) if "--box" in opt else None, opt.get("--ref"),
              float(opt["--max-off"]) if "--max-off" in opt else None, int(opt.get("--list", 0)))
    sys.stdout.flush()
    os._exit(rc)
