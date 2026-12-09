"""Write the project schematic from design.py: a root sheet plus one hierarchical sheet per design block.

Each sheet is drawn as a circuit, not as a labelled netlist (redrawn 2026-11-20 after an external review could not
follow the label-only version). sch_layout.py lists the functional groups of every sheet; within a group:

- an "anchor" (IC, transistor, connector) is drawn as its symbol. The two-pin parts on a pin's net are wired to that
  pin: the pin's wire fans out to a horizontal line, shunt parts hang from the line (down to GND, up to a rail) and
  series parts sit in it. The line ends in a global label when the net goes on to another group or sheet;
- two-pin parts that reach no anchor pin form their own wired chain, which starts at a global label;
- parts between two rails (decoupling) stand in a row with a power symbol at each end;
- GND, +3V3, +5V and VBAT use power symbols. Every other net that leaves a group carries a global label.

Pin positions come from the real library symbols. The result is checked by ERC and by a node-for-node netlist
comparison with design.py (verify_sch.py), so a wire or label that misses its pin cannot go unnoticed. Symbol and
sheet UUIDs depend only on the reference and the sheet file name, so redrawing does not break the link to the board.
"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KICAD_SYM, LIB, LIBNAME, PROJECT, SCH, Str, dump_sexp, fmt, parse_sexp, q, textw, uid  # noqa: E402
import design  # noqa: E402
import sch_layout  # noqa: E402

G = 2.54
H = 1.27
DATE = "2026-12-08"
REV = "A"
BOARD = "Electraton VCU base board for the i.MX 93 EVK system-on-module"
ROOT_UUID = uid("root-sheet")
_lib_cache = {}


def lib_tree(lib):
    if lib not in _lib_cache:
        path = os.path.join(LIB, LIBNAME + ".kicad_sym") if lib == LIBNAME else os.path.join(KICAD_SYM, lib + ".kicad_sym")
        with open(path) as f:
            tree = parse_sexp(f.read())
        _lib_cache[lib] = {s[1]: s for s in tree if isinstance(s, list) and s[0] == "symbol"}
    return _lib_cache[lib]


_flat_cache = {}


def flatten(lib_id):
    """Return the symbol as it must appear in the schematic's lib_symbols (derived symbols merged)."""
    if lib_id in _flat_cache:
        return _flat_cache[lib_id]
    lib, name = lib_id.split(":")
    syms = lib_tree(lib)
    node = syms[name]
    ext = [x for x in node if isinstance(x, list) and x[0] == "extends"]
    if ext:
        parent = flatten(f"{lib}:{ext[0][1]}")
        parent_name = ext[0][1]
        child_props = {x[1]: x for x in node if isinstance(x, list) and x[0] == "property"}
        out = [node[0], Str(lib_id)]
        for x in parent[2:]:
            if isinstance(x, list) and x[0] == "property" and x[1] in child_props:
                out.append(child_props.pop(x[1]))
            elif isinstance(x, list) and x[0] == "symbol":
                sub = list(x)
                sub[1] = Str(str(x[1]).replace(parent_name.split(":")[-1], name, 1))
                out.append(sub)
            else:
                out.append(x)
        out[2:2] = list(child_props.values())
        for x in node:
            if isinstance(x, list) and x[0] in ("pin_names", "pin_numbers") and not any(
                    isinstance(y, list) and y[0] == x[0] for y in out):
                out.insert(2, x)
    else:
        out = list(node)
        out[1] = Str(lib_id)
    _flat_cache[lib_id] = out
    return out


def sym_pins(flat):
    """{number: (x, y, angle, etype)} for body style 1 of a flattened symbol."""
    pins = {}

    def walk(n, unit_ok):
        for x in n:
            if not isinstance(x, list):
                continue
            if x[0] == "symbol":
                parts = str(x[1]).rsplit("_", 2)
                ok = len(parts) == 3 and parts[2] in ("0", "1") and parts[1] in ("0", "1")
                walk(x, ok)
            elif x[0] == "pin" and unit_ok:
                at = next(y for y in x if isinstance(y, list) and y[0] == "at")
                num = next(y for y in x if isinstance(y, list) and y[0] == "number")[1]
                pins[str(num)] = (float(at[1]), float(at[2]), int(float(at[3])), x[1])
    walk(flat, False)
    return pins


def xform(px, py, rot):
    """Symbol coords (y up) -> schematic offset (y down), rotated CCW by rot degrees."""
    x, y = px, -py
    t = math.radians(rot)
    return (round(x * math.cos(t) + y * math.sin(t), 4), round(-x * math.sin(t) + y * math.cos(t), 4))


def outward(angle, rot):
    """Unit vector (schematic coords) pointing away from the body for a pin of this angle."""
    a = math.radians(angle + 180 + rot)
    return (round(math.cos(a)), round(-math.sin(a)))


def sym_box(flat):
    """(x1, y1, x2, y2) of the graphics of a flattened symbol (unit 1, body style 1), in symbol coordinates (y up).
    Pins are not included; a symbol without graphics gets the box of its pin positions."""
    pts, pins = [], []

    def walk(n, ok):
        for x in n:
            if not isinstance(x, list):
                continue
            if x[0] == "symbol":
                parts = str(x[1]).rsplit("_", 2)
                walk(x, len(parts) == 3 and parts[2] in ("0", "1") and parts[1] in ("0", "1"))
            elif not ok:
                continue
            elif x[0] == "pin":
                at = next(y for y in x if isinstance(y, list) and y[0] == "at")
                pins.append((float(at[1]), float(at[2])))
            elif x[0] == "circle":
                c = next(y for y in x if isinstance(y, list) and y[0] == "center")
                r = float(next(y for y in x if isinstance(y, list) and y[0] == "radius")[1])
                pts.extend([(float(c[1]) - r, float(c[2]) - r), (float(c[1]) + r, float(c[2]) + r)])
            elif x[0] in ("rectangle", "polyline", "arc", "bezier"):
                for y in x:
                    if isinstance(y, list) and y[0] in ("start", "mid", "end"):
                        pts.append((float(y[1]), float(y[2])))
                    elif isinstance(y, list) and y[0] == "pts":
                        pts.extend((float(z[1]), float(z[2])) for z in y[1:] if isinstance(z, list) and z[0] == "xy")
    walk(flat, False)
    pts = pts or pins
    return (min(a for a, b in pts), min(b for a, b in pts), max(a for a, b in pts), max(b for a, b in pts))


