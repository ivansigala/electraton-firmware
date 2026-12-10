"""Write vcu_baseboard.kicad_pro (net classes, board rules) and vcu_baseboard.kicad_dru (custom rules).

Fabrication target: JLCPCB, 6 layers, 1.6 mm, standard process (docs/board_constraints.md). The track geometries of
the impedance classes are first values for a 0.1 mm prepreg between the outer layer and its ground plane: they are
NOT yet taken from the fabricator's impedance calculator for the stack-up that is ordered, and must be before an
order. The pack-side nets come from gen/barrier_check.py, so the 4 mm rule follows the circuit data.
The .kicad_dru carries no comments: the reasons for each rule are here, next to the code that writes it. (Tested
2026-12-09 with KiCad 10: '#' lines after (version 1) are accepted, so a hand-commented copy still works.)
Merges into an existing project file instead of overwriting user settings.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DRU, PRO  # noqa: E402
import barrier_check  # noqa: E402

# Pins with no connection on pack-side parts get a net of their own ("unconnected-(...)") in class Default, and the
# barrier rule would then ask 4 mm between them and their own neighbours. They are pack-side copper: same class.
FLOATING = {"PackCAN": ["unconnected-(U401-NC-Pad14)", "unconnected-(J401-Pin_4-Pad4)"]}

# RGMII by name, both sides of the receive lines' series resistors (ETH_PHY_R* is the PHY side). Not ETH_R*: that
# would also take ETH_RST_N and ETH_RSET.
RGMII = [f"{p}_{n}" for p in ("ETH", "ETH2") for n in ("TD?", "TXC", "TX_CTL", "RD?", "RXC", "RX_CTL",
                                                         "PHY_RD?", "PHY_RXC", "PHY_RX_CTL")]

NETCLASSES = [
    # name, track, clearance, via dia, via drill, diff pair width, diff pair gap, nets (patterns)
    # Default: 0.127 mm tracks, 0.1 mm clearance and 0.45 / 0.2 mm vias (JLCPCB's multilayer limits are
    # 0.09 mm and 0.2 mm holes): the board does not route at 0.15 / 0.15 with 0.6 mm vias
    ("Default", 0.127, 0.1, 0.45, 0.2, 0.2, 0.2, []),
    *[(name, 0.25, 0.2, 0.6, 0.3, 0.2, 0.2, nets + FLOATING.get(name, []))
      for name, nets in barrier_check.domains().items()],
    ("Input", 1.0, 0.25, 0.8, 0.4, 0.2, 0.2, ["+12V_IN", "+12V_FUSED", "+12V_PROT", "BK_SW"]),
    ("Power", 0.5, 0.2, 0.8, 0.4, 0.2, 0.2, ["+12V_VTX", "+5V2_SOM", "+5V", "+3V3_M2", "M2B_SW", "AMP_OUT_*", "SPK_*"]),
    ("Rail", 0.3, 0.15, 0.6, 0.3, 0.2, 0.2, ["+3V3", "+1V8", "+3V3_SD", "+3V3_DBG", "+1V8_MAG", "VMEAS_3V3", "VBUS_DBG", "GPS_5V"]),
    ("Diff100", 0.13, 0.15, 0.45, 0.2, 0.13, 0.18, ["ETH_MDI?_?", "ETH2_MDI?_?", "LVDS_CLK_?", "LVDS_TX?_?"]),
    ("Diff90", 0.16, 0.15, 0.45, 0.2, 0.16, 0.15, ["USB1_D?", "USB2_D?", "DBG_USB_D?"]),
    ("Line50", 0.16, 0.15, 0.45, 0.2, 0.2, 0.2, [*RGMII, "SD2_*", "M2_SDIO_*"]),
    ("CAN", 0.25, 0.2, 0.6, 0.3, 0.25, 0.2, ["CANB_H", "CANB_L"]),
]

PACK = list(barrier_check.DOMAINS)


def _rules():
    """The barrier: 4 mm between each pack-side domain and the chassis side, 1 mm between two pack-side domains
    (they can differ by the pack voltage when a battery cable is open). Exceptions follow the general rules, because
    the rule that comes later in the file wins. They apply only between two pads of the same part: the module U601
    gives about 3.6 mm between its own pins; the two fallback links of the VE.Direct port (R711, JP701) join two
    domains only when someone fits them.

    Rules found necessary by the two layout trials (2026-12-09); none of them lowers the 4 mm between a pack domain
    and the chassis:
    - U601's pins 1 and 2 are both on the chassis side, 2.54 mm apart: the module's 3 mm applies only across it.
    - JP401's printed bridge is copper without a net between two traction CAN pads: it is CAN-domain copper.
    - U2002 (SOT-583, 0.5 mm pitch) has 0.2 mm between its own pads and a +12V_PROT pin between two others; inside its
      courtyard the package's own gap applies, and an Input track narrows to 0.25 mm to reach the pin.
    - R711 and JP701: copper entering one pad passes the other pad of the same part, inside its courtyard.
    - The pack-side corner holes H1701 and H1703: the screw is chassis metal, so no copper within 7.5 mm of the
      hole's centre (5.9 mm from its edge), on any layer. The keep-out circles on the board say the same.
    - The exposed pads of U201 and U901 have their thermal vias in the footprint: solid to the ground pours."""
    out = ["(version 1)"]
    for d in PACK:
        others = " && ".join(f"B.NetClass != '{o}'" for o in PACK)
        out.append(f"""
