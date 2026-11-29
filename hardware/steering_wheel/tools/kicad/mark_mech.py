"""Draw the steering-wheel assembly's keep-out zones on a user layer, so they are visible
while routing or moving parts in KiCad.

    python tools/kicad/mark_mech.py in.kicad_pcb out.kicad_pcb [--layer User.Comments] [--stl DIR]

Each piece of hardware that reaches above the PCB top becomes a rectangle labelled with the
height that is free beneath it, e.g. "MECH 2.85 enc-screw". Anything already drawn by a
previous run is removed first (they are tagged with the MARK prefix), so re-running is safe.

This is documentation drawn on the board, not a DRC rule: KiCad will not stop you putting a
tall part inside one of these. Run tools/mech_check.py for the actual check.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import pcbnew  # noqa: E402
import mech_check as MC  # noqa: E402

MARK = "MECH "
SHORT = {"socket countersunk head screw": "enc-screw", "hex nut style 2": "enc-nut",
         "soporte encoder": "enc-bracket"}


def short(name):
    for k, v in SHORT.items():
        if k in name:
            return v
    return name.split("-")[0].strip()


def main(src, out, layer_name, stl_dir):
    b = pcbnew.LoadBoard(src)
    layer = b.GetLayerID(layer_name)
    if layer < 0:
        # this board only declares User.Drawings and User.Comments; the LCD outline already
        # lives on User.Drawings, so comments is the free one.
        print(f"no layer {layer_name} on this board, using User.Comments")
        layer_name = "User.Comments"
        layer = b.GetLayerID(layer_name)
    if layer < 0:
        sys.exit("board declares no usable user layer")
    bb = b.GetBoardEdgesBoundingBox()
    ox, oy = bb.GetLeft(), bb.GetTop()

    # remove whatever a previous run drew
    old = [d for d in b.GetDrawings()
           if d.GetLayer() == layer and (
               (d.Type() == pcbnew.PCB_TEXT_T and d.GetText().startswith(MARK))
               or d.Type() == pcbnew.PCB_SHAPE_T and d.GetShape() == pcbnew.SHAPE_T_RECT)]
    for d in old:
        b.Remove(d)
        d.thisown = 0            # BOARD.Remove hands ownership back; see pcbnew notes
    print(f"removed {len(old)} previous marker(s)")

    local, ceiling, _ = MC.load_zones(stl_dir)
    ceil_h = min(bb_[4] for _, bb_ in ceiling)

    n = 0
    for name, (x0, x1, y0, y1, h0, h1) in sorted(local, key=lambda t: t[1][4]):
        if h1 <= 0 or h0 >= ceil_h:
            continue             # below the board, or above the global ceiling anyway
        px0, px1 = ox + pcbnew.FromMM(x0), ox + pcbnew.FromMM(x1)
        py0, py1 = oy + pcbnew.FromMM(y0), oy + pcbnew.FromMM(y1)

        r = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
        r.SetStart(pcbnew.VECTOR2I(px0, py0))
        r.SetEnd(pcbnew.VECTOR2I(px1, py1))
        r.SetLayer(layer)
        r.SetWidth(pcbnew.FromMM(0.1))
        r.SetFilled(False)
        b.Add(r)

        t = pcbnew.PCB_TEXT(b)
        t.SetText(f"{MARK}{max(h0, 0.0):.2f} {short(name)}")
        t.SetPosition(pcbnew.VECTOR2I((px0 + px1) // 2, py0 - pcbnew.FromMM(0.9)))
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.7), pcbnew.FromMM(0.7)))
        t.SetTextThickness(pcbnew.FromMM(0.1))
        b.Add(t)
        n += 1

    print(f"drew {n} keep-out(s) on {layer_name}; global ceiling {ceil_h:.2f} mm")
    b.Save(out)
    sys.stdout.flush()
    os._exit(0)                  # skip C++ teardown after heavy board edits


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        sys.exit(__doc__)
    lay = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--layer=")), None)
    if lay is None and "--layer" in sys.argv:
        lay = sys.argv[sys.argv.index("--layer") + 1]
    d = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--stl=")), None)
    if d is None and "--stl" in sys.argv:
        d = sys.argv[sys.argv.index("--stl") + 1]
    if d is None:
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "mech", "stl")
    main(args[0], args[1], lay or "User.Comments", os.path.normpath(d))
