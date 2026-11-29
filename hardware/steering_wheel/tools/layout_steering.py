"""Board layout for the IRT steering wheel controller.

    python tools/layout_steering.py place     # placement + fan-out -> build/placed.kicad_pcb + DSN
    (Freerouting)                              # build/board.dsn -> build/board.ses
    python tools/layout_steering.py finish    # import SES -> steering_wheel.kicad_pcb

Board: outline and mounting holes from docs/PCB_Volante_2026.DXF (about 139 x 84 mm,
mirror-symmetric), 4 layers (JLC04161H-7628): F.Cu signals, In1 GND plane, In2 +3V3 plane,
B.Cu signals. All parts on the top side.

Floorplan (board-relative mm, y down):
  * LCD module (108 x 60.88) centred on the mirror axis, parts underneath (<= 8 mm).
  * RW612 at the top centre with the U.FL J401 on the top bump. The RF front end, the
    crystals, the core-buck inductors and the bulk caps are at the FRDM-RW612 V2 positions
    relative to the BGA (FRDM_REL, rev 0.3); flash and PSRAM next to it.
  * Power: the previous floorplan moved as a rigid group (PWR offset) so USB-C J101 sits in
    the bump at the bottom centre; battery J103 and power switch SW101 moved to the edge.
  * Encoder / button JST connectors in the side wings, outside the LCD, so cables can be
    plugged with the display fitted; LCD cable (J501), SWD, UART, RESET/ISP in the strip
    above it; NeoPixel output at the top of the right wing.
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from pcbgen import Board, Footprint, FootprintLib, rot_pt, uid, f, stackup_jlc08161h_7628  # noqa
from netinfo import load  # noqa: E402
from geom import Shape, SpatialIndex, distance  # noqa: E402
from sexp import QStr  # noqa: E402
from dxf_outline import load_outline  # noqa: E402
import board_rules  # noqa: E402
import fanout  # noqa: E402
import silk  # noqa: E402
import escape  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(HERE, "build")
OX, OY = 40.0, 30.0          # board origin on the page
DXF = os.path.join(HERE, "docs", "PCB_Volante_2026.DXF")
OUT = load_outline(DXF)      # board-relative outline, holes, mirror axis
W, H = OUT.width, OUT.height  # bounding box (138.9 x 83.8)
AXIS = OUT.axis_x             # mirror axis, x = 69.45
# LCDwiki MSP4031 module, 108 x 60.88, centred on the axis; its bottom edge sits 0.5 mm
# inside the lowest point of the bottom edge, which leaves a ~10 mm strip above it
LCD_W, LCD_H = 108.0, 60.88
LCD = (AXIS - LCD_W / 2, 12.8, AXIS + LCD_W / 2, 12.8 + LCD_H)
# rigid moves of the hand-placed blocks from the old 160 x 90 layout (old -> new coords)
CORE = (AXIS - 78.2, 0.3)     # U.FL J401 (old x 78.2) onto the axis, top edge
PWR = (AXIS - 62.0, 75.3 - 4.15 - 85.85)   # USB-C mouth (old y 85.85 + 4.15) onto the bump
HOLE_KEEPOUT = 3.5            # radius kept free around the mounting holes (screw head)
COPPER = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu"]
# 8-layer JLC08161H-7628: 4 routing layers, each against a ground plane.
SIGNAL_LAYERS = ["F.Cu", "In2.Cu", "In5.Cu", "B.Cu"]
PLANE_LAYERS = ["In1.Cu", "In3.Cu", "In4.Cu", "In6.Cu"]
# net -> the plane layers it owns. Only membership is used elsewhere, but the layer
# lists drive add_zones().
PLANE_NETS = {"GND": ["In1.Cu", "In4.Cu", "In6.Cu"], "+3V3": ["In3.Cu"]}
# the escape may leave the ball field on any inner signal layer
ESCAPE_LAYERS = ("In2.Cu", "In5.Cu")

# design rules (mm) -- JLCPCB 4-layer capability with margin
RULES = dict(clearance=0.1, track=0.127, via_d=0.4, via_drill=0.2, bga_via_d=0.35, bga_via_drill=0.2,
             edge=0.3)
BGA_VIA = (RULES["bga_via_d"], RULES["bga_via_drill"])
NETCLASS = {   # name: (track width, clearance, via d, via drill, [nets])
    "Power": (0.5, 0.2, 0.6, 0.3, ["VBUS", "VSYS", "VSYS_SW", "VBAT", "+5V", "/power/BAT_N",
                                   "LCD_VCC", "/power/BST_SW", "/power/BB_L1", "/power/BB_L2",
                                   "/hmi/VCC_BTN"]),
    "CorePower": (0.25, 0.1, 0.4, 0.2, ["+1V8", "VCORE", "/mcu_core/BUCK18_SW",
                                        "/mcu_core/BUCK11_SW", "/mcu_core/AVDD18_J15"]),
    "USB": (0.2, 0.15, 0.4, 0.2, ["USB_D_P", "USB_D_N"]),
}
RF_NETS = {"/rf/RF5G_SOC", "/rf/RF5G_FLT", "/rf/RF2G_SOC", "/rf/RF2G_FLT", "/rf/BLE_SOC",
           "/rf/BLE_FLT", "/rf/RFSW_OUT1", "/rf/RFSW_OUT2", "/rf/RFSW_IN", "/rf/DPX_LB",
           "/rf/ANT_COM", "/rf/ANT_FEED"}
RF_W = 0.34          # 50 ohm microstrip on 0.2104 mm 7628 prepreg over In1 GND
                     # (JLC08161H-7628 keeps the same F.Cu -> In1.Cu prepreg as the
                     #  4-layer JLC04161H-7628, so this width carries over: ~51.7 ohm)
# The escape solve is the one expensive stage (CP-SAT, 8 workers, ~2.4 GB). It returns the
# best solution found when the limit expires -- the 1200 s default reports FEASIBLE, not
# OPTIMAL, so it is already a best-effort answer rather than a proof. Nothing is written
# until it finishes, so on a machine that may lose power mid-solve, override the limit:
#     ESCAPE_TIME_LIMIT=420 python tools/layout_steering.py
# The limit is part of the cache key, so a later longer run re-solves instead of reusing a
# shorter run's answer.
ESCAPE_ARGS = dict(time_limit=int(os.environ.get("ESCAPE_TIME_LIMIT", 1200)), margin=3)
ESCAPE_LOCKED = False     # True: hand every escape to the autorouter as fixed wiring
# True: fix the inner-layer (In2/In5) escapes and leave only the B.Cu ones movable. This is
# what the 4-layer board did -- it had to, since Freerouting did not route In2 at all -- and
# it stops the autorouter unpicking the exactly-solved escape inside the ball field.
ESCAPE_LOCK_INNER = False   # measured: fixing the inner escapes made Freerouting worse (attempt e)


def A(x, y):
    """board-relative -> absolute page coordinates"""
    return OX + x, OY + y


_OFF = [0.0, 0.0]


class shift:
    """with shift(CORE): coordinates given to P / T / V / poly are those of the old layout,
    moved by the block offset."""

    def __init__(self, d):
        self.d = d

    def __enter__(self):
        self.prev = tuple(_OFF)
        _OFF[0], _OFF[1] = self.d

    def __exit__(self, *a):
        _OFF[0], _OFF[1] = self.prev


def S(x, y):
    return x + _OFF[0], y + _OFF[1]


def in_core(x, y):
    """old-layout coordinates of the core block -> new board-relative"""
    return x + CORE[0], y + CORE[1]


def edge_bottom(x):
    """y of the bottom board edge at board-relative x"""
    from shapely.geometry import LineString, Polygon
    g = LineString([(x, -1.0), (x, H + 1.0)]).intersection(Polygon(OUT.polygon))
    return g.bounds[3]


class Layout:
    def __init__(self):
        self.comps, self.nets, self.pin_net = load()
        dirs = {d[:-7]: os.path.join(HERE, "lib", "kicad10_fp", d)
                for d in os.listdir(os.path.join(HERE, "lib", "kicad10_fp"))}
        dirs["steering_wheel"] = os.path.join(HERE, "lib", "steering_wheel.pretty")
        self.lib = FootprintLib(dirs)
        self.b = Board("IRT steering wheel controller (RW612)")
        for ref, c in sorted(self.comps.items()):
            fp = Footprint(ref, c["footprint"], self.lib.load(c["footprint"]), c["value"])
            fp.path, fp.sheetname, fp.sheetfile = c["path"], c["sheetname"], c["sheetfile"]
            fp.dnp = c["dnp"]
            for k in ("Datasheet", "Description", "MPN", "Manufacturer", "LCSC"):
                if c["props"].get(k):
                    fp.props[k] = c["props"][k]
            for p in fp.pads:
                n = self.pin_net.get((ref, p.num))
                if n:
                    fp.pad_net[p.num] = n
            fp.placed = False
            self.b.add_fp(fp)
        # KiCad names every unconnected pin's net "unconnected-(REF-PIN-PadN)": give the
        # pads the same names so DRC's schematic-parity check matches (netlist exported by
        # kicad-cli from the schematic, see README)
        unc = os.path.join(BUILD, "kicad_netlist.net")
        if os.path.exists(unc):
            from sexp import parse as _parse, find as _find, find_all as _find_all
            doc = _parse(open(unc).read())
            for n in _find_all(_find(doc, "nets"), "net"):
                name = str(_find(n, "name")[1])
                if not name.startswith("unconnected-("):
                    continue
                for nd in _find_all(n, "node"):
                    ref, pin = str(_find(nd, "ref")[1]), str(_find(nd, "pin")[1])
                    fp = self.b.fps.get(ref)
                    if fp is not None:
                        for p in fp.pads_by_num(pin):
                            if p.num not in fp.pad_net:
                                # written to the file only: the routing tools keep
                                # treating these pads as unconnected
                                fp.pad_nc = getattr(fp, "pad_nc", {})
                                fp.pad_nc[p.num] = name
                                self.b.net(name)
        for n in self.nets:
            self.b.net(n)
        self.keepouts = []    # (x0,y0,x1,y1) board-relative areas closed to auto-placement
        self.obst = []
        self.obst_idx = SpatialIndex(1.0)
        # auto-placed courtyards stay 0.5 mm inside the outline and off the screw heads
        from shapely.geometry import Point, Polygon
        from shapely.prepared import prep
        region = Polygon([A(*p) for p in OUT.polygon]).buffer(-0.5)
        for hx, hy, _ in OUT.holes:
            region = region.difference(Point(*A(hx, hy)).buffer(HOLE_KEEPOUT))
        self.region = prep(region)

    # ------------------------------------------------------------------ helpers
    def fp(self, ref):
        return self.b.fps[ref]

    def P(self, ref, x, y, rot=0):
        fp = self.fp(ref)
        fp.place(*A(*S(x, y)), rot)
        fp.placed = True
        return fp

    def pad_pos(self, ref, num):
        fp = self.fp(ref)
        p = fp.pads_by_num(num)[0]
        return fp.pad_xy(p)

    def ball(self, name):
        return self.pad_pos("U201", name)

    def placed_boxes(self, skip=None):
        out = []
        for r, fp in self.b.fps.items():
            if fp.placed and r != skip:
                out.append((r, fp.courtyard()))
        return out

    # ------------------------------------------------------------------ auto placement
    def free(self, box, margin=0.12, skip=None):
        x0, y0, x1, y1 = box
        if x0 < OX + 0.5 or y0 < OY + 0.5 or x1 > OX + W - 0.5 or y1 > OY + H - 0.5:
            return False
        from shapely.geometry import box as sbox
        if not self.region.contains(sbox(x0, y0, x1, y1)):
            return False
        for r, b in self._boxes:
            if r == skip:
                continue
            if x0 < b[2] + margin and x1 > b[0] - margin and y0 < b[3] + margin and y1 > b[1] - margin:
                return False
        for k in self.keepouts:
            kx0, ky0, kx1, ky1 = A(k[0], k[1]) + A(k[2], k[3])
            if x0 < kx1 and x1 > kx0 and y0 < ky1 and y1 > ky0:
                return False
        if self.obst:
            s = Shape("box", (x0, y0, x1, y1), None, "x")
            for t in self.obst_idx.near(s, 1.0):
                if distance(s, t) < 0.05:
                    return False
        return True

    def add_obstacle(self, x1, y1, x2, y2, w):
        """pre-routed copper the auto-placer must keep courtyards off (absolute coords)"""
        s = Shape("seg", (x1, y1, x2, y2, w / 2), None, "x")
        self.obst.append(s)
        self.obst_idx.add(s)

    def auto_place(self, ref, target, pad_targets=None, rmax=25.0, step=0.25, rots=(0, 90, 180, 270),
                   margin=0.12):
        """Place ref as close as possible to target (absolute point, or a list of candidate
        centres), trying rotations. Score = distance from the centre + weighted distance of
        each pad to the nearest of its desired points
        (pad_targets: num -> (x, y[, w]) or ([(x, y), ...], w))."""
        fp = self.fp(ref)
        if ref in getattr(self, "given", {}):      # position known (post-routing tools)
            fp.place(*self.given[ref])
            fp.placed = True
            self._boxes.append((ref, fp.courtyard()))
            return fp
        centres = target if isinstance(target, list) else [target]
        norm = {}
        for k, t in (pad_targets or {}).items():
            if isinstance(t[0], (list, tuple)):
                norm[k] = (list(t[0]), t[1])
            else:
                norm[k] = ([(t[0], t[1])], t[2] if len(t) > 2 else 0.6)
        def est(c):
            return sum(w * min(math.hypot(c[0] - qx, c[1] - qy) for qx, qy in pts)
                       for pts, w in norm.values())
        centres = sorted(centres, key=est)
        best = None
        for tx, ty in centres:
            r = 0.0
            local = best
            while r <= rmax:
                n = max(1, int(2 * math.pi * r / step)) if r > 0 else 1
                for i in range(n):
                    a = 2 * math.pi * i / n
                    x = round((tx + r * math.cos(a)) / 0.05) * 0.05
                    y = round((ty + r * math.sin(a)) / 0.05) * 0.05
                    for rot in rots:
                        fp.place(x, y, rot)
                        if not self.free(fp.courtyard(), margin, skip=ref):
                            continue
                        score = r
                        for p in fp.pads:
                            t = norm.get(p.num)
                            if t:
                                px, py = fp.pad_xy(p)
                                score += t[1] * min(math.hypot(px - qx, py - qy) for qx, qy in t[0])
                        if local is None or score < local[0]:
                            local = (score, x, y, rot)
                if local is not None and r > local[0] + 0.01:
                    break
                r += step
            best = local
        if best is None:
            raise RuntimeError(f"no room for {ref} near {target}")
        _, x, y, rot = best
        fp.place(x, y, rot)
        fp.placed = True
        self._boxes.append((ref, fp.courtyard()))
        return fp

    def connected_points(self, ref, num, exclude=("GND",)):
        """Positions of placed pads on the same net (other parts)."""
        n = self.fp(ref).pad_net.get(num)
        if not n or n in exclude:
            return []
        pts = []
        for r2, p2 in self.nets.get(n, []):
            if r2 == ref:
                continue
            f2 = self.fp(r2)
            if f2.placed:
                pts.append(f2.pad_xy(f2.pads_by_num(p2)[0]))
        return pts


def place_power(L):
    """Power section floorplan (board-relative mm). Switcher loops follow the TI layout
    guidance: inductor on the L1/L2 (SW) pins, input cap on VIN/PGND, output caps on
    VOUT/PGND; charger BAT pins face the battery, OUT faces the power switch.
    Coordinates are those of the old 160 x 90 layout: call inside shift(PWR). The battery
    connector J103 and power switch SW101 are placed at the new board edge by build()."""
    P = L.P
    # USB-C input: CC resistors and ESD array right behind the receptacle
    P("J101", 62.0, 85.85, 0)
    P("U101", 62.0, 76.2, 90)
    P("R101", 60.3, 79.35, 90); P("R102", 63.75, 79.35, 90)
    P("C101", 57.5, 78.1, 90)
    P("TP101", 68.8, 79.2, 0)
    # charger (BQ24074) + main power switch (AO3401A)
    P("U102", 47.0, 78.5, 0)
    P("R104", 45.85, 75.4, 90); P("R106", 46.85, 75.4, 90)
    P("R105", 50.15, 76.9, 90)
    P("C103", 42.6, 78.9, 90)
    P("Q102", 52.6, 78.5, 0)
    P("C102", 51.3, 81.9, 0)
    P("TP103", 48.4, 83.4, 0); P("TP104", 55.6, 80.9, 0)
    # battery connector, DW01A + FS8205A protection, MAX17048 fuel gauge
    P("Q101", 22.5, 82.8, 0)
    P("U103", 29.8, 81.3, 0)
    P("U104", 19.0, 74.0, 0)
    P("TP102", 33.5, 78.2, 0)
    # 3.3 V buck-boost (TPS63001)
    P("U105", 40.0, 65.5, 0); P("L101", 35.4, 65.5, 90)
    P("C108", 38.5, 61.6, 90); P("C109", 41.0, 61.6, 90)
    P("C107", 39.3, 69.35, 0)
    P("C106", 43.3, 65.5, 0); P("R120", 42.82, 66.9, 90)
    # 5 V boost (TPS61023)
    P("U106", 52.0, 64.0, 0); P("L102", 52.0, 67.3, 0)
    P("C111", 48.9, 66.6, 90)
    P("C112", 52.6, 61.8, 180); P("C113", 52.6, 59.7, 180)
    P("TP105", 71.0, 80.0, 0); P("TP106", 55.2, 84.0, 0); P("TP107", 71.0, 83.0, 0)


def T(L, net, w, pts, layer="F.Cu"):
    """locked track polyline (board-relative points); F.Cu copper also blocks auto-placement"""
    for a, b_ in zip(pts, pts[1:]):
        t = L.b.track(layer, A(*S(*a)), A(*S(*b_)), w, net, locked=True)
        if layer == "F.Cu":
            L.add_obstacle(t["x1"], t["y1"], t["x2"], t["y2"], w + 0.1)


def V(L, net, x, y, d=0.6, drill=0.3):
    v = L.b.via(*A(*S(x, y)), d, drill, net, locked=True)
    L.add_obstacle(v["x"], v["y"], v["x"], v["y"], d + 0.1)
    return v


# battery connector: mouth towards the bottom-left ear, clear of Q101 and of the screw
J103_AT = (21.6, 71.0)


def route_power(L):
    """Hand-routed high-current / switching copper of the power section (old-layout
    coordinates: call inside shift(PWR))."""
    jx, jy = J103_AT[0] - PWR[0], J103_AT[1] - PWR[1]      # J103 in old-layout coordinates
    # ---- USB-C receptacle breakout (USB 2.0: A6/B6 = D+, A7/B7 = D-)
    T(L, "USB_D_P", 0.2, [(61.75, 81.5), (61.75, 80.3), (62.75, 80.3), (62.75, 81.5)])
    T(L, "USB_D_P", 0.2, [(61.75, 80.3), (61.05, 79.6), (61.05, 77.6)])          # -> U101.1
    for x in (61.25, 62.25):
        T(L, "USB_D_N", 0.2, [(x, 81.5), (x, 80.8)])
        V(L, "USB_D_N", x, 80.8, 0.4, 0.2)
    T(L, "USB_D_N", 0.2, [(61.25, 80.8), (62.25, 80.8), (62.95, 80.1), (62.95, 79.3)], "B.Cu")
    V(L, "USB_D_N", 62.95, 79.3, 0.4, 0.2)
    T(L, "USB_D_N", 0.2, [(62.95, 79.3), (62.95, 77.6)])                         # -> U101.3
    T(L, "/power/CC1", 0.2, [(60.75, 81.5), (60.75, 80.6), (60.3, 80.15)])
    T(L, "/power/CC2", 0.2, [(63.75, 81.5), (63.75, 79.9)])
    # VBUS: both receptacle VBUS pads joined on B.Cu, trunk to the charger IN pin
    T(L, "VBUS", 0.5, [(59.55, 81.5), (59.55, 80.3), (59.3, 80.05), (59.3, 74.3), (47.75, 74.3),
                       (47.75, 76.3)])
    T(L, "VBUS", 0.25, [(47.75, 76.3), (47.75, 77.0)])                          # U102.13 IN
    T(L, "VBUS", 0.5, [(64.45, 81.5), (64.45, 80.2), (64.7, 79.95), (64.7, 79.4), (68.8, 79.2)])
    for x in (59.3, 64.7):
        V(L, "VBUS", x, 79.4)
    T(L, "VBUS", 0.6, [(59.3, 79.4), (59.3, 78.4), (64.7, 78.4), (64.7, 79.4)], "B.Cu")
    T(L, "VBUS", 0.5, [(59.3, 79.4), (58.0, 79.4)])                              # C101
    T(L, "VBUS", 0.25, [(62.0, 74.6), (62.0, 73.9)])                             # U101.5 VBUS
    V(L, "VBUS", 62.0, 73.9, 0.4, 0.2)
    T(L, "VBUS", 0.3, [(62.0, 73.9), (62.0, 78.4)], "B.Cu")
    # ---- battery: J103 -> protection FETs (BAT-) and -> charger BAT (VBAT)
    T(L, "/power/BAT_N", 0.8, [(jx + 1.0, 82.8), (19.64, 82.8)])          # J103.2 -> Q101 S1
    T(L, "GND", 0.8, [(25.36, 82.8), (26.6, 82.8)])
    T(L, "GND", 0.8, [(26.6, 82.1), (26.6, 83.5)])
    V(L, "GND", 26.6, 82.1); V(L, "GND", 26.6, 83.5)
    T(L, "VBAT", 0.8, [(jx - 1.0, jy - 2.85), (jx - 1.0, 76.3), (44.3, 76.3), (44.3, 79.85),
                       (43.0, 79.85)])                                        # J103.1 -> C103
    T(L, "VBAT", 0.5, [(44.3, 78.5), (45.5, 78.5)])                              # U102.2/3 BAT
    T(L, "VBAT", 0.3, [(17.8, 74.0), (17.3, 74.0), (17.3, 76.0)])                # U104 CELL/VDD
    T(L, "VBAT", 0.5, [(33.5, 76.3), (33.5, 78.2)])                              # TP102
    # ---- charger output -> power switch -> VSYS_SW (B.Cu trunk to both regulators)
    T(L, "VSYS", 0.5, [(48.6, 78.5), (49.8, 78.5), (50.75, 79.45), (51.3, 79.45)])
    T(L, "VSYS", 0.5, [(51.5, 79.6), (50.6, 80.5), (50.6, 81.5)])                 # C102
    T(L, "/power/CHG_ILIM", 0.2, [(48.6, 77.75), (49.4, 77.75), (49.9, 77.41)])
    T(L, "VSYS_SW", 0.6, [(53.8, 78.5), (55.4, 78.5), (55.4, 77.6)])
    T(L, "VSYS_SW", 0.5, [(55.4, 78.5), (55.6, 80.9)])                           # TP104
    V(L, "VSYS_SW", 55.4, 78.5); V(L, "VSYS_SW", 55.4, 77.6)
    T(L, "VSYS_SW", 0.8, [(55.4, 77.6), (55.4, 70.6), (37.6, 70.6), (37.6, 69.8)], "B.Cu")
    V(L, "VSYS_SW", 50.8, 69.95); V(L, "VSYS_SW", 49.95, 70.6)
    T(L, "VSYS_SW", 0.8, [(50.8, 70.6), (50.8, 69.95)], "B.Cu")
    T(L, "VSYS_SW", 0.6, [(49.95, 70.6), (50.8, 69.95), (50.8, 69.0)])           # L102.1
    V(L, "VSYS_SW", 37.6, 69.8); V(L, "VSYS_SW", 37.6, 70.6)
    T(L, "VSYS_SW", 0.6, [(37.6, 70.6), (37.6, 69.8), (38.4, 69.35)])             # C107.1
    # ---- TPS63001: VIN bus, L1/L2 to the inductor, VOUT + FB at the output caps
    T(L, "VSYS_SW", 0.5, [(38.52, 69.0), (38.52, 67.85)])
    T(L, "VSYS_SW", 0.5, [(38.53, 66.6), (38.53, 67.85), (42.82, 67.85), (42.82, 67.4)])
    T(L, "VSYS_SW", 0.28, [(41.47, 66.6), (41.47, 67.85)])                       # EN = VIN
    # L101 is on the FNR3015S pattern (rev 0.3): pads 0.8 x 2.7 at y 65.5 +/- 1.15, so the
    # links end on the pad centres instead of the old MAPI-3015 pad edge
    T(L, "/power/BB_L1", 0.3, [(38.3, 66.0), (36.05, 66.0), (35.4, 66.65)])
    T(L, "/power/BB_L2", 0.3, [(38.3, 65.0), (36.05, 65.0), (35.4, 64.35)])
    T(L, "+3V3", 0.28, [(38.53, 64.4), (38.53, 62.8)])
    T(L, "+3V3", 0.2, [(41.47, 64.4), (41.3, 64.2), (41.3, 62.8)])                # FB
    T(L, "+3V3", 0.5, [(39.0, 62.55), (40.5, 62.55)])
    V(L, "+3V3", 39.75, 62.55)
    T(L, "/power/BB_VINA", 0.25, [(41.8, 65.5), (42.8, 65.5)])
    T(L, "/power/BB_VINA", 0.25, [(42.82, 66.39), (42.82, 65.6)])
    for a, b_ in (((38.8, 65.5), (39.4, 65.5)), ((41.2, 65.0), (40.6, 65.0)),
                  ((41.2, 66.0), (40.6, 66.0))):                                  # GND pins -> EP
        T(L, "GND", 0.25, [a, b_])
    # ---- TPS61023: VIN/SW to the inductor, VOUT to the output caps, GND through the
    #      channel between the pin rows (tight output loop)
    T(L, "VSYS_SW", 0.3, [(51.1, 64.55), (51.1, 65.6)])
    T(L, "/power/BST_SW", 0.3, [(52.9, 64.0), (53.45, 64.0), (53.45, 65.6)])
    T(L, "+5V", 0.35, [(52.9, 63.5), (53.3, 63.5), (53.3, 62.4)])
    T(L, "+5V", 0.5, [(53.55, 61.8), (53.55, 59.7)])
    T(L, "GND", 0.5, [(51.65, 61.8), (51.65, 59.7)])
    T(L, "GND", 0.3, [(51.65, 62.4), (52.0, 62.75), (52.0, 65.6)])
    T(L, "GND", 0.25, [(52.45, 64.5), (52.0, 64.75)])
    V(L, "GND", 52.0, 64.75, 0.4, 0.2); V(L, "GND", 52.0, 65.6, 0.4, 0.2)
    T(L, "VSYS_SW", 0.6, [(49.2, 67.375), (50.6, 67.375)])                       # C111.1
    # ---- RW612 internal bucks: switch node straight to the inductors, caps on the output
    #      (part of the core block, not the power block)
    # (positions from the FRDM copy, so the links are built from the pads)
    for net, ball, lref, cref, w in (("/mcu_core/BUCK18_SW", "A11", "L201", None, 0.3),
                                     ("/mcu_core/BUCK11_SW", "A9", "L202", None, 0.3),
                                     ("+1V8", None, "L201", "C216", 0.4),
                                     ("VCORE", None, "L202", "C234", 0.4)):
        lf = L.fp(lref)
        lp = lf.pad_xy(next(p for p in lf.pads if lf.pad_net.get(p.num) == net))
        if ball:
            link(L, net, w, L.ball(ball), lp, obstacle=True, exit=ball_exit(L, ball))
        else:
            cf = L.fp(cref)
            cp = cf.pad_xy(next(p for p in cf.pads if cf.pad_net.get(p.num) == net))
            link(L, net, w, lp, cp, obstacle=True)


def route_bga_periphery(L):
    """Short, critical top-layer connections at the edge of the RW612 that an autorouter
    tends to box in: the 40 MHz crystal, the AVDD18 ball, the core-rail balls of the outer
    ring (tied to their neighbours or stubbed out), and the ISENSE bias resistor.
    Old-layout coordinates: call inside shift(CORE)."""
    # 40 MHz crystal at the FRDM position: short links from the XTAL balls to its pads
    for net, ball in (("/mcu_core/XTAL40_IN", "H15"), ("/mcu_core/XTAL40_OUT", "G15")):
        y = L.fp("Y201")
        yp = next(p for p in y.pads if y.pad_net.get(p.num) == net)
        link(L, net, 0.15, L.ball(ball), y.pad_xy(yp), obstacle=True, exit=ball_exit(L, ball))
    # +1V8 K15-L15-M15-N15 column tie (keeps K15 from walling in J15), F15 onto F14
    T(L, "+1V8", 0.2, [(74.5, 23.0), (74.5, 21.5)])
    T(L, "+1V8", 0.2, [(74.5, 25.0), (75.0, 25.0)])
    # AVDD18 (J15) out between the +1V8 column and the crystal
    T(L, "/mcu_core/AVDD18_J15", 0.2, [(74.5, 23.5), (73.45, 23.5), (72.95, 23.0), (72.95, 21.8)])
    # VCORE outer balls: stub clear of the ball field
    T(L, "VCORE", 0.2, [(74.5, 26.0), (73.0, 26.0)])
    T(L, "VCORE", 0.2, [(81.5, 24.0), (82.7, 24.0)])        # H1 (G1 is depopulated)
    # (R202, the ISENSE bias resistor, is placed by place_core_frdm; the autorouter links it)


BALL_RE = re.compile(r"\b([A-HJ-NPR](?:1[0-5]|[1-9]))\b")


def wing_slots():
    """JST GH connector slots in the side wings, outside the LCD: two columns of three per
    side, rotation 90. Returns {name: (x, y)} board-relative, as the FOOTPRINT ORIGIN.

    Note the origin convention. B4B-PH-K put pad 1 on the footprint origin, so the old slot
    table could talk about "pin 1" and mean the same point. BM04B-GHS-TBT puts the origin at
    the body centre, with pad 1 at local (-1.88, 1.95), so the two differ by ~2.7 mm and the
    table has to be written against the origin.

    BM04B-GHS-TBT at rot 90, relative to the origin (the footprint is symmetric about it):
        courtyard  x +/-3.30 (6.60 wide)   y +/-4.73 (9.46 tall)
        copper     x +/-2.80 (5.60 wide)
    Against the B4B-PH-K it replaces, the body is 1.10 mm deeper, so the column pair needs
    2.2 mm more width. The SMD tabs also make the copper 5.60 mm wide against PH's 1.75 mm
    of through-hole pins, which is what set the copper-to-edge limit.

    LEFT is set by the MECHANICS, not by the board edge (rev 0.2b). From the steering-wheel
    assembly (mech/stl, see tools/mech_check.py for the zones in board coordinates):

        encoder bracket        x -1.9 .. 4.1    from  5.3 mm above the PCB top
        its 4 mounting screws  x -1.5 .. 3.8    from  2.8 mm above the PCB top

    A GH header is ~4.25 mm tall and a mated housing taller still, so a column at the old
    LEFT = 1.30 fouled both: J508 and J512 overlapped a screw by ~2.5 x 5.4 mm, and J507 /
    J511 sat under the bracket itself. LEFT = 6.70 clears the bracket by 2.60 mm, mirrored
    on the right (column A ends at x 132.20, the right bracket starts at 134.80). Column B
    then reaches x 20.30, i.e. 4.85 mm under the LCD outline at x 15.45 -- which is free,
    because the LCD module sits 15.2 mm above the board and the gasket above it 14.5 mm.
    The trade is that the faceplate has to come off to plug these cables.
    """
    # rev 0.3: LEFT 6.70 -> 18.70. The user wants the controls closer to the centre, not out
    # in the ears. Column A now spans x 18.70..25.30 and column B 25.70..32.30 (mirrored to
    # 113.60..120.20 and 106.60..113.20), all under the LCD (15.25 mm of headroom against a
    # 4.25 mm header) and 14.6 mm clear of the encoder brackets. The faceplate has to come off
    # to plug any of them (it already did for column B).
    CW, GAP, LEFT = 6.60, 0.40, 18.70      # courtyard width, inter-column gap, outer edge
    HX, HY = CW / 2, 9.46 / 2              # half extents of the courtyard at rot 90
    col_l = {"A": LEFT + HX, "B": LEFT + CW + GAP + HX}
    tops = [25.5, 37.6, 49.7]              # courtyard tops, 9.46 tall + 2.64 gap
    out = {}
    for c, x in col_l.items():
        for i, top in enumerate(tops):
            y = top + HY
            out[f"L{c}{i + 1}"] = (x, y)
            out[f"R{c}{i + 1}"] = (2 * AXIS - x, y)   # symmetric about its own origin
    return out


# which connector goes in which wing slot (L/R = side, A = outer column, B = inner)
WING = {"J507": "LA1", "J508": "LA2", "J509": "LA3",        # ABTN1-3
        "J510": "LB1", "J503": "LB2", "J505": "LB3",        # ABTN4, ENC1, BTN1
        "J511": "RA1", "J512": "RA2", "J513": "RA3",        # ABTN5-7
        "J514": "RB1", "J504": "RB2", "J506": "RB3"}        # ABTN8, ENC2, BTN2


def build(given=None):
    L = Layout()
    L.given = given or {}
    b = L.b
    # ---------------------------------------------------------------- mechanical (DXF)
    b.outline = [A(*p) for p in OUT.polygon]
    k = 0
    for seg in OUT.segments:
        stroke = [["stroke", ["width", "0.1"], ["type", "default"]], ["layer", QStr("Edge.Cuts")]]
        if seg[0] == "line":
            b.graphics.append(["gr_line", ["start", *map(f, A(*seg[1]))], ["end", *map(f, A(*seg[2]))],
                               *stroke, ["uuid", uid("edge", k)]])
            k += 1
        elif seg[0] == "arc":
            b.graphics.append(["gr_arc", ["start", *map(f, A(*seg[1]))], ["mid", *map(f, A(*seg[2]))],
                               ["end", *map(f, A(*seg[3]))], *stroke, ["uuid", uid("edge", k)]])
            k += 1
        else:
            for p0, p1 in zip(seg[1], seg[1][1:]):
                b.graphics.append(["gr_line", ["start", *map(f, A(*p0))], ["end", *map(f, A(*p1))],
                                   *stroke, ["uuid", uid("edge", k)]])
                k += 1
    # LCD module outline (MSP4031, 108 x 60.88) on User.Drawings
    lx0, ly0, lx1, ly1 = LCD
    for i, (s_, e) in enumerate((((lx0, ly0), (lx1, ly0)), ((lx1, ly0), (lx1, ly1)),
                                 ((lx1, ly1), (lx0, ly1)), ((lx0, ly1), (lx0, ly0)))):
        b.graphics.append(["gr_line", ["start", *map(f, A(*s_))], ["end", *map(f, A(*e))],
                           ["stroke", ["width", "0.15"], ["type", "dash"]], ["layer", QStr("Dwgs.User")],
                           ["uuid", uid("lcd", i)]])
    b.graphics.append(["gr_text", QStr("LCD MSP4031 outline (108 x 60.88), cable to J501 - verify position"),
                       ["at", *map(f, A(AXIS + 30.0, ly1 - 12.0)), "0"], ["layer", QStr("Dwgs.User")],
                       ["uuid", uid("lcdtxt")],
                       ["effects", ["font", ["size", "1.2", "1.2"], ["thickness", "0.15"]]]])
    b.graphics.append(["gr_text", QStr("Outline + holes: PCB_Volante_2026.DXF (3.0 mm holes as drawn)"),
                       ["at", *map(f, A(AXIS + 30.0, ly1 - 9.8)), "0"], ["layer", QStr("Dwgs.User")],
                       ["uuid", uid("dxftxt")],
                       ["effects", ["font", ["size", "1.2", "1.2"], ["thickness", "0.15"]]]])
    for i, (x, y, dia) in enumerate(OUT.holes):
        ref = f"H{i + 1}"
        # the DXF holes are 3.0 mm and only 1.3 mm from the edge at the top: plain NPTH,
        # no pad ring (a 6 mm ring would run off the board)
        fp = Footprint(ref, "MountingHole:MountingHole_3mm",
                       L.lib.load("MountingHole:MountingHole_3mm"), "MountingHole")
        fp.place(*A(x, y)); fp.placed = True
        fp.board_only = True
        b.add_fp(fp)

    # ---------------------------------------------------------------- fixed placements
    P = L.P
    with shift(CORE):
        # RW612 at the top centre; the U.FL on the top bump (mechanical, not from the FRDM)
        P("U201", 78, 24, 180)
        P("J401", 78.2, 3.3, 90)
        # memory (not on the FRDM's RW612 periphery: it sits across the board there)
        P("U301", 96.0, 24.0, 0)
        P("U302", 88.5, 33.5, 0)
    # RF front end, crystals, buck inductors and bulk caps at the FRDM-RW612 V2 positions
    place_core_frdm(L)

    # LCD cable connector (JST PH 14-pin, 1:1 to the module header): strip above the LCD,
    # left of the RF block, on the side where the module has its header
    # BM14B-GHS-TBT is origin-centred, where B14B-PH-K had pad 1 on the origin, so the
    # body sits ~11 mm further left for the same number. 33.0 puts its left edge at
    # 22.02, clear of mounting hole H4 (courtyard to x 21.20) and its screw-head keep-out.
    # GH is 8.9 mm narrower than PH, so the right edge still comes in at 43.98.
    P("J501", 33.0, 5.4, 0)
    # NeoPixel output: top of the right wing, bulk cap next to the connector, buffer
    # under the LCD corner
    # NeoPixel feed, moved inboard by the same 5.40 mm as the wing columns (rev 0.2b).
    # The LED strip itself is a separate module at board x 22..117, y -0.3..8.7 (16.8 mm
    # above the PCB, under the polycarbonate), so inboard is also a shorter cable run.
    # rev 0.3: 12 mm further inboard, with the wing columns (see wing_slots)
    P("J502", 110.2, 21.2, 0)   # was 122.2 (rev 0.2b), 127.6 (0.2a)
    P("C504", 111.9, 13.9, 0)   # was 123.9
    P("U501", 103.1, 21.5, 0)   # was 115.1, moved with J502
    # strip above the LCD, right of the RF block: debug and boot
    P("J201", 80.5, 7.0, 0)          # SWD
    P("SW201", 91.0, 6.5, 0)         # RESET
    P("SW202", 101.0, 6.5, 0)        # ISP
    P("J202", 108.5, 6.5, 90)        # UART
    P("D301", 119.0, 10.6, 0)        # user LED, visible with the LCD fitted (rev 0.3: right of C504)
    # expansion header: top of the left wing, above the connector columns
    P("J515", 20.0, 9.7, 0)      # rev 0.3: was 11.0, inboard with the wing columns (clear of J501)
    # wings: encoder and button connectors
    slots = wing_slots()
    for ref, slot in WING.items():
        P(ref, *slots[slot], 90)
    # active-button expander + fused 3.3 V feed: under the LCD, right of centre
    # rev 0.3: moved left (104 -> 97) to make room for the inboard right-hand column B
    P("U502", 97.0, 44.0, 0)
    P("F501", 97.0, 52.0, 0)

    # power section: the old floorplan as one rigid block (see place_power / route_power)
    with shift(PWR):
        place_power(L)
        P("D101", 40.5, 88.3, 0); P("D102", 44.5, 88.3, 0)
    P("J103", *J103_AT, 0)
    # optional pack-NTC header (DNP) in the left ear next to the battery connector
    P("J102", 28.3, 75.0, 90)
    # SW101 (PCM12 slide switch) is gone in rev 0.2b -- the body has no cutout for it, so
    # on/off is a momentary button on J506 plus the Q103/Q104 soft latch. That frees the
    # bottom-edge strip around x 36..43 that the switch and its actuator used to need.
    # Q103, Q104 and their pull-ups are auto-placed next to Q102's gate node.
    with shift(PWR):
        route_power(L)
    with shift(CORE):
        route_bga_periphery(L)

    # keep the RF corridor, the BGA escape halo and the LCD socket row free of auto-placed parts
    L.keepouts += [(*in_core(72.8, 1.0), *in_core(83.2, 20.6)),        # RF front end
                   (*in_core(73.0, 19.3), *in_core(83.0, 28.7))]       # BGA pads + 0.8 mm

    L._boxes = L.placed_boxes()

    # The soft-power latch belongs hard against Q102's gate. Left to the general
    # auto-placer it lands mid-board, because Q103/Q104 straddle two ends of the design:
    # PWR_SW_G in the power section and PWR_HOLD/PWR_BTN at the RW612, and the placer
    # averages the two. PWR_SW_G is a 100 k high-impedance gate node, so a long run of it
    # under the LCD and past the switching nodes is exactly what not to do -- coupling
    # there can bias Q102 partly on. Seeding the four parts here keeps that node local and
    # leaves only the two slow logic signals to travel.
    _q102 = L.fp("Q102")
    _gate = _q102.pad_xy(next(p for p in _q102.pads if p.num == "1"))
    _seed = (_gate[0], _gate[1] - 3.6)        # the free band just above the gate pull-up
    for _ref in ("Q103", "Q104", "R124", "R125", "C114"):
        L.auto_place(_ref, _seed, rots=(0, 90, 180, 270), margin=0.12)

    # ---------------------------------------------------------------- auto placement of passives
    ball_xy = {}

    def note_ball(ref):
        note = L.comps[ref]["props"].get("Note", "")
        m = BALL_RE.findall(note)
        return m[0] if m else None

    # 1) RW612 decoupling (notes name the ball)
    decaps = []
    for ref, c in L.comps.items():
        if ref.startswith("C2") and not L.fp(ref).placed:
            bname = note_ball(ref)
            if bname:
                decaps.append((ref, bname))
    # bulk caps first so they get the close spots near their inductor/ball
    order = sorted(decaps, key=lambda t: (-L.fp(t[0]).courtyard()[2] + L.fp(t[0]).courtyard()[0], t[0]))
    for ref, bname in order:
        bx, by = L.ball(bname)
        cx, cy = L.fp("U201").x, L.fp("U201").y
        # push the target radially out of the BGA halo
        dx, dy = bx - cx, by - cy
        if abs(dx) >= abs(dy):
            tx, ty = cx + math.copysign(5.8, dx if dx else 1), by
        else:
            tx, ty = bx, cy + math.copysign(5.8, dy if dy else 1)
        L.auto_place(ref, (tx, ty), rots=(0, 90), margin=0.1)

    # 2) everything else: near the pads it connects to inside its own schematic block,
    #    else near anything it connects to, else near the block's main part
    group_of = {r: c["group"] for r, c in L.comps.items()}

    def anchor(group):
        best = None
        for r, g in group_of.items():
            fp = L.fp(r)
            if g == group and fp.placed and (best is None or len(fp.pads) > len(best.pads)):
                best = fp
        return (best.x, best.y) if best else None

    def mean(v):
        return (sum(x for x, y in v) / len(v), sum(y for x, y in v) / len(v))

    def targets(ref):
        """(same-block placed pad positions per pad, other-block ones, has unplaced
        same-block neighbours)"""
        fp = L.fp(ref)
        per_same, per_other, waiting = {}, {}, False
        for p in fp.pads:
            n = fp.pad_net.get(p.num)
            if not n or n in ("GND", "+3V3"):
                continue
            for r2, p2 in L.nets.get(n, []):
                if r2 == ref:
                    continue
                f2 = L.fp(r2)
                same = group_of.get(r2) == group_of[ref]
                if not f2.placed:
                    waiting |= same
                    continue
                xy = f2.pad_xy(f2.pads_by_num(p2)[0])
                (per_same if same else per_other).setdefault(p.num, []).append(xy)
        return per_same, per_other, waiting

    pending = [r for r in sorted(L.comps) if not L.fp(r).placed]
    while pending:
        scored = []
        for ref in pending:
            per_same, per_other, waiting = targets(ref)
            ns = sum(len(v) for v in per_same.values())
            no = sum(len(v) for v in per_other.values())
            if ns:
                tier = (0, -ns)          # grow the block from what is already placed
            elif no and not waiting:
                tier = (1, -no)          # only talks to other blocks: sit next to them
            elif no:
                tier = (2, -no)          # wait for its own block first
            else:
                tier = (3, 0)
            scored.append((tier, ref, per_same, per_other))
        scored.sort()
        tier, ref, per_same, per_other = scored[0]
        if per_same:
            pts = [xy for v in per_same.values() for xy in v]
            pad_t = {k: (v, 0.6) for k, v in per_same.items()}
            # pads that only reach other blocks steer the rotation, not the position
            for k, v in per_other.items():
                if k not in pad_t:
                    pad_t[k] = (v, 0.12)
        elif per_other and tier[0] == 1:
            pts = [xy for v in per_other.values() for xy in v]
            pad_t = {k: (v, 0.6) for k, v in per_other.items()}
        else:
            a = anchor(group_of[ref])
            pts = [a] if a else [A(AXIS, 42.0)]
            pad_t = {k: (v, 0.12) for k, v in per_other.items()}
        m = mean(pts)
        # a net can join far-apart pads (e.g. on-board switch + external pads): also try
        # each distant target point as a search centre, nearest-point scoring decides
        centres = [m]
        for p in pts:
            if math.hypot(p[0] - m[0], p[1] - m[1]) > 3.0 and \
                    all(math.hypot(p[0] - c[0], p[1] - c[1]) > 2.0 for c in centres):
                centres.append(p)
        L.auto_place(ref, centres, pad_t)
        pending.remove(ref)
    return L


# ============================================================================ pre-routing
RF_CORRIDOR = (*in_core(72.6, 1.2), *in_core(83.4, 20.25))   # no F.Cu pour, no autorouting on F.Cu


def poly(L, net, w, pts, layer="F.Cu"):
    """Locked track polyline, board-relative points."""
    out = []
    for a, b_ in zip(pts, pts[1:]):
        out.append(L.b.track(layer, A(*S(*a)), A(*S(*b_)), w, net, locked=True))
    return out


# ---------------------------------------------------------------------------- FRDM copy
# RW612 periphery copied from the FRDM-RW612 V2 layout (NXP design files: XY.xlsx + BOM).
# The FRDM's offsets from the RW612 centre (x east, y up, PADS frame) were turned a quarter
# turn, because here the RF chain leaves NORTHWARDS to the U.FL on the top bump instead of
# eastwards:  ours = (-frdm_y, -frdm_x).  The table below is in that board frame (mm from the
# U201 centre, y down); the FRDM ref and its original offset are in the comment.
#
# Spacing: KiCad's stock courtyards (0201: 1.49 x 0.79, 0402: 1.91 x 1.01, SKY13323 1.69 x
# 1.89) are larger than the FRDM's, so the chain keeps the FRDM's x positions and order but is
# stretched along the line by ~0.5 mm per part, enough for a courtyard-clean DRC.
# Only top-side parts are copied (the FRDM's four bottom-side 0201 decaps and 0201 ISENSE
# resistor under the BGA are not: single-side assembly). The antenna section is adapted:
# the FRDM has a second antenna switch (U16) and a PCB antenna there; this board has the
# series match C414, three DNP shunt pads and the U.FL.
CORE_REL = {   # ours: (x, y)                FRDM ref, FRDM (dx, dy)   function
    "C401": (-4.82, -5.50),    # C51  (5.50, 4.82)    0.3p shunt, 5G SOC side
    "L401": (-4.59, -6.70),    # L4   (6.44, 4.59)    1.6nH series
    "C402": (-4.82, -7.90),    # C52  (7.37, 4.82)    0.3p shunt, 5G filter side
    "C403": (-0.70, -5.40),    # C67  (5.40, 0.43)    NL shunt, 2.4G SOC side (GND pad clear of the R9 stub)
    "C404": (-0.20, -6.60),    # C69  (6.32, 0.20)    10p series
    "C405": (-0.42, -7.80),    # C70  (7.22, 0.42)    NL shunt
    "C406": (0.03, -9.00),     # C74  (7.95, -0.03)   10p series -> switch OUT1
    "C407": (3.44, -5.39),     # C85  (5.39, -3.44)   1.6p shunt, BLE SOC side
    "L402": (3.21, -6.59),     # L7   (6.32, -3.21)   3.3nH series
    "C408": (3.44, -7.79),     # C86  (7.22, -3.44)   1.6p shunt
    "C409": (2.98, -8.99),     # C87  (7.95, -2.98)   10p series -> switch OUT2
    "U401": (1.57, -10.75),    # U7   (9.23, -1.57)   SKY13323, OUT pins south, IN north
    "C410": (-0.05, -10.95),   # C75  (9.50, -0.19)   100p on VCTL1 (RF_CTL0), west of U401
    "C411": (3.20, -10.95),    # C88  (9.49, -2.90)   100p on VCTL2 (RF_CTL1), east of U401
    "C412": (1.57, -12.50),    # C65  (10.77, -1.57)  10p series, switch -> diplexer LB
    "FL401": (-2.00, -13.60),  # DP1  (12.52, 4.10)   diplexer; HB/LB pads south, COM north
    "C413": (-2.32, -15.30),   # C134 (16.92, 2.39)   DNP shunt on ANT_COM, pad 1 on the x -2.0 leg, body west
    "C414": (-2.00, -16.50),   # C56  (17.15, 1.49)   5.6p series match
    "L403": (-1.30, -16.68),   # L5   (16.92, -1.04)  DNP shunt on ANT_FEED, pad 1 on the y -17.0 leg, body south
    "C415": (-0.40, -17.32),   # C135 (16.92, 0.56)   DNP shunt on ANT_FEED, pad 1 on the y -17.0 leg, body north
    "Y201": (-7.52, 1.37),     # Y2   (-1.37, 7.52)   40 MHz, pads 1/3 towards H15/G15
    "R201": (-7.63, -2.45),    # R90  (1.71, 7.63)    2.0 ohm AVDD18 filter (spaced 1.15 for 0402 courtyards)
    "C232": (-7.63, -1.30),    # C36  (0.78, 7.63)    2.2u on AVDD18_J15
    "C233": (-7.63, -3.50),    # --                   100n on AVDD18_J15
    "L201": (-4.59, 6.84),     # L3   (-6.84, 4.59)   1.0uH buck (BUCK18)
    "L202": (-0.16, 6.78),     # L6   (-6.78, 0.16)   1.0uH buck (BUCK11)
    "C216": (-5.45, 9.85),     # C41  (-9.67, 5.45)   22u, +1V8 output
    "C234": (0.25, 9.80),      # C72  (-8.89, -0.25)  22u, VCORE output
    "C201": (-2.93, 9.10),     # C58  (-8.89, 2.93)   22u, VBAT/+3V3
    "C204": (-1.85, -7.37),    # C63  (7.37, 1.85)    10u VPA (R15 side), between 5G and 2.4G lines
    "C206": (1.64, -6.29),     # C81  (6.29, -1.64)   10u VPA (R8 side), between 2.4G and BLE lines
    "C205": (-5.88, -4.42),    # C50  (4.42, 5.88)    100p VPA (R15 side)
    "C207": (1.00, -5.35),     # C73  (5.44, -0.84)   100p VPA (R8 side) (+0.16/+0.09: courtyards)
    "Y202": (4.31, 10.69),     # Y3   (-10.69, -4.31) 32.768 kHz
    "R202": (-6.90, 5.20),     # R106 (bottom side on the FRDM) 6.04k ISENSE, top side here
}
# orientation: fixed for the asymmetric parts, a pair of candidates for the 2-pad parts
# (shunts ACROSS the line, series parts ALONG it, as on the FRDM); orient_by_nets picks
# the member of the pair whose signal pad is nearest its partner pad
ROT_FIXED = {"U401": 90, "FL401": 180, "Y201": 270, "R201": 0, "C232": 180, "C233": 180,
             "C413": 180, "L403": 270, "C415": 90, "C403": 180, "C405": 180, "R202": 0}
# which way a track leaves each RF part's signal pad: along the chain (y) for the parts that
# sit on the north-running line, sideways (x) for the two shunts on the horizontal antenna
# leg and for C412 (its diplexer pad is west of it)
RF_EXIT = {"C412": "x", "L403": "x", "C415": "x"}
# (ref, pad) -> via offset from that GND pad, mm (board frame, y down)
# (C401/C402: the auto-placed +1V8 decaps sit west of them, so their vias go into the gap
#  between the two shunt columns at x -5.40)
RF_GND_VIAS = {("C401", "2"): (-0.26, -0.8), ("C402", "2"): (-0.26, 0.8), ("C403", "2"): (-0.55, 0.0),
               ("L403", "2"): (0.0, 0.55), ("U401", "2"): (0.0, 0.75)}
ROT_ACROSS = {"C401", "C402", "C407", "C408", "C410", "C411", "C205", "C207", "C206",
              "C201"}                            # candidates (0, 180): horizontal
ROT_ALONG = {"L401", "C404", "C406", "L402", "C409", "C412", "C414", "C204",
             "L201", "L202", "C216", "C234"}     # candidates (90, 270): vertical
RF_CHAIN_PARTS = ["U201", "C401", "L401", "C402", "C403", "C404", "C405", "C406", "C407", "L402",
                  "C408", "C409", "U401", "C412", "FL401", "C413", "C414", "C415", "L403", "J401"]


def place_core_frdm(L):
    with shift(CORE):
        for ref, (x, y) in CORE_REL.items():
            rot = ROT_FIXED.get(ref, 90 if ref in ROT_ALONG else 0)
            L.P(ref, 78.0 + x, 24.0 + y, rot)
    cand = {}
    for ref in CORE_REL:
        if ref in ROT_FIXED:
            continue
        cand[ref] = (90, 270) if ref in ROT_ALONG else (0, 180)
    orient_by_nets(L, cand)


def orient_by_nets(L, cand, passes=2, hysteresis=0.05):
    """Turn each part (cand: ref -> allowed rotations) so that its signal pads are nearest
    the pads they connect to. The first candidate is kept unless another is better by more
    than `hysteresis` mm."""
    refs = list(cand)
    group = set(CORE_REL) | {"U201", "J401"}

    def cost_of(fp, ref):
        cost = 0.0
        for p in fp.pads:
            n = fp.pad_net.get(p.num)
            if not n or n in ("GND", "+3V3"):
                continue
            px, py = fp.pad_xy(p)
            d = None
            for r2, p2 in L.nets.get(n, []):
                if r2 == ref or r2 not in group:
                    continue
                f2 = L.fp(r2)
                if not f2.placed:
                    continue
                qx, qy = f2.pad_xy(f2.pads_by_num(p2)[0])
                dd = math.hypot(px - qx, py - qy)
                d = dd if d is None else min(d, dd)
            if d is not None:
                cost += d
        return cost

    for _ in range(passes):
        for ref in refs:
            fp = L.fp(ref)
            x, y, rot0 = fp.x, fp.y, fp.rot
            costs = {}
            for rot in cand[ref]:
                fp.place(x, y, rot)
                costs[rot] = cost_of(fp, ref)
            if rot0 not in costs:
                rot0 = cand[ref][0]
            best = min(costs, key=costs.get)
            rot = best if costs[best] < costs[rot0] - hysteresis else rot0
            fp.place(x, y, rot)


def jog(a, b, exit=None, e0=0.6):
    """Polyline from a to b: straight along the longer axis, then one 45-degree segment.
    With exit="x"/"y" the first segment leaves a along that axis (at least e0 mm when it is
    the shorter one), e.g. perpendicular to a BGA edge; the rest is diagonal + straight."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) < 0.02 or abs(dy) < 0.02:
        return [a, b]
    if exit == "y" and abs(dy) < abs(dx):
        e = min(e0, abs(dy) - 0.05)
        m1 = (a[0], a[1] + math.copysign(e, dy))
        d = abs(dy) - e
        m2 = (m1[0] + math.copysign(d, dx), b[1])
        return [a, m1, m2, b]
    if exit == "x" and abs(dx) < abs(dy):
        e = min(e0, abs(dx) - 0.05)
        m1 = (a[0] + math.copysign(e, dx), a[1])
        d = abs(dx) - e
        m2 = (b[0], m1[1] + math.copysign(d, dy))
        return [a, m1, m2, b]
    if abs(dy) >= abs(dx):
        m = (a[0], a[1] + math.copysign(abs(dy) - abs(dx), dy))
    else:
        m = (a[0] + math.copysign(abs(dx) - abs(dy), dx), a[1])
    return [a, m, b]


