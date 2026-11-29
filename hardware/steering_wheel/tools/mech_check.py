"""Check the board against the steering-wheel assembly (STL) for mechanical interference.

    python tools/mech_check.py steering_wheel.kicad_pcb [--stl DIR] [--zones]

The assembly lives outside this project (default ../mech/stl, from "Volante STL.zip").
Every part is read as a triangle soup and reduced to an axis-aligned box, then mapped into
KiCad board coordinates:

    x_board = x_stl - 997.43
    y_board = 1120.07 - y_stl        <- the STL y axis runs opposite to KiCad's
    h       = z_stl  - 1061.47       <- height above the PCB top surface

Those constants were fixed by fitting the four 3.0 mm mounting holes: in the flipped
orientation all four land with 12 mesh vertices each at r = 1.38..1.55 mm, and in the
unflipped one they do not land at all. tools/../docs/design_notes.md records this.

Two kinds of check:

  1. a global height ceiling, from the parts that lie across the whole board (the gasket,
     the faceplate, the LCD module) -- nothing on the board may be taller than the lowest
     of them;
  2. local keep-outs, from the small hardware whose bounding box really is its shape
     (bracket screws, nuts, the encoder brackets). A part whose courtyard overlaps one of
     these must be shorter than that item's underside.

A local item only constrains top-side components if it actually reaches above the PCB top.
Items that sit entirely below the board (paddle hardware, the pack) cannot foul anything on
a board with no bottom-side parts, and are listed as such. Items that straddle the board
plane are reported separately: they need a clearance hole or an outline cutout, which this
tool cannot judge from a bounding box -- it only names the footprints in the way, for you
to check against Edge.Cuts.

Shell parts are deliberately NOT used as keep-outs: `cuerpo volante` and `placa volante`
are hollow mouldings whose bounding boxes span the entire board, so treating them as solid
would flag everything. They only contribute to the ceiling. Anything the tool skips is
listed in the output, so the exclusions stay visible rather than silent.

Component heights come from HEIGHTS below, keyed by a substring of the footprint name,
because KiCad keeps no height in the footprint itself. Unlisted footprints fall back to
DEFAULT_H, which is deliberately generous for anything that is not obviously a chip
passive -- better a false alarm than a missed collision.
"""
import glob
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DX, DY, DZ = 997.43, 1120.07, 1061.47

# mm above the PCB top, by footprint-name substring (first match wins)
HEIGHTS = [
    ("JST_GH_BM", 4.25),        # GH vertical header body; a mated housing is taller
    ("JST_PH_S2B", 4.75),
    ("USB_C_Receptacle", 3.20),
    ("U.FL", 2.50),
    ("PinHeader", 8.50),        # 2.54 mm header pins
    ("SW_SPST_TL3342", 1.60),
    ("SW_SPDT_PCM12", 3.00),
    ("L_Wuerth_MAPI-4020", 2.00),
    ("L_Wuerth_MAPI-3015", 1.50),
    ("WPN252012", 1.20),        # Sunlord WPN252012H
    ("FNR4020S", 2.00),         # Sunlord SWPA4020S on the Changjiang 4020 pattern
    ("FNR3015S", 1.50),         # Sunlord SWPA3015S on the Changjiang 3015 pattern
    ("C_0805", 0.90),
    ("C_0603", 0.90),
    ("C_0402", 0.55),
    ("C_0201", 0.35),
    ("R_0402", 0.45),
    ("R_0603", 0.55),
    ("R_0201", 0.30),
    ("LED_0603", 0.75),
    ("SOT-23", 1.15),
    ("TSSOP", 1.20),
    ("TDFN", 0.80),
    ("QFN", 1.00),
    ("BGA", 1.11),
    ("Crystal", 0.80),
]
DEFAULT_H = 4.00

# assembly parts used as LOCAL keep-outs: their bounding box is their real shape
LOCAL = ("socket countersunk head screw", "hex nut", "soporte encoder")
# assembly parts used only for the global CEILING: they lie across the whole board
CEILING = ("Empaque", "MSP4030", "policarbonato", "placa volante")
# everything else is reported as skipped, with the reason


def stl_box(path):
    """(x0, x1, y0, y1, z0, z1) of a binary or ASCII STL, in its own coordinates."""
    with open(path, "rb") as fh:
        head = fh.read(84)
        if head[:5].lower().lstrip() == b"solid":
            fh.seek(0)
            pts = []
            for line in fh.read().decode("utf-8", "replace").splitlines():
                w = line.split()
                if w and w[0] == "vertex":
                    pts.append(tuple(float(v) for v in w[1:4]))
        else:
            n = struct.unpack("<I", head[80:84])[0]
            data = fh.read(n * 50)
            pts = []
            for i in range(n):
                off = i * 50 + 12
                for j in range(3):
                    pts.append(struct.unpack_from("<3f", data, off + j * 12))
    if not pts:
        return None
    xs, ys, zs = zip(*pts)
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def to_board(box):
    """STL box -> (x0, x1, y0, y1, h0, h1) in board coordinates."""
    x0, x1, y0, y1, z0, z1 = box
    return (x0 - DX, x1 - DX, DY - y1, DY - y0, z0 - DZ, z1 - DZ)


def height_of(fp_name):
    for key, h in HEIGHTS:
        if key in fp_name:
            return h, key
    return DEFAULT_H, "default"


