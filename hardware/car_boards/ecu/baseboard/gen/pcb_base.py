"""Stage 0 of the board: the starting file that every placement and routing attempt begins from.

Reads KiCad's netlist export (build/vcu_baseboard.net, written by gen/verify_sch.py) and writes a 6-layer board with:
the outline, every footprint with its nets and its link to the schematic symbol, the SOM's four receptacles and four
standoffs at NXP's coordinates (gen/floorplan.py), the two plated mounting holes of the schematic (right corners, on
GND), the two unplated ones of the pack-side corners (board only, with a copper keep-out circle on every layer), six
fiducials, and the floor-plan zones drawn on User.1 as a guide. Those parts are locked. Every other part is parked in
rows to the right of the board.

    /usr/bin/python3 gen/pcb_base.py      # writes build/stage0.kicad_pcb and vcu_baseboard.kicad_pcb

The receptacles' rotations are not trusted: for each one the script tries the four rotations and keeps the one that
puts pads 1, 2 and the last two pads on NXP's coordinates within 0.01 mm, and stops if none does.
"""
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew  # noqa: E402
import floorplan as F  # noqa: E402
from common import BUILD, KICAD_FP, LIB, LIBNAME, PCB, PROJECT, parse_sexp, with_rules  # noqa: E402
import design  # noqa: E402

OX, OY = 50.0, 50.0                       # where the board's lower-left corner sits on KiCad's page
STAGE0 = os.path.join(BUILD, "stage0.kicad_pcb" if F.LAYERS == 8 else f"stage0_{F.LAYERS}layer.kicad_pcb")
# The left fiducials sit just right of the barrier (chassis side, more than 4 mm from pack copper), the right ones
# clear of the radio card's antenna (which overhangs the top edge between x 116 and 139).
FIDUCIALS = {"FID1": (31.0, 3.5, "F"), "FID2": (F.W - 12.0, 3.5, "F"), "FID3": (31.0, F.H - 3.5, "F"),
             "FID4": (34.0, 3.5, "B"), "FID5": (F.W - 10.0, 3.5, "B"), "FID6": (34.0, F.H - 3.5, "B")}
UNPLATED_HOLE_FP = "MountingHole:MountingHole_3.2mm_M3"


def V(x, y):
    """Board frame (mm, Y up) -> KiCad internal units (Y down)."""
    return pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + F.H - y))


def mm(v):
    return (round(pcbnew.ToMM(v.x) - OX, 4), round(OY + F.H - pcbnew.ToMM(v.y), 4))


def read_netlist():
    tree = parse_sexp(open(os.path.join(BUILD, PROJECT + ".net")).read())
    comps, nets = {}, {}
    for sec in tree:
        if isinstance(sec, list) and sec[0] == "components":
            for c in sec[1:]:
                d = {x[0]: x for x in c if isinstance(x, list)}
                sheet = next(y for y in d["sheetpath"] if isinstance(y, list) and y[0] == "tstamps")[1]
                comps[str(d["ref"][1])] = dict(value=str(d["value"][1]), footprint=str(d["footprint"][1]),
                                               path=str(sheet) + str(d["tstamps"][1]))
        if isinstance(sec, list) and sec[0] == "nets":
            for n in sec[1:]:
                name = str(next(x for x in n if isinstance(x, list) and x[0] == "name")[1])
                nets[name] = [(str(next(y for y in x if y[0] == "ref")[1]), str(next(y for y in x if y[0] == "pin")[1]))
                              for x in n if isinstance(x, list) and x[0] == "node"]
    return comps, nets


def load_fp(fpid):
    lib, name = fpid.split(":")
    path = os.path.join(LIB, LIBNAME + ".pretty") if lib == LIBNAME else os.path.join(KICAD_FP, lib + ".pretty")
    if not os.path.exists(os.path.join(path, name + ".kicad_mod")):
        return None
    fp = pcbnew.FootprintLoad(path, name)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def shape(board, kind, layer, width=0.1):
    s = pcbnew.PCB_SHAPE(board, kind)
    s.SetLayer(layer)
    s.SetWidth(pcbnew.FromMM(width))
    board.Add(s)
    return s