def ball_exit(L, name):
    """Axis along which a ball on the edge of the array should leave it."""
    x, y = L.ball(name)
    u = L.fp("U201")
    return "x" if abs(abs(x - u.x) - 3.5) < 0.01 else "y"


def _split(pts, d):
    """(first d mm of the polyline, the rest)."""
    out, rest = [pts[0]], None
    for p, q in zip(pts, pts[1:]):
        seg = math.hypot(q[0] - p[0], q[1] - p[1])
        if d >= seg - 1e-9:
            out.append(q)
            d -= seg
            continue
        t = d / seg
        m = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
        out.append(m)
        rest = [m, q] + list(pts[pts.index(q) + 1:])
        return out, rest
    return out, None


def link(L, net, w, a, b, layer="F.Cu", neck_a=None, neck_b=None, obstacle=False, exit=None,
         exit_b=None):
    """Locked F.Cu polyline between two absolute points, optionally necked down at either
    end (width, length). `exit`/`exit_b`: axis along which the track leaves a / arrives at b
    (the a-side rule wins when both are given). Returns the track dicts."""
    if exit is None and exit_b is not None:
        pts = list(reversed(jog(b, a, exit_b)))
    else:
        pts = jog(a, b, exit)
    parts = []
    if neck_a:
        first, rest = _split(pts, neck_a[1])
        parts.append((first, neck_a[0]))
        pts = rest
    if pts and neck_b:
        rev = list(reversed(pts))
        first, rest = _split(rev, neck_b[1])
        if rest:
            pts = list(reversed(rest))
            parts.append((pts, w))
        else:
            pts = None
        parts.append((list(reversed(first)), neck_b[0]))
    elif pts:
        parts.append((pts, w))
    out = []
    for poly_, ww in parts:
        for p, q in zip(poly_, poly_[1:]):
            if math.hypot(q[0] - p[0], q[1] - p[1]) < 1e-6:
                continue
            t = L.b.track(layer, p, q, ww, net, locked=True)
            out.append(t)
            if obstacle and layer == "F.Cu":
                L.add_obstacle(t["x1"], t["y1"], t["x2"], t["y2"], ww + 0.1)
    return out