(rule barrier_{d}
  (condition "A.NetClass == '{d}' && {others}")
  (constraint clearance (min 4mm)))""")
    for i, d in enumerate(PACK):
        for o in PACK[i + 1:]:
            out.append(f"""
(rule between_{d}_{o}
  (condition "(A.NetClass == '{d}' && B.NetClass == '{o}') || (A.NetClass == '{o}' && B.NetClass == '{d}')")
  (constraint clearance (min 1mm)))""")
    out.append("""
(rule barrier_inside_the_module
  (condition "A.memberOfFootprint('U601') && B.memberOfFootprint('U601')")
  (constraint clearance (min 3mm)))

(rule ved_fallback_link_R711
  (condition "A.memberOfFootprint('R711') && B.memberOfFootprint('R711')")
  (constraint clearance (min 0.2mm)))

(rule ved_fallback_link_JP701
  (condition "A.memberOfFootprint('JP701') && B.memberOfFootprint('JP701')")
  (constraint clearance (min 0.2mm)))

(rule module_chassis_pins_U601
  (condition "A.memberOfFootprint('U601') && B.memberOfFootprint('U601') && A.NetClass != 'PackCAN' && B.NetClass != 'PackCAN'")
  (constraint clearance (min 0.2mm)))

(rule bridge_of_JP401
  (condition "(A.memberOfFootprint('JP401') && A.NetName == '' && B.NetClass == 'PackCAN') || (B.memberOfFootprint('JP401') && B.NetName == '' && A.NetClass == 'PackCAN')")
  (constraint clearance (min 0.2mm)))

(rule bridge_of_JP401_other_domains
  (condition "(A.memberOfFootprint('JP401') && A.NetName == '' && (B.NetClass == 'PackVED' || B.NetClass == 'PackBMS')) || (B.memberOfFootprint('JP401') && B.NetName == '' && (A.NetClass == 'PackVED' || A.NetClass == 'PackBMS'))")
  (constraint clearance (min 1mm)))

(rule ved_fallback_link_R711_entry
  (condition "A.intersectsCourtyard('R711') && B.intersectsCourtyard('R711')")
  (constraint clearance (min 0.2mm)))

(rule ved_fallback_link_JP701_entry
  (condition "A.intersectsCourtyard('JP701') && B.intersectsCourtyard('JP701')")
  (constraint clearance (min 0.2mm)))

(rule input_width
  (condition "A.NetClass == 'Input'")
  (constraint track_width (min 0.8mm)))

