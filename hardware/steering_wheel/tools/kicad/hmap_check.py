"""Every footprint courtyard against the true wheel-body surface (KiCad's own Python).

    /usr/bin/python3 tools/kicad/hmap_check.py steering_wheel.kicad_pcb [build/hmap_0p5mm.npy]

build/hmap_0p5mm.npy is the minimum height of any assembly surface above the PCB top, on a
0.5 mm grid in the layout frame (x = column * 0.5, y = row * 0.5, y down, origin = the
board's top-left corner, which is (40, 30) in KiCad coordinates), built from every triangle of the mech/stl bodies (brackets, screws, nuts, faceplate,
LCD, gasket, polycarbonate; the PCB, battery and paddles excluded). Part heights come from
tools/mech_check.py. Prints the free height over each part and fails on < 1 mm margin.
"""
import os
import sys

import numpy as np
import pcbnew

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from mech_check import height_of  # noqa: E402

RES = 0.5
MARGIN = 1.0
ORIGIN = (40.0, 30.0)   # KiCad position of the layout frame's (0, 0); checked against Edge.Cuts


def main(path, hmap_path):
    hm = np.load(hmap_path)
    ny, nx = hm.shape
    b = pcbnew.LoadBoard(path)
    eb = b.GetBoardEdgesBoundingBox()
    if abs(eb.GetLeft() / 1e6 - ORIGIN[0]) > 0.3 or abs(eb.GetTop() / 1e6 - ORIGIN[1]) > 0.3:
        sys.exit(f"board edge bbox starts at ({eb.GetLeft()/1e6:.1f},{eb.GetTop()/1e6:.1f}), expected {ORIGIN}")
    rows, bad = [], []
    for fp in b.Footprints():
        if fp.GetLayer() != pcbnew.F_Cu:
            continue
        bb = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
        if bb.GetWidth() == 0:
            bb = fp.GetBoundingBox(False, False)
        x0, x1 = bb.GetLeft() / 1e6 - ORIGIN[0], bb.GetRight() / 1e6 - ORIGIN[0]
        y0, y1 = bb.GetTop() / 1e6 - ORIGIN[1], bb.GetBottom() / 1e6 - ORIGIN[1]
        i0, i1 = max(0, int(x0 / RES)), min(nx - 1, int(x1 / RES) + 1)
        j0, j1 = max(0, int(y0 / RES)), min(ny - 1, int(y1 / RES) + 1)
        free = float(hm[j0:j1 + 1, i0:i1 + 1].min()) if i1 >= i0 and j1 >= j0 else float("inf")
        h, key = height_of(fp.GetFPID().GetLibItemName().__str__())
        margin = free - h
        rows.append((margin, fp.GetReference(), h, key, free))
        if margin < MARGIN:
            bad.append(rows[-1])
    rows.sort()
    print(f"{len(rows)} top-side parts checked against {os.path.basename(hmap_path)}")
    print("tightest ten (margin = free height above PCB - part height):")
    for m, ref, h, key, free in rows[:10]:
        fs = "none" if free == float("inf") else f"{free:.2f}"
        print(f"   {ref:6s} h {h:4.2f} ({key:18s}) free {fs:>6s}  margin {m:6.2f}")
    if bad:
        print(f"INTERFERENCE (< {MARGIN} mm): " + ", ".join(r[1] for r in bad))
        return 1
    print(f"OK: no part within {MARGIN} mm of the assembly")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "build/hmap_0p5mm.npy"))