def rf_route(L):
    """50 ohm microstrip (RF_W over the In1 GND plane) through the RF chain, built from the
    pad positions: for every RF net the pads are ordered from the BGA outwards (south to
    north) and joined pairwise with straight + 45-degree segments. Necks: 0.2 mm at the
    BGA balls, 0.18 mm at the SKY13323 pins, 0.3 mm at the diplexer pads."""
    NECK = {"U201": (0.2, 0.45), "U401": (0.18, 0.4), "FL401": (0.3, 0.5)}
    # the DNP shunt pads are chain members too: the line runs through their signal pad
    for net in sorted(RF_NETS):
        pads = []
        for ref in RF_CHAIN_PARTS:
            fp = L.fp(ref)
            for p in fp.pads:
                if fp.pad_net.get(p.num) == net:
                    pads.append((fp.pad_xy(p), ref, p.num))
        pads.sort(key=lambda t: (-t[0][1], t[0][0]))      # south -> north
        def ex(ref, pad):
            return ball_exit(L, pad) if ref == "U201" else RF_EXIT.get(ref, "y")
        for (a, ra, pa), (b, rb, pb) in zip(pads, pads[1:]):
            link(L, net, RF_W, a, b, neck_a=NECK.get(ra), neck_b=NECK.get(rb),
                 exit=ex(ra, pa), exit_b=ex(rb, pb))
    # GND returns of the RF shunt caps and the switch, inside the no-pour corridor: the
    # plane fan-out finds no site for them between the lines, so the via goes on the
    # outer side of the GND pad, 0.55 mm out, with a short stub (plane_fanout then reuses it)
    for (ref, num), (dx, dy) in RF_GND_VIAS.items():
        fp = L.fp(ref)
        p = fp.pads_by_num(num)[0]
        px, py = fp.pad_xy(p)
        vx, vy = px + dx, py + dy
        L.b.track("F.Cu", (px, py), (vx, vy), 0.2 if ref != "U401" else 0.15, "GND", locked=True)
        L.b.via(vx, vy, 0.35, 0.2, "GND", locked=True)
    # the SKY13323 exposed pad (0.3 x 0.7) is 0.15 mm from its GND pin 2: join them
    u = L.fp("U401")
    L.b.track("F.Cu", u.pad_xy(u.pads_by_num("7")[0]), u.pad_xy(u.pads_by_num("2")[0]), 0.15, "GND",
              locked=True)
    # RF switch control: 100p bypass cap -> switch pin on top, via next to the cap for the
    # autorouter (the balls N3/P5 are inner-ring and reach it through their fan-out)
    for cref, net in (("C410", "/rf/RF_CTL0"), ("C411", "/rf/RF_CTL1")):
        c = L.fp(cref)
        u = L.fp("U401")
        cp = next(p for p in c.pads if c.pad_net.get(p.num) == net)
        up = next(p for p in u.pads if u.pad_net.get(p.num) == net)
        a, b = c.pad_xy(cp), u.pad_xy(up)
        link(L, net, 0.15, a, b)
        # via 0.55 mm from the cap pad, away from the switch
        vx = a[0] + (0.55 if a[0] < b[0] - 0.1 else -0.55 if a[0] > b[0] + 0.1 else 0.0)
        vy = a[1] + (0.0 if vx != a[0] else (0.55 if a[1] > b[1] else -0.55))
        L.b.track("F.Cu", a, (vx, vy), 0.15, net, locked=True)
        L.b.via(vx, vy, 0.4, 0.2, net, locked=True)


