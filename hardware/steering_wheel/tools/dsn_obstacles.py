"""Leave Freerouting only the nets that are really open; everything else becomes plain obstacles.

    python tools/dsn_obstacles.py IN.dsn DRC.json OUT.dsn [--also NET,NET] [--not NET,NET]
                                  [--pins NET=REF-PAD,REF-PAD ...] [--scope SCOPE.json]

Freerouting's idea of "connected" differs from KiCad's (a track that tees into another, an end
that sits off-centre in a pad, pads joined by a pour): on this board it reports about 280
unrouted connections where KiCad has 75, spends its passes "repairing" complete nets, and adds
small stubs to them. Here every net that KiCad's DRC (json of the same board) does not list as
unconnected is taken out of the netlist:
  * its wires and vias leave the (wiring) section and come back as (keepout ...) polygons /
    circles in (structure), grown by what its net class asks beyond the default clearance;
  * its pin list is removed, so its pads are net-less pads (obstacles).
--also  nets to keep although DRC lists them as complete (the nets of movable tracks)
--not   nets to turn into obstacles although they are open (routed by hand)
--pins  only these pins of a net stay in the netlist (plane nets: the pads that are really cut off)
--scope per net, the wires, vias and pins that stay (tools/kicad/prep_links.py: what lies in the
        re-routed area plus one stub per outside island); the net's other copper becomes obstacles
        too. Without it Freerouting also "repairs" the far ends of the open nets.
"""
import json
import re
import sys

from shapely.geometry import LineString

DEFAULT_CL = 100          # um, the DSN's default clearance


def main(src, drc, dst, also=(), skip=(), pins=None, scope=None):
    pins = pins or {}
    scope = json.load(open(scope)) if scope else {}
    sw = {n: {tuple(k) for k in v["wires"]} for n, v in scope.items()}
    sv = {n: {tuple(k) for k in v["vias"]} for n, v in scope.items()}
    for n, v in scope.items():
        if n not in pins:
            pins[n] = v["pins"]
    want = set(also) | set(pins)
    for u in json.load(open(drc))["unconnected_items"]:
        for it in u["items"]:
            m = re.search(r"\[([^\]]+)\]", it["description"])
            if m:
                want.add(m.group(1))
    want -= set(skip)
    s = open(src).read()
    # net -> clearance of its class
    cl = {}
    for m in re.finditer(r"\(class\s+(\S+)\s+(.*?)\(circuit.*?\(clearance\s+([\d.]+)\)", s, re.S):
        for n in re.findall(r'"[^"]+"|\S+', m.group(2)):
            cl[n.strip('"')] = float(m.group(3))
    keep_out, n_w, n_v = [], 0, 0

    def grow(net):
        return max(0.0, cl.get(net, DEFAULT_CL) - DEFAULT_CL)

    def wire(m):
        nonlocal n_w
        net = m.group(4).strip('"')
        lay, w = m.group(1), float(m.group(2))
        xy = [float(v) for v in m.group(3).split()]
        pts = [(xy[i], xy[i + 1]) for i in range(0, len(xy), 2)]
        if net in want:
            if net not in sw:
                return m.group(0)
            a, e = (round(pts[0][0]), round(pts[0][1])), (round(pts[-1][0]), round(pts[-1][1]))
            if (lay,) + min(a, e) + max(a, e) in sw[net]:
                return m.group(0)
        if len(pts) < 2 or all(p == pts[0] for p in pts):
            return ""
        poly = LineString(pts).buffer(w / 2 + grow(net), quad_segs=2)
        c = " ".join("%.0f %.0f" % p for p in poly.exterior.coords)
        keep_out.append('    (keepout "" (polygon %s 0  %s))' % (lay, c))
        n_w += 1
        return ""

    def via(m):
        nonlocal n_v
        net = m.group(4).strip('"')
        if net in want and (net not in sv or (round(float(m.group(2))), round(float(m.group(3)))) in sv[net]):
            return m.group(0)
        d = float(re.search(r"_(\d+):\d+_um", m.group(1)).group(1)) + 2 * grow(net)
        for lay in ("F.Cu", "B.Cu"):
            keep_out.append('    (keepout "" (circle %s %.0f %s %s))' % (lay, d, m.group(2), m.group(3)))
        n_v += 1
        return ""

    a = s.index("(wiring")
    head, wiring = s[:a], s[a:]
    wiring = re.sub(r'[ \t]*\(wire \(path (\S+) ([\d.]+)\s+([-\d.\s]+?)\)\(net ("[^"]+"|\S+?)\)\(type \w+\)\)\n', wire, wiring)
    wiring = re.sub(r'[ \t]*\(via ("[^"]+")\s+([-\d.]+) ([-\d.]+) \(net ("[^"]+"|\S+?)\)\(type \w+\)\)\n', via, wiring)
    # netlist
    n = head.index("(network")
    pre, netw = head[:n], head[n:]
    left = []

    def net(m):
        name = m.group(1).strip('"')
        if name in pins and name in want:
            left.append(name)
            if not pins[name]:
                return "(net %s\n    )" % m.group(1)
            return "(net %s\n      (pins %s)\n    )" % (m.group(1), " ".join(pins[name]))
        if name in want:
            left.append(name)
            return m.group(0)
        return "(net %s\n    )" % m.group(1)

    netw = re.sub(r'\(net\s+("[^"]+"|\S+)\s*\(pins[^)]*\)\s*\)', net, netw)
    # keepouts go in front of the (via ...) rule of (structure)
    k = pre.index('    (via "')
    pre = pre[:k] + "\n".join(keep_out) + "\n" + pre[k:]
    open(dst, "w").write(pre + netw + wiring)
    print("dsn_obstacles: %d nets left to route, %d wires and %d vias of the others turned into keepouts" % (len(left), n_w, n_v))
    missing = sorted(want - set(left))
    if missing:
        print("   wanted but without pins in the DSN:", missing)


if __name__ == "__main__":
    a = sys.argv[1:]
    also, skip, pins, pos, scope = [], [], {}, [], None
    i = 0
    while i < len(a):
        if a[i] == "--also":
            also = a[i + 1].split(","); i += 2
        elif a[i] == "--not":
            skip = a[i + 1].split(","); i += 2
        elif a[i] == "--pins":
            k, v = a[i + 1].split("="); pins[k] = v.split(","); i += 2
        elif a[i] == "--scope":
            scope = a[i + 1]; i += 2
        else:
            pos.append(a[i]); i += 1
    main(pos[0], pos[1], pos[2], also, skip, pins, scope)
