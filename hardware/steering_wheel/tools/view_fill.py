"""Picture of a tools/kicad/dump_fill.py dump:  python tools/view_fill.py FILL.json OUT.png X0,Y0,X1,Y1"""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, PathPatch  # noqa: E402
from matplotlib.path import Path  # noqa: E402

d = json.load(open(sys.argv[1]))
win = [float(v) for v in sys.argv[3].split(",")]
fig, ax = plt.subplots(figsize=(15, 15 * (win[3] - win[1]) / (win[2] - win[0])))
col = {"+3V3": "#2ca02c", "+1V8": "#d62728", "VCORE": "#1f77b4", "GND": "#888888"}
for p in d["polys"]:
    verts, codes = [], []
    for ring in [p["pts"]] + p["holes"]:
        verts += ring + [ring[0]]
        codes += [Path.MOVETO] + [Path.LINETO] * (len(ring) - 1) + [Path.CLOSEPOLY]
    ax.add_patch(PathPatch(Path(verts, codes), fc=col.get(p["net"], "k"), ec="k", lw=0.4, alpha=0.45))
for n, x, y in d["vias"]:
    if win[0] < x < win[2] and win[1] < y < win[3]:
        ax.add_patch(Circle((x, y), 0.2, fc="none", ec=col.get(n, "#555555"), lw=2))
        ax.text(x, y, n[-7:], fontsize=5, ha="center", va="center")
ax.set_xlim(win[0], win[2]); ax.set_ylim(win[3], win[1]); ax.set_aspect("equal"); ax.grid(True, lw=0.2)
ax.set_title("fill: green +3V3, red +1V8, blue VCORE; rings = vias")
plt.savefig(sys.argv[2], dpi=80)