def add_keepout(board, name, cx, cy, r, n=48):
    """A circular rule area on every copper layer: no tracks, vias or zone fill inside. Pads are not restricted here,
    because the hole's own pad would trip it; the rule pack_corner_screws in the .kicad_dru keeps every pad (and all
    other copper) 5.9 mm from the hole's edge."""
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    z.SetLayerSet(pcbnew.LSET.AllCuMask(F.LAYERS))
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowFootprints(False)
    ol = z.Outline()
    ol.NewOutline()
    for i in range(n):
        a = 2 * math.pi * i / n
        v = V(cx + r * math.cos(a), cy + r * math.sin(a))
        ol.Append(v.x, v.y)
    z.SetLocked(True)
    board.Add(z)


def add_outline(board):
    r, w, h = F.CORNER_R, F.W, F.H
    for p, q in (((r, 0), (w - r, 0)), ((w, r), (w, h - r)), ((w - r, h), (r, h)), ((0, h - r), (0, r))):
        s = shape(board, pcbnew.SHAPE_T_SEGMENT, pcbnew.Edge_Cuts)
        s.SetStart(V(*p))
        s.SetEnd(V(*q))
    for cx, cy, sx, sy in ((r, r, -1, -1), (w - r, r, 1, -1), (w - r, h - r, 1, 1), (r, h - r, -1, 1)):
        s = shape(board, pcbnew.SHAPE_T_ARC, pcbnew.Edge_Cuts)
        k = 0.70710678 * r
        s.SetArcGeometry(V(cx + sx * r, cy), V(cx + sx * k, cy + sy * k), V(cx, cy + sy * r))


