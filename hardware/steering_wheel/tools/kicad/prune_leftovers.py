"""Remove copper that leads nowhere after the block transplant (KiCad's Python):
    /usr/bin/python3 tools/kicad/prune_leftovers.py IN.kicad_pcb build/frdm_plan.json OUT.kicad_pcb [DRC.json of IN]

Zones are filled first. Then, one item at a time and only among copper that is not in a plane net:
a via with nothing but itself on its net island, or a track with a free end (KiCad's own dangling
test), is removed if KiCad's count of unconnected pads does not go up; otherwise it is put back.
Imported FRDM vias (locked) and anything the router just added are treated the same way: what
connects nothing is not kept."""
import json
import os
import sys

import pcbnew

PLANE_NETS = ("GND", "+3V3", "+1V8", "VCORE")
b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.BuildConnectivity()
conn = b.GetConnectivity()
base = conn.GetUnconnectedCount(False)
removed = 0
keep = []
# nets that are still open keep their stubs: they are the ends a hand route or a later router run
# starts from
open_nets = set()
if len(sys.argv) > 4:
    import re
    for u in json.load(open(sys.argv[4]))["unconnected_items"]:
        for it in u["items"]:
            m = re.search(r"\[([^\]]+)\]", it["description"])
            if m:
                open_nets.add(m.group(1))
for sweep in range(6):
    n = 0
    for t in list(b.GetTracks()):
        if t.GetNetname() in PLANE_NETS or t.GetNetname() in open_nets:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            dangling = len(conn.GetConnectedItems(t, 0)) == 0
        else:
            dangling = conn.TestTrackEndpointDangling(t, True)
        if not dangling:
            continue
        b.Remove(t)
        b.BuildConnectivity()
        conn = b.GetConnectivity()
        if conn.GetUnconnectedCount(False) > base:
            b.Add(t)
            b.BuildConnectivity()
            conn = b.GetConnectivity()
        else:
            t.thisown = 0
            keep.append(t)
            n += 1
    removed += n
    if n == 0:
        break
for z in b.Zones():
    z.UnFill()
b.Save(sys.argv[3])
print(f"prune_leftovers: {removed} dangling tracks / vias removed, unconnected count unchanged at {base}")
sys.stdout.flush()
os._exit(0)
