"""Copper islands of one net as KiCad sees them, zones filled first (KiCad's Python):
    /usr/bin/python3 tools/kicad/net_clusters.py BOARD NET [NET ...]
Prints every island with its pads, vias and track count; positions in mm from U201."""
import sys

import pcbnew

MM = 1e6
b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.BuildConnectivity()
conn = b.GetConnectivity()
c = b.FindFootprintByReference("U201").GetPosition()


def P(p):
    return "(%.2f,%.2f)" % ((p.x - c.x) / MM, (p.y - c.y) / MM)


for name in sys.argv[2:]:
    code = b.GetNetcodeFromNetname(name)
    items = [t for t in b.GetTracks() if t.GetNetCode() == code]
    items += [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetCode() == code]
    zones = [z for z in b.Zones() if z.GetNetCode() == code]
    seen, clusters = {}, []
    key = lambda it: it.m_Uuid.AsString()      # noqa: E731
    for it in items:
        if key(it) in seen:
            continue
        cl, todo = [], [it]
        seen[key(it)] = True
        while todo:
            x = todo.pop()
            cl.append(x)
            for y in conn.GetConnectedItems(x, 0):
                if y.Type() in (pcbnew.PCB_ZONE_T,):
                    continue
                if key(y) not in seen:
                    seen[key(y)] = True
                    todo.append(y)
        clusters.append(cl)
    print("%s: %d islands (track/pad/via level; zones join them if they touch)" % (name, len(clusters)))
    for cl in sorted(clusters, key=len, reverse=True):
        pads = ["%s.%s" % (p.GetParentFootprint().GetReference(), p.GetNumber()) for p in cl if p.Type() == pcbnew.PCB_PAD_T]
        vias = [P(v.GetPosition()) for v in cl if v.Type() == pcbnew.PCB_VIA_T]
        tr = [t for t in cl if t.Type() == pcbnew.PCB_TRACE_T]
        zin = []
        for v in cl:
            if v.Type() == pcbnew.PCB_VIA_T:
                for z in zones:
                    for lay in z.GetLayerSet().Seq():
                        if z.GetFilledPolysList(lay).Contains(v.GetPosition()):
                            zin.append(b.GetLayerName(lay))
        print("   pads %s | vias %s | %d tracks | via-in-zone %s" % (" ".join(sorted(pads)) or "-", " ".join(vias) or "-", len(tr), sorted(set(zin)) or "-"))
