"""Check a board against the transplant plan (KiCad's Python):
    /usr/bin/python3 tools/kicad/verify_frdm.py BOARD build/frdm_plan.json
Every planned via must be on the board at its position with the planned net (pcbnew can re-net
vias that touch no pad), and every planned track segment must still be there."""
import json
import sys

import pcbnew

MM = 1e6
b = pcbnew.LoadBoard(sys.argv[1]); plan = json.load(open(sys.argv[2]))
c = b.FindFootprintByReference("U201").GetPosition()
vias = {(round((v.GetPosition().x - c.x) / MM, 3), round((v.GetPosition().y - c.y) / MM, 3)): v for v in b.GetTracks() if v.Type() == pcbnew.PCB_VIA_T}
bad = missing = 0
for v in plan["vias"]:
    k = (round(v["x"], 3), round(v["y"], 3))
    if k not in vias:
        missing += 1
    elif vias[k].GetNetname() != v["net"]:
        bad += 1
        print("  via at", k, "is", vias[k].GetNetname(), "planned", v["net"])
segs = {(b.GetLayerName(t.GetLayer()), round((t.GetStart().x - c.x) / MM, 3), round((t.GetStart().y - c.y) / MM, 3),
         round((t.GetEnd().x - c.x) / MM, 3), round((t.GetEnd().y - c.y) / MM, 3)): t.GetNetname()
        for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T}
tm = tb = n = 0
for t in plan["tracks"]:
    for a, e in zip(t["pts"], t["pts"][1:]):
        if abs(a[0] - e[0]) < 1e-6 and abs(a[1] - e[1]) < 1e-6:
            continue
        n += 1
        k = (t["layer"], round(a[0], 3), round(a[1], 3), round(e[0], 3), round(e[1], 3))
        if k not in segs:
            tm += 1
        elif segs[k] != t["net"]:
            tb += 1
print(f"plan vias {len(plan['vias'])}: missing {missing}, wrong net {bad}; plan segments {n}: missing {tm}, wrong net {tb}")
