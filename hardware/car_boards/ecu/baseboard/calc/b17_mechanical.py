"""Sheet 17, mechanical: the few figures of the board's mounting holes and fiducials.

    python3 calc/b17_mechanical.py

The hole and pad sizes are those of KiCad's footprint MountingHole_3.2mm_M3_Pad_Via. Screw and washer sizes are the
usual ones for M3 (pan head about 5.6 mm, plain washer 7 mm); they were not read from a standard here, so the
keep-out is to be checked against the hardware that is bought.
"""


def line(name, value, unit, note=""):
    print(f"  {name:<58} {value:>10} {unit:<6} {note}")


print("17.1 mounting holes")
D_SCREW = 3.0                       # mm, M3 thread
D_HOLE = 3.2                        # mm, plated hole
D_PAD = 6.4                         # mm, pad on both sides
D_WASHER = 7.0                      # mm, plain washer for M3 (usual size)
N_VIAS, D_VIA_DRILL = 8, 0.5        # stitching vias in the pad
line("clearance of the screw in the hole, all round", f"{(D_HOLE - D_SCREW) / 2:.1f}", "mm")
line("copper ring around the hole", f"{(D_PAD - D_HOLE) / 2:.1f}", "mm")
line("keep-out circle for parts and tracks", f"{D_WASHER + 0.5:.1f}", "mm", "washer 7 mm + 0.25 mm all round")
line("washer beyond the pad, all round", f"{(D_WASHER - D_PAD) / 2:.1f}", "mm", "no other net under it on the outer layers")
line("stitching vias per hole", f"{N_VIAS}", "", f"{D_VIA_DRILL} mm drill, on a 4.8 mm circle")
line("distance to pack-side copper, at least", "4.0", "mm", "the barrier of the specification; the holes are chassis")

print("17.2 fiducials (not drawn yet)")
D_DOT, D_MASK = 1.0, 2.0
line("copper dot", f"{D_DOT:.1f}", "mm")
line("mask opening", f"{D_MASK:.1f}", "mm", f"{(D_MASK - D_DOT) / 2:.1f} mm of bare board around the dot")