def load_zones(stl_dir):
    local, ceiling, skipped = [], [], []
    for path in sorted(glob.glob(os.path.join(stl_dir, "*.STL"))):
        name = os.path.basename(path).replace("Volante ASS - ", "").replace(".STL", "")
        box = stl_box(path)
        if box is None:
            skipped.append((name, "no vertices"))
            continue
        bb = to_board(box)
        if name in ("pcb", "pcb-2"):
            skipped.append((name, "the board itself"))
        elif any(k in name for k in LOCAL):
            local.append((name, bb))
        elif any(k in name for k in CEILING):
            ceiling.append((name, bb))
        else:
            skipped.append((name, "shell or below/outside the board -- ceiling only"))
    return local, ceiling, skipped


def main(pcb, stl_dir, show_zones):
    import pcbnew

    local, ceiling, skipped = load_zones(stl_dir)
    if not local and not ceiling:
        sys.exit(f"no assembly STLs found in {stl_dir}")

    # global ceiling: the lowest underside among the parts lying across the board
    ceil_name, ceil_h = min(((n, bb[4]) for n, bb in ceiling), key=lambda t: t[1])

    if show_zones:
        print(f"ceiling {ceil_h:.2f} mm, set by {ceil_name}\n")
        print("local keep-outs above the PCB (max height = the item's underside):")
        for n, (x0, x1, y0, y1, h0, h1) in sorted(local, key=lambda t: t[1][4]):
            if h0 >= 0 and h0 < ceil_h:
                print(f"  {n:40s} x {x0:7.2f}..{x1:7.2f}  y {y0:6.2f}..{y1:6.2f}"
                      f"  max {h0:5.2f} mm")
        print("\nhardware crossing the board plane (needs a hole or an outline cutout):")
        for n, (x0, x1, y0, y1, h0, h1) in sorted(local, key=lambda t: t[1][4]):
            if h0 < 0 < h1:
                print(f"  {n:40s} x {x0:7.2f}..{x1:7.2f}  y {y0:6.2f}..{y1:6.2f}"
                      f"  z {h0:6.2f}..{h1:5.2f} mm")
        print("\nhardware entirely below the board (no top-side parts can foul it):")
        for n, (x0, x1, y0, y1, h0, h1) in sorted(local, key=lambda t: t[1][4]):
            if h1 <= 0:
                print(f"  {n:40s} top at {h1:6.2f} mm")
        print("\nnot used as keep-outs:")
        for n, why in skipped:
            print(f"  {n:40s} {why}")
        print()

    b = pcbnew.LoadBoard(pcb)
    bb = b.GetBoardEdgesBoundingBox()
    ox, oy = bb.GetLeft() / 1e6, bb.GetTop() / 1e6

    problems, crossing = [], []
    for fp in b.Footprints():
        cy = fp.GetCourtyard(pcbnew.F_Cu)
        if cy.IsEmpty():
            continue
        r = cy.BBox()
        x0, x1 = r.GetLeft() / 1e6 - ox, r.GetRight() / 1e6 - ox
        y0, y1 = r.GetTop() / 1e6 - oy, r.GetBottom() / 1e6 - oy
        fpn = fp.GetFPIDAsString()
        h, src = height_of(fpn)
        ref = fp.GetReference()

        if h > ceil_h:
            problems.append((h - ceil_h, ref, fp.GetValue()[:16],
                             f"{h:.2f} mm tall vs the {ceil_h:.2f} mm ceiling ({ceil_name})",
                             src))
        for n, (zx0, zx1, zy0, zy1, zh0, zh1) in local:
            if zh0 >= ceil_h:
                continue
            if zh1 <= 0:
                continue            # entirely below the board; nothing on top can hit it
            if x1 < zx0 or x0 > zx1 or y1 < zy0 or y0 > zy1:
                continue
            if zh0 < 0 < zh1:
                crossing.append((ref, fp.GetValue()[:16], n,
                                 min(x1, zx1) - max(x0, zx0), min(y1, zy1) - max(y0, zy0)))
                continue            # a hole/cutout question, not a height question
            if h > zh0:
                ovx = min(x1, zx1) - max(x0, zx0)
                ovy = min(y1, zy1) - max(y0, zy0)
                problems.append((h - zh0, ref, fp.GetValue()[:16],
                                 f"{h:.2f} mm tall under {n} (clear below {zh0:.2f} mm), "
                                 f"overlap {ovx:.2f} x {ovy:.2f} mm", src))

    if crossing:
        print(f"mech_check: {len(crossing)} footprint(s) overlap hardware that crosses the "
              f"board plane -- check these against Edge.Cuts by eye:")
        for ref, val, n, ovx, ovy in sorted(crossing):
            print(f"  {ref:7s} {val:16s} vs {n}  overlap {ovx:.2f} x {ovy:.2f} mm")
        print()

    if not problems:
        print(f"mech_check: no height interference. ceiling {ceil_h:.2f} mm ({ceil_name}), "
              f"{sum(1 for _, bb in local if bb[5] > 0)} local keep-outs above the board.")
        return 0
    print(f"mech_check: {len(problems)} interference(s), worst first:")
    for over, ref, val, why, src in sorted(problems, reverse=True):
        print(f"  [{over:5.2f} mm over] {ref:7s} {val:16s} {why}   (height from: {src})")
    return 1


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    d = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--stl=")), None)
    if d is None and "--stl" in sys.argv:
        d = sys.argv[sys.argv.index("--stl") + 1]
    if d is None:
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "mech", "stl")
    sys.exit(main(args[0], os.path.normpath(d), "--zones" in sys.argv))