def label_len(text):
    """Length of a global label's box (measured on KiCad's plot: the text plus 1.6 to 1.9 mm)."""
    return textw(text) + 2.0


def tw(text):
    """Width of a 1.27 mm text as KiCad draws it."""
    return textw(text)


def snap(v, g=H):
    return round(round(v / g) * g, 4)


def snapu(v, g=H):
    return round(math.ceil(v / g - 1e-6) * g, 4)


# --------------------------------------------------------------------------- emitters
PWR = [0]                                       # power-symbol numbering shared by all sheets (#PWR / #FLG unique)
# The net of a power symbol is its value, so a rail without a library symbol borrows the drawing of a similar one.
PWR_SYM = {"GND": "power:GND", "GND_ISO": "power:GND2", "VED_GND": "power:GNDA", "BMS_COM": "power:GNDD", "+3V3": "power:+3V3", "+1V8": "power:+1V8", "+5V": "power:+5V",
           "+5V2_SOM": "power:+5V", "+12V_PROT": "power:+12V", "+3V3_M2": "power:+3V3", "+5V_ISO": "power:+5V"}
GNDS = {"GND", "GND_ISO", "VED_GND", "BMS_COM"}                       # drawn hanging down; every other rail stands up


class Sheet:
    def __init__(self, path="/" + ROOT_UUID):
        self.items = []
        self.lib_ids = {}
        self.path = path                       # instance path of the symbols placed on this sheet
        self.bb = [1e9, 1e9, -1e9, -1e9]       # bounding box of everything drawn
        self.wend = {}                         # point -> number of wire ends there
        self.terms = {}                        # point -> number of pins / labels there
        self.wires = set()

    def mark(self, x, y):
        b = self.bb
        b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)

    def term(self, x, y):
        k = (round(x, 3), round(y, 3))
        self.terms[k] = self.terms.get(k, 0) + 1
        self.mark(x, y)

    def symbol(self, lib_id, ref, value, x, y, rot, props, pins, dnp=False, in_bom=True, ref_at=None, val_at=None, hide_ref=False,
               field_rot=0, mirror=False, hide_value=False):
        if lib_id not in self.lib_ids:
            self.lib_ids[lib_id] = flatten(lib_id)
        u = uid("sym", ref)
        rx, ry = ref_at or (x, y - 5)
        vx, vy = val_at or (x, y + 5)
        out = [f'\t(symbol (lib_id {q(lib_id)}) (at {fmt(x)} {fmt(y)} {rot}){" (mirror y)" if mirror else ""} (unit 1) (exclude_from_sim no) '
               f'(in_bom {"yes" if in_bom else "no"}) (on_board yes) (dnp {"yes" if dnp else "no"}) (uuid {q(u)})',
               f'\t\t(property "Reference" {q(ref)} (at {fmt(rx)} {fmt(ry)} {field_rot}) (effects (font (size 1.27 1.27)){" (hide yes)" if hide_ref else ""}))',
               f'\t\t(property "Value" {q(value)} (at {fmt(vx)} {fmt(vy)} {field_rot}) (effects (font (size 1.27 1.27)){" (hide yes)" if hide_value else ""}))']
        for k, v in props.items():
            out.append(f'\t\t(property {q(k)} {q(v)} (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        for pn in pins:
            out.append(f'\t\t(pin {q(pn)} (uuid {q(uid("pin", ref, pn))}))')
        out.append(f'\t\t(instances (project {q(PROJECT)} (path {q(self.path)} (reference {q(ref)}) (unit 1))))')
        out.append("\t)")
        self.items.append("\n".join(out))
        if not hide_ref:
            self.mark(rx - tw(ref) / 2, ry - 1)
            self.mark(rx + tw(ref) / 2, ry + 1)
        if not hide_value:
            self.mark(vx - tw(value) / 2, vy - 1)
            self.mark(vx + tw(value) / 2, vy + 1)

    def wire(self, x1, y1, x2, y2):
        x1, y1, x2, y2 = round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)
        if (x1, y1) == (x2, y2):
            return
        key = tuple(sorted(((x1, y1), (x2, y2))))
        if key in self.wires:
            return
        self.wires.add(key)
        for p in key:
            k = (round(p[0], 3), round(p[1], 3))
            self.wend[k] = self.wend.get(k, 0) + 1
            self.mark(*p)
        self.items.append(f'\t(wire (pts (xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)})) (stroke (width 0) (type default)) '
                          f'(uuid {q(uid("w", self.path, x1, y1, x2, y2))}))')

    def glabel(self, text, x, y, d):
        ang = {(-1, 0): 180, (1, 0): 0, (0, -1): 90, (0, 1): 270}[d]
        just = "right" if ang in (180, 270) else "left"
        self.items.append(f'\t(global_label {q(text)} (shape passive) (at {fmt(x)} {fmt(y)} {ang}) (fields_autoplaced yes) '
                          f'(effects (font (size 1.27 1.27)) (justify {just})) (uuid {q(uid("gl", self.path, text, x, y))}))')
        self.term(x, y)
        n = label_len(text)
        self.mark(x + d[0] * n - abs(d[1]) * 1.6, y + d[1] * n - abs(d[0]) * 1.6)
        self.mark(x + d[0] * n + abs(d[1]) * 1.6, y + d[1] * n + abs(d[0]) * 1.6)

    def noconnect(self, x, y):
        self.items.append(f'\t(no_connect (at {fmt(x)} {fmt(y)}) (uuid {q(uid("nc", self.path, x, y))}))')
        self.mark(x, y)

    def power(self, net, x, y):
        """Power symbol for a rail: GND hangs down from (x, y), the others stand up from it."""
        PWR[0] += 1
        gnd = net in GNDS
        self.symbol(PWR_SYM[net], f"#PWR{PWR[0]:03d}", net, x, y, 0, {"Footprint": "", "Datasheet": ""}, ["1"], in_bom=False,
                    ref_at=(x, y), val_at=(x, y + 4.2 if gnd else y - 4.0), hide_ref=True)
        self.term(x, y)
        self.mark(x - 1.6, y + (2.6 if gnd else -2.6))
        self.mark(x + 1.6, y + (2.6 if gnd else -2.6))

    def flag(self, x, y):
        PWR[0] += 1
        self.symbol("power:PWR_FLAG", f"#FLG{PWR[0]:03d}", "PWR_FLAG", x, y, 0, {"Footprint": "", "Datasheet": ""}, ["1"],
                    in_bom=False, ref_at=(x, y), val_at=(x, y - 5), hide_ref=True)
        self.term(x, y)

    def text(self, t, x, y, size=1.27, bold=False):
        self.items.append(f'\t(text {q(t)} (exclude_from_sim no) (at {fmt(x)} {fmt(y)} 0) '
                          f'(effects (font (size {size} {size}){" (bold yes)" if bold else ""}) (justify left bottom)) '
                          f'(uuid {q(uid("t", self.path, t, x, y))}))')
        self.mark(x, y - size * 1.3)
        self.mark(x + textw(t, size) * (1.05 if bold else 1.0), y)

    def rect(self, x1, y1, x2, y2):
        self.items.append(f'\t(rectangle (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)}) '
                          f'(stroke (width 0.254) (type dash)) (fill (type none)) (uuid {q(uid("r", self.path, x1, y1))}))')
        self.mark(x1, y1)
        self.mark(x2, y2)

    def sheet_symbol(self, name, fname, x, y, w, h, page):
        u = uid("sheet", fname)
        self.items.append(f'''\t(sheet (at {fmt(x)} {fmt(y)}) (size {fmt(w)} {fmt(h)}) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)
\t\t(fields_autoplaced yes) (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000)) (uuid {q(u)})
\t\t(property "Sheetname" {q(name)} (at {fmt(x)} {fmt(y - 0.7)} 0) (effects (font (size 1.27 1.27)) (justify left bottom)))
\t\t(property "Sheetfile" {q(fname)} (at {fmt(x)} {fmt(y + h + 0.6)} 0) (effects (font (size 1.27 1.27)) (justify left top)))
\t\t(instances (project {q(PROJECT)} (path {q("/" + ROOT_UUID)} (page {q(str(page))}))))
\t)''')
        return u

    def write(self, path, paper, title, file_uuid=ROOT_UUID, root=True, about=""):
        for pt, n in sorted(self.wend.items()):         # a dot wherever three or more connections meet
            if n >= 3 or (n >= 2 and self.terms.get(pt)):
                self.items.append(f'\t(junction (at {fmt(pt[0])} {fmt(pt[1])}) (diameter 0) (color 0 0 0 0) '
                                  f'(uuid {q(uid("j", self.path, pt[0], pt[1]))}))')
        libs = "\n".join(dump_sexp(s, 2) for s in self.lib_ids.values())
        tail = '\t(sheet_instances (path "/" (page "1")))\n' if root else ""
        with open(path, "w") as f:
            f.write(f'''(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0")
\t(uuid {q(file_uuid)})
\t(paper {q(paper)})
\t(title_block (title {q(title)}) (date {q(DATE)}) (rev {q(REV)}) (company {q(BOARD)})
\t\t(comment 1 "Generated by gen/sch.py from gen/design.py and the block files - edit the generators, not this file")
\t\t(comment 2 {q(about)}))
\t(lib_symbols
{libs}
\t)
{chr(10).join(self.items)}
{tail}\t(embedded_fonts no)
)
''')


