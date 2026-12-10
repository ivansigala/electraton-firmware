"""Sheet 17: the board's mounting holes (and, later, the fiducials).

The field connectors are drawn on the sheets of their functions (docs/baseboard_spec.md section 10); the SOM's four
standoffs are on sheet 3 and the radio card's standoff on sheet 16. What is left here are the features that belong
to the board itself. Their positions are fixed with the placement study.
"""
from kit import add, block, group

B = block(17, "Mechanical: board mounting holes on chassis ground")

# Two M3 holes with a plated pad, at the right corners (chassis side). The 12 V negative is the chassis
# (specification, requirement 1), so the pads are on GND and each screw bonds the ground plane to the chassis through
# its standoff. The two left corners lie on the pack side: their holes (H1701, H1703) are unplated and have no net, so
# they are not drawn here; gen/pcb_base.py puts them on the board with a 7.5 mm copper keep-out circle on every layer.
for n in (2, 4):
    add(f"H170{n}", "Mechanical:MountingHole_Pad", "M3", "MountingHole:MountingHole_3.2mm_M3_Pad_Via", {1: "GND"}, B,
        in_bom=False,
        spec="Board mounting hole for an M3 screw: 3.2 mm plated hole, 6.4 mm pad on both sides, eight stitching vias "
             "in the pad. The pad is on GND, which is the chassis. Keep parts and tracks out of a 7.5 mm circle "
             "(screw head or washer). At least 4 mm from any pack-side copper")
group(B, "17.1  Board mounting holes, M3, pad on GND (the chassis)", ["H1702", "H1704"],
      note=["Hole 3.2 mm for an M3 screw (0.1 mm clearance all round); pad 6.4 mm, 1.6 mm of copper around the hole.",
            "Each screw bonds GND to the chassis. The pack-side corners (H1701, H1703) have unplated holes",
            "on the board only, with no copper within 7.5 mm: their screws are chassis metal next to pack copper."])

# The three fiducials are not in this file yet. KiCad's symbol Mechanical:Fiducial has no pin, and the drawing code
# places one-pin, two-pin and multi-pin parts only. They are added to the board directly, or here once the drawing
# code accepts a part without pins: reference FID1701 to FID1703, footprint Fiducial:Fiducial_1mm_Mask2mm (1 mm copper
# dot in a 2 mm mask opening), top side, two on a diagonal and the third in another corner, not in the bill of
# materials.