(rule fine_pitch_U2002
  (condition "A.intersectsCourtyard('U2002') && B.intersectsCourtyard('U2002')")
  (constraint clearance (min 0.15mm)))

(rule input_neck_U2002
  (condition "A.NetClass == 'Input' && A.Type == 'Track' && A.intersectsCourtyard('U2002')")
  (constraint track_width (min 0.25mm)))

(rule pack_corner_screws
  (condition "A.memberOfFootprint('H1701') || A.memberOfFootprint('H1703')")
  (constraint hole_clearance (min 5.9mm)))

(rule exposed_pads_solid
  (condition "A.Type == 'Pad' && (A.memberOfFootprint('U201') || A.memberOfFootprint('U901')) && A.NetName == 'GND'")
  (constraint zone_connection solid))

# The strap resistors hang on the PHY-side ends of the RGMII receive lines; their stubs pass between
# 0402 pads at 1 mm pitch (0.36 mm gap) at 0.127 mm with 0.1 mm to the pads.
(rule strap_stub_between_pads
  (condition "A.NetName == 'ETH_PHY_R*' || A.NetName == 'ETH2_PHY_R*'")
  (constraint clearance (min 0.1mm)))
""")
    return "\n".join(out)


RULES = _rules()


def main():
    pro = {}
    if os.path.exists(PRO):
        with open(PRO) as f:
            pro = json.load(f)
    pro.setdefault("meta", {"filename": os.path.basename(PRO), "version": 3})
    classes = []
    for name, tw, cl, vd, vdr, dpw, dpg, _ in NETCLASSES:
        classes.append({"name": name, "track_width": tw, "clearance": cl, "via_diameter": vd, "via_drill": vdr,
                        "microvia_diameter": 0.3, "microvia_drill": 0.1, "diff_pair_width": dpw, "diff_pair_gap": dpg,
                        "diff_pair_via_gap": 0.25, "wire_width": 6, "bus_width": 12, "line_style": 0,
                        "schematic_color": "rgba(0, 0, 0, 0.000)", "pcb_color": "rgba(0, 0, 0, 0.000)", "priority": 0})
    ns = pro.setdefault("net_settings", {})
    ns["classes"] = classes
    ns["meta"] = {"version": 4}
    ns["netclass_patterns"] = [{"netclass": name, "pattern": pat} for name, *_, pats in NETCLASSES for pat in pats]
    board = pro.setdefault("board", {})
    ds = board.setdefault("design_settings", {})
    ds.setdefault("defaults", {})
    rules = ds.setdefault("rules", {})
    rules.update({"min_clearance": 0.09, "min_track_width": 0.09, "min_via_diameter": 0.45, "min_through_hole_diameter": 0.2,
                  "min_via_annular_width": 0.1, "min_hole_to_hole": 0.5, "min_hole_clearance": 0.2,
                  "min_copper_edge_clearance": 0.3, "min_silk_clearance": 0.0, "min_text_height": 0.6,
                  "min_text_thickness": 0.08, "solder_mask_to_copper_clearance": 0.0, "max_error": 0.005,
                  "allow_blind_buried_vias": False, "allow_microvias": False})
    ds["track_widths"] = [0.0, 0.13, 0.16, 0.2, 0.3, 0.5, 0.8, 1.0, 2.0]
    ds["via_dimensions"] = [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.45, "drill": 0.2},
                            {"diameter": 0.6, "drill": 0.3}, {"diameter": 0.8, "drill": 0.4}]
    sev = ds.setdefault("rule_severities", {})
    sev.update({"silk_overlap": "warning", "silk_over_copper": "warning", "lib_footprint_issues": "warning",
                "lib_footprint_mismatch": "warning", "courtyards_overlap": "error"})
    pro.setdefault("libraries", {"pinned_footprint_libs": [], "pinned_symbol_libs": []})
    with open(PRO, "w") as f:
        json.dump(pro, f, indent=2)
    print("wrote", PRO)
    with open(DRU, "w") as f:
        f.write(RULES)
    print("wrote", DRU)


if __name__ == "__main__":
    main()