def measure(fn):
    """Bounding box of what fn(sheet, 0, 0) draws."""
    probe, saved = Sheet(), PWR[0]
    fn(probe, 0, 0)
    PWR[0] = saved
    return probe.bb


# --------------------------------------------------------------------------- parts
def geom(p, rot=0, mirror=False):
    """{pin: (x, y, outward direction, electrical type)} relative to the symbol origin."""
    pins = sym_pins(flatten(p.lib))
    assert set(pins) == set(p.pins), f"{p.ref}: symbol pins {sorted(pins)} vs design {sorted(p.pins)}"
    pts = {}
    for num, (px, py, ang, et) in pins.items():
        ox, oy = xform(px, py, rot)
        d = outward(ang, rot)
        if mirror:
            ox, d = -ox, (-d[0], d[1])
        pts[num] = (ox, oy, d, et)
    return pts


def body_box(p, rot=0, mirror=False):
    """(x1, y1, x2, y2) of the symbol's graphics relative to its origin, in schematic coordinates (y down)."""
    x1, y1, x2, y2 = sym_box(flatten(p.lib))
    c = [xform(x, y, rot) for x in (x1, x2) for y in (y1, y2)]
    xs = [-a if mirror else a for a, b in c]
    return (min(xs), min(b for a, b in c), max(xs), max(b for a, b in c))


def shown_value(p):
    return p.value + (" (DNP)" if p.dnp else "")


def side_off(p):
    """Distance from the pin line of a vertical two-pin part to the start of its reference and value texts."""
    return max(2.8, body_box(p, 0)[2] + 0.8, body_box(p, 180)[2] + 0.8)


def left_pad(p):
    """Distance a vertical two-pin part keeps to the start of its slot: wider for symbols with marks on the left and
    for parts that are not populated, whose red cross KiCad draws 1.3 mm wider than the body."""
    return max(G, snapu(max(-body_box(p, 0)[0], -body_box(p, 180)[0]) + (1.8 if p.dnp else 0.5), G))


