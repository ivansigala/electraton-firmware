"""Apply the r6 GPIO swaps to the board (KiCad's Python), 2026-11-25.

    /usr/bin/python3 tools/kicad/gpio_swap.py IN OUT --netlist build/kicad_netlist.net
        --plane-nets NET,..   tracks of these nets on In1 / In2 are removed (the hand-routed plane runs)
        --swapped NET,..      copper islands of these nets that reach no pad of theirs any more are removed
                              (the old FRDM escapes of the balls the nets left, and pieces that only fed
                              the plane runs)
        --escape BALL[:Y1],.. FRDM escape copper (build/frdm_block.json) of these balls is added inside the
                              RW612 box, re-netted to the ball's new net; optional Y1 cuts it short of the
                              box's south edge (mm from the U201 centre)
        --escape-top BALL,..  of these balls' escapes only the F.Cu part and the via are added (the router
                              continues from the via)
        --reroute NET:X0,Y0,X1,Y1;..   unlocked copper of NET with both ends inside the page-mm window is
                              removed and the FRDM escape of NET's ball is put back
        --rip NET:LAYER:X0,Y0,X1,Y1;..  unlocked tracks of NET on LAYER with both ends inside the window
                              are removed (the router re-links them)

U201 pad nets are set from the netlist first (so the pads of the old balls get their no-connect nets).
Zones are left unfilled: refill on a fresh load (a stale fill re-nets vias)."""
import argparse
import collections
import json
import os
import re
import sys

import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FROM = pcbnew.FromMM
TO = pcbnew.ToMM

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--netlist", required=True)
ap.add_argument("--plane-nets", default="")
ap.add_argument("--swapped", default="")
ap.add_argument("--escape", default="")
ap.add_argument("--reroute", default="")
ap.add_argument("--escape-top", default="")
ap.add_argument("--rip", default="")
ap.add_argument("--assign", default="", help="BALL=NET,.. overrides the netlist (trials); NET 'NC' = a no-connect net")
a = ap.parse_args()

blk = json.load(open(os.path.join(ROOT, "build", "frdm_block.json")))
plan = json.load(open(os.path.join(ROOT, "build", "frdm_plan.json")))
X0, Y0, X1, Y1 = plan["box"]
b = pcbnew.LoadBoard(a.src)
u = b.FindFootprintByReference("U201")
C = u.GetPosition()
pads = {p.GetNumber(): p for p in u.Pads()}
log = collections.Counter()


def P(x, y):
    return pcbnew.VECTOR2I(C.x + FROM(x), C.y + FROM(y))


def net(name):
    n = b.FindNet(name)
    if n is None:
        n = pcbnew.NETINFO_ITEM(b, name)
        b.Add(n)
    return n


def remove(t, what):
    b.Remove(t)
    t.thisown = 0
    log[what] += 1


# 1. U201 pad nets from the netlist
txt = open(a.netlist).read()
want = {}
for blkm in re.split(r'\n\s*\(net\s*\n', txt)[1:]:
    m = re.search(r'\(name "([^"]*)"', blkm)
    if m:
        for n in re.finditer(r'\(ref "U201"\)\s*\(pin "([A-Z]+\d+)"', blkm):
            want[n.group(1)] = m.group(1)
for spec in filter(None, a.assign.split(",")):
    ball, name = spec.split("=")
    want[ball] = f"unconnected-(U201-{ball}-trial)" if name == "NC" else name
freed = set()           # no-connect nets of the balls a signal left
for ball, name in sorted(want.items()):
    if pads[ball].GetNetname() != name:
        print(f"  U201.{ball}: {pads[ball].GetNetname()} -> {name}")
        pads[ball].SetNet(net(name))
        log["pads re-netted"] += 1
        if name.startswith("unconnected-"):
            freed.add(name)

# 2. plane runs
plane_nets = set(filter(None, a.plane_nets.split(",")))
for t in list(b.GetTracks()):
    if t.Type() == pcbnew.PCB_TRACE_T and t.GetLayerName() in ("In1.Cu", "In2.Cu") and t.GetNetname() in plane_nets:
        remove(t, "plane-layer tracks removed")

# 3. BuildConnectivity propagates the pad nets: the old FRDM escape of a ball that became unconnected
#    now carries that ball's no-connect net. All of it goes. Then the islands of the swapped nets that
#    reach none of their pads (pieces that only fed the plane runs) go too.
b.BuildConnectivity()
for t in list(b.GetTracks()):
    if t.GetNetname() in freed:
        remove(t, "old escape copper removed")
b.BuildConnectivity()
conn = b.GetConnectivity()
key = lambda it: it.m_Uuid.AsString()      # noqa: E731
for name in filter(None, a.swapped.split(",")):
    code = b.GetNetcodeFromNetname(name)
    items = [t for t in b.GetTracks() if t.GetNetCode() == code]
    items += [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetCode() == code]
    seen = set()
    for it in items:
        if key(it) in seen:
            continue
        cl, todo = [], [it]
        seen.add(key(it))
        while todo:
            x = todo.pop()
            cl.append(x)
            for y in conn.GetConnectedItems(x, 0):
                if y.Type() != pcbnew.PCB_ZONE_T and key(y) not in seen:
                    seen.add(key(y))
                    todo.append(y)
        if not any(x.Type() == pcbnew.PCB_PAD_T for x in cl):
            for x in cl:
                remove(x, f"dead copper removed ({name})")


