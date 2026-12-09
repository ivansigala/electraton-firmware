"""Find overlapping items in the drawn schematic, measured on KiCad's own SVG plot of every sheet.

    /usr/bin/python3 gen/sch_overlap.py [-v] [--mark] [--keep DIR]

KiCad plots each text as a group of strokes with the string in a <desc>, so the boxes checked here are the rendered
ones (fields, pin names and numbers, labels, notes), not an estimate from the generator. Reported per sheet:

  text/text   two texts whose boxes overlap or come closer than 0.3 mm
  text/line   a wire, symbol outline, pin or label outline that runs through a text
  wire/box    a wire that runs through a label box or a filled symbol body
  box/box     two label boxes that overlap

Exit status 1 when anything is found. Read-only: it plots into build/sch_svg (or DIR) and reads the plots.
"""
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SCH  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"
WIRE = "#009600"
DNP = "#DC090D"                                 # the red cross over a part that is not populated
FIELD = "#006464"                               # reference and value texts
NUM = re.compile(r"-?\d+\.?\d*")
TOL = 0.05                                      # mm a box is shrunk by before a line counts as running through it
GAP = 0.3                                       # mm two texts must keep between them


def style_of(el, inherited):
    st = dict(inherited)
    for k, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", el.get("style", "")):
        st[k] = v.strip()
    return st


def pts_of(d):
    """Points of a path. An arc (A rx ry rot large sweep x y) contributes its end point only."""
    pts = []
    for cmd, body in re.findall(r"([MLAZ]?)([^MLAZ]*)", d):
        v = [float(x) for x in NUM.findall(body)]
        if cmd == "A":
            v = [x for i in range(0, len(v) - 6, 7) for x in v[i + 5:i + 7]]
        pts += list(zip(v[0::2], v[1::2]))
    return pts


def bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def read(svg):
    """Texts [(string, box, colour)], segments [(x1, y1, x2, y2, colour, owner)], closed shapes [(box, filled, colour,
    is a polygon of five or more points = a label outline)]."""
    texts, segs, boxes = [], [], []

    def walk(el, st, in_text):
        tag = el.tag.replace(NS, "")
        if tag == "g":
            st = style_of(el, st)
            if el.get("class") == "stroked-text":
                pts = [p for c in el.iter(NS + "path") for p in pts_of(c.get("d", ""))]
                desc = el.find(NS + "desc")
                if pts and desc is not None and (desc.text or "").strip():
                    b = bbox(pts)
                    texts.append((desc.text.strip(), b, st.get("stroke")))
                return
            for c in el:
                walk(c, st, in_text)
        elif tag == "path":
            d = el.get("d", "")
            pts = pts_of(d)
            closed = "Z" in d
            if closed and len(pts) >= 3:
                boxes.append((bbox(pts), st.get("fill", "none") != "none", st.get("stroke"), len(pts) >= 5))
                pts = pts + pts[:1]
            for a, b in zip(pts, pts[1:]):
                segs.append((a[0], a[1], b[0], b[1], st.get("stroke"), len(boxes) - 1 if closed else None))
        elif tag == "rect":
            x, y, w, h = (float(el.get(k)) for k in ("x", "y", "width", "height"))
            if w > 400 and h > 250:             # page background
                return
            boxes.append(((x, y, x + w, y + h), st.get("fill", "none") != "none", st.get("stroke"), False))
            c = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
            for a, b in zip(c, c[1:]):
                segs.append((a[0], a[1], b[0], b[1], st.get("stroke"), len(boxes) - 1))

    root = ET.parse(svg).getroot()
    for c in root:
        walk(c, {}, False)
    # KiCad plots a sheet in passes (fills, then outlines and text), so most items appear twice
    uniq, keep = {}, []
    for i, (b, filled, col, lab) in enumerate(boxes):
        k = tuple(round(v, 3) for v in b)
        if k in uniq:
            j = uniq[k]
            keep[j] = (keep[j][0], keep[j][1] or filled, keep[j][2], keep[j][3] and lab)
        else:
            uniq[k] = len(keep)
            keep.append((b, filled, col, lab))
    texts = list({(t, tuple(round(v, 3) for v in b)): (t, b, c) for t, b, c in texts}.values())
    segs = list({tuple(round(v, 3) for v in s[:4]): s for s in segs}.values())
    return texts, segs, keep


def inter(a, b, tol=TOL):
    """Overlap of two boxes after shrinking each by tol, or None."""
    x1, y1 = max(a[0], b[0]) + tol, max(a[1], b[1]) + tol
    x2, y2 = min(a[2], b[2]) - tol, min(a[3], b[3]) - tol
    return (x1, y1, x2, y2) if x2 > x1 and y2 > y1 else None


