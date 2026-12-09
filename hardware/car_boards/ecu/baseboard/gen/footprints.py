"""Project footprints that KiCad's libraries lack, each drawn from the land pattern in its maker's drawing.

Every function returns (name, text of the .kicad_mod file); its docstring names the drawing, the page and what was
assumed. FOOTPRINTS lists them for libgen.py, which writes them into lib/vcu.pretty. The module imports nothing of
the generator, so it can be loaded on its own.

Conventions: millimetres; KiCad's axes (x to the right, y downwards) seen from the component side. Courtyard 0.25 mm
outside body and pads; a pin 1 triangle may stand just outside it, as in KiCad's own footprints. A silkscreen line
keeps its centre at least SILK_CLR from any copper (0.14 mm clear of the pad with a 0.12 mm line), so it never
crosses a pad. Pin 1 is marked on the silkscreen by a filled triangle pointing at it (and a square pad on the
through-hole jack) and on the fabrication layer by a chamfered corner.
"""
import math
import uuid

_NS = uuid.UUID("6a1f0c3e-52b7-5d0a-9c41-3b7e2f6d8a15")      # the namespace of common.uid()

SILK_W = 0.12
FAB_W = 0.10
CRT_W = 0.05
SILK_CLR = 0.20


def fmt(v):
    """A number written compactly (KiCad accepts plain decimals)."""
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def uid(*parts):
    """Deterministic UUID, so that writing the library again does not change it."""
    return str(uuid.uuid5(_NS, "/".join(str(p) for p in parts)))


