"""Read NXP's FRDM-RW612 V2 layout (IPC-D-356A netlist with conductors) and express the
neighbourhood of the RW612 (FRDM U6) in this board's frame.

    python tools/frdm_import.py IPC_FILE XY_XLSX build/frdm_block.json [--box X0,Y0,X1,Y1]

The IPC file ("Gerbers/IPC/FRDM-RW612-V2.ipc" of the NXP design files) holds every pad (327),
every hole/via (317) and every conductor (378 + 078 continuation) with its net, layer and
width, in 0.001 mm. Frame: FRDM x east, y north (PADS). This board has the BGA a quarter turn
round (no mirror), so a point at (dx, dy) from the U6 centre lands at

    ours = (-dy, -dx)        mm from the U201 centre, x east, y DOWN (KiCad)

Checked on the balls: A1, A15 and R1 land on our U201 pads A1, A15 and R1.

Output JSON (all coordinates U201-relative, y down):
  balls   {ball: frdm net}
  parts   {frdm ref: {decal, side, rot, x, y, pads: {pin: [net, x, y, w, h]}}}   (inside --box)
  vias    [{net, x, y, pad, drill}]
  tracks  [{net, layer (1..4), w, pts: [[x, y], ...]}]     polylines clipped to nothing: whole
          polylines that have at least one point inside --box; the caller clips.
"""
import json
import math
import re
import sys

XY_RE = re.compile(r"X([+-]\d+)Y([+-]\d+)")


def parse_ipc(path):
    alias, pads, vias, cond = {}, [], [], []
    cur = None
    for ln in open(path, errors="replace"):
        rt = ln[:3]
        if ln.startswith("P  NNAME"):
            m = re.match(r"P  (NNAME\d+)\s+(\S+)", ln)
            alias[m.group(1)] = m.group(2)
            continue
        if rt in ("317", "327"):
            net = ln[3:17].strip()
            net = alias.get(net, net)
            ref, pin = ln[20:26].strip(), ln[27:31].strip()
            m = re.search(r"(?:D\s*(\d+)([PU]))?\s*A(\d\d)X([+-]\d+)Y([+-]\d+)(?:X(\d+))?(?:Y(\d+))?", ln[31:])
            rec = dict(net=net, ref=ref, pin=pin, drill=int(m.group(1) or 0) / 1000, acc=m.group(3),
                       x=int(m.group(4)) / 1000, y=int(m.group(5)) / 1000,
                       w=int(m.group(6) or 0) / 1000, h=int(m.group(7) or m.group(6) or 0) / 1000)
            (vias if ref == "VIA" else pads).append(rec)
            cur = None
        elif rt == "378":
            net = ln[3:17].strip()
            net = alias.get(net, net)
            m = re.search(r"L(\d\d) X(\d+)", ln)
            cur = dict(net=net, layer=int(m.group(1)), w=int(m.group(2)) / 1000,
                       pts=[(int(a) / 1000, int(b) / 1000) for a, b in XY_RE.findall(ln)])
            cond.append(cur)
        elif rt == "078" and cur is not None:
            cur["pts"] += [(int(a) / 1000, int(b) / 1000) for a, b in XY_RE.findall(ln)]
        elif rt != "078":
            cur = None
    return pads, vias, cond


def load(ipc, xy_xlsx, box=(-14.0, -21.0, 14.0, 14.0)):
    import openpyxl
    pads, vias, cond = parse_ipc(ipc)
    u6 = [p for p in pads if p["ref"] == "U6"]
    assert len(u6) == 145, len(u6)
    cx = (min(p["x"] for p in u6) + max(p["x"] for p in u6)) / 2
    cy = (min(p["y"] for p in u6) + max(p["y"] for p in u6)) / 2

    def T(x, y):
        return (round(-(y - cy), 4), round(-(x - cx), 4))

    def inbox(p):
        return box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]

    xy = {r[1]: r for r in list(openpyxl.load_workbook(xy_xlsx, read_only=True).active.iter_rows(values_only=True))[1:] if r[1]}
    out = dict(balls={p["pin"]: p["net"] for p in u6}, parts={}, vias=[], tracks=[], frdm_centre=[cx, cy])
    byref = {}
    for p in pads:
        byref.setdefault(p["ref"], []).append(p)
    for ref, pl in byref.items():
        if ref == "U6" or ref not in xy:
            continue
        c = T(xy[ref][6], xy[ref][7])
        if not inbox(c):
            continue
        # pad sizes are given in the FRDM frame; a quarter turn swaps them
        out["parts"][ref] = dict(decal=xy[ref][2], side=xy[ref][4], rot=xy[ref][5], x=c[0], y=c[1],
                                 pads={p["pin"]: [p["net"], *T(p["x"], p["y"]), p["h"], p["w"]] for p in pl})
    for v in vias:
        c = T(v["x"], v["y"])
        if inbox(c):
            out["vias"].append(dict(net=v["net"], x=c[0], y=c[1], pad=v["w"], drill=v["drill"]))
    for c in cond:
        pts = [T(*p) for p in c["pts"]]
        if any(inbox(p) for p in pts):
            out["tracks"].append(dict(net=c["net"], layer=c["layer"], w=c["w"], pts=pts))
    return out


if __name__ == "__main__":
    box = (-14.0, -21.0, 14.0, 14.0)
    if "--box" in sys.argv:
        box = tuple(float(v) for v in sys.argv[sys.argv.index("--box") + 1].split(","))
    d = load(sys.argv[1], sys.argv[2], box)
    json.dump(d, open(sys.argv[3], "w"))
    print(f"{len(d['parts'])} parts, {len(d['vias'])} vias, {len(d['tracks'])} conductors "
          f"({sum(1 for t in d['tracks'] if t['w'] > 0)} with width) in box {box}")
