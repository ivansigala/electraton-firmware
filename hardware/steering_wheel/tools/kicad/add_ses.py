"""Add the NEW copper of a Freerouting session to a board, leaving everything else as it is
(KiCad's Python):

    /usr/bin/python3 tools/kicad/add_ses.py FULL.kicad_pcb SESSION.ses OUT.kicad_pcb [--via 0.4,0.2]
                                            [--rippable KEYS.json] [--nets DRC.json]

pcbnew.ImportSpecctraSES deletes all tracks and re-creates them from the session, which loses
locks, "free via" flags and item identity. Here a session wire segment is added only if the
board has no track with the same layer and end points, and a session via only if there is no
via at that position. New vias get the given pad / drill (session padstack sizes are honoured
if --via is not given); nothing new is locked.
--rippable  segments that were movable in the DSN (tools/kicad/prep_links.py): they are removed
            first, and come back from the session in whatever form the router left them.
--nets      a kicad-cli DRC json of FULL: new copper is only taken for nets that it lists as
            unconnected (plus the nets of the rippable segments). Freerouting also "repairs"
            complete nets whose tracks end off-centre in a pad or tee into another track.
"""
import re
import sys

import pcbnew

MM = 1e6


def tokens(text):
    return re.findall(r'"[^"]*"|\(|\)|[^\s()]+', text)


def parse(text):
    tok = tokens(text)
    pos = 0

    def rd():
        nonlocal pos
        t = tok[pos]
        pos += 1
        if t == "(":
            out = []
            while tok[pos] != ")":
                out.append(rd())
            pos += 1
            return out
        return t.strip('"')
    return rd()


def find(node, name):
    return [n for n in node if isinstance(n, list) and n and n[0] == name]


def main(full, ses, out, via=None, rippable=None, nets=None):
    b = pcbnew.LoadBoard(full)
    want = None
    if nets:
        import json
        want = set()
        for u in json.load(open(nets))["unconnected_items"]:
            for it in u["items"]:
                m = re.search(r"\[([^\]]+)\]", it["description"])
                if m:
                    want.add(m.group(1))
    n_rip = 0
    if rippable:
        import json
        keys = {tuple(k) for k in json.load(open(rippable))["keys"]}
        for t in list(b.GetTracks()):
            if t.Type() == pcbnew.PCB_VIA_T:
                continue
            a, e = (round(t.GetStart().x, -3), round(t.GetStart().y, -3)), (round(t.GetEnd().x, -3), round(t.GetEnd().y, -3))
            if (t.GetLayer(),) + min(a, e) + max(a, e) in keys:
                if want is not None:
                    want.add(t.GetNetname())
                b.Remove(t); t.thisown = 0
                n_rip += 1
    tree = parse(open(ses).read())
    routes = find(tree, "routes")[0]
    res = find(routes, "resolution")[0]
    unit = {"um": 1e3, "mm": 1e6, "mil": 25400.0}[res[1]] / float(res[2])        # nm per session unit
    have = set()
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            have.add(("via", round(t.GetPosition().x, -3), round(t.GetPosition().y, -3)))
        else:
            a, e = (round(t.GetStart().x, -3), round(t.GetStart().y, -3)), (round(t.GetEnd().x, -3), round(t.GetEnd().y, -3))
            have.add((t.GetLayer(),) + min(a, e) + max(a, e))
    n_t = n_v = n_len = 0
    per = {}
    skipped = {}
    for net in find(find(routes, "network_out")[0], "net"):
        if want is not None and net[1] not in want:
            skipped[net[1]] = skipped.get(net[1], 0) + len(find(net, "wire"))
            continue
        ni = b.FindNet(net[1])
        assert ni is not None, net[1]
        for w in find(net, "wire"):
            path = find(w, "path")[0]
            lay = b.GetLayerID(path[1])
            width = int(round(float(path[2]) * unit))
            xy = [float(v) for v in path[3:]]
            pts = [(int(round(xy[i] * unit)), -int(round(xy[i + 1] * unit))) for i in range(0, len(xy), 2)]
            for a, e in zip(pts, pts[1:]):
                if a == e:
                    continue
                ka, ke = (round(a[0], -3), round(a[1], -3)), (round(e[0], -3), round(e[1], -3))
                k = (lay,) + min(ka, ke) + max(ka, ke)
                if k in have:
                    continue
                have.add(k)
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(*a)); t.SetEnd(pcbnew.VECTOR2I(*e))
                t.SetWidth(width); t.SetLayer(lay); t.SetNet(ni)
                b.Add(t)
                n_t += 1
                n_len += t.GetLength() / MM
                per[net[1]] = per.get(net[1], 0) + t.GetLength() / MM
        for v in find(net, "via"):
            x, y = int(round(float(v[2]) * unit)), -int(round(float(v[3]) * unit))
            k = ("via", round(x, -3), round(y, -3))
            if k in have:
                continue
            have.add(k)
            m = re.search(r"_(\d+):(\d+)_um", v[1])
            pad, drill = via or (int(m.group(1)) / 1000, int(m.group(2)) / 1000)
            nv = pcbnew.PCB_VIA(b)
            nv.SetViaType(pcbnew.VIATYPE_THROUGH); nv.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            nv.SetPosition(pcbnew.VECTOR2I(x, y)); nv.SetWidth(pcbnew.F_Cu, int(pad * MM)); nv.SetDrill(int(drill * MM))
            nv.SetNet(ni); nv.SetIsFree(True)
            b.Add(nv)
            n_v += 1
    for z in b.Zones():
        z.UnFill()
    b.Save(out)
    print(f"{out}: {n_rip} movable segments taken out, {n_t} track segments added ({n_len:.0f} mm), {n_v} new vias; "
          f"session copper of {len(skipped)} other nets ignored")
    print("   new copper by net (mm):", " ".join("%s %.1f" % kv for kv in sorted(per.items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    import os
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    def opt(name):
        return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None
    via = tuple(float(v) for v in opt("--via").split(",")) if opt("--via") else None
    a = [x for x in a if x not in (opt("--via"), opt("--rippable"), opt("--nets"))]
    main(a[0], a[1], a[2], via, opt("--rippable"), opt("--nets"))
    sys.stdout.flush()
    os._exit(0)