def emit_part(sh, p, x, y, rot, ref_at, val_at, mirror=False, hide_value=False):
    props = {"Footprint": p.fp, "Datasheet": "", "MPN": p.mpn, "Manufacturer": p.mfr, "Spec": p.spec}
    flat = flatten(p.lib)
    # test points and mounting holes are copper features, not purchased parts
    # a library symbol marked "not in BOM" (a mounting hole) is still bought when it carries an order code (a standoff)
    lib_no = any(isinstance(t, list) and t[0] == "in_bom" and t[1] == "no" for t in flat)
    in_bom = p.in_bom and p.lib != "Connector:TestPoint" and (not lib_no or bool(p.lcsc))
    sh.symbol(p.lib, p.ref, shown_value(p), x, y, rot, props, list(p.pins), dnp=p.dnp, in_bom=in_bom, ref_at=ref_at,
              val_at=val_at, field_rot=90 if rot % 180 == 90 else 0, mirror=mirror, hide_value=hide_value)


def pin_on(p, net):
    return next(n for n, v in p.pins.items() if v == net)


def put2(sh, p, x, y, pin, d, below=False):
    """Draw a two-pin part with `pin` at (x, y) and its other pin in direction d. Returns the other pin's position.
    A horizontal part carries its reference and value above it, or under it with below=True."""
    other = next(n for n in p.pins if n != pin)
    for rot in (0, 90, 180, 270):
        pts = geom(p, rot)
        dx, dy = pts[other][0] - pts[pin][0], pts[other][1] - pts[pin][1]
        if (d[0] and abs(dy) < 1e-6 and dx * d[0] > 0) or (d[1] and abs(dx) < 1e-6 and dy * d[1] > 0):
            break
    else:
        raise AssertionError(f"{p.ref}: no rotation puts pin {other} in direction {d}")
    cx, cy = x - pts[pin][0], y - pts[pin][1]
    val = shown_value(p)
    bx1, by1, bx2, by2 = body_box(p, rot)
    if d[1]:                                   # vertical: reference and value to the right of the body
        off = side_off(p)
        ref_at, val_at = (cx + off + tw(p.ref) / 2, cy - 1.2), (cx + off + tw(val) / 2, cy + 1.2)
    else:                                      # horizontal: both on one line above (or under) it
        half = (tw(p.ref) + 1.2 + tw(val)) / 2
        ty = y + max(3.3, by2 + 1.5) if below else y + min(-3.3, by1 - 1.5)
        ref_at, val_at = (cx - half + tw(p.ref) / 2, ty), (cx + half - tw(val) / 2, ty)
    sh.mark(cx + bx1 - 0.5, cy + by1 - 0.3)
    sh.mark(cx + bx2 + 0.5, cy + by2 + 0.3)
    emit_part(sh, p, cx, cy, rot, ref_at, val_at)
    sh.term(x, y)
    sh.term(x + dx, y + dy)
    return (round(x + dx, 4), round(y + dy, 4))


def put1(sh, p, x, y):
    """Draw a one-pin part (test point, mounting hole) with its pin end at (x, y), body above."""
    pts = geom(p)
    (ox, oy, d, et), = pts.values()
    cx, cy = x - ox, y - oy
    tp = p.lib == "Connector:TestPoint"
    emit_part(sh, p, cx, cy, 0, (x + 2.6 + tw(p.ref) / 2, y - 4.4), (x + 2.6 + tw(p.value) / 2, y - 2.2), hide_value=tp)
    sh.term(x, y)
    sh.mark(x - 2.2, y - 6)


def is_anchor(p):
    return len(p.pins) >= 3 or re.match(r"JW?\d", p.ref) is not None


# --------------------------------------------------------------------------- net roles
GNDLIKE = set()
# Rails without a power symbol: parts between a signal and one of them hang upwards from the signal's wire.
SUPPLY = re.compile(r"\+\w+|VBUS\w*|VMEAS_3V3|\w*VDD\w*|\w+_VCC\w*|\w+_VREF")
FLOW_LIBS = {"Device:Fuse", "Device:Polyfuse", "Device:L", "Device:FerriteBead"}       # parts the power flows through: always drawn in line
NODEK = ("sig", "supply")
NETS = design.nets()


def kind(net, nodes=()):
    if net in nodes:
        return "sig"
    if net in GNDS:
        return "gnd"
    if net in GNDLIKE:
        return "gndlike"
    if net in PWR_SYM:
        return "pwr"
    return "supply" if SUPPLY.fullmatch(net) else "sig"


def terminate(sh, net, x, y, up):
    """End a hanging part: power symbol for a rail, otherwise a global label."""
    if net in GNDS and not up:
        sh.power(net, x, y)
    elif net in PWR_SYM and net not in GNDS and up:
        sh.power(net, x, y)
    else:
        sh.glabel(net, x, y, (0, -1) if up else (0, 1))