class Fp:
    """Collects the lines of one footprint."""

    def __init__(self, name, descr, tags, smd=True, mask_bridges=False):
        self.name = name
        self.out = [f'(footprint {q(name)} (version 20241229) (generator "vcu_libgen") (generator_version "1.0") '
                    f'(layer "F.Cu")',
                    f'\t(descr {q(descr)})', f'\t(tags {q(tags)})']
        # mask_bridges: one solder mask opening over pads of different nets is intended (DRC accepts it)
        self.attr = ("smd" if smd else "through_hole") + (" allow_soldermask_bridges" if mask_bridges else "")

    def texts(self, ref_xy, val_xy, fab_xy, ref_size=1.0, fab_size=None):
        """Reference on the silkscreen, value and a second reference on the fabrication layer."""
        fs = fab_size or ref_size
        for pname, value, (x, y), layer, size, hide in (
                ("Reference", "REF**", ref_xy, "F.SilkS", ref_size, False),
                ("Value", self.name, val_xy, "F.Fab", fs, False),
                ("Footprint", "", (0, 0), "F.Fab", 1.0, True),
                ("Datasheet", "", (0, 0), "F.Fab", 1.0, True),
                ("Description", "", (0, 0), "F.Fab", 1.0, True)):
            self.out.append(f'\t(property {q(pname)} {q(value)} (at {fmt(x)} {fmt(y)} 0) (layer {q(layer)})'
                            f'{" (hide yes)" if hide else ""} (uuid {q(uid("fp", self.name, pname))}) '
                            f'(effects (font (size {fmt(size)} {fmt(size)}) (thickness {fmt(size * 0.15)}))))')
        self.out.append(f'\t(attr {self.attr})')
        self.out.append(f'\t(fp_text user "${{REFERENCE}}" (at {fmt(fab_xy[0])} {fmt(fab_xy[1])} 0) (layer "F.Fab") '
                        f'(effects (font (size {fmt(fs)} {fmt(fs)}) (thickness {fmt(fs * 0.15)}))))')

    # -- graphics
    def line(self, x1, y1, x2, y2, layer, w):
        self.out.append(f'\t(fp_line (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)}) '
                        f'(stroke (width {fmt(w)}) (type solid)) (layer {q(layer)}))')

    def rect(self, x1, y1, x2, y2, layer, w, fill=False):
        self.out.append(f'\t(fp_rect (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)}) '
                        f'(stroke (width {fmt(w)}) (type solid)) (fill {"yes" if fill else "no"}) (layer {q(layer)}))')

    def circle(self, x, y, r, layer, w):
        self.out.append(f'\t(fp_circle (center {fmt(x)} {fmt(y)}) (end {fmt(x + r)} {fmt(y)}) '
                        f'(stroke (width {fmt(w)}) (type solid)) (fill no) (layer {q(layer)}))')

    def arc(self, cx, cy, r, a1, a2, layer, w):
        """Arc of radius r about (cx, cy) from angle a1 to a2 (degrees, measured with y downwards)."""
        (sx, sy), (mx, my), (ex, ey) = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
                                        for a in (a1, (a1 + a2) / 2, a2)]
        self.out.append(f'\t(fp_arc (start {fmt(sx)} {fmt(sy)}) (mid {fmt(mx)} {fmt(my)}) (end {fmt(ex)} {fmt(ey)}) '
                        f'(stroke (width {fmt(w)}) (type solid)) (layer {q(layer)}))')

    def poly(self, pts, layer, w, fill=False):
        xy = " ".join(f"(xy {fmt(x)} {fmt(y)})" for x, y in pts)
        self.out.append(f'\t(fp_poly (pts {xy}) (stroke (width {fmt(w)}) (type solid)) '
                        f'(fill {"yes" if fill else "no"}) (layer {q(layer)}))')

    def text(self, t, x, y, layer, size):
        self.out.append(f'\t(fp_text user {q(t)} (at {fmt(x)} {fmt(y)} 0) (layer {q(layer)}) '
                        f'(effects (font (size {fmt(size)} {fmt(size)}) (thickness {fmt(size * 0.15)}))))')

    def outline(self, pts, layer, w):
        """Closed outline through the points (courtyard and fabrication outlines)."""
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            self.line(x1, y1, x2, y2, layer, w)

    def pin1_arrow(self, x, y, direction, size=0.4):
        """Filled silkscreen triangle whose tip is at (x, y), pointing in direction 'right', 'left', 'down', 'up'."""
        h, b = size, size * 0.6
        dx, dy = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}[direction]
        bx, by = x - dx * h, y - dy * h                 # middle of the base
        pts = [(x, y), (bx - dy * b, by - dx * b), (bx + dy * b, by + dx * b)]
        self.poly(pts, "F.SilkS", 0.1, fill=True)

    def fab_body(self, x1, y1, x2, y2, chamfer):
        """Body outline on the fabrication layer with the corner nearest pin 1 (top left) cut off."""
        c = chamfer
        self.outline([(x1 + c, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1 + c)], "F.Fab", FAB_W)

    # -- pads
    def smd(self, num, x, y, w, h, shape="roundrect", extra="", layers='"F.Cu" "F.Paste" "F.Mask"'):
        rr = f" (roundrect_rratio {fmt(min(0.05 / min(w, h), 0.25))})" if shape == "roundrect" else ""
        self.out.append(f'\t(pad {q(num)} smd {shape} (at {fmt(x)} {fmt(y)}) (size {fmt(w)} {fmt(h)}) '
                        f'(layers {layers}){rr}{extra})')

    def tht(self, num, x, y, d, drill, square=False):
        shape = "roundrect" if square else "circle"
        rr = " (roundrect_rratio 0.15)" if square else ""
        self.out.append(f'\t(pad {q(num)} thru_hole {shape} (at {fmt(x)} {fmt(y)}) (size {fmt(d)} {fmt(d)}) '
                        f'(drill {fmt(drill)}) (layers "*.Cu" "*.Mask") (remove_unused_layers no){rr})')

    def npth(self, x, y, d):
        self.out.append(f'\t(pad "" np_thru_hole circle (at {fmt(x)} {fmt(y)}) (size {fmt(d)} {fmt(d)}) '
                        f'(drill {fmt(d)}) (layers "*.Cu" "*.Mask"))')

    def keepout(self, label, pts, tracks=False, vias=False, pour=False, layers='"F.Cu"'):
        """Rule area: what is not allowed inside the polygon (pads and footprints stay allowed)."""
        def a(ok):
            return "allowed" if ok else "not_allowed"
        xy = " ".join(f"(xy {fmt(x)} {fmt(y)})" for x, y in pts)
        self.out.append(
            f'\t(zone (layers {layers}) (uuid {q(uid("fp", self.name, "zone", label))}) (name {q(label)}) '
            f'(hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25)\n'
            f'\t\t(keepout (tracks {a(tracks)}) (vias {a(vias)}) (pads allowed) (copperpour {a(pour)}) '
            f'(footprints allowed))\n'
            f'\t\t(placement (enabled no) (sheetname ""))\n'
            f'\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5) (island_removal_mode 0))\n'
            f'\t\t(polygon (pts {xy})))')

    def done(self):
        return self.name, "\n".join(self.out) + "\n)\n"


