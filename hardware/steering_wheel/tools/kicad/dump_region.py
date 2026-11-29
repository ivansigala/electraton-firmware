"""Dump the copper around a footprint to JSON for tools/view_region.py (KiCad's Python).

    /usr/bin/python3 tools/kicad/dump_region.py BOARD OUT.json [REF=U201] [HALF=24]

Coordinates are mm relative to REF's position (x east, y down).
"""
import json
import sys

import pcbnew

MM = 1e6


def main(board, out, ref="U201", half=24.0):
    b = pcbnew.LoadBoard(board)
    c = b.FindFootprintByReference(ref).GetPosition()

    def rel(p):
        return [round((p.x - c.x) / MM, 4), round((p.y - c.y) / MM, 4)]

    def near(p):
        return abs(p.x - c.x) < half * MM and abs(p.y - c.y) < half * MM

    d = dict(origin=[c.x / MM, c.y / MM], tracks=[], vias=[], pads=[], parts={})
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            if near(t.GetPosition()):
                d["vias"].append(dict(net=t.GetNetname(), p=rel(t.GetPosition()), pad=t.GetWidth(pcbnew.F_Cu) / MM,
                                      drill=t.GetDrillValue() / MM, locked=t.IsLocked()))
        elif near(t.GetStart()) or near(t.GetEnd()):
            d["tracks"].append(dict(net=t.GetNetname(), layer=b.GetLayerName(t.GetLayer()), w=t.GetWidth() / MM,
                                    a=rel(t.GetStart()), b=rel(t.GetEnd())))
    for f in b.GetFootprints():
        if not near(f.GetPosition()):
            continue
        d["parts"][f.GetReference()] = dict(p=rel(f.GetPosition()), rot=f.GetOrientationDegrees(), val=f.GetValue(),
                                            fp=str(f.GetFPID().GetLibItemName()), top=f.GetLayer() == pcbnew.F_Cu)
        for p in f.Pads():
            bb = p.GetBoundingBox()
            d["pads"].append(dict(ref=f.GetReference(), num=p.GetNumber(), net=p.GetNetname(), p=rel(p.GetPosition()),
                                  w=bb.GetWidth() / MM, h=bb.GetHeight() / MM, top=p.IsOnLayer(pcbnew.F_Cu),
                                  bot=p.IsOnLayer(pcbnew.B_Cu), drill=p.GetDrillSize().x / MM))
    json.dump(d, open(out, "w"))
    print(len(d["tracks"]), "tracks", len(d["vias"]), "vias", len(d["parts"]), "parts")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], a[2] if len(a) > 2 else "U201", float(a[3]) if len(a) > 3 else 24.0)