def prerouting(L, log=print):
    b = L.b
    rf_route(L)
    cop = fanout.Copper(b, b.outline)
    os.makedirs(BUILD, exist_ok=True)
    _, _, used, pos = fanout.bga_fanout(b, cop, "U201", skip_nets=RF_NETS, log=log, via=BGA_VIA,
                                        cache_path=os.path.join(BUILD, "fanout_cache.json"))
    # escape of every dogbone via to 1.5 mm outside the ball array, on B.Cu / In2 / In5
    u = L.fp("U201")
    dest = {}
    for n in set(used.values()):
        pts = [L.fp(r).pad_xy(L.fp(r).pads_by_num(pn)[0]) for r, pn in L.nets.get(n, []) if r != "U201"]
        if pts:
            dest[n] = (sum(x for x, y in pts) / len(pts), sum(y for x, y in pts) / len(pts))
    # the exact escape solve takes minutes: cache it, keyed on its inputs
    import hashlib
    import json as _json
    def side(d):         # the escape only uses the destination to pick a side
        dx, dy = d[0] - u.x, d[1] - u.y
        return ("E" if dx > 0 else "W") if abs(dx) >= abs(dy) else ("S" if dy > 0 else "N")
    sig = hashlib.sha1(_json.dumps([sorted((list(k), v) for k, v in used.items()),
                                    sorted((n, side(d)) for n, d in dest.items()), ESCAPE_ARGS,
                                    list(ESCAPE_LAYERS), list(BGA_VIA)],
                                   sort_keys=True).encode()).hexdigest()
    cache = os.path.join(BUILD, "escape_cache.json")
    c = _json.load(open(cache)) if os.path.exists(cache) else {}
    if c.get("sig") == sig:
        trk, evias, L.escape_skipped = c["tracks"], c["vias"], c["skipped"]
        log(f"  escape: cached solution ({len(L.escape_skipped)} left to the autorouter)")
    else:
        trk, evias, L.escape_skipped = escape.solve(b, cop, pos, used, dest, (u.x, u.y), log=log,
                                                    inner_layers=ESCAPE_LAYERS, exit_via=BGA_VIA,
                                                    **ESCAPE_ARGS)
        os.makedirs(BUILD, exist_ok=True)
        _json.dump(dict(sig=sig, tracks=trk, vias=evias, skipped=[[list(v), n] for v, n in
                                                                   L.escape_skipped]),
                   open(cache, "w"))
    for t in trk:
        # with 8 layers every escape layer (B.Cu, In2, In5) is routable, so the escapes all
        # go to the autorouter as ordinary (movable) wiring: a warm start it may push or
        # re-route. On 4 layers the In2 ones had to stay fixed, since it did not route In2.
        t = dict(t, locked=(ESCAPE_LOCKED or
                            (ESCAPE_LOCK_INNER and t["layer"] != "B.Cu")))
        b.tracks.append(t)
        cop.add_track(t)
    for v in evias:
        b.vias.append(v)
        cop.add_via(v)
    # keep the ring around the BGA free for escape routing: plane vias of the
    # decoupling caps go on the far side of the caps
    bx = A(*in_core(74.5 - 2.0, 20.5 - 0.6)) + A(*in_core(81.5 + 2.0, 27.5 + 2.0))
    # keep radial corridors open beyond each escape end (through the decoupling ring).
    # Counted per layer, so an end on B.Cu and one on In2 at the same point stay distinct.
    corr = []
    ends = {}
    for t in trk:
        for x, y in ((t["x1"], t["y1"]), (t["x2"], t["y2"])):
            k = (t["layer"], round(x, 3), round(y, 3))
            ends[k] = ends.get(k, 0) + 1
    seen = set()
    for (_layer, x, y), cnt in ends.items():
        dx, dy = x - u.x, y - u.y
        if cnt != 1 or max(abs(dx), abs(dy)) < 4.9:
            continue                         # only track ends on the region boundary
        if (round(x, 3), round(y, 3)) in seen:
            continue                         # one corridor per point, whatever the layer
        seen.add((round(x, 3), round(y, 3)))
        if abs(dx) >= abs(dy):
            corr.append((x, y, x + 4.0 * (1 if dx > 0 else -1), y, 0.55, 3.0))
        else:
            corr.append((x, y, x, y + 4.0 * (1 if dy > 0 else -1), 0.55, 3.0))
    failed = fanout.plane_fanout(b, cop, skip_refs=("U201",), log=log, avoid=[bx + (1.5,)], avoid_segs=corr)
    if HOOKUP:
        hookup(L, cop, log=log)
    L.cop = cop
    return failed


