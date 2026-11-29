"""Picture of the copper around U201 from a tools/kicad/dump_region.py dump.

    python tools/view_region.py DUMP.json OUT.png [X0,Y0,X1,Y1] [layers=F.Cu,B.Cu] [--rats DRC.json]

--rats draws the open connections of a kicad-cli DRC json as magenta lines.
"""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

PWR = ("+3V3", "+1V8", "VCORE", "VSYS", "VBAT", "+5V", "VBUS")


def colour(net):
    if net == "GND":
        return "#999999"
    if net in PWR or "AVDD" in net:
        return "#d62728"
    if net.startswith("/rf/"):
        return "#c8a000"
    if not net or net.startswith("unconnected"):
        return "#ff66ff"
    return "#1f77b4"


def main(dump, out, win=(-12, -12, 12, 12), layers=("F.Cu", "B.Cu"), rats=None):
    d = json.load(open(dump))
    ox, oy = d["origin"]
    lines = []
    if rats:
        for u in json.load(open(rats))["unconnected_items"]:
            pts = [(i["pos"]["x"] - ox, i["pos"]["y"] - oy) for i in u["items"]]
            lines.append((pts, u["items"][0]["description"]))
    fig, axs = plt.subplots(1, len(layers), figsize=(17 * len(layers), 17 * (win[3] - win[1]) / (win[2] - win[0])))
    axs = [axs] if len(layers) == 1 else list(axs)
    sc = 17 * 72 / (win[2] - win[0])
    for ax, L in zip(axs, layers):
        for t in d["tracks"]:
            if t["layer"] != L:
                continue
            ax.plot([t["a"][0], t["b"][0]], [t["a"][1], t["b"][1]], color=colour(t["net"]), lw=t["w"] * sc * 0.8,
                    solid_capstyle="round", alpha=0.8)
        for v in d["vias"]:
            ax.add_patch(Circle(v["p"], v["pad"] / 2, fc="none", ec=colour(v["net"]), lw=1.4))
        for p in d["pads"]:
            if (L == "F.Cu" and p["top"]) or (L == "B.Cu" and p["bot"]) or p["drill"] > 0:
                ax.add_patch(Rectangle((p["p"][0] - p["w"] / 2, p["p"][1] - p["h"] / 2), p["w"], p["h"],
                                       fc=colour(p["net"]), ec="k", lw=0.3, alpha=0.45))
        for ref, p in d["parts"].items():
            if (p["top"] and L == "F.Cu") or (not p["top"] and L == "B.Cu"):
                if win[0] < p["p"][0] < win[2] and win[1] < p["p"][1] < win[3] and ref != "U201":
                    ax.text(p["p"][0], p["p"][1], ref, fontsize=6, ha="center", va="center", clip_on=True)
        for pts, desc in lines:
            ax.plot([pts[0][0], pts[1][0]], [pts[0][1], pts[1][1]], color="magenta", lw=1.2, ls="--")
        ax.set_xlim(win[0], win[2])
        ax.set_ylim(win[3], win[1])
        ax.set_aspect("equal")
        ax.grid(True, lw=0.2)
        ax.set_title(f"{L} (top view), mm from U201. blue signal, red power, grey GND, ochre RF")
    plt.tight_layout()
    plt.savefig(out, dpi=100)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    win = tuple(float(v) for v in a[2].split(",")) if len(a) > 2 else (-12, -12, 12, 12)
    layers = tuple(a[3].split(",")) if len(a) > 3 else ("F.Cu", "B.Cu")
    rats = sys.argv[sys.argv.index("--rats") + 1] if "--rats" in sys.argv else None
    a = [x for x in a if x != rats]
    win = tuple(float(v) for v in a[2].split(",")) if len(a) > 2 else (-12, -12, 12, 12)
    layers = tuple(a[3].split(",")) if len(a) > 3 else ("F.Cu", "B.Cu")
    main(a[0], a[1], win, layers, rats)
