"""Remove exactly the copper that a DRC report flags as dangling (KiCad's Python), 2026-11-25.

    /usr/bin/python3 tools/kicad/drop_flagged.py IN.kicad_pcb DRC.json OUT.kicad_pcb

For every via_dangling / track_dangling violation, the via (by net and position) or the track
(by net, layer and an end at the reported position, within 0.01 mm) is taken out, one at a time,
with the zones refilled; if KiCad's count of unconnected items goes up it is put back. Locked
items are removed too (a dangling locked via is dead copper all the same). Zones are left filled."""
import json
import os
import re
import sys

import pcbnew

src, drc, out = sys.argv[1:4]
b = pcbnew.LoadBoard(src)
TOL = pcbnew.FromMM(0.01)


def unconnected():
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    return b.GetConnectivity().GetUnconnectedCount(False)


def find(desc, x, y):
    net = re.search(r"\[([^\]]+)\]", desc).group(1)
    p = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    near = lambda q: abs(q.x - p.x) <= TOL and abs(q.y - p.y) <= TOL   # noqa: E731
    for t in b.GetTracks():
        if t.GetNetname() != net:
            continue
        if desc.startswith("Via") and t.Type() == pcbnew.PCB_VIA_T and near(t.GetPosition()):
            return t
        if desc.startswith("Track") and t.Type() == pcbnew.PCB_TRACE_T:
            lay = re.search(r" on ([^ ,]+)", desc).group(1)
            length = float(re.search(r"length ([\d.]+) mm", desc).group(1))
            if t.GetLayerName() == lay and abs(pcbnew.ToMM(t.GetLength()) - length) < 0.0015 \
                    and (near(t.GetStart()) or near(t.GetEnd()) or near(t.GetCenter())):
                return t
    return None


base = unconnected()
print("unconnected at start:", base)
kept = removed = 0
for v in json.load(open(drc))["violations"]:
    if v["type"] not in ("via_dangling", "track_dangling"):
        continue
    it = v["items"][0]
    t = find(it["description"], it["pos"]["x"], it["pos"]["y"])
    if t is None:
        print("  not found:", it["description"], it["pos"])
        continue
    b.Remove(t)
    if unconnected() > base:
        b.Add(t)
        kept += 1
        print("  kept (needed):", it["description"])
    else:
        t.thisown = 0
        removed += 1
        print("  removed:", it["description"], "@", round(it["pos"]["x"], 2), round(it["pos"]["y"], 2))
print(f"drop_flagged: removed {removed}, kept {kept}; unconnected {unconnected()} (was {base})")
b.Save(out)
sys.stdout.flush()
os._exit(0)
