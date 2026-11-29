"""Plan the transplant of the FRDM-RW612 V2 layout around the RW612 onto this board.

    python tools/frdm_plan.py build/frdm_block.json build/region_s1.json FRDM_BOM.xlsx build/frdm_plan.json

Inputs: the FRDM neighbourhood in our frame (tools/frdm_import.py) and a dump of our board
around U201 (tools/kicad/dump_region.py). Output: what tools/kicad/apply_frdm.py has to do.

  place   our part -> the FRDM part whose position (and pad targets) it takes
  vias    FRDM via sites inside BOX with our net names
  tracks  FRDM tracks on L1 / L4 clipped to BOX, with our net names
  zones   FRDM copper pours (closed outlines) of the core rails: L1 / L4 pours and the L3
          islands of +1V8 / VCORE (-> In2, inside the +3V3 plane)
  exits   where a clipped track meets the BOX edge: the ends the link routing starts from

Net names: a FRDM net is ours if one of its RW612 balls is ours (checked: no FRDM net maps to
two of our nets). BRIDGES are FRDM series parts we do not fit (33 ohm series resistors, 0 ohm
current-measurement links, solder jumpers): the net on their far side takes the same name and
a track replaces the part. The first RF stage (shunt / series / shunt on each line) is inside
the box and comes over with its copper, drawn RF_W wide (JLC stackup) instead of the FRDM's
0.305 mm; north of the box the board's own RF chain continues.
"""
import collections
import json
import math
import re
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment
from shapely.geometry import LineString, Point, Polygon, box as sbox
from shapely.ops import unary_union

BOX = (-8.8, -8.2, 6.9, 12.0)          # mm from the U201 centre, y down
IS_RF = lambda n: n.startswith("/rf/") and "RF_CTL" not in n        # noqa: E731
RF_W = 0.33                             # inside the box: 0.34 (50 ohm on JLC04161H-7628) would leave 0.117 mm
                                        # between the two track ends on a 0201 at the FRDM's 0.457 pitch (rule 0.12)
XTAL_CUT = -6.3                         # FRDM 40 MHz crystal tracks west of this x are not copied
                                        # (our crystal is a 2016, the FRDM's a 1612: local re-route)
# our parts that stay but must leave the box: ref -> new position
MOVES = {"R401": (8.5, -6.1)}
# The 40 MHz crystal is a 2016 here (FRDM: 1612, not stocked). It lies with its long side along
# x just west of the FRDM position, signal pads NE (OUT) and SW (IN); the FRDM's two crystal
# tracks are cut at XTAL_CUT and finished by hand. ref -> (x, y, rotation, side)
FIXED = {"Y201": (-7.8, 1.2, 0, "F")}
EXTRA_TRACKS = [
    ("/mcu_core/XTAL40_OUT", "F.Cu", 0.127, [(-6.3, 0.907), (-7.1, 0.907)]),
    # IN passes north of the crystal's two northern pads (0.15 mm) and comes back to the SW pad
    ("/mcu_core/XTAL40_IN", "F.Cu", 0.127, [(-6.3, 0.239), (-6.499, 0.04), (-9.0, 0.04), (-9.2, 0.24), (-9.2, 1.55),
                                            (-9.0, 1.75), (-8.5, 1.75)]),
]
# Supply connections the FRDM makes outside the box (jumpers, current-measurement links): here a
# via into the +3V3 plane or the VCORE island, just outside the islands. (net, x, y)
EXTRA_VIAS = [("+3V3", -3.5, 13.2), ("+3V3", -2.7, 13.2),                           # VBAT (A10/B10, buck input)
              ("+3V3", 1.255, 13.3),                                                # AVDD33_USB B8 (FRDM R196 link)
              ("VCORE", -9.7, 0.67)]                                                # C235 (10 uF) into the VCORE island