# Pre-routing the core-supply islands looked attractive, but the locked top-layer links
# between the decoupling caps fence in the BGA perimeter: Freerouting left ~85 connections
# open with them against ~30 without. Off; the finishing router closes what is left.
HOOKUP = False
HOOKUP_NETS = {"+1V8": (0.25, 0.15, 0.127), "VCORE": (0.25, 0.15, 0.127),
               "/mcu_core/AVDD18_J15": (0.2, 0.15, 0.127)}


def hookup(L, cop, log=print, reach=10.0):
    """Join the copper islands of the RW612 core supplies near the BGA (ball groups, stubs,
    decoupling caps, inductor outputs) with short, locked maze routes, nearest pair first.
    These are the connections a person routes together with the fan-out; left to the
    autorouter they get boxed in by the escape wiring."""
    import finish_router as FR
    b = L.b
    u = L.fp("U201")
    r = FR.Router(L, list(b.tracks), list(b.vias), (OX, OY, OX + W, OY + H))
    # top layer only: B.Cu around the BGA belongs to the escape wiring
    r.add_keepout("B.Cu", Shape("box", (u.x - reach - 3, u.y - reach - 3, u.x + reach + 3, u.y + reach + 3),
                                None, "B.Cu"))
    # keep a straight top-layer exit open for every outer-ring signal ball that has no
    # escape yet (the autorouter takes those out on F.Cu)
    comps0 = FR.components(r.items)
    single = set()
    for n, cc in comps0.items():
        for c in cc.values():
            if len(c) == 1 and r.items[c[0]]["kind"] == "pad":
                single.add(r.items[c[0]]["ref"])
    n_exit = 0
    for p in u.pads:
        net = u.pad_net.get(p.num)
        if not net or net in HOOKUP_NETS or net in PLANE_NETS or ("U201", p.num) not in single:
            continue
        x, y = u.pad_xy(p)
        bxr, byr = x - OX - CORE[0], y - OY - CORE[1]      # old-layout coordinates
        d = None
        if abs(byr - 27.5) < 0.01:
            d = (0, 1)
        elif abs(byr - 20.5) < 0.01:
            d = (0, -1)
        elif abs(bxr - 81.5) < 0.01:
            d = (1, 0)
        elif abs(bxr - 74.5) < 0.01:
            d = (-1, 0)
        if d:
            r.add_keepout("F.Cu", Shape("seg", (x, y, x + 3.0 * d[0], y + 3.0 * d[1], 0.3), None, "F.Cu"))
            n_exit += 1
    log(f"  hookup: {n_exit} outer-ring ball exits kept open")

    def centre(comp):
        bbs = [FR.item_bbox(r.items[k]) for k in comp]
        return (min(q[0] for q in bbs) + max(q[2] for q in bbs)) / 2, \
               (min(q[1] for q in bbs) + max(q[3] for q in bbs)) / 2

    def gap(ca, cb):
        best = 1e9
        for ka in ca:
            sa = Shape(*r.items[ka]["shape"], None, "x")
            for kb in cb:
                best = min(best, distance(sa, Shape(*r.items[kb]["shape"], None, "x")))
        return best
    n_t = n_v = 0
    for net, widths in HOOKUP_NETS.items():
        dead = set()
        while True:
            cs = list(FR.components(r.items).get(net, {}).values())
            near = [c for c in cs if max(abs(centre(c)[0] - u.x), abs(centre(c)[1] - u.y)) <= reach]
            if len(near) < 2:
                break
            pairs = []
            for i, ca in enumerate(near):
                key = tuple(sorted(ca))
                if key in dead:
                    continue
                others = [c for j, c in enumerate(near) if j != i]
                pairs.append((min(gap(ca, cb) for cb in others), i, key))
            if not pairs:
                break
            pairs.sort()
            d, i, key = pairs[0]
            ca = near[i]
            cb = [k for j, c in enumerate(near) if j != i for k in c]
            res = None
            for w in widths:
                res = r.checked_route(net, ca, cb, w, via=(0.4, 0.2), via_cost=40, margins=(1.0, 2.0))
                if res is not None:
                    break
            if res is not None:
                length = sum(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) for t in res[0])
                if length > 1.8 * d + 1.5:          # a detour: leave it to the autorouter
                    res = None
            if res is None:
                dead.add(key)
                continue
            t_new, v_new = res
            for t in t_new:
                t["locked"] = True
            for v in v_new:
                v["locked"] = True
            r.add(t_new, v_new)
            for t in t_new:
                cop.add_track(t)
            for v in v_new:
                cop.add_via(v)
            n_t += len(t_new)
            n_v += len(v_new)
        left = [c for c in FR.components(r.items).get(net, {}).values()
                if max(abs(centre(c)[0] - u.x), abs(centre(c)[1] - u.y)) <= reach]
        log(f"  hookup {net}: {len(left)} island(s) left near the BGA")
    b.tracks = list(b.tracks) + [t for t in r.new_tracks]
    b.vias = list(b.vias) + [v for v in r.new_vias]
    log(f"  hookup: {n_t} tracks, {n_v} vias")


