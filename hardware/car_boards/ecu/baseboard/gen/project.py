"""Write vcu_baseboard.kicad_pro (net classes, board rules).

Schematic stage: the project file exists so that KiCad finds the project library tables, and it carries the net
classes the board will use. Placement-dependent rules (the isolation barrier, the areas under the SOM) come with the
board generator. Merges into an existing project file instead of overwriting user settings.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PRO  # noqa: E402

NETCLASSES = [
    # name, track, clearance, via dia, via drill, nets (patterns)
    ("Default", 0.15, 0.15, 0.6, 0.3, []),
    ("Power", 0.5, 0.2, 0.8, 0.4, ["+12V_IN", "+12V_PROT", "+12V_VTX", "+5V2_SOM", "+5V", "+3V3_M2", "SPK_*"]),
    ("Rail", 0.3, 0.15, 0.6, 0.3, ["+3V3", "+1V8", "+3V3_SD", "+5V_ISO", "VMEAS_3V3"]),
    ("CAN", 0.25, 0.2, 0.6, 0.3, ["CANA_H", "CANA_L", "CANB_H", "CANB_L"]),
]


def main():
    pro = {}
    if os.path.exists(PRO):
        with open(PRO) as f:
            pro = json.load(f)
    pro.setdefault("meta", {"filename": os.path.basename(PRO), "version": 3})
    classes = []
    for name, tw, cl, vd, vdr, _ in NETCLASSES:
        classes.append({"name": name, "track_width": tw, "clearance": cl, "via_diameter": vd, "via_drill": vdr,
                        "microvia_diameter": 0.3, "microvia_drill": 0.1, "diff_pair_width": 0.2, "diff_pair_gap": 0.25,
                        "diff_pair_via_gap": 0.25, "wire_width": 6, "bus_width": 12, "line_style": 0,
                        "schematic_color": "rgba(0, 0, 0, 0.000)", "pcb_color": "rgba(0, 0, 0, 0.000)", "priority": 0})
    ns = pro.setdefault("net_settings", {})
    ns["classes"] = classes
    ns["meta"] = {"version": 4}
    ns["netclass_patterns"] = [{"netclass": name, "pattern": pat} for name, *_, pats in NETCLASSES for pat in pats]
    pro.setdefault("libraries", {"pinned_footprint_libs": [], "pinned_symbol_libs": []})
    with open(PRO, "w") as f:
        json.dump(pro, f, indent=2)
    print("wrote", PRO)


if __name__ == "__main__":
    main()
