"""Dump the filled zone polygons of one layer around U201 to JSON (KiCad's Python):
    /usr/bin/python3 tools/kicad/dump_fill.py BOARD LAYER OUT.json [HALF=16]"""
import json
import sys

import pcbnew

MM = 1e6
b = pcbnew.LoadBoard(sys.argv[1]); lay = b.GetLayerID(sys.argv[2]); half = float(sys.argv[4]) if len(sys.argv) > 4 else 16
c = b.FindFootprintByReference("U201").GetPosition()
out = dict(polys=[], vias=[])
for z in b.Zones():
    if not z.IsOnLayer(lay) or z.GetIsRuleArea():
        continue
    fp = z.GetFilledPolysList(lay)
    for i in range(fp.OutlineCount()):
        ol = fp.Outline(i)
        pts = [[(ol.CPoint(k).x - c.x) / MM, (ol.CPoint(k).y - c.y) / MM] for k in range(ol.PointCount())]
        if any(abs(x) < half and abs(y) < half for x, y in pts):
            holes = []
            for h in range(fp.HoleCount(i)):
                hl = fp.Hole(i, h)
                holes.append([[(hl.CPoint(k).x - c.x) / MM, (hl.CPoint(k).y - c.y) / MM] for k in range(hl.PointCount())])
            out["polys"].append(dict(net=z.GetNetname(), pts=pts, holes=holes))
for v in b.GetTracks():
    if v.Type() == pcbnew.PCB_VIA_T:
        p = v.GetPosition()
        if abs(p.x - c.x) < half * MM and abs(p.y - c.y) < half * MM:
            out["vias"].append([v.GetNetname(), (p.x - c.x) / MM, (p.y - c.y) / MM])
json.dump(out, open(sys.argv[3], "w"))
print(len(out["polys"]), "filled outlines")