# --------------------------------------------------------------------------- RJ45 jack with magnetics
def fp_rj45_hr911130a():
    """HanRun HR911130A: RJ45, 1000BASE-T magnetics, two LEDs, shielded, right angle, through hole.

    Source: HanRun sheet rev. A, page 2, "Component Side View (Mounting Pattern)". The sheet's origin is the midpoint
    of the two plastic pegs, +Y towards the plug opening. Here the opening faces downwards (+y) and the origin is
    pin 1, as in KiCad's own HanRun jacks: x = 5.715 - X, y = 8.89 + Y.
    Holes as the sheet gives them: pins 1 to 10 0.89 mm, LED pins 1.02 mm, shield tabs 1.63 mm (plated), pegs 3.25 mm
    (not plated). Pads: 1.5 mm on the signal pins, 1.6 mm on the LED pins, 2.4 mm on the shield tabs (the sheet
    gives no pad size). The LED pins are placed by the sheet's dimensions (13.25 and 2.54 mm); the drawing itself
    is not to scale there.
    """
    f = Fp("RJ45_HanRun_HR911130A",
           "RJ45 jack with 1000BASE-T magnetics and two LEDs, shielded, right angle, HanRun HR911130A "
           "(sheet rev. A, p. 2, mounting pattern); plug opening towards +y",
           "RJ45 8P8C ethernet magjack magnetics LED gigabit shielded HanRun", smd=False)

    def at(X, Y):                                  # sheet coordinates to footprint coordinates
        return 5.715 - X, 8.89 + Y

    body = (*at(8.05, -10.38), *at(-8.05, 10.92))  # 16.10 x 21.30 mm: x1, y1, x2, y2
    x1, y1, x2, y2 = body
    f.texts(ref_xy=(5.715, y1 - 1.1), val_xy=(5.715, y2 + 1.2), fab_xy=(5.715, 10.5))

    pins = {1: (5.715, -8.89), 3: (3.175, -8.89), 5: (0.635, -8.89), 7: (-1.905, -8.89), 9: (-4.445, -8.89),
            2: (4.445, -6.35), 4: (1.905, -6.35), 6: (-0.635, -6.35), 8: (-3.175, -6.35), 10: (-5.715, -6.35)}
    for n in range(1, 11):
        f.tht(str(n), *at(*pins[n]), 1.5, 0.89, square=(n == 1))
    for n, X in ((11, 6.625), (12, 4.085), (13, -4.085), (14, -6.625)):
        f.tht(str(n), *at(X, 4.90), 1.6, 1.02)
    sh = 2.4
    for X in (7.745, -7.745):
        f.tht("SH", *at(X, -3.05), sh, 1.63)
    for X in (5.715, -5.715):
        f.npth(*at(X, 0), 3.25)

    # fabrication: body, and the edge the plug enters
    f.fab_body(x1, y1, x2, y2, 1.0)
    f.text("plug side", 5.715, y2 - 1.0, "F.Fab", 0.8)

    # silkscreen: body outline 0.12 mm outside the body, open where the shield-tab pads come through it
    o = SILK_W
    sx1, sy1, sx2, sy2 = x1 - o, y1 - o, x2 + o, y2 + o
    tab_y = at(0, -3.05)[1]
    gap = sh / 2 + SILK_CLR + 0.02
    f.line(sx1, sy1, sx2, sy1, "F.SilkS", SILK_W)
    f.line(sx1, sy2, sx2, sy2, "F.SilkS", SILK_W)
    for sx in (sx1, sx2):
        f.line(sx, sy1, sx, tab_y - gap, "F.SilkS", SILK_W)
        f.line(sx, tab_y + gap, sx, sy2, "F.SilkS", SILK_W)
    f.pin1_arrow(0, -0.75 - SILK_CLR - 0.03, "down", size=0.4)   # between the rear edge and pin 1

    # courtyard: body + 0.25, with a step out around each shield-tab pad
    c = 0.25
    cx1, cy1, cx2, cy2 = x1 - c, y1 - c, x2 + c, y2 + c
    tl, tr = at(7.745, 0)[0] - sh / 2 - c, at(-7.745, 0)[0] + sh / 2 + c
    ty1, ty2 = tab_y - sh / 2 - c, tab_y + sh / 2 + c
    f.outline([(cx1, cy1), (cx2, cy1), (cx2, ty1), (tr, ty1), (tr, ty2), (cx2, ty2), (cx2, cy2), (cx1, cy2),
               (cx1, ty2), (tl, ty2), (tl, ty1), (cx1, ty1)], "F.CrtYd", CRT_W)
    return f.done()