def in_box(x, y, y1=Y1, x0=X0):
    return x0 <= x <= X1 and Y0 <= y <= y1


def vias_of(n):
    return [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == n.GetNetCode()]


def snap(x, y, n):
    """FRDM point -> board point, onto an existing via of the same net within 0.05 mm"""
    p = P(x, y)
    for v in vias_of(n):
        q = v.GetPosition()
        if abs(q.x - p.x) <= FROM(0.05) and abs(q.y - p.y) <= FROM(0.05):
            return pcbnew.VECTOR2I(q.x, q.y)
    return p


def add_escape(ball, y1=Y1, layers=(1, 4), add_vias=True, x0=X0):
    fn = blk["balls"][ball]
    n = net(pads[ball].GetNetname())
    if add_vias:
        for v in blk["vias"]:
            if v["net"] == fn and in_box(v["x"], v["y"], y1, x0):
                via = pcbnew.PCB_VIA(b)
                via.SetPosition(P(v["x"], v["y"]))
                via.SetWidth(FROM(0.4))
                via.SetDrill(FROM(0.2))
                via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                via.SetNet(n)
                via.SetIsFree(True)
                b.Add(via)
                log[f"escape vias added ({n.GetNetname()})"] += 1
    for t in blk["tracks"]:
        if t["net"] != fn or t["w"] <= 0 or t["layer"] not in layers:
            continue
        lay = pcbnew.F_Cu if t["layer"] == 1 else pcbnew.B_Cu
        for (xa, ya), (xb, yb) in zip(t["pts"], t["pts"][1:]):
            ia, ib = in_box(xa, ya, y1, x0), in_box(xb, yb, y1, x0)
            if not (ia or ib):
                continue
            if ia != ib:                       # cut at the box edge
                ix, iy = (xa, ya) if ia else (xb, yb)
                ox, oy = (xb, yb) if ia else (xa, ya)
                fs = []
                if ox < x0: fs.append((x0 - ix) / (ox - ix))
                if ox > X1: fs.append((X1 - ix) / (ox - ix))
                if oy < Y0: fs.append((Y0 - iy) / (oy - iy))
                if oy > y1: fs.append((y1 - iy) / (oy - iy))
                f = min([g for g in fs if 0 < g <= 1] + [1])
                xa, ya, xb, yb = ix, iy, ix + f * (ox - ix), iy + f * (oy - iy)
            if abs(xb - xa) + abs(yb - ya) < 1e-4:
                continue
            s = pcbnew.PCB_TRACK(b)
            s.SetStart(snap(xa, ya, n))
            s.SetEnd(snap(xb, yb, n))
            s.SetWidth(FROM(t["w"]))
            s.SetLayer(lay)
            s.SetNet(n)
            b.Add(s)
            log[f"escape tracks added ({n.GetNetname()})"] += 1


# 4. re-routes inside the block: unlocked copper of NET in a window goes, the FRDM B.Cu path comes back
for spec in filter(None, a.reroute.split(";")):
    name, win = spec.split(":")
    wx0, wy0, wx1, wy1 = [float(v) for v in win.split(",")]
    code = b.GetNetcodeFromNetname(name)
    inside = lambda q: wx0 <= TO(q.x) <= wx1 and wy0 <= TO(q.y) <= wy1   # noqa: E731
    for t in list(b.GetTracks()):
        if t.GetNetCode() != code or t.IsLocked():
            continue
        if inside(t.GetStart()) and inside(t.GetEnd()):
            remove(t, f"unlocked copper removed ({name})")
    ball = [k for k, v in want.items() if v == name][0]
    add_escape(ball, layers=(4,), add_vias=False)

for spec in filter(None, a.rip.split(";")):
    name, layer, win = spec.split(":")
    wx0, wy0, wx1, wy1 = [float(v) for v in win.split(",")]
    code = b.GetNetcodeFromNetname(name)
    inside = lambda q: wx0 <= TO(q.x) <= wx1 and wy0 <= TO(q.y) <= wy1   # noqa: E731
    for t in list(b.GetTracks()):
        if t.GetNetCode() != code or t.IsLocked() or not (inside(t.GetStart()) and inside(t.GetEnd())):
            continue
        if (layer == "via" and t.Type() == pcbnew.PCB_VIA_T) or \
                (t.Type() == pcbnew.PCB_TRACE_T and t.GetLayerName() == layer):
            remove(t, f"unlocked {layer} items removed ({name})")

# 5. escapes of the new balls
top_only = set(filter(None, a.escape_top.split(",")))
for spec in filter(None, a.escape.split(",")):
    ball, _, cut = spec.partition(":")
    y1, x0 = Y1, X0
    if cut:
        side, _, val = cut.rpartition("=")
        if side in ("", "S"):
            y1 = float(val)
        elif side == "W":
            x0 = float(val)
    add_escape(ball, y1, layers=(1,) if ball in top_only else (1, 4), x0=x0)

for z in b.Zones():
    z.UnFill()
b.Save(a.out)
for k, v in log.items():
    print(f"  {k}: {v}")
print("gpio_swap ->", a.out)
sys.stdout.flush()
os._exit(0)
