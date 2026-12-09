"""Generate the project-local symbol and footprint library (lib/vcu.*).

Symbols: every part KiCad's libraries lack is declared in its block file with kit.symbol() (pin numbers from the
part's datasheet, noted there) and drawn here as a rectangle with named pins. Footprints: written by the functions
at the end of this file, one per part, from the land pattern in its datasheet.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import GEN, LIB, LIBNAME, fmt, q, textw, uid  # noqa: E402,F401
import design  # noqa: E402,F401  (loads the block files)
import footprints  # noqa: E402
import kit  # noqa: E402

FONT = '(effects (font (size 1.27 1.27)))'
HIDE = '(effects (font (size 1.27 1.27)) (hide yes))'
G = 2.54



# --------------------------------------------------------------------------- symbols
def box_symbol(name, ref, footprint, datasheet, descr, left=(), right=(), top=(), bottom=(), width=None, pin_len=1):
    """A rectangular symbol. Each side is a list of (number, name, etype); None = gap. pin_len = pin length in
    grid steps (2 where a pin number has three digits, which would not fit over a 2.54 mm pin)."""
    def span(n):
        return max(n, 1) * G
    longest = max([len(p[1]) for side in (left, right) for p in side if p] + [4])
    w = width or (2 * G * max(4, int((longest * 1.27 * 2 + 4 * G) / (2 * G)) + 1))
    w = max(w, span(len(top)) + 2 * G, span(len(bottom)) + 2 * G)
    w = 2 * G * round(w / (2 * G))
    h = max(span(len(left)), span(len(right))) + 2 * G
    h = 2 * G * round(h / (2 * G) + 0.49)
    L = G * pin_len
    pins = []

    def row_y(n, i):
        y = (n - 1) * G / 2 - i * G
        return G * round(y / G) if n % 2 else G * round((y - G / 2) / G) + G / 2

    def col_x(n, i):
        sp = 2 * G if n <= 4 else G              # wider spacing leaves room for the labels
        x = -(n - 1) * sp / 2 + i * sp
        return G * round(x / G) if n % 2 else G * round((x - G / 2) / G) + G / 2

    def room(items, sign):
        """Extra body height on the top (sign +1) or bottom (-1) edge, so the names of the pins on that edge, which
        run into the body, stay clear of the names of the left and right pins (they overlapped until 2026-11-21)."""
        cols = [(col_x(len(items), i), textw(p[1])) for i, p in enumerate(items) if p]
        rows = [(row_y(len(left), i), -w / 2 + 1.0, -w / 2 + 1.0 + textw(p[1])) for i, p in enumerate(left) if p]
        rows += [(row_y(len(right), i), w / 2 - 1.0 - textw(p[1]), w / 2 - 1.0) for i, p in enumerate(right) if p]
        r = 0.0
        while any(x1 - 1.0 < cx + 0.9 and x2 + 1.0 > cx - 0.9 and sign * y + 0.9 > h / 2 + r - 1.0 - cw - 0.6
                  for cx, cw in cols for y, x1, x2 in rows):
            r += G
        return r

    rt, rb = room(top, 1), room(bottom, -1)

    def add(side, items):
        n = len(items)
        for i, p in enumerate(items):
            if p is None:
                continue
            num, pname, et = p[:3]
            hidden = len(p) > 3 and p[3]
            if side in ("L", "R"):
                y = row_y(n, i)
                x = -w / 2 - L if side == "L" else w / 2 + L
                ang = 0 if side == "L" else 180
            else:
                x = col_x(n, i)
                y = h / 2 + rt + L if side == "T" else -h / 2 - rb - L
                ang = 270 if side == "T" else 90
            pins.append(f'\t\t\t(pin {et} line (at {fmt(x)} {fmt(y)} {ang}) (length {fmt(L)}){" (hide yes)" if hidden else ""}\n'
                        f'\t\t\t\t(name {q(pname)} {FONT}) (number {q(num)} {FONT}))')
    add("L", left)
    add("R", right)
    add("T", top)
    add("B", bottom)
    # snap pin rows so every pin end lands on the 1.27 mm connection grid
    return f'''\t(symbol {q(name)} (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)
\t\t(property "Reference" {q(ref)} (at {fmt(-w / 2)} {fmt(h / 2 + rt + 1.27)} 0) (effects (font (size 1.27 1.27)) (justify left bottom)))
\t\t(property "Value" {q(name)} (at {fmt(-w / 2)} {fmt(-h / 2 - rb - 1.27)} 0) (effects (font (size 1.27 1.27)) (justify left top)))
\t\t(property "Footprint" {q(footprint)} (at 0 0 0) {HIDE})
\t\t(property "Datasheet" {q(datasheet)} (at 0 0 0) {HIDE})
\t\t(property "Description" {q(descr)} (at 0 0 0) {HIDE})
\t\t(symbol {q(name + "_0_1")}
\t\t\t(rectangle (start {fmt(-w / 2)} {fmt(h / 2 + rt)}) (end {fmt(w / 2)} {fmt(-h / 2 - rb)}) (stroke (width 0.254) (type default)) (fill (type background)))
\t\t)
\t\t(symbol {q(name + "_1_1")}
{chr(10).join(pins)}
\t\t)
\t)'''


def symbols():
    return [box_symbol(**s) for s in kit.SYMBOLS]


def write_symbol_lib():
    body = "\n".join(symbols())
    text = f'(kicad_symbol_lib (version 20241209) (generator "vcu_libgen") (generator_version "1.0")\n{body}\n)\n'
    with open(os.path.join(LIB, LIBNAME + ".kicad_sym"), "w") as f:
        f.write(text)


# --------------------------------------------------------------------------- footprints
def fp_header(name, descr, tags, smd=True):
    return [f'(footprint {q(name)} (version 20241229) (generator "vcu_libgen") (generator_version "1.0") (layer "F.Cu")',
            f'\t(descr {q(descr)})', f'\t(tags {q(tags)})',
            f'\t(attr {"smd" if smd else "through_hole"})']


def prop(name, value, x, y, layer, hide=False, size=1.0):
    return (f'\t(property {q(name)} {q(value)} (at {fmt(x)} {fmt(y)} 0) (layer {q(layer)}){" (hide yes)" if hide else ""} '
            f'(uuid {q(uid("fp", name, value, x, y))}) (effects (font (size {size} {size}) (thickness {fmt(size * 0.15)}))))')


def line(x1, y1, x2, y2, layer, w):
    return f'\t(fp_line (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)}) (stroke (width {fmt(w)}) (type solid)) (layer {q(layer)}))'


def rect(x1, y1, x2, y2, layer, w):
    return f'\t(fp_rect (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)}) (stroke (width {fmt(w)}) (type solid)) (fill no) (layer {q(layer)}))'


def circle(x, y, r, layer, w, fill=False):
    return (f'\t(fp_circle (center {fmt(x)} {fmt(y)}) (end {fmt(x + r)} {fmt(y)}) (stroke (width {fmt(w)}) (type solid)) '
            f'(fill {"yes" if fill else "no"}) (layer {q(layer)}))')


def text(t, x, y, layer, size=0.6):
    return (f'\t(fp_text user {q(t)} (at {fmt(x)} {fmt(y)} 0) (layer {q(layer)}) '
            f'(effects (font (size {fmt(size)} {fmt(size)}) (thickness {fmt(size * 0.15)}))))')


def pad_rect(num, x, y, w, h, layers='"F.Cu" "F.Mask" "F.Paste"', extra="", shape="roundrect"):
    rr = f" (roundrect_rratio {fmt(min(0.05 / min(w, h), 0.25))})" if shape == "roundrect" else ""
    return f'\t(pad {q(num)} smd {shape} (at {fmt(x)} {fmt(y)}) (size {fmt(w)} {fmt(h)}) (layers {layers}){rr}{extra})'


def via_pad(num, x, y, d=0.6, drill=0.3):
    return (f'\t(pad {q(num)} thru_hole circle (at {fmt(x)} {fmt(y)}) (size {fmt(d)} {fmt(d)}) (drill {fmt(drill)}) '
            f'(layers "*.Cu") (remove_unused_layers no) (zone_connect 2))')


def fp_standoff(name, mpn, height):
    """Sinhoo SMTSO20xxCTJ reflow standoff, M2: body 5.56 mm, pilot 3.60 mm x 1.53 mm into the board (drawing rev. A).
    The drawing gives no land pattern. This one: plated hole 3.75 mm, pad 6.2 mm on every copper layer, and solder
    paste as eight apertures on a 4.95 mm circle (the ring between the hole and the pad's edge)."""
    import math
    out = fp_header(name, f"Reflow standoff M2 x {height} mm, Sinhoo {mpn}: pilot 3.6 mm in a 3.75 mm plated hole",
                    "standoff M2 reflow", smd=False)
    out += [prop("Reference", "REF**", 0, -4.2, "F.SilkS"), prop("Value", name, 0, 4.2, "F.Fab"),
            prop("Footprint", "", 0, 0, "F.Fab", hide=True), prop("Datasheet", "", 0, 0, "F.Fab", hide=True),
            prop("Description", "", 0, 0, "F.Fab", hide=True)]
    out.append('\t(pad "1" thru_hole circle (at 0 0) (size 6.2 6.2) (drill 3.75) (layers "*.Cu" "*.Mask") '
               '(remove_unused_layers no) (zone_connect 2))')
    for k in range(8):
        a = math.radians(45 * k + 22.5)
        out.append(f'\t(pad "" smd circle (at {fmt(2.475 * math.cos(a))} {fmt(2.475 * math.sin(a))}) (size 1.0 1.0) '
                   f'(layers "F.Paste"))')
    out += [circle(0, 0, 2.78, "F.Fab", 0.1), circle(0, 0, 3.4, "F.CrtYd", 0.05), circle(0, 0, 3.25, "F.SilkS", 0.12)]
    out.append(")")
    return name, "\n".join(out) + "\n"


FOOTPRINTS = [
    lambda: fp_standoff("Standoff_SMTSO2015CTJ", "SMTSO2015CTJ", 1.5),      # under the SOM's four holes
    lambda: fp_standoff("Standoff_SMTSO2025CTJ", "SMTSO2025CTJ", 2.5),      # under the M.2 card's end
]
FOOTPRINTS += footprints.FOOTPRINTS                                       # the six of gen/footprints.py


def write_footprints():
    pretty = os.path.join(LIB, LIBNAME + ".pretty")
    for gen in FOOTPRINTS:
        name, txt = gen()
        with open(os.path.join(pretty, name + ".kicad_mod"), "w") as f:
            f.write(txt)


if __name__ == "__main__":
    os.makedirs(os.path.join(LIB, LIBNAME + ".pretty"), exist_ok=True)
    write_symbol_lib()
    write_footprints()
    print("library written to", LIB, "with", len(kit.SYMBOLS), "symbols")
