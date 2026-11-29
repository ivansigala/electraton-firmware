"""The board copy a Specctra DSN is exported from (KiCad's Python):
    /usr/bin/python3 tools/kicad/dsn_copy.py IN.kicad_pcb build/frdm_plan.json OUT.kicad_pcb RIPPABLE.json
Outer-layer zones are removed (Freerouting takes a pour outline for solid copper) and every track
and via is locked (= "(type fix)" in the DSN), except the FRDM's B.Cu signal tracks inside the box
that are still as imported and not yet joined to anything outside it (listed in RIPPABLE.json)."""
import json
import os
import sys

import pcbnew

MM = 1e6
SUPPLY = ("GND", "+3V3", "+1V8", "VCORE", "/mcu_core/AVDD18_J15")
b = pcbnew.LoadBoard(sys.argv[1])
box = json.load(open(sys.argv[2]))["box"]
c = b.FindFootprintByReference("U201").GetPosition()


def inbox(p):
    x, y = (p.x - c.x) / MM, (p.y - c.y) / MM
    return box[0] - 0.01 <= x <= box[2] + 0.01 and box[1] - 0.01 <= y <= box[3] + 0.01


def seg_key(t):
    a = (round(t.GetStart().x, -3), round(t.GetStart().y, -3))
    e = (round(t.GetEnd().x, -3), round(t.GetEnd().y, -3))
    return [t.GetLayer()] + list(min(a, e)) + list(max(a, e))


# nets that already have copper crossing the box edge are linked: their escape stays as it is
linked = set()
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_TRACE_T and inbox(t.GetStart()) != inbox(t.GetEnd()):
        linked.add(t.GetNetname())
keys, nets = [], set()
for t in b.GetTracks():
    free = (t.Type() == pcbnew.PCB_TRACE_T and t.GetLayer() == pcbnew.B_Cu and t.GetNetname() not in SUPPLY
            and t.GetNetname() not in linked and inbox(t.GetStart()) and inbox(t.GetEnd()))
    t.SetLocked(not free)
    if free:
        keys.append(seg_key(t))
        nets.add(t.GetNetname())
for z in list(b.Zones()):
    if not z.GetIsRuleArea() and z.GetFirstLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
        b.Remove(z)
        z.thisown = 0
for z in b.Zones():
    z.UnFill()
b.Save(sys.argv[3])
json.dump(dict(keys=keys, nets=sorted(nets)), open(sys.argv[4], "w"))
print(f"DSN copy: {len(keys)} FRDM B.Cu segments of {len(nets)} unlinked nets movable, the rest fixed")
sys.stdout.flush()
os._exit(0)