def add_text(board, text, x, y, layer, size=1.5):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(V(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    board.Add(t)


def add_zones(board):
    for name, (x0, y0, x1, y1, what) in F.ZONES.items():
        s = shape(board, pcbnew.SHAPE_T_RECTANGLE, pcbnew.User_1, 0.15)
        s.SetStart(V(x0, y1))
        s.SetEnd(V(x1, y0))
        add_text(board, name, x0 + 1.0, y1 - 2.0, pcbnew.User_1, 1.5)


def place_som_part(fp, ref):
    """Put a receptacle or standoff where NXP's layout has it; return the rotation used."""
    want = {k: F.som(*v) for k, v in F.SOM_PADS.get(ref, {}).items()}
    cx, cy = F.som(*F.SOM_PARTS[ref])
    if not want:                                         # a standoff: its origin is the hole's centre
        fp.SetPosition(V(cx, cy))
        return 0
    for rot in (0, 90, 180, 270):
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(V(0, 0))
        pads = {p.GetNumber(): mm(p.GetPosition()) for p in fp.Pads()}
        p1 = pads["1"]
        dx, dy = want["1"][0] - p1[0], want["1"][1] - p1[1]
        if all(abs(pads[k][0] + dx - x) < 0.01 and abs(pads[k][1] + dy - y) < 0.01 for k, (x, y) in want.items()):
            fp.SetPosition(V(dx, dy))
            got = {p.GetNumber(): mm(p.GetPosition()) for p in fp.Pads()}
            centre = mm(fp.GetPosition())
            assert all(abs(got[k][0] - x) < 0.01 and abs(got[k][1] - y) < 0.01 for k, (x, y) in want.items()), ref
            print(f"  {ref}: rotation {rot}, centre ({centre[0]:.3f}, {centre[1]:.3f}), pads "
                  + ", ".join(f"{k} ({got[k][0]:.3f}, {got[k][1]:.3f})" for k in want))
            return rot
    raise SystemExit(f"{ref}: no rotation puts its pads on NXP's coordinates")


def main():
    comps, nets = read_netlist()
    parts = {p.ref: p for p in design.PARTS}
    board = pcbnew.CreateEmptyBoard()
    board.SetCopperLayerCount(F.LAYERS)
    board.GetDesignSettings().SetBoardThickness(pcbnew.FromMM(F.THICKNESS))
    add_outline(board)
    add_zones(board)
    netinfo = {}
    for name in nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    pin_net = {node: name for name, nodes in nets.items() for node in nodes}
    fps, missing = {}, []
    for ref, c in sorted(comps.items()):
        fp = load_fp(c["footprint"])
        if fp is None:
            missing.append((ref, c["footprint"]))
            continue
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
        p = parts.get(ref)
        if p:
            for k, v in (("MPN", p.mpn), ("Manufacturer", p.mfr), ("Spec", p.spec), ("LCSC", p.lcsc)):
                fp.SetField(k, v)
                fp.GetField(k).SetVisible(False)
            fp.SetDNP(p.dnp)
            if not p.in_bom:
                fp.SetExcludedFromBOM(True)
        board.Add(fp)
        for pad in fp.Pads():
            n = pin_net.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(netinfo[n])
        fps[ref] = fp

    print("SOM parts:")
    for ref in F.SOM_PARTS:
        place_som_part(fps[ref], ref)
        fps[ref].SetLocked(True)
    for ref, (x, y) in F.HOLES.items():
        fps[ref].SetPosition(V(x, y))
        fps[ref].SetLocked(True)
    for ref, (x, y) in F.HOLES_UNPLATED.items():     # pack-side corners: no net, no copper, nothing near
        fp = load_fp(UNPLATED_HOLE_FP)
        fp.SetReference(ref)
        fp.SetValue("M3 unplated")
        fp.Reference().SetVisible(False)
        fp.SetBoardOnly(True)
        fp.SetExcludedFromBOM(True)
        fp.SetExcludedFromPosFiles(True)
        board.Add(fp)
        fp.SetPosition(V(x, y))
        fp.SetLocked(True)
        add_keepout(board, f"SCREW_{ref}", x, y, F.HOLE_KEEPOUT_R)
    for ref, (x, y, side) in FIDUCIALS.items():
        fp = load_fp("Fiducial:Fiducial_1mm_Mask2mm")
        fp.SetReference(ref)
        fp.SetValue("Fiducial")
        fp.SetBoardOnly(True)
        fp.SetExcludedFromBOM(True)
        fp.SetExcludedFromPosFiles(False)
        board.Add(fp)
        if side == "B":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetPosition(V(x, y))
        fp.SetLocked(True)

    fixed = set(F.SOM_PARTS) | set(F.HOLES)
    col, x, y, rowh = 0, F.W + 10.0, F.H, 0.0          # park the rest beside the board, by sheet
    for p in design.PARTS:
        fp = fps.get(p.ref)
        if fp is None or p.ref in fixed:
            continue
        bb = fp.GetBoundingBox(False)
        w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
        if x + w > F.W + 10.0 + 160.0:
            x, y, rowh = F.W + 10.0, y - rowh - 1.0, 0.0
        fp.SetPosition(V(x + w / 2, y - h / 2))
        x, rowh = x + w + 1.0, max(rowh, h)

    os.makedirs(BUILD, exist_ok=True)
    board.Save(STAGE0)
    if F.LAYERS == 8:                                   # another layer count does not replace the project's board
        shutil.copy(STAGE0, PCB)
    with_rules(STAGE0)
    print(f"wrote {STAGE0}: {F.LAYERS} copper layers, {len(fps)} footprints, {len(nets)} nets, {len(FIDUCIALS)} fiducials")
    for ref, fpid in missing:
        print("MISSING FOOTPRINT (not on the board yet):", ref, fpid)


if __name__ == "__main__":
    main()