# --------------------------------------------------------------------------- M.2 Key E socket
def fp_m2_key_e_apci0108():
    """Lian Xin APCI0108-P001A: M.2 socket, Key E, 0.5 mm pitch, 4.2 mm height class.

    Source: drawing AP-APCI0108 rev. 1, sheet 4, "Recommended PCB layout (top view)" (sheet 1 for the housing).
    Pin 1 row (odd pins) on top at y = -3.775, pin 2 row at +3.775 (7.55 mm apart), pads 0.30 x 1.55 mm at 0.5 mm in
    each row, the even row 0.25 mm to the left of the odd one (pin 1 at x = -9.25, pin 2 at -9.00); no pads 24 to
    31 (the key). Solder tabs MP 1.20 x 2.75 mm at x = +-10.35, their centres 4.50 mm from the line of the locating
    holes. Holes (not plated): 1.10 mm at the pin 1 end, 1.60 mm at the pin 75 end, 20.00 mm apart, on the line
    5.275 mm from the pin 1 row and 2.275 mm from the pin 2 row (y = +1.5). The card lies over the pin 2 row side
    (+y). The same pattern as Foxconn AS0BC21 (both heights) and KiCad's TE_M.2_E_2x38-1MP_P0.5mm, whose second
    hole is 1.8 mm.
    Housing on the fabrication layer: 21.85 x 7.15 mm, its edge on the card side 2.80 mm from the hole line
    (the drawing's connector outline); the other edge follows from the 7.15 mm.
    """
    f = Fp("M2_KeyE_APCI0108-P001A",
           "M.2 socket, Key E, 0.5 mm pitch, 4.2 mm height class, Lian Xin APCI0108-P001A "
           "(drawing AP-APCI0108 rev. 1, sheet 4); same pattern as Foxconn AS0BC21; card over the pin 2 side (+y)",
           "M.2 NGFF key E socket card connector 2230 Lian Xin APCI0108")
    pw, pl, row = 0.30, 1.55, 3.775
    hx1, hx2, hy2 = -10.925, 10.925, 1.5 + 2.80                              # housing 21.85 mm; card-side edge
    hy1 = hy2 - 7.15
    f.texts(ref_xy=(0, -5.9), val_xy=(0, 5.9), fab_xy=(0, 0.3))
    for n in list(range(1, 24)) + list(range(32, 76)):
        x = -9.5 + 0.25 * n
        f.smd(str(n), x, -row if n % 2 else row, pw, pl)
    for x in (-10.35, 10.35):
        f.smd("MP", x, -3.0, 1.2, 2.75, shape="rect")
    f.npth(-10.0, 1.5, 1.1)
    f.npth(10.0, 1.5, 1.6)

    f.fab_body(hx1, hy1, hx2, hy2, 0.6)
    f.line(-11.0, 1.5, 11.0, 1.5, "Cmts.User", 0.05)                       # line of the locating holes

    # silkscreen: the housing's ends and the gaps of the pad rows; nothing crosses a pad
    o = SILK_W
    sx = 10.95 + SILK_CLR + 0.02                                             # outside the tabs (x up to 10.95)
    sy1, sy2 = hy1 - o, hy2 + o
    for s in (-1, 1):
        f.line(s * sx, sy1, s * sx, sy2, "F.SilkS", SILK_W)
    edge = pw / 2 + SILK_CLR + 0.02
    for xa, xb in ((-sx, -9.0 - edge), (-4.0 + edge, -1.5 - edge), (9.0 + edge, sx)):
        f.line(xa, sy2, xb, sy2, "F.SilkS", SILK_W)                          # card side, between pin groups
    f.line(-3.75 + edge, sy1, -1.25 - edge, sy1, "F.SilkS", SILK_W)        # key gap of the pin 1 row
    f.pin1_arrow(-9.25, -row - pl / 2 - SILK_CLR - 0.02, "down")

    c = 0.25
    cx, cy = max(-hx1, 10.35 + 0.6, 11.0) + c, row + pl / 2 + c              # 11.0: the drawing's 22.00 max
    f.rect(-cx, -cy, cx, cy, "F.CrtYd", CRT_W)
    return f.done()