EXTRA_TRACKS += [
    ("+3V3", "B.Cu", 0.203, [(1.255, 12.0), (1.255, 13.3)]),
    # VBAT: from the 22 uF cap (C201) south past the VCORE pour to two plane vias
    ("+3V3", "F.Cu", 0.4, [(-2.45, 9.1), (-2.9, 9.55), (-2.9, 12.9), (-3.2, 13.2), (-3.5, 13.2)]),
    ("+3V3", "F.Cu", 0.4, [(-2.9, 12.9), (-2.7, 13.2)]),
    ("VCORE", "F.Cu", 0.3, [(-10.4545, 0.67), (-9.7, 0.67)]),
    # the patch of the VCORE island round the D4 via is cut off from the rest by the antipads of four
    # signal vias and the neck between them is under the 0.1 mm fill limit: a 0.2 mm bridge on In2
    # through the middle of the 1 mm gap between the UART_TX and FLASH_CS_N vias (0.2 mm to each pad)
    ("VCORE", "In2.Cu", 0.2, [(1.5, 1.4), (1.5, 2.0), (1.92, 2.42), (2.0, 2.42)]),
    # Connections the FRDM makes only through a copper pour on the top layer. The pours are copied
    # too, but a pour gives way to any track that is routed across it later (the first link run cut
    # the 1.8 V buck output off this way), so each gets a track of its own:
    ("+1V8", "F.Cu", 0.5, [(-5.42, 6.835), (-5.42, 8.895)]),                       # L201 out -> C216
    ("+1V8", "F.Cu", 0.5, [(-5.42, 8.895), (-7.015, 8.895), (-7.419, 9.299)]),     # C216 -> the R89 link
    ("VCORE", "F.Cu", 0.5, [(0.8, 6.78), (0.8, 8.893)]),                           # L202 out -> C234
    ("VCORE", "F.Cu", 0.5, [(1.031, 8.893), (1.031, 10.935)]),                     # C234 -> the R113 link
    ("+3V3", "F.Cu", 0.4, [(-6.236, -6.29), (-6.236, -7.432), (-6.492, -7.688)]),  # VPA caps -> the R218 link
]
# nets that live entirely inside the copied block: their old copper is removed board-wide
LOCAL_NETS = ["VCORE", "/mcu_core/BUCK18_SW", "/mcu_core/BUCK11_SW", "/mcu_core/AVDD18_J15",
              "/mcu_core/XTAL40_IN", "/mcu_core/XTAL40_OUT", "/mcu_core/ISENSE"]
# USB D+/D-: the FRDM runs them as a coupled pair on its layer 3 (power), straight from the BGA
# vias to the connector; in our frame that is the way to our USB vias. Copied onto In2 (approved
# 2026-11-11): same stack geometry (plane 0.93 / 1.07 mm above, bottom-layer copper 0.19 / 0.21 mm
# below), FRDM chart: 6.6 / 4.5 / 6.6 mil = 90 ohm. The straight run is shifted sideways if a via
# of ours is in the way; the two ends go to our existing vias near U101.
USB = dict(P=dict(net="USB_D_P", frdm="USB_DP", end=(-0.2545, 31.0)),
           N=dict(net="USB_D_N", frdm="USB_DM", end=(1.6455, 31.5)))
USB_W, USB_PITCH = 0.168, 0.282         # track width, centre spacing (gap 0.114)
# FRDM series caps we do not place inside the box (ours sit 1.1 mm further north): their south
# pad is extended straight north to the box edge, where the board's own RF line continues
RF_STUBS = [("C74", "/rf/RF2G_FLT"), ("C87", "/rf/BLE_FLT")]
PITCH = 0.5
MOAT = 2.0                              # as in tools/kicad/apply_frdm.py

# our part -> FRDM part, where the pairing is one to one by function
PAIRS = {"L201": "L3", "L202": "L6", "C216": "C41", "C234": "C72", "C201": "C58",
         "Y202": "Y3", "C244": "C83", "C245": "C89",
         "R201": "R90", "C232": "C36", "C233": "C45", "R202": "R106",
         "C204": "C38", "C206": "C81", "C217": "C63", "C205": "C50", "C207": "C73",
         # first RF stage
         "C401": "C51", "L401": "L4", "C402": "C52", "C403": "C67", "C404": "C69", "C405": "C70",
         "C407": "C85", "L402": "L7", "C408": "C86"}
# decoupling caps declared per ball in steering_wheel.py: our ref -> the ball it serves
BALL_OF = dict(zip(["C202", "C203", "C208", "C209", "C210", "C211", "C212", "C213", "C214", "C215"],
                   ["B10", "A10", "B8", "K1", "F1", "A5", "D1", "A4", "B15", "R6"]))
BALL_OF.update(zip(["C%d" % i for i in range(218, 232)],
                   ["B12", "A7", "F14", "F15", "M15", "N15", "R10", "R12", "R11", "R2", "R1", "P1", "K15", "L15"]))