def add_zones(L, signal_pours=True):
    """In1 = GND plane, In2 = +3V3 plane; optional GND pours on the outer layers (left out
    of the DSN handed to the autorouter, which would treat them as solid copper)."""
    b = L.b
    b.zones = [z for z in b.zones if False]
    pts = b.outline
    for ln in PLANE_NETS["GND"]:
        b.zones.append(dict(net="GND", layers=[ln], pts=pts, priority=0, clearance=0.2, min_w=0.2,
                            name=f"GND plane {ln.split(chr(46))[0]}"))
    for ln in PLANE_NETS["+3V3"]:
        b.zones.append(dict(net="+3V3", layers=[ln], pts=pts, priority=0, clearance=0.2, min_w=0.2,
                            name=f"+3V3 plane {ln.split(chr(46))[0]}"))
    if signal_pours:
        b.zones.append(dict(net="GND", layers=["F.Cu"], pts=pts, priority=0, clearance=0.2, min_w=0.2,
                            name="GND top"))
        b.zones.append(dict(net="GND", layers=["B.Cu"], pts=pts, priority=0, clearance=0.2, min_w=0.2,
                            name="GND bottom"))
    x0, y0, x1, y1 = RF_CORRIDOR
    b.zones.append(dict(keepout=dict(tracks="allowed", vias="allowed", pads="allowed",
                                     copperpour="not_allowed", footprints="allowed"),
                        layers=["F.Cu"], pts=[A(x0, y0), A(x1, y0), A(x1, y1), A(x0, y1)],
                        name="RF microstrip: no top pour"))