# --------------------------------------------------------------------------- CR1220 cell holder
def fp_bs12_b3aa003():
    """MYOUNG BS-12-B3AA003: CR1220 holder, SMD. Pad 1 = plus (the side clip), pad 2 = minus.

    Source: drawing MY-CP-0030 rev. A/0, the "PCB Layout Diagram (Top View)" and the top and bottom views. Two pads
    4.4 x 2.8 mm, 20.25 mm over both; two holes for the housing's pegs, 1.2 mm at 3.60 mm left of the holder's centre
    (minus side) and 1.4 mm at 3.90 mm right of it (plus side), not plated. The layout gives only the overall 20.25 mm
    and the pad size: the pads are placed as the drawing (scale 2:1) shows them, each 0.50 mm beyond the end of its
    terminal tab (tabs end 9.45 mm left and 9.80 mm right of the centre), so they are not centred on the holder:
    minus pad -9.95 to -5.55, plus pad +5.90 to +10.30. Origin: the centre of the cell.
    Body: 14.90 mm round housing with the plus clip's box on the right (15.40 x 14.20 mm over housing and clip).
    """
    f = Fp("BatteryHolder_MYOUNG_BS-12-B3AA003",
           "CR1220 coin cell holder, SMD, MYOUNG BS-12-B3AA003 (drawing MY-CP-0030 rev. A/0, PCB layout, top view); "
           "pad 1 plus (side clip, right), pad 2 minus",
           "battery holder coin cell CR1220 SMD MYOUNG")
    pw, ph = 4.4, 2.8
    p1x, p2x = 10.30 - pw / 2, -9.95 + pw / 2                                  # 8.10, -7.75
    R, box_x1, box_x2, box_h = 7.45, 5.3, 7.95, 7.10
    f.texts(ref_xy=(0, -8.9), val_xy=(0, 8.9), fab_xy=(0, 0))
    f.smd("1", p1x, 0, pw, ph)
    f.smd("2", p2x, 0, pw, ph)
    f.npth(-3.60, 0, 1.2)
    f.npth(3.90, 0, 1.4)

    # fabrication: housing circle, the clip's box, the two terminal tabs, polarity
    f.circle(0, 0, R, "F.Fab", FAB_W)
    f.rect(box_x1, -box_h, box_x2, box_h, "F.Fab", FAB_W)
    f.rect(-9.45, -0.9, -R, 0.9, "F.Fab", FAB_W)
    f.rect(box_x2, -0.9, 9.80, 0.9, "F.Fab", FAB_W)
    for t, x in (("+", 4.0), ("-", -4.0)):
        f.text(t, x, -2.5, "F.Fab", 1.5)

    # silkscreen: the housing's arc and the clip's box, open across both pads; a "+" beside pad 1
    rs = R + SILK_W
    yc = ph / 2 + SILK_CLR + 0.06                                              # clear of the pads in y
    a_left = math.degrees(math.atan2(-yc, -math.sqrt(rs * rs - yc * yc)))   # where the arc meets the pad 2 gap
    xe = 4.6
    a_right = math.degrees(math.atan2(-math.sqrt(rs * rs - xe * xe), xe))  # where the arc meets the clip box
    for s in (1, -1):
        if s == 1:
            f.arc(0, 0, rs, a_left, a_right, "F.SilkS", SILK_W)
        else:
            f.arc(0, 0, rs, -a_right, -a_left, "F.SilkS", SILK_W)
        ye = s * math.sqrt(rs * rs - xe * xe)
        bx2, bh = box_x2 + SILK_W, box_h + SILK_W
        f.line(xe, -ye, box_x1, -s * bh, "F.SilkS", SILK_W)
        f.line(box_x1, -s * bh, bx2, -s * bh, "F.SilkS", SILK_W)
        f.line(bx2, -s * bh, bx2, -s * yc, "F.SilkS", SILK_W)
    px, py, pl = 9.55, -2.65, 0.4
    f.line(px - pl, py, px + pl, py, "F.SilkS", SILK_W)
    f.line(px, py - pl, px, py + pl, "F.SilkS", SILK_W)

    # courtyard: housing + 0.25 and pads + 0.25 (the right arm reaches up over the "+")
    c = 0.25
    bx1, bx2, by = -R - c, box_x2 + c, R + c
    lx, rx, py1, py2 = -9.95 - c, 10.30 + c, -ph / 2 - c, ph / 2 + c
    ry1 = py - pl - SILK_W / 2 - 0.15
    f.outline([(bx1, -by), (bx2, -by), (bx2, ry1), (rx, ry1), (rx, py2), (bx2, py2), (bx2, by), (bx1, by),
               (bx1, py2), (lx, py2), (lx, py1), (bx1, py1)], "F.CrtYd", CRT_W)
    return f.done()