BALL_OF.update({"C236": "D15", "C237": "D15", "C238": "D4", "C239": "D4",
                "C240": "H1", "C241": "H1", "C242": "K10", "C243": "K10"})
# FRDM part, pin a, pin b, track width, layer: parts replaced by a track
BRIDGES = [("R101", "1", "2", 0.102), ("R102", "1", "2", 0.102), ("R105", "1", "2", 0.102),
           ("SJ21", "2", "3", 0.2), ("SJ22", "2", "3", 0.2), ("R89", "1", "2", 0.6), ("R113", "1", "2", 0.6),
           ("R208", "1", "2", 0.3), ("R209", "1", "2", 0.3), ("R216", "1", "2", 0.3), ("R196", "1", "2", 0.3),
           ("R218", "1", "2", 0.6)]
ISLAND_NETS = ("+1V8", "VCORE")        # L3 islands re-created on In2
ROWS = "ABCDEFGHJKLMNPR"


def ball_xy(ball):
    """our U201 pad position (mm from the centre, y down) for a ball name like 'K10'"""
    row, col = ROWS.index(ball[0]), int(ball[1:])
    return (3.5 - (col - 1) * PITCH, 3.5 - row * PITCH)


def value_class(desc):
    m = re.search(r"([\d.]+)\s*([pnuµ])F", desc or "", re.I)
    if not m:
        return None
    v, u = float(m.group(1)), m.group(2).lower()
    if u == "u" and v < 1:
        v, u = v * 1000, "n"
    return ("%g" % v) + u