def build_from(board_path):
    """The layout model with the footprint positions taken from an existing board file, so
    the post-routing tools (finishing router, stitching) stay valid when the placement code
    has changed since that board was generated."""
    from sexp import parse, find, find_all
    doc = parse(open(board_path).read())
    pos = {}
    for node in find_all(doc, "footprint"):
        ref = None
        for p in find_all(node, "property"):
            if str(p[1]) == "Reference":
                ref = str(p[2])
        at = find(node, "at")
        if ref is None or at is None:
            continue
        pos[ref] = (float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0)
    L = build(given=pos)
    moved = 0
    for ref, (x, y, rot) in pos.items():
        if ref not in L.b.fps:
            continue
        fp = L.b.fps[ref]
        if abs(fp.x - x) > 1e-4 or abs(fp.y - y) > 1e-4 or abs((fp.rot - rot) % 360) > 1e-3:
            fp.place(x, y, rot)
            moved += 1
    if moved:
        print(f"build_from: {moved} footprints re-placed from {os.path.basename(board_path)}")
    return L


def write_pro(path):
    import json
    src = os.path.join(HERE, "steering_wheel.kicad_pro")
    pro = json.load(open(src))
    board_rules.apply(pro)
    pro["meta"]["filename"] = os.path.basename(path)
    with open(path, "w") as fh:
        json.dump(pro, fh, indent=2)
        fh.write("\n")


def save(L, name):
    os.makedirs(BUILD, exist_ok=True)
    path = os.path.join(BUILD, name + ".kicad_pcb")
    L.b.write(path, stackup_jlc08161h_7628())
    write_pro(os.path.join(BUILD, name + ".kicad_pro"))
    return path


if __name__ == "__main__" and "place" in sys.argv[1:]:
    # placement only: footprints, outline, holes, the locked pre-placed power/RF/BGA-edge
    # copper that belongs to the floorplan, silkscreen and plane zones
    L = build()
    silk.place_references(L.b)
    add_zones(L)
    print("placed:", save(L, "placed"))
elif __name__ == "__main__":
    L = build()
    save(L, "placed")
    prerouting(L)
    silk.place_references(L.b)
    add_zones(L, signal_pours=False)
    save(L, "prerouted_dsn")
    add_zones(L)
    save(L, "prerouted")
    print("tracks", len(L.b.tracks), "vias", len(L.b.vias))