# --------------------------------------------------------------------------- CAN common-mode choke
def fp_act45b():
    """TDK ACT45B (ACT45B-510-2P-TL003): common-mode choke, 4.5 x 3.2 x 2.8 mm, four terminals.

    Source: TDK ACT45B sheet dated 2022-10-24, page 3: "Recommended land pattern" (5.9 x 3.4 mm over the pads,
    3.2 mm between left and right pads, 1.6 mm between upper and lower pads, so pads 1.35 x 0.9 mm at x = +-2.275,
    y = +-1.25), "Shape & dimensions" (body 4.5 x 3.2 mm, terminal numbers seen from the marked top: 1 upper left,
    4 upper right, 2 lower left, 3 lower right) and the circuit diagram (windings 1-4 and 2-3, no polarity).
    """
    f = Fp("L_CMC_TDK_ACT45B",
           "Common-mode choke 4.5 x 3.2 mm, TDK ACT45B (sheet 2022-10-24, p. 3, recommended land pattern); "
           "windings 1-4 and 2-3",
           "common mode choke CAN TDK ACT45B")
    px, py, pw, ph = 2.275, 1.25, 1.35, 0.9
    bx, by = 2.25, 1.6
    f.texts(ref_xy=(0, -2.9), val_xy=(0, 2.9), fab_xy=(0, 0), ref_size=1.0, fab_size=0.8)
    for n, x, y in (("1", -px, -py), ("4", px, -py), ("2", -px, py), ("3", px, py)):
        f.smd(n, x, y, pw, ph)
    f.fab_body(-bx, -by, bx, by, 0.6)
    # silkscreen: long sides between the pads, triangle at pad 1
    xs = px - pw / 2 - SILK_CLR - 0.02
    ys = by + SILK_W
    for s in (-1, 1):
        f.line(-xs, s * ys, xs, s * ys, "F.SilkS", SILK_W)
    f.pin1_arrow(-px - pw / 2 - SILK_CLR - 0.02, -py, "right")
    c = 0.25
    f.rect(-(px + pw / 2 + c), -(max(by, py + ph / 2) + c), px + pw / 2 + c, max(by, py + ph / 2) + c,
           "F.CrtYd", CRT_W)
    return f.done()