def main(block_json, region_json, bom_xlsx, out):
    import openpyxl
    d = json.load(open(block_json))
    r = json.load(open(region_json))
    desc = {}
    for row in list(openpyxl.load_workbook(bom_xlsx, read_only=True).active.iter_rows(values_only=True))[1:]:
        if row[2]:
            for ref in str(row[2]).split():
                desc[ref] = str(row[3] or "")
    ours = collections.defaultdict(dict)                   # ref -> {pad: net}
    for p in r["pads"]:
        if p["num"]:                                   # (paste-only pads have no number)
            ours[p["ref"]][p["num"]] = p["net"]
    # ---- net map from the balls
    f2p = collections.defaultdict(set)
    for ball, fnet in d["balls"].items():
        n = ours["U201"][ball]
        f2p[fnet].add(None if n.startswith("unconnected-") else n)
    bad = {k: v for k, v in f2p.items() if len(v - {None}) > 1}
    assert not bad, bad
    netmap = {k: next(iter(v - {None}), None) for k, v in f2p.items()}
    netmap.update({k: "GND" for k in ("GND_SIGNAL",)})
    # the FRDM feeds the VIO / VBAT / VPA balls from separate 3.3 V nets through 0 ohm links;
    # here they are all +3V3 (the In2 plane)
    netmap.update({k: "+3V3" for k in ("VIO_DUT", "+3.3V_DUT")})
    for ref, a, b, w in BRIDGES:                           # extend across the replaced parts
        pads = d["parts"][ref]["pads"]
        na, nb = pads[a][0], pads[b][0]
        ma, mb = netmap.get(na), netmap.get(nb)
        assert ma or mb, (ref, na, nb)
        assert not (ma and mb and ma != mb), (ref, ma, mb)
        netmap[na] = netmap[nb] = ma or mb
    for _ in range(3):                                     # through paired two-pad parts
        for ref, fref in PAIRS.items():
            fp = list(d["parts"][fref]["pads"].values())
            op = list(ours[ref].values())
            if len(fp) != 2 or len(op) != 2:
                continue
            fn = [q[0] for q in fp]
            known = [netmap.get(n) for n in fn]
            for i in (0, 1):
                if known[i] and not known[1 - i] and known[i] in op:
                    other = op[1 - op.index(known[i])]
                    if op[0] != op[1]:
                        netmap[fn[1 - i]] = other
    B = sbox(*BOX)

    def inbox(x, y):
        return BOX[0] <= x <= BOX[2] and BOX[1] <= y <= BOX[3]

    # ---- part pairing
    place, used = {}, set()

    def targets(fref):
        return [[netmap.get(n), x, y] for (n, x, y, w, h) in d["parts"][fref]["pads"].values()]

    for ref, fref in PAIRS.items():
        place[ref] = fref
        used.add(fref)
    groups = collections.defaultdict(list)                 # (our net, value) -> our refs
    val = {ref: p["val"].split()[0] for ref, p in r["parts"].items()}
    for ref, ball in BALL_OF.items():
        rail = next(n for n in ours[ref].values() if n != "GND")
        groups[(rail, val[ref])].append(ref)
    for (rail, v), refs in sorted(groups.items()):
        cands = []
        for fref, p in d["parts"].items():
            if fref in used or p["decal"] != "C0201" or value_class(desc.get(fref)) != v:
                continue
            nets = {netmap.get(q[0]) for q in p["pads"].values()}
            if nets == {rail, "GND"} and inbox(p["x"], p["y"]):
                cands.append(fref)
        assert len(cands) >= len(refs), (rail, v, refs, cands)
        cost = np.zeros((len(refs), len(cands)))
        for i, ref in enumerate(refs):
            bx, by = ball_xy(BALL_OF[ref])
            for j, fref in enumerate(cands):
                pw = next(q for q in d["parts"][fref]["pads"].values() if netmap.get(q[0]) == rail)
                cost[i, j] = math.hypot(pw[1] - bx, pw[2] - by)
                if pw[0].endswith("PIN" + BALL_OF[ref]):
                    cost[i, j] -= 100
        ri, ci = linear_sum_assignment(cost)
        for i, j in zip(ri, ci):
            place[refs[i]] = cands[j]
            used.add(cands[j])
        left = [c for k, c in enumerate(cands) if k not in ci]
        if left:
            print("  FRDM caps without a part of ours (%s %s):" % (rail, v), left)
    plan = dict(box=BOX, place={}, vias=[], tracks=[], zones=[], exits=[], bridges=[])
    for ref, fref in sorted(place.items()):
        p = d["parts"][fref]
        plan["place"][ref] = dict(frdm=fref, side="B" if p["side"].startswith("Bot") else "F", x=p["x"], y=p["y"],
                                  targets=targets(fref), desc=desc.get(fref, "not fitted on the FRDM"))
    # ---- copper
    skipped = collections.Counter()
    for v in d["vias"]:
        n = netmap.get(v["net"])
        if not inbox(v["x"], v["y"]):
            continue
        if not n:
            skipped[v["net"]] += 1
            continue
        plan["vias"].append(dict(net=n, x=v["x"], y=v["y"], frdm_pad=v["pad"], frdm_net=v["net"]))
    LAY = {1: "F.Cu", 4: "B.Cu"}
    pours = collections.defaultdict(list)
    for t in d["tracks"]:
        n = netmap.get(t["net"])
        pts = t["pts"]
        closed = len(pts) > 3 and math.dist(pts[0], pts[-1]) < 0.01
        if closed:
            if n and n != "GND" and t["w"] > 0 and not IS_RF(n):
                pours[(n, t["layer"], t["net"])].append(Polygon(pts).buffer(0))
            continue
        if t["w"] <= 0 or t["layer"] not in LAY or len(pts) < 2:
            continue
        ls = LineString(pts)
        if not ls.intersects(B):
            continue
        if not n:
            skipped[t["net"]] += 1
            continue
        clipbox = B
        if "XTAL40" in n:
            clipbox = sbox(XTAL_CUT, BOX[1], BOX[2], BOX[3])
        w = RF_W if (IS_RF(n) and t["w"] >= 0.25) else t["w"]
        x = ls.intersection(clipbox)
        for g in getattr(x, "geoms", [x]):
            if g.geom_type != "LineString" or g.length < 0.01:
                continue
            c = [list(map(lambda v: round(v, 4), q)) for q in g.coords]
            plan["tracks"].append(dict(net=n, layer=LAY[t["layer"]], w=w, pts=c, frdm_net=t["net"]))
            for q in (c[0], c[-1]):
                if min(abs(q[0] - BOX[0]), abs(q[0] - BOX[2]), abs(q[1] - BOX[1]), abs(q[1] - BOX[3])) < 1e-3:
                    plan["exits"].append(dict(net=n, layer=LAY[t["layer"]], x=q[0], y=q[1], w=w))
    for ref, a, b, w in BRIDGES:
        p = d["parts"][ref]
        pa, pb = p["pads"][a], p["pads"][b]
        if inbox(pa[1], pa[2]) or inbox(pb[1], pb[2]):      # (R113 has one pad on the box edge)
            lay = "B.Cu" if p["side"].startswith("Bot") else "F.Cu"
            plan["tracks"].append(dict(net=netmap[pa[0]], layer=lay, w=w, pts=[pa[1:3], pb[1:3]], frdm_net="bridge " + ref))
            plan["bridges"].append(ref)
    l3 = collections.defaultdict(list)                     # every L3 island, by FRDM net
    for t in d["tracks"]:
        pts = t["pts"]
        if t["layer"] == 3 and len(pts) > 3 and math.dist(pts[0], pts[-1]) < 0.01:
            l3[t["net"]].append(Polygon(pts).buffer(0))
    l3 = {k: [pg for pg in v if not any(o is not pg and o.contains(pg) for o in v)] for k, v in l3.items()}
    for fref, n in RF_STUBS:
        q = next(q for q in d["parts"][fref]["pads"].values() if netmap.get(q[0]) == n)
        plan["tracks"].append(dict(net=n, layer="F.Cu", w=RF_W, pts=[[q[1], q[2]], [q[1], BOX[1]]], frdm_net="RF stub " + fref))
        plan["exits"].append(dict(net=n, layer="F.Cu", x=q[1], y=BOX[1], w=RF_W))
    for n, lay, w, pts in EXTRA_TRACKS:
        plan["tracks"].append(dict(net=n, layer=lay, w=w, pts=[list(q) for q in pts], frdm_net="ours"))
    # pads of FRDM parts we do not fit that the FRDM uses as a junction (a via overlapping the
    # pad, a track ending on it): join those items at the pad centre
    for fref, fp in d["parts"].items():
        if fref in used or fref == "SH1" or len(fp["pads"]) > 3:
            continue
        lay = "B.Cu" if fp["side"].startswith("Bot") else "F.Cu"
        for (fn, x, y, w, h) in fp["pads"].values():
            n = netmap.get(fn)
            if not n or n == "GND" or not inbox(x, y):
                continue
            hit = [(v["x"], v["y"]) for v in plan["vias"] if v["net"] == n and abs(v["x"] - x) < w / 2 + 0.2 and abs(v["y"] - y) < h / 2 + 0.2]
            for t in plan["tracks"]:
                if t["net"] == n and t["layer"] == lay:
                    hit += [tuple(q) for q in (t["pts"][0], t["pts"][-1]) if abs(q[0] - x) < w / 2 + 0.05 and abs(q[1] - y) < h / 2 + 0.05]
            hit = sorted(set(hit))
            if len(hit) >= 2:
                for q in hit:
                    if math.dist(q, (x, y)) > 0.01:
                        plan["tracks"].append(dict(net=n, layer=lay, w=0.15, pts=[list(q), [x, y]], frdm_net="pad of %s (not fitted)" % fref))
                print("  junction at the pad of %s (not fitted): %d items of %s joined" % (fref, len(hit), n))
    for n, x, y in EXTRA_VIAS:
        plan["vias"].append(dict(net=n, x=x, y=y, frdm_pad=0.4, frdm_net="ours"))
    # ---- USB pair on In2
    usb_l3 = {}
    for t in d["tracks"]:
        if t["layer"] == 3 and t["w"] > 0 and t["net"] in ("USB_DP", "USB_DM"):
            pts = t["pts"] if t["pts"][0][1] < t["pts"][-1][1] else t["pts"][::-1]      # from the BGA southwards
            usb_l3[t["net"]] = pts
    headP = [q for q in usb_l3["USB_DP"] if q[1] < 4.5]          # the FRDM's own start under the BGA
    headN = [q for q in usb_l3["USB_DM"] if q[1] < 4.5]
    # what the pair has to clear: our vias that survive the rip (outside the box; in the moat only the
    # ground vias stay), through-hole pads, and the imported vias
    def stays(v):
        x, y = v["p"]
        if inbox(x, y):
            return False
        in_moat = BOX[0] - 6.0 <= x <= BOX[2] + 6.0 and BOX[1] - 6.0 <= y <= BOX[3] + 6.0
        return not in_moat          # (a ground via in the moat gives way: apply_frdm.py removes it)
    others = [(v["p"], v["pad"], v["drill"], 0.15, 0.25) for v in r["vias"] if v["net"] not in ("USB_D_P", "USB_D_N") and stays(v)]
    others += [(q["p"], max(q["w"], q["h"]), q["drill"], 0.15, 0.25) for q in r["pads"] if q["drill"] > 0]
    others += [((v["x"], v["y"]), 0.4, 0.2, 0.1, 0.2) for v in plan["vias"] if v["net"] not in ("USB_D_P", "USB_D_N")]

    # inside the box the pair keeps the FRDM's position (its corridor between the FRDM vias is only
    # 1.1 mm wide); south of the box the straight run may shift sideways (dx) to pass our own vias.
    # The shifted part is drawn as a centre line and offset to both sides, so the jog keeps the gap.
    xP0 = max(q[0] for q in usb_l3["USB_DP"] if q[1] < 20)       # the FRDM's straight run (1.96 / 2.24)
    xN0 = max(q[0] for q in usb_l3["USB_DM"] if q[1] < 20)
    yj = BOX[3] + 0.4                                          # the jog starts just south of the box

    def pair(dx):
        xc = (xP0 + xN0) / 2
        endP, endN = USB["P"]["end"], USB["N"]["end"]
        yP = endP[1] - (xP0 + dx - endP[0])                    # where D+ leaves for its via (45 degrees)
        yN = endN[1] - (xN0 + dx - endN[0])
        ys = min(yP, yN) - 0.2                                 # the coupled part ends here
        centre = [(xc, 6.2), (xc, yj)] + ([(xc + dx, yj + abs(dx))] if abs(dx) > 1e-6 else []) + [(xc + dx, ys)]
        c = LineString(centre)
        left = list(c.offset_curve(-USB_PITCH / 2, join_style=2).coords)       # west of a southbound line
        right = list(c.offset_curve(USB_PITCH / 2, join_style=2).coords)
        if left[0][0] > right[0][0]:
            left, right = right, left
        P = [q for q in headP if q[1] < 6.2] + [[xP0, headP[-1][1] + (xP0 - headP[-1][0])]] + [list(q) for q in left] + [[xP0 + dx, yP], list(endP)]
        N = [q for q in headN if q[1] < 6.2] + [[xN0, headN[-1][1] + (xN0 - headN[-1][0])]] + [list(q) for q in right] + [[xN0 + dx, yN], list(endN)]
        return P, N

    def worst(P, N):
        lsP, lsN = LineString(P), LineString(N)
        m = 9.0
        for (pos, pad, drill, cp, ch) in others:
            pt = Point(pos)
            dist = min(lsP.distance(pt), lsN.distance(pt)) - USB_W / 2
            m = min(m, dist - pad / 2 - cp + 1e-4, dist - drill / 2 - ch + 1e-4)      # to the pad, to the hole wall
        return m

    best = None
    for k in range(0, 90):
        for sgn in ((1,) if k == 0 else (-1, 1)):
            dx = sgn * 0.02 * k
            P, N = pair(dx)
            if worst(P, N) >= 0:
                best = (dx, P, N)
                break
        if best:
            break
    if not best:
        P, N = pair(0.0)
        lsP, lsN = LineString(P), LineString(N)
        rows = []
        for (pos, pad, drill, cp, ch) in others:
            dist = min(lsP.distance(Point(pos)), lsN.distance(Point(pos))) - USB_W / 2
            rows.append((min(dist - pad / 2 - cp, dist - drill / 2 - ch), pos, pad, drill))
        for row in sorted(rows)[:8]:
            print("   USB pair at the FRDM position: margin %.3f to via/pad at %s (pad %.2f drill %.2f)" % (row[0], [round(v, 2) for v in row[1]], row[2], row[3]))
    assert best, "no clear run for the USB pair on In2"
    xp, P, N = best
    for key, pts in (("P", P), ("N", N)):
        plan["tracks"].append(dict(net=USB[key]["net"], layer="In2.Cu", w=USB_W, pts=[[round(a, 4), round(b, 4)] for a, b in pts], frdm_net="USB pair (FRDM L3)"))
    lp, ln = LineString(P).length, LineString(N).length
    print("  USB pair on In2: FRDM run at x = %.2f / %.2f, shifted %+.2f mm south of the box; D+ %.1f mm, D- %.1f mm, skew %.2f mm" % (xP0, xN0, xp, lp, ln, abs(lp - ln)))
    plan["local_nets"] = LOCAL_NETS
    plan["moves"] = MOVES
    plan["fixed"] = FIXED
    for (n, L, fnet), lst in pours.items():
        tops = [pg for pg in lst if not any(o is not pg and o.contains(pg) for o in lst)]
        if L == 3:                                         # holes = smaller islands of other nets
            tops = [pg.difference(unary_union([o for k, v in l3.items() if netmap.get(k) != n for o in v if o.area < pg.area]))
                    for pg in tops]
            tops = [g for pg in tops for g in getattr(pg, "geoms", [pg])]
        if L in (1, 4):
            lay, prio = LAY[L], 2
        elif L == 3 and (n in ISLAND_NETS or n == "+3V3"):
            # +3V3 islands (FRDM VIO / VPA / 3V3_DUT) lie in our +3V3 plane anyway; as zones of their
            # own they keep the FRDM's 0.1 mm gap to the +1V8 island, where the plane's 0.2 mm would
            # close the necks that feed the VIO_RF pocket
            lay, prio = "In2.Cu", 1
        else:
            continue
        for pg in tops:
            # pours and islands stop at the box (outside it the links are routed; an island cut in
            # two by the vias of a link would leave a piece of copper that connects nothing). Only
            # the VCORE island goes on 3.3 mm to the west: the FRDM's wraps round the +1V8 one
            # there, and its two halves only meet west of the box.
            if L == 3 and n == "VCORE":
                x = pg.intersection(sbox(BOX[0] - 3.3, BOX[1], BOX[2], BOX[3] + 0.6))
            else:
                x = pg.intersection(B)
            for g in getattr(x, "geoms", [x]):
                if g.geom_type == "Polygon" and g.area > 0.3:
                    g = g.simplify(0.01)
                    plan["zones"].append(dict(net=n, layer=lay, prio=prio, pts=[[round(a, 4), round(b, 4)] for a, b in g.exterior.coords[:-1]]))
    # zones of one net on one layer may not overlap each other (DRC: zones_intersect): merge them
    merged = collections.defaultdict(list)
    for z in plan["zones"]:
        merged[(z["net"], z["layer"], z["prio"])].append(Polygon(z["pts"]).buffer(0))
    plan["zones"] = []
    for (n, lay, prio), lst in merged.items():
        u = unary_union(lst)
        for g in getattr(u, "geoms", [u]):
            if g.geom_type == "Polygon" and g.area > 0.3:
                plan["zones"].append(dict(net=n, layer=lay, prio=prio, pts=[[round(a, 4), round(b, 4)] for a, b in g.exterior.coords[:-1]]))
    # ---- report
    json.dump(plan, open(out, "w"), indent=0)
    nets = sorted({t["net"] for t in plan["tracks"]} | {v["net"] for v in plan["vias"]})
    print(f"box {BOX}: {len(plan['place'])} parts placed, {len(plan['vias'])} vias, {len(plan['tracks'])} track polylines "
          f"({sum(len(t['pts']) - 1 for t in plan['tracks'])} segments), {len(plan['zones'])} zones, {len(plan['exits'])} exits, {len(nets)} of our nets")
    print("via pads (FRDM):", dict(collections.Counter(v["frdm_pad"] for v in plan["vias"])),
          " by net kind:", dict(collections.Counter("GND" if v["net"] == "GND" else "power" if v["net"] in ("+3V3", "+1V8", "VCORE") else "signal" for v in plan["vias"])))
    print("FRDM-only nets dropped (items inside the box):", dict(skipped.most_common(40)))
    for z in plan["zones"]:
        xs, ys = zip(*z["pts"])
        print("  zone %-7s %-6s prio %d  x %.1f..%.1f  y %.1f..%.1f" % (z["layer"], z["net"], z["prio"], min(xs), max(xs), min(ys), max(ys)))
    mapped = set(place)
    stay = [(ref, p["p"], p["val"]) for ref, p in r["parts"].items()
            if ref not in mapped and ref not in MOVES and ref != "U201" and inbox(*p["p"])]
    print("our parts inside the box that are not re-placed:", [(a, [round(v, 2) for v in b], c) for a, b, c in sorted(stay)])
    for ref, p in sorted(plan["place"].items()):
        print("  %-5s <- %-5s %s (%.2f, %.2f)  %s" % (ref, p["frdm"], p["side"], p["x"], p["y"], p["desc"][:40]))


if __name__ == "__main__":
    main(*sys.argv[1:5])