def seg_hits(s, b, tol=TOL):
    """Does the segment pass through box b shrunk by tol? (Liang-Barsky)"""
    x1, y1, x2, y2 = s[:4]
    bx1, by1, bx2, by2 = b[0] + tol, b[1] + tol, b[2] - tol, b[3] - tol
    if bx2 <= bx1 or by2 <= by1:
        return False
    t0, t1, dx, dy = 0.0, 1.0, x2 - x1, y2 - y1
    for p, qv in ((-dx, x1 - bx1), (dx, bx2 - x1), (-dy, y1 - by1), (dy, by2 - y1)):
        if abs(p) < 1e-12:
            if qv < 0:
                return False
            continue
        t = qv / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return t1 - t0 > 1e-9 or (dx == 0 and dy == 0)


def check(svg):
    texts, segs, boxes = read(svg)
    out = []
    order = sorted(range(len(texts)), key=lambda i: texts[i][1][0])
    for n, i in enumerate(order):               # text/text, sweep along x
        a = texts[i]
        for j in order[n + 1:]:
            b = texts[j]
            if b[1][0] > a[1][2] + GAP:
                break
            if inter(a[1], b[1], -GAP / 2):
                u = (min(a[1][0], b[1][0]), min(a[1][1], b[1][1]), max(a[1][2], b[1][2]), max(a[1][3], b[1][3]))
                out.append(("text/text", u, f'"{a[0]}" and "{b[0]}"' + ("" if inter(a[1], b[1], 0) else " (closer than %.1f mm)" % GAP)))
    for t, b, col in texts:                     # anything drawn through a text
        # KiCad's DNP cross runs corner to corner over a symbol and its pin numbers by design: it only counts
        # against the fields (reference, value), which the generator can move out of its way
        hit = [s for s in segs if seg_hits(s, b) and (s[4] != DNP or col == FIELD)]
        if hit:
            kinds = sorted({"wire" if s[4] == WIRE else "outline" for s in hit})
            out.append(("text/line", b, f'"{t}" crossed by {" + ".join(kinds)}'))
    wires = [s for s in segs if s[4] == WIRE]
    labels = [b for b in boxes if b[3] and not b[1] and b[2] != WIRE]      # label outlines: unfilled closed polygons
    for b, filled, col, lab in boxes:           # a wire through a label box or a filled body
        if not (filled or lab):
            continue
        if col == WIRE or (b[2] - b[0]) < 1.0 or (b[3] - b[1]) < 1.0:
            continue
        if any(seg_hits(s, b, 0.3) for s in wires):
            out.append(("wire/box", b, "wire through a " + ("symbol body" if filled else "label box")))
    labels.sort(key=lambda b: b[0][0])
    for n, a in enumerate(labels):
        for b in labels[n + 1:]:
            if b[0][0] > a[0][2]:
                break
            if inter(a[0], b[0], 0.2):
                out.append(("box/box", a[0], "two label boxes overlap"))
    return out, len(texts)


def main():
    verbose = "-v" in sys.argv
    out = sys.argv[sys.argv.index("--keep") + 1] if "--keep" in sys.argv else os.path.join(os.path.dirname(SCH), "build", "sch_svg")
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith(".svg"):
            os.remove(os.path.join(out, f))
    subprocess.run(["kicad-cli", "sch", "export", "svg", "--exclude-drawing-sheet", "-o", out, SCH], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    total = 0
    for f in sorted(os.listdir(out)):
        if not f.endswith(".svg"):
            continue
        hits, ntext = check(os.path.join(out, f))
        total += len(hits)
        kinds = {}
        for k, b, msg in hits:
            kinds[k] = kinds.get(k, 0) + 1
        print(f"{f[:60]:60} {ntext:5} texts  {len(hits):4} overlaps  {kinds if kinds else ''}")
        if verbose:
            for k, b, msg in sorted(hits, key=lambda h: (h[0], h[1][1], h[1][0])):
                print(f"    {k:10} at ({(b[0] + b[2]) / 2:6.1f}, {(b[1] + b[3]) / 2:6.1f})  {msg}")
        if "--mark" in sys.argv and hits:      # a copy of the plot with a magenta frame around every overlap
            os.makedirs(os.path.join(out, "marked"), exist_ok=True)
            marks = "".join(f'<rect x="{b[0] - 0.6:.2f}" y="{b[1] - 0.6:.2f}" width="{b[2] - b[0] + 1.2:.2f}" '
                            f'height="{b[3] - b[1] + 1.2:.2f}" style="fill:none;stroke:#FF00FF;stroke-width:0.35"/>'
                            for k, b, msg in hits)
            with open(os.path.join(out, f)) as fh:
                svg = fh.read()
            with open(os.path.join(out, "marked", f), "w") as fh:
                fh.write(svg.replace("</svg>", marks + "</svg>"))
    print("overlaps:", total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