# --------------------------------------------------------------------------- barometer
def fp_bmp581():
    """Bosch BMP581: barometric pressure sensor, LGA-10, 2.0 x 2.0 x 0.8 mm (max), pitch 0.5 mm.

    Source: datasheet BST-BMP581-DS004-13, figure 32 "Landing pattern" (p. 69) with the text above it, figures 29
    and 30 (p. 68, package top and bottom views) and figure 23 (p. 46, pin-out). The landing pattern is the package's
    pads (0.275 x 0.25 mm) plus 25 um on each side: 0.325 mm (across the edge) x 0.30 mm (along it), outer edge
    0.075 mm inside the package, centres 1.525 mm apart across the package, 0.5 mm along a side. Top view with the
    pin 1 corner at the top left: pins 1, 2 on the left (downwards), 3, 4, 5 along the bottom, 6, 7 on the right
    (upwards), 8, 9, 10 along the top (counter-clockwise).
    Bosch asks for no solder mask under the sensor and no vias or traces under it: one mask opening over the
    figure's 2.2 x 2.2 mm square (package + 0.1 mm a side), a keep-out for vias and copper pour over the package,
    and a keep-out for tracks too in the middle, inside the ring of pads (tracks have to reach the pads, so the
    band between the pads and the edge cannot be closed to them).
    """
    f = Fp("BMP581_LGA-10_2x2mm_P0.5mm",
           "Barometric pressure sensor, LGA-10 2.0 x 2.0 mm, pitch 0.5 mm, Bosch BMP581 (datasheet DS004-13, "
           "figure 32, p. 69); no solder mask, vias or pour under the package",
           "Bosch BMP581 pressure sensor LGA-10", mask_bridges=True)
    c1, a, b = 0.7625, 0.325, 0.30                     # pad centre line, size across / along the edge
    f.texts(ref_xy=(0, -2.0), val_xy=(0, 2.0), fab_xy=(0, 0), ref_size=1.0, fab_size=0.4)
    pads = [("1", -c1, -0.25, a, b), ("2", -c1, 0.25, a, b),
            ("3", -0.5, c1, b, a), ("4", 0, c1, b, a), ("5", 0.5, c1, b, a),
            ("6", c1, 0.25, a, b), ("7", c1, -0.25, a, b),
            ("8", 0.5, -c1, b, a), ("9", 0, -c1, b, a), ("10", -0.5, -c1, b, a)]
    for n, x, y, w, h in pads:
        f.smd(n, x, y, w, h)
    f.rect(-1.1, -1.1, 1.1, 1.1, "F.Mask", 0, fill=True)          # no solder mask under the sensor
    sq = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    f.keepout("BMP581 no vias or pour under the package", sq, tracks=True)
    inner = 0.6 - 0.1                                               # pads' inner edges at +-0.6
    f.keepout("BMP581 no tracks inside the pad ring",
              [(-inner, -inner), (inner, -inner), (inner, inner), (-inner, inner)])
    f.fab_body(-1.0, -1.0, 1.0, 1.0, 0.3)
    s = 1.1 + SILK_W / 2 + 0.02                                     # just outside the mask opening
    f.outline([(-s, -s), (s, -s), (s, s), (-s, s)], "F.SilkS", SILK_W)
    f.pin1_arrow(-s - 0.12, -0.25, "right", size=0.3)
    c = 1.0 + 0.25
    f.rect(-c, -c, c, c, "F.CrtYd", CRT_W)
    return f.done()


# --------------------------------------------------------------------------- magnetometer
def fp_bmm350():
    """Bosch BMM350: magnetometer, WLCSP-9, 1.28 x 1.28 x 0.5 mm, ball pitch 0.4 mm.

    Source: handling, soldering and mounting instructions BST-BMM350-HS000-08, figure 16 "Recommended landing
    pattern" (p. 15): nine round pads of 0.25 mm on a 0.4 mm grid. Ball names from the datasheet BST-BMM350-DS002-29,
    figure 10 (p. 54, top view: A1 marker top left, rows A to C downwards, columns 1 to 3 to the right); figure 3
    (p. 23) shows the same map turned a quarter.
    Not given by Bosch and chosen here: solder mask opening 0.30 mm (0.025 mm around the pad, a 0.10 mm web between
    neighbours) and paste 1:1 (0.25 mm; Bosch's own process uses an 80 um stencil).
    """
    f = Fp("BMM350_WLCSP-9_1.28x1.28mm_P0.4mm",
           "Magnetometer, WLCSP-9 1.28 x 1.28 mm, ball pitch 0.4 mm, Bosch BMM350 (mounting instructions "
           "HS000-08, figure 16, p. 15); ball A1 top left",
           "Bosch BMM350 magnetometer WLCSP-9 CSP")
    f.texts(ref_xy=(0, -1.6), val_xy=(0, 1.6), fab_xy=(0, 0), ref_size=1.0, fab_size=0.3)
    for r, row in enumerate("ABC"):
        for col in range(3):
            f.smd(f"{row}{col + 1}", (col - 1) * 0.4, (r - 1) * 0.4, 0.25, 0.25, shape="circle",
                  extra=" (solder_mask_margin 0.025)")
    b = 0.64
    f.fab_body(-b, -b, b, b, 0.25)
    s = 0.4 + 0.125 + SILK_CLR + 0.02 + 0.03                         # 0.775: clear of the outer pads
    f.outline([(-s, -s), (s, -s), (s, s), (-s, s)], "F.SilkS", 0.1)
    f.pin1_arrow(-s - 0.12, -0.4, "right", size=0.3)
    c = b + 0.25
    f.rect(-c, -c, c, c, "F.CrtYd", CRT_W)
    return f.done()


FOOTPRINTS = [fp_rj45_hr911130a, fp_m2_key_e_apci0108, fp_bs12_b3aa003, fp_act45b, fp_bmp581, fp_bmm350]
