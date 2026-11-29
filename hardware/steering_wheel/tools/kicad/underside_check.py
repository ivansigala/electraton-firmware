"""Clearance under the board for the parts mounted on the bottom side (KiCad's Python).

    /usr/bin/python3 tools/kicad/underside_check.py BOARD [--stl ../mech/stl] [--fit ../mech/fit.json]

tools/mech_check.py and hmap_check.py only look at the top side (the board had no bottom-side
parts). The 4-layer board has five 0201 parts under the RW612, as on the FRDM-RW612. For every
footprint on B.Cu this lists the highest point of any assembly body below the board inside the
part's courtyard grown by 1 mm, and the free height under the part (board 1.6 mm, 0201 0.35 mm,
0402 0.55 mm). The assembly's own PCB bodies are left out. Fails under 1 mm of free height.
"""
import glob
import json
import os
import struct
import sys

import numpy as np
import pcbnew

MM = 1e6
ORIGIN = (40.0, 30.0)        # KiCad position of the layout frame's (0, 0), as in hmap_check.py
THICK = 1.6
HEIGHT = [("0201", 0.35), ("0402", 0.55), ("0603", 0.9)]
MARGIN = 1.0


def read_stl(path):
    data = open(path, "rb").read()
    n = struct.unpack("<I", data[80:84])[0]
    if 84 + 50 * n != len(data):
        return np.zeros((0, 3, 3))
    a = np.frombuffer(data, dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]), count=n, offset=84)
    return a["v"].reshape(-1, 3, 3).astype(float)


def main(board, stl_dir, fit_path):
    fit = json.load(open(fit_path))
    m = fit["map"]
    b = pcbnew.LoadBoard(board)
    parts = [fp for fp in b.GetFootprints() if fp.GetLayer() == pcbnew.B_Cu]
    if not parts:
        print("underside: no bottom-side parts")
        return 0
    bodies = []
    for f in sorted(glob.glob(os.path.join(stl_dir, "*.STL"))):
        name = os.path.basename(f)
        if "pcb" in name.lower():
            continue
        t = read_stl(f)
        if not len(t):
            continue
        x = m["x"][1] * t[:, :, 0] + m["x"][2]
        y = m["y"][1] * t[:, :, 1] + m["y"][2]
        z = m["z"][1] * t[:, :, 2] + m["z"][2]
        bodies.append((name, x, y, z))
    bad = 0
    print("bottom-side parts: free height under the part (board frame, z = 0 at the PCB top, bottom at -%.1f)" % THICK)
    for fp in sorted(parts, key=lambda f: f.GetReference()):
        bb = fp.GetCourtyard(pcbnew.B_Cu).BBox()
        x0, x1 = bb.GetLeft() / MM - ORIGIN[0] - MARGIN, bb.GetRight() / MM - ORIGIN[0] + MARGIN
        y0, y1 = bb.GetTop() / MM - ORIGIN[1] - MARGIN, bb.GetBottom() / MM - ORIGIN[1] + MARGIN
        name = str(fp.GetFPID().GetLibItemName())
        h = next((v for k, v in HEIGHT if k in name), 1.0)
        top, who = -1e9, "nothing below"
        for bn, x, y, z in bodies:
            # triangles whose bounding box overlaps the window and that lie below the board
            sel = (x.min(1) <= x1) & (x.max(1) >= x0) & (y.min(1) <= y1) & (y.max(1) >= y0) & (z.min(1) < -THICK)
            if sel.any():
                zz = np.minimum(z[sel].max(1), -THICK).max()
                if zz > top:
                    top, who = zz, bn
        free = (-THICK - h) - top if top > -1e8 else float("inf")
        flag = "" if free >= 1.0 else "  <-- LESS THAN 1 mm"
        bad += free < 1.0
        print("  %-5s %-14s %.2f mm tall | highest body below: %s%s | free %s%s" % (
            fp.GetReference(), name, h, who[:38], "" if top < -1e8 else " at z %.2f" % top,
            "unlimited" if free == float("inf") else "%.2f mm" % free, flag))
    return 1 if bad else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    stl = a[a.index("--stl") + 1] if "--stl" in a else "../mech/stl"
    fit = a[a.index("--fit") + 1] if "--fit" in a else "../mech/fit.json"
    rc = main(a[0], stl, fit)
    sys.stdout.flush()
    os._exit(rc)
