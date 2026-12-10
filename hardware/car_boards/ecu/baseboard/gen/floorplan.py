"""Floor plan of the VCU base board: outline, SOM position, zones. Data only; gen/pcb_base.py draws it.

Board frame: origin at the board's lower-left corner seen from the top, X to the right, Y up, mm.
docs/board_constraints.md gives the reasons; the numbers live here.

Why this arrangement:
- The 12 V input (J_PDU) and the main buck sit at the right edge, next to the SOM's supply pins (J301 pins 1 to 10,
  at the SOM's lower right): the 5 A path is a few centimetres long. The amplifier and the VTX feed are there too.
- The pack side is the left edge. Its signals (traction CAN, VE.Direct, five inputs) are slow and cross under or
  around the SOM on inner layers; the supply path is what must be short.
- J301 (lower edge of the SOM) carries both Ethernet ports: the two jacks are on the bottom edge below it.
- J302 (upper edge) carries LVDS and USB: the LVDS header, the device USB-C socket, the buttons and the boot switch
  are on the top edge.
- The radio card stands upright at the upper right, socket at its lower end, its printed antenna over the TOP edge,
  far from the sensors at the lower left. Over the right edge it does not fit: from the socket to the
  standoff the card needs about 38 mm, and between the SOM and the right edge there are 34 mm. The standoff's pad
  must be on the board, so the card overhangs by about 10.5 mm, not 14: the first 3.5 mm of the antenna lie over the
  board, over the card's own ground screw, with no other copper there.
- The two left corners are on the pack side: their mounting holes are unplated, with no copper within 7.5 mm of the
  hole's centre (screw head or standoff, 3.5 mm, plus the 4 mm of the barrier). The two right corners have plated
  holes on GND, which bond the board to the chassis.
"""

W, H = 150.0, 110.0          # board size
CORNER_R = 3.0
LAYERS = int(__import__('os').environ.get("VCU_LAYERS", "8"))     # 8 (decided 2026-12-09); VCU_LAYERS=6 builds the old 6-layer stage 0
THICKNESS = 1.6

# SOM frame (NXP's layout, origin = centre of the standoff under SOM hole BH803, X right, Y up, top view)
# placed with its origin here, not turned:
SOM_ORIGIN = (60.0, 38.0)
SOM_OUTLINE = (-17.86, -4.01, 55.88, 57.10)          # x0, y0, x1, y1 in the SOM frame
SOM_PARTS = {                                        # ref: (x, y) in the SOM frame
    "H301": (0.0, 0.0), "H302": (53.340, 0.0), "H303": (0.0, 53.340), "H304": (53.340, 53.340),
    "J301": (40.343, 5.682), "J302": (33.423, 53.263), "J303": (50.324, 29.634), "J304": (14.995, 51.451),
}
SOM_PADS = {                                         # ref: {pad: (x, y)} in the SOM frame; the placement must hit them
    "J301": {"1": (48.143, 7.222), "2": (48.143, 4.142), "79": (32.543, 7.222), "80": (32.543, 4.142)},
    "J302": {"1": (25.623, 51.723), "2": (25.623, 54.803), "79": (41.223, 51.723), "80": (41.223, 54.803)},
    "J303": {"1": (48.784, 39.434), "2": (51.864, 39.434), "99": (48.784, 19.834), "100": (51.864, 19.834)},
    "J304": {"1": (13.455, 52.451), "2": (16.535, 52.451), "11": (13.455, 50.451), "12": (16.535, 50.451)},
}

HOLES = {"H1702": (W - 4.0, 4.0), "H1704": (W - 4.0, H - 4.0)}             # plated, GND (schematic sheet 17)
HOLES_UNPLATED = {"H1701": (4.0, 4.0), "H1703": (4.0, H - 4.0)}           # pack side: board only, no net
HOLE_KEEPOUT_R = 7.5                                                       # no copper of any kind inside, all layers

BARRIER_X = (25.0, 29.0)     # the 4 mm gap: pack side left of it, chassis side right of it

# Zones: name -> (x0, y0, x1, y1, what goes there). A guide for placement, drawn on User.1; not a rule.
ZONES = {
    "PACK": (0.0, 0.0, BARRIER_X[0], H, "pack side: J401, J701, J801 on the left edge; the pack half of U401, U601, U701 "
                                         "and the optocouplers; their pack-side parts"),
    "BARRIER": (BARRIER_X[0], 0.0, BARRIER_X[1], H, "4 mm, no copper on any layer; only U401, U601, U701, U811 to U851 span it"),
    "ISO_CHASSIS": (BARRIER_X[1], 34.0, 42.0, H, "chassis halves of the isolators and optocouplers, chassis CAN"),
    "SENSORS": (29.0, 0.0, 52.0, 34.0, "GNSS module connector at the bottom edge, magnetometer, barometer"),
    "ETHERNET": (52.0, 0.0, 112.0, 34.0, "two PHYs and two RJ45 jacks on the bottom edge (NETWORK, VTX), microSD at the edge"),
    "POWER": (116.0, 0.0, W, 70.0, "J101 PDU, J1101 VTX, J901 and J902 speakers on the right edge; input protection, "
                                   "main buck next to J301 pins 1 to 10, the M.2 buck, the amplifier"),
    "RADIO": (116.0, 70.0, 140.0, H, "M.2 socket (about x 127, y 77, turned 180 degrees) and standoff H1601 3.5 mm "
                                     "from the top edge; the card's antenna overhangs the top edge by about 10.5 mm"),
    "DEBUG": (140.0, 70.0, W, H, "debug USB-C and debug header on the right edge, beside the card"),
    "TOP": (42.0, 95.5, 116.0, H, "LVDS header, device and host USB-C with the host port's buck, buttons, boot switch"),
    "SOM": (SOM_ORIGIN[0] + SOM_OUTLINE[0], SOM_ORIGIN[1] + SOM_OUTLINE[1], SOM_ORIGIN[0] + SOM_OUTLINE[2],
            SOM_ORIGIN[1] + SOM_OUTLINE[3], "under the SOM: receptacles, standoffs and 0402 parts only (1.5 mm gap)"),
}


def som(x, y):
    """SOM frame -> board frame."""
    return (SOM_ORIGIN[0] + x, SOM_ORIGIN[1] + y)