class Exit:
    """One net leaving an anchor: a pin, or a run of adjacent pins on the same net joined at their stub ends."""

    def __init__(self, net, d, run):
        self.net, self.d, self.run = net, d, run
        mid = run[len(run) // 2]
        self.pt = (mid[0], mid[1])
        self.npins = sum(len(e[3]) for e in run)


def anchor_exits(p, mirror):
    pts = geom(p, 0, mirror)
    bypos = {}
    for num, (ox, oy, d, et) in pts.items():
        bypos.setdefault((ox, oy), []).append(num)
    stubs, ncs = {}, []
    for (ox, oy), nums in bypos.items():
        nets = {p.pins[n] for n in nums}
        assert len(nets) == 1, f"{p.ref}: stacked pins {nums} on different nets"
        net, d = nets.pop(), pts[nums[0]][2]
        if net is None:
            if any(pts[n][3] != "no_connect" for n in nums):
                ncs.append((ox, oy, pts[nums[0]][2]))
            continue
        stubs.setdefault((net, d), []).append((round(ox + d[0] * G, 4), round(oy + d[1] * G, 4), (ox, oy), nums))
    exits = []
    for (net, d), lst in stubs.items():
        along = 1 if d[1] == 0 else 0          # horizontal pins line up along y, vertical ones along x
        lst.sort(key=lambda e: e[along])
        run = [lst[0]]
        for e in lst[1:]:
            if abs(e[along] - run[-1][along]) <= G + 0.01 and abs(e[1 - along] - run[-1][1 - along]) < 0.01:
                run.append(e)
            else:
                exits.append(Exit(net, d, run))
                run = [e]
        exits.append(Exit(net, d, run))
    return pts, exits, ncs


# --------------------------------------------------------------------------- one functional group
class Group:
    def __init__(self, spec, by_ref):
        self.title, self.note, self.nodes, self.flip = spec["title"], spec["note"], spec["nodes"], spec["flip"]
        self.parts = [by_ref[r] for r in spec["refs"]]
        self.anchors = [p for p in self.parts if is_anchor(p)]
        self.pas = [p for p in self.parts if not is_anchor(p) and len(p.pins) == 2]
        self.ones = [p for p in self.parts if len(p.pins) == 1]
        self.claimed, self.visited, self.chains = set(), set(), {}
        self.exits = {p.ref: anchor_exits(p, p.ref in self.flip) for p in self.anchors}
        self.anchor_nets = {n for p in self.anchors for n in p.pins.values() if n}
        self.rootable = {e.net for p in self.anchors for e in self.exits[p.ref][1] if e.d[1] == 0 and self.k(e.net) in NODEK}
        self.items = self.plan()

    def k(self, net):
        return kind(net, self.nodes)

    def cls(self, p):
        """How a two-pin part is drawn: ("bank",), ("shunt", node net, far net, up?) or ("series", net a, net b)."""
        a, b = p.pins.values()
        ka, kb = self.k(a), self.k(b)
        if ka not in NODEK and kb not in NODEK:
            return ("bank",)
        if kb not in NODEK:
            return ("shunt", a, b, kb == "pwr")
        if ka not in NODEK:
            return ("shunt", b, a, ka == "pwr")
        flow = p.lib in FLOW_LIBS or p.lib.startswith("Jumper:")
        if (ka, kb) == ("sig", "supply") and not flow:
            return ("shunt", a, b, True)
        if (ka, kb) == ("supply", "sig") and not flow:
            return ("shunt", b, a, True)
        return ("series", a, b)

    def owner(self, p):
        """The net that draws a series part between two anchor pins: the one with fewer nodes, else the part's pin 1."""
        a, b = p.pins.values()
        return b if len(NETS[b]) < len(NETS[a]) else a

    def build(self, n, wired, defer, free=False):
        """The wired chain that starts at net n. Returns (elements, start) where start is the label / power symbol a
        free chain begins with. Elements: ("node", net, [(up item, down item), ...], [sub-chain, ...]),
        ("ser", part, parallel parts, from net, to net), ("end", net). A sub-chain is a second chain leaving the node; it
        is drawn on its own line below the main one."""
        elems, start, first = [], None, True
        while True:
            self.visited.add(n)
            ups, downs, used = [], [], wired
            for p in self.pas:
                c = self.cls(p)
                if p.ref not in self.claimed and c[0] == "shunt" and c[1] == n:
                    self.claimed.add(p.ref)
                    (ups if c[3] else downs).append(("part", p, c[2]))
                    used += 1
            for t in self.ones:
                if t.ref not in self.claimed and t.pins["1"] == n:
                    self.claimed.add(t.ref)
                    ups.append(("tp", t))
                    used += 1
            take = []
            for p in self.pas:
                c = self.cls(p)
                if p.ref in self.claimed or c[0] != "series" or n not in c[1:]:
                    continue
                m = c[2] if c[1] == n else c[1]
                if defer and m in self.rootable and m not in self.visited and self.owner(p) == m:
                    continue                    # the other pin's chain draws it
                take.append((p, m))
            ext = [(p, m) for p, m in take if m not in self.visited and m not in self.anchor_nets]
            flow = [(p, m) for p, m in take if p.lib in FLOW_LIBS or p.lib.startswith("Jumper:")]
            main = flow[0] if flow else (ext[0] if ext else (take[0] if take else None))
            main_ext = main in ext
            pars = [p for p, m in take if main and m == main[1] and p is not main[0]
                    and p.lib == main[0].lib]
            if main_ext:
                self.visited.add(main[1])
            subs, handled = [], {p.ref for p in pars} | ({main[0].ref} if main else set())
            for p, m in take:
                self.claimed.add(p.ref)
                used += 1
            for p, m in take:
                if p.ref in handled:
                    continue
                handled.add(p.ref)
                if m not in self.visited and m not in self.anchor_nets:      # a second chain leaving this node
                    sp = [pp for pp, mm in take if mm == m and pp.ref not in handled and pp.lib == p.lib]
                    handled.update(pp.ref for pp in sp)
                    subs.append([("ser", p, sp, n, m)] + self.build(m, 0, False)[0])
                else:
                    (ups if self.k(m) == "supply" else downs).append(("part", p, m))
            need = True                        # every net carries its design name, also when all its pins are wired here:
                                               # a local label would get the sheet path as a prefix and rename the net
            if need and first and free:
                start = ("pwr" if n in PWR_SYM else "label", n)
            elif need and main:
                ups.append(("pwr" if n in PWR_SYM else "label", n))
            slots = [(ups[i] if i < len(ups) else None, downs[i] if i < len(downs) else None)
                     for i in range(max(len(ups), len(downs)))]
            elems.append(("node", n, slots, subs))
            if not main:
                if need and not (first and free):
                    elems.append(("end", n))
                return elems, start
            elems.append(("ser", main[0], pars, n, main[1]))
            if not main_ext:
                elems.append(("end", main[1]))
                return elems, start
            n, wired, first = main[1], 0, False

    def plan(self):
        """The group's drawing items, in reading order. Each is a function (sheet, x, y)."""
        for p in self.anchors:                 # pass 1: every horizontal anchor pin claims the parts on its net
            exits = self.exits[p.ref][1]
            for i in sorted(range(len(exits)), key=lambda i: (exits[i].d[0], exits[i].pt[1])):
                e = exits[i]
                if e.d[1] != 0 or self.k(e.net) not in NODEK or e.net in self.visited:
                    continue
                ch, _ = self.build(e.net, e.npins, True)
                if any(el[0] == "ser" or (el[0] == "node" and (el[2] or el[3])) for el in ch):
                    self.chains[(p.ref, i)] = ch
        items, bank = [], []

        def flush():
            if bank:
                items.append(lambda s, x, y, b=list(bank): draw_bank(s, self, b, x, y))
                bank.clear()

        for p in self.parts:                   # pass 2: anchors, free chains and rail-to-rail parts, in listed order
            if is_anchor(p):
                flush()
                items.append(lambda s, x, y, p=p: draw_anchor(s, self, p, x, y))
            elif p.ref in self.claimed:
                continue
            elif len(p.pins) == 1 or self.cls(p)[0] == "bank":
                self.claimed.add(p.ref)
                bank.append(p)
            else:
                flush()
                ch, start = self.build(self.cls(p)[1], 0, False, free=True)
                items.append(lambda s, x, y, ch=ch, start=start: draw_ladder(s, ch, x, y, 1, start))
        flush()
        left = [p.ref for p in self.parts if not is_anchor(p) and p.ref not in self.claimed]
        assert not left, f"{self.title}: parts not drawn {left}"
        return items


def item_pad(it):
    """Distance from the start of a hanging item's slot to its pin line."""
    return left_pad(it[1]) if it and it[0] == "part" else G


def item_w(it, pad=None):
    """Width of the slot of a hanging item whose pin line is `pad` from the slot's start: the body, then the texts to
    its right, then 0.6 mm to the next body (which starts at least 0.5 mm inside its own slot)."""
    if it is None:
        return 0
    pad = item_pad(it) if pad is None else pad
    if it[0] == "part":
        return max(3 * G, snapu(pad + side_off(it[1]) + max(tw(it[1].ref), tw(shown_value(it[1]))) + 0.1, G))
    if it[0] == "tp":
        return max(3 * G, snapu(pad + 2.6 + tw(it[1].ref) + 0.1, G))
    return 2 * G


def draw_hang(sh, it, x, y, net, up):
    d = (0, -1) if up else (0, 1)
    if it[0] == "part":
        end = put2(sh, it[1], x, y, pin_on(it[1], net), d)
        terminate(sh, it[2], end[0], end[1], up)
    elif it[0] == "tp":
        put1(sh, it[1], x, y)
    elif it[0] == "label":
        sh.wire(x, y, x, y - G)
        sh.glabel(it[1], x, y - G, (0, -1))
    else:
        sh.wire(x, y, x, y - G)
        sh.power(it[1], x, y - G)


def draw_ladder(sh, elems, x0, y, dr, start=None, subs=True):
    """Draw a chain along the horizontal line y, from x0 in direction dr (+1 right, -1 left)."""
    last, cur = [x0], x0
    sub_y = {}
    allsubs = [(i, j, sc) for i, el in enumerate(elems) if el[0] == "node" for j, sc in enumerate(el[3])] if subs else []
    if allsubs:                                # lines below the main one; the last sub-chain gets the nearest line
        below = y + measure(lambda s, a, b: draw_ladder(s, elems, 0, 0, dr, start, subs=False))[3]
        for i, j, sc in reversed(allsubs):
            bb = measure(lambda s, a, b, sc=sc: draw_ladder(s, sc, 0, 0, dr))
            sub_y[(i, j)] = y + snapu(below - y - bb[1] + H, H)
            below = sub_y[(i, j)] + bb[3]
    sh.mark(x0, y - H)
    sh.mark(x0, y + H)

    def line_to(x):
        sh.wire(last[0], y, x, y)
        last[0] = x

    if start and start[0] == "label":
        sh.glabel(start[1], x0, y, (-dr, 0))
    elif start:
        sh.wire(x0, y, x0, y - G)
        sh.power(start[1], x0, y - G)
    for i, el in enumerate(elems):
        if el[0] == "node":
            for up, dn in el[2]:
                pad = max(item_pad(up), item_pad(dn))
                w = max(item_w(up, pad), item_w(dn, pad))
                px = (cur if dr > 0 else cur - w) + pad
                line_to(px)
                if up:
                    draw_hang(sh, up, px, y, el[1], True)
                if dn:
                    draw_hang(sh, dn, px, y, el[1], False)
                cur += dr * w
            for j, sc in enumerate(el[3] if subs else []):
                px = (cur if dr > 0 else cur - 2 * G) + G
                line_to(px)
                sh.wire(px, y, px, sub_y[(i, j)])
                draw_ladder(sh, sc, px, sub_y[(i, j)], dr)
                cur += dr * 2 * G
        elif el[0] == "ser":
            _, p, pars, n, m = el
            g2 = geom(p)                       # the texts may be wider than the part: lead in and out by the excess
            span = max(abs(g2[a][0] - g2[b][0]) + abs(g2[a][1] - g2[b][1]) for a in g2 for b in g2)
            wide = max(tw(pp.ref) + 1.2 + tw(shown_value(pp)) for pp in [p] + pars)
            lead = max(G, snapu((wide - span) / 2 + H + 0.6, H))
            ex = cur + dr * lead
            if dr * (ex - last[0]) < G:
                ex = last[0] + dr * G
            line_to(ex)
            # with parallel parts above it, the part on the line carries its texts underneath: the wires that join
            # the parallel parts would otherwise run through them
            far = put2(sh, p, ex, y, pin_on(p, n), (dr, 0), below=bool(pars))
            for k, pp in enumerate(pars, 1):   # parallel parts stacked above the main one
                yy = y - 3 * G * k
                sh.wire(ex, yy + 3 * G, ex, yy)
                f2 = put2(sh, pp, ex, yy, pin_on(pp, n), (dr, 0))
                assert abs(f2[0] - far[0]) < 1e-6
                sh.wire(far[0], yy, far[0], yy + 3 * G)
            last[0], cur = far[0], far[0] + dr * (lead - G)
        else:
            m = el[1]                          # the closing label, past the texts of the last part on the line
            line_to(cur if dr * (cur - last[0]) >= G else last[0] + dr * G)
            if m in PWR_SYM and m not in GNDS:
                sh.wire(last[0], y, last[0], y - G)
                sh.power(m, last[0], y - G)
            else:
                sh.glabel(m, last[0], y, (dr, 0))


def draw_bank(sh, g, parts, x, y):
    """Parts between two rails, and loose one-pin parts, side by side."""
    rank = {"pwr": 0, "supply": 1, "sig": 1, "gndlike": 2, "gnd": 3}
    cur = x
    for p in parts:
        if len(p.pins) == 1:
            net = p.pins["1"]
            put1(sh, p, cur + G, y)
            terminate(sh, net, cur + G, y, False)
            cur += max(4 * G, snapu(G + 2.6 + max(tw(p.ref), tw(p.value)) + 0.1, G))
            continue
        a, b = p.pins.values()
        top, bot = (a, b) if rank[kind(a)] <= rank[kind(b)] else (b, a)
        pad = left_pad(p)
        end = put2(sh, p, cur + pad, y, pin_on(p, top), (0, 1))
        terminate(sh, top, cur + pad, y, True)
        terminate(sh, bot, end[0], end[1], False)
        cur += item_w(("part", p))


def draw_anchor(sh, g, p, x, y):
    """Draw an anchor at (x, y) with a stub on every pin, then fan the pins that own a chain out to their chains."""
    pts, exits, ncs = g.exits[p.ref]
    bx1, by1, bx2, by2 = body_box(p, 0, p.ref in g.flip)
    horiz = [oy for ox, oy, d, et in pts.values() if d[1] == 0]
    top, bot = min(horiz + [0, by1 + G]) - G, max(horiz + [0, by2 - G]) + G
    for e in exits:
        if e.d[1]:
            sym = (e.d[1] > 0 and e.net in GNDS) or (e.d[1] < 0 and e.net in PWR_SYM and e.net not in GNDS)
            reach = 6.5 if sym else label_len(e.net)
            top, bot = min(top, e.pt[1] - reach if e.d[1] < 0 else top), max(bot, e.pt[1] + reach if e.d[1] > 0 else bot)
    for ox, oy, d, et in pts.values():
        top, bot = min(top, oy - H), max(bot, oy + H)
        sh.mark(x + ox, y + oy)
    for ox, oy, d in ncs:                      # the stub of an unconnected pin, see below
        top, bot = min(top, oy + d[1] * G - H), max(bot, oy + d[1] * G + H)
    # Reference over the body's top-left corner and value under its bottom-left corner. A text wider than the body is
    # centred on it instead, clear of the pin numbers. Where a bottom pin is in the way the value follows the
    # reference on the top line; where a top pin is in the way the text goes above (below) everything those pins carry.
    val = shown_value(p)
    ytop = min(by1 - 1.4, min(horiz + [1e9]) - 3.0)       # pin numbers stand 0.4 to 1.9 mm above their pins
    ybot = by2 + (2.6 if p.dnp else 1.6)                  # KiCad's DNP cross reaches a little under the body

    def spot(width, dy):
        """Where a text of this width goes on the top (dy -1) or bottom (dy 1) line: its left end at the body's
        corner, or centred on the body when it is wider. None when a pin leaves the body there."""
        wide = width > bx2 - bx1 + 1.0
        lx = (bx1 + bx2 - width) / 2 if wide else bx1
        if any(d == (0, dy) and lx - 1.5 < ox < lx + width + 1.5 for ox, oy, d, et in pts.values()):
            return None
        return (x + lx, y + ((ytop if wide else by1 - 1.4) if dy < 0 else ybot))

    both = tw(p.ref) + 1.2 + tw(val)
    at = spot(tw(val), 1)
    if at:
        val_at, at = (at[0] + tw(val) / 2, at[1]), None
    else:
        at = spot(both, -1)
        if at:
            ref_at, val_at = (at[0] + tw(p.ref) / 2, at[1]), (at[0] + both - tw(val) / 2, at[1])
        else:
            val_at = (x, y + bot + 1.6)
    if not at:
        at = spot(tw(p.ref), -1)
        ref_at = (at[0] + tw(p.ref) / 2, at[1]) if at else (x, y + top - 1.4)
    emit_part(sh, p, x, y, 0, ref_at, val_at, mirror=p.ref in g.flip)
    sh.mark(x + bx1, y + by1)
    sh.mark(x + bx2, y + by2)
    for ox, oy, d in ncs:                      # no-connect mark at the end of a short stub: on the pin end itself it
        ex, ey = x + ox + d[0] * G, y + oy + d[1] * G      # covers the pin number of a 2.54 mm pin
        sh.wire(x + ox, y + oy, ex, ey)
        sh.term(x + ox, y + oy)
        sh.noconnect(ex, ey)
    sides = {1: [], -1: []}
    for i, e in enumerate(exits):
        for ex, ey, tip, nums in e.run:
            sh.wire(x + tip[0], y + tip[1], x + ex, y + ey)
            sh.term(x + tip[0], y + tip[1])
        for a, b in zip(e.run, e.run[1:]):
            sh.wire(x + a[0], y + a[1], x + b[0], y + b[1])
        ex, ey = x + e.pt[0], y + e.pt[1]
        if (p.ref, i) in g.chains:
            sides[e.d[0]].append((ey, ex, g.chains[(p.ref, i)]))
        elif e.d[1] > 0 and e.net in GNDS:
            sh.power(e.net, ex, ey)
        elif e.d[1] < 0 and e.net in PWR_SYM and e.net not in GNDS:
            sh.power(e.net, ex, ey)
        else:
            sh.glabel(e.net, ex, ey, e.d)
    for dr in (1, -1):
        lst = sorted(sides[dr], key=lambda t: t[0])
        if not lst:
            continue
        reach = [abs(e.pt[0]) + (0 if (p.ref, i) in g.chains else label_len(e.net))
                 for i, e in enumerate(exits) if e.d[0] == dr]
        f0 = x + dr * snapu(max(reach) + G, G)
        box = [measure(lambda s, a, b, ch=ch: draw_ladder(s, ch, 0, 0, dr)) for ey, ex, ch in lst]
        ys, exc = [], 0
        for i, (ey, ex, ch) in enumerate(lst):  # stack the chains in pin order; the offset from the pin row never shrinks
            yy = ey + exc
            if i:
                yy = max(yy, ys[-1] + box[i - 1][3] - box[i][1] + H)
            exc = snapu(yy - ey, H)
            ys.append(ey + exc)
        shift = snap(exc / 2, H)
        ys = [v - shift for v in ys]
        up = [i for i in range(len(lst)) if ys[i] < lst[i][0] - 1e-6]
        dn = [i for i in range(len(lst)) if ys[i] > lst[i][0] + 1e-6]
        col = {i: j for j, i in enumerate(up)}             # wires going up: the upper pin turns first
        col.update({i: j for j, i in enumerate(reversed(dn))})   # wires going down: the lower pin turns first
        x1 = f0 + dr * max(len(up), len(dn)) * G
        for i, (ey, ex, ch) in enumerate(lst):
            if i in col:
                cx = f0 + dr * col[i] * G
                sh.wire(ex, ey, cx, ey)
                sh.wire(cx, ey, cx, ys[i])
                sh.wire(cx, ys[i], x1, ys[i])
            else:
                sh.wire(ex, ey, x1, ey)
            draw_ladder(sh, ch, x1, ys[i], dr)


# --------------------------------------------------------------------------- page layout
MARGIN = 15
PAD = 4
PAPERS = [("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841)]


def layout_group(sh, g, x0, y0, maxw):
    """Draw a group in a dashed box whose top-left corner is (x0, y0). Returns (width, height)."""
    sh.text(g.title, x0 + 2, y0 + 5.5, size=2.2, bold=True)
    for i, line in enumerate(g.note):
        sh.text(line, x0 + 2, y0 + 9.5 + 2.6 * i, size=1.5)
    top = y0 + 9 + 2.6 * len(g.note) + (2 if g.note else 0)
    cx, cy, rowh = x0 + PAD, top, 0
    right = x0 + PAD + max([textw(g.title, 2.2) * 1.05] + [textw(n, 1.5) for n in g.note])
    for fn in g.items:
        bb = measure(fn)
        w = bb[2] - bb[0]
        if cx + w > x0 + maxw - PAD and cx > x0 + PAD:
            cx, cy, rowh = x0 + PAD, cy + rowh, 0
        ox, oy = snapu(cx - bb[0], G), snapu(cy - bb[1], G)
        fn(sh, ox, oy)
        cx = ox + bb[2] + 3 * G
        rowh = max(rowh, oy + bb[3] - cy + 2 * G)
        right = max(right, ox + bb[2])
    w, h = right + PAD - x0, cy + rowh - y0
    sh.rect(x0, y0, x0 + w, y0 + h)
    return w, h


def layout_sheet(sh, groups, pw):
    """Place the groups left to right, wrapping at the page width. Returns the height used."""
    x, y, rowh = MARGIN, MARGIN, 0
    for g in groups:
        probe, saved = Sheet(), PWR[0]
        w, h = layout_group(probe, g, 0, 0, pw - 2 * MARGIN)
        PWR[0] = saved
        if x + w > pw - MARGIN and x > MARGIN:
            x, y, rowh = MARGIN, y + rowh + 5, 0
        layout_group(sh, g, x, y, pw - 2 * MARGIN)
        x, rowh = x + w + 5, max(rowh, h)
    return y + rowh


def block_slug(num, title):
    words = "".join(c if c.isalnum() else " " for c in title.split(":")[0]).split()[1:4]
    return f"{PROJECT}_{num:02d}_" + "_".join(w.lower() for w in words)


def main():
    blocks = {}
    for p in design.PARTS:
        blocks.setdefault(p.block, []).append(p)
    by_ref = {p.ref: p for p in design.PARTS}
    root = Sheet()
    root.text(BOARD + ", revision " + REV, 20, 22, size=3, bold=True)
    root.text("One sheet per block. On a sheet, each dashed box is one functional group, drawn left to right. Ground and the "
              "main supply rails use power symbols;", 20, 29, size=1.6)
    root.text("every other net that leaves a group carries a global label with the same name wherever it appears.", 20, 32.5,
              size=1.6)
    for i, (title, parts) in enumerate(blocks.items()):
        num = int(title.split()[0])
        fname = block_slug(num, title) + ".kicad_sch"
        specs = sch_layout.GROUPS[num]
        listed = [r for s in specs for r in s["refs"]]
        assert sorted(listed) == sorted(p.ref for p in parts), \
            f"sheet {num}: the groups list {sorted(set(listed) ^ {p.ref for p in parts})} differently from design.py"
        groups = [Group(s, by_ref) for s in specs]
        for paper, pw, ph in PAPERS:                       # smallest paper the sheet fits on
            probe, saved = Sheet(), PWR[0]
            used = layout_sheet(probe, groups, pw)
            PWR[0] = saved
            if used <= ph - MARGIN - 35:                   # leave the title block free
                break
        col, row = i % 4, i // 4
        su = root.sheet_symbol(title.split(":")[0].strip()[:60], fname, 20 + col * 95, 45 + row * 45, 80, 30, i + 2)
        sh = Sheet("/" + ROOT_UUID + "/" + su)
        layout_sheet(sh, groups, pw)
        head, _, rest = title.partition(":")
        sh.write(os.path.join(os.path.dirname(SCH), fname), paper, "Sheet " + head.strip(), file_uuid=uid("sheetfile", fname),
                 root=False, about=rest.strip()[:110])
        print(f"  sheet {i + 2}: {fname} ({paper}, {len(parts)} parts, {len(groups)} groups)")
    # power flags for nets fed through passives or connectors (root sheet)
    fx, fy = 20, 45 + ((len(blocks) + 3) // 4) * 45 + 10
    root.text("ERC power flags", fx, fy, size=2.5, bold=True)
    for i, net in enumerate(design.POWER_FLAGS):
        px, py = snap(fx + 10 + (i % 8) * 30, G), snap(fy + 15 + (i // 8) * 25, G)     # eight to a row
        root.flag(px, py)
        root.wire(px, py, px, py + G)
        root.glabel(net, px, py + G, (0, 1))           # GND too: a power symbol alone on the root sheet stays unresolved
    root.write(SCH, "A2", "VCU base board", about="i.MX 93 EVK SOM, two CAN buses (one isolated), VE.Direct, I2S amplifier, Wi-Fi, two Ethernet ports")
    print("wrote", SCH, "with", len(design.PARTS), "parts on", len(blocks), "sheets")


if __name__ == "__main__":
    main()
