"""Sheet 18: the LVDS display header.

No panel is chosen yet. The header has the pin allocation of the display header on NXP's base board for this SOM, so
that a cable made for that board fits. The five LVDS pairs come straight from the SOM's connector (100 ohm
differential) and pass three flow-through protection arrays at the header. The panel supply and the backlight supply
are each selected by a solder link between +5V and +12V_PROT, open as delivered (12 V on a 5 V panel destroys it),
and each is fused with 1 A. Enable and backlight PWM leave through 100 ohm.

Values: calc/b18_display.py. Part research: docs/parts.md section 12.
"""
from kit import NC, R0603, C, R, TPT, add, block, group, symbol

B = block(18, "Display: LVDS header, protection arrays, panel and backlight supply by solder link, enable and PWM")

# --------------------------------------------------------------------------- panel and backlight supply
_JP = "Jumper:SolderJumper-3_P1.3mm_Open_RoundedPad1.0x1.5mm"
# KiCad's Jumper:SolderJumper_3_Open has the same three pads. It is redrawn as a box with the common pad on the right
# so that the supply reads from left to right: the drawing code wires only left and right pins.
_LINK = symbol("SolderLink_3_Open", "JP", _JP, "", "Solder link with three pads, open: pad 2 is the common pad",
               left=[("1", "A", "passive"), ("3", "B", "passive")], right=[("2", "COM", "passive")])
_FUSE = dict(mpn="0466001.NRHF", mfr="Littelfuse", lcsc="C151135")
for n, (sel, out, what, pins) in enumerate([("LVDS_VCC_SEL", "LVDS_VCC", "panel supply", "1, 2, 3"),
                                            ("LVDS_BL_VCC_SEL", "LVDS_BL_VCC", "backlight supply", "23, 24, 25")], 1):
    add(f"JP180{n}", _LINK, "open", _JP, {1: "+5V", 2: sel, 3: "+12V_PROT"}, B,
        in_bom=False,
        spec=f"Solder link, three pads, open as delivered: selects the {what}. Bridge pads 1 and 2 for +5V or pads "
             "2 and 3 for +12V_PROT (9 to 16 V), never all three. Copper only; the bridge carries far more than "
             "the 1 A of the fuse behind it")
    add(f"F180{n}", "Device:Fuse", "1A", "Fuse:Fuse_1206_3216Metric", {1: sel, 2: out}, B,
        spec=f"Fuse 1 A, 63 V, very fast, 1206, 0.075 ohm cold, breaks 50 A: protects the cable and the rail behind "
             f"the {what}. 0.75 A continuous after the maker's 25 % re-rating. The +5V rail has no current limit "
             "of its own", **_FUSE)
    C(f"C18{2 * n - 1:02d}", "10u", out, "GND", B, part="10u/50V", spec=f"at header pins {pins}; 50 V part because "
      "the link can select 12 V")
    C(f"C18{2 * n:02d}", "100n", out, "GND", B, spec=f"at header pins {pins}")
    TPT(f"TP180{n}", out, B)
group(B, "18.1  Panel and backlight supply: +5V or +12V_PROT by solder link (open as delivered), 1 A fuses",
      ["JP1801", "F1801", "C1801", "C1802", "TP1801", "JP1802", "F1802", "C1803", "C1804", "TP1802"],
      note=["Each link: pads 1-2 = +5V, pads 2-3 = +12V_PROT. Open until a panel is chosen: 12 V on a 5 V panel destroys it.",
            "Fuse 1 A (0.75 A continuous): 3.8 W at 5 V, 9 W at 12 V. It is the smallest rating in the path: three "
            "header pins carry 4.5 A, the solder bridge more.",
            "80 mV across the fuse at 1 A. Tracks of these two nets 0.5 mm or wider."])

# --------------------------------------------------------------------------- protection
_ESD = dict(mpn="TPD4E05U06DQAR", mfr="Texas Instruments", lcsc="C138714")
_ESD_SPEC = ("Four-line protection array, 0.5 pF per line, working voltage 5.5 V, breakdown 6.5 V min, leakage 10 nA "
             "max, IEC 61000-4-2 12 kV contact. Flow-through: pads 10, 9, 7, 6 have no internal connection and carry "
             "the net of the pad opposite (1, 2, 4, 5). At the header; keep each pair together through the package. ")
for ref, nets, what in [
        ("U1801", ["LVDS_TX0_P", "LVDS_TX0_N", "LVDS_TX1_P", "LVDS_TX1_N"], "Data pairs 0 and 1"),
        ("U1802", ["LVDS_TX2_P", "LVDS_TX2_N", "LVDS_CLK_P", "LVDS_CLK_N"], "Data pair 2 and the clock pair"),
        ("U1803", ["LVDS_TX3_P", "LVDS_TX3_N", "LVDS_EN_R", "LVDS_BL_PWM_R"],
         "Data pair 3; the two spare lines protect the enable and PWM lines on the cable side of their resistors")]:
    a, b, c, d = nets
    add(ref, "Power_Protection:TPD4E05U06DQA", "TPD4E05U06", "Package_SON:USON-10_2.5x1.0mm_P0.5mm",
        {1: a, 10: a, 2: b, 9: b, 4: c, 7: c, 5: d, 6: d, 3: "GND", 8: "GND"}, B, spec=_ESD_SPEC + what, **_ESD)
group(B, "18.2  Protection arrays at the header (flow-through); the five pairs come straight from the SOM, 100 ohm differential",
      ["U1801", "U1802", "U1803"],
      note=["0.5 pF per line on a 100 ohm pair: 25 ps, against a bit time of 1.8 ns at an 80 MHz pixel clock. No common-mode "
            "filters: the cable is short and inside the enclosure.",
            "Ground on both sides of each pair from the SOM connector to the header, no layer change if it can be avoided."])

# --------------------------------------------------------------------------- header
add("J1801", "Connector_Generic:Conn_02x20_Odd_Even", "LVDS 2x20 2.0mm",
    "Connector_PinHeader_2.00mm:PinHeader_2x20_P2.00mm_Vertical",
    {1: "LVDS_VCC", 2: "LVDS_VCC", 3: "LVDS_VCC", 4: "GND", 5: "GND", 6: "GND",
     7: "LVDS_TX0_N", 8: "LVDS_TX0_P", 9: "LVDS_TX1_N", 10: "LVDS_TX1_P", 11: "LVDS_TX2_N", 12: "LVDS_TX2_P",
     13: "GND", 14: "GND", 15: "LVDS_CLK_N", 16: "LVDS_CLK_P", 17: "LVDS_TX3_N", 18: "LVDS_TX3_P",
     19: NC, 20: NC, 21: NC, 22: NC, 23: "LVDS_BL_VCC", 24: "LVDS_BL_VCC", 25: "LVDS_BL_VCC",
     26: "GND", 27: "GND", 28: "GND", 29: "LVDS_BL_PWM_R", 30: "LVDS_EN_R",
     31: "LVDS_1V8", 33: "LVDS_1V8", 32: "LVDS_3V3", 34: "LVDS_3V3", 35: "GND", 36: "GND",
     37: NC, 38: NC, 39: NC, 40: NC}, B,
    mpn="PZ200-2-20-Z", mfr="HCTL", lcsc="C2906006", hand=True,
    spec="Pin header 2 x 20, 2.0 mm, straight, through hole, 1.5 A per pin, -40 to +105 C. Second source Mintron "
         "MTP220-1220S1 (C376094). Pin allocation of the display header of NXP's base board: minus of each pair on "
         "the odd pin, plus on the even pin. Pins 19 to 22 and 37 to 40 carry touch-panel and unnamed nets there "
         "and are open here. Not shrouded: mark pin 1 on the silkscreen. Through hole: soldered by hand, and it can stay "
         "off until a panel is chosen")
R("R1801", "100", "LVDS_BL_PWM", "LVDS_BL_PWM_R", B,
  spec="1%, 0402 (series resistor at the SOM connector: backlight PWM from TPM6 channel 0, 3.3 V)")
R("R1802", "100k", "LVDS_BL_PWM", "GND", B, spec="1%, 0402 (backlight off while the SOM does not drive the line)")
R("R1803", "100", "LVDS_EN", "LVDS_EN_R", B,
  spec="1%, 0402 (series resistor at the SOM connector: panel and backlight enable, 3.3 V, high = on)")
R("R1804", "100k", "LVDS_EN", "GND", B, spec="1%, 0402 (display off while the SOM does not drive the line)")
R("R1805", "0", "+1V8", "LVDS_1V8", B, fp=R0603, dnp=True,
  spec="1%, 0603 (not fitted. Link that puts the SOM's 1.8 V on header pins 31 and 33, for a panel that needs it)")
R("R1806", "0", "+3V3", "LVDS_3V3", B, fp=R0603, dnp=True,
  spec="1%, 0603 (not fitted. Link that puts the SOM's 3.3 V on header pins 32 and 34, for a panel that needs it)")
TPT("TP1803", "LVDS_1V8", B)
TPT("TP1804", "LVDS_3V3", B)
group(B, "18.3  LVDS header, pin allocation of NXP's base board; enable and backlight PWM through 100 ohm",
      ["J1801", "R1801", "R1802", "R1803", "R1804", "R1805", "TP1803", "R1806", "TP1804"],
      note=["Enable and PWM: 100 ohm in series at the SOM, 100 kohm to GND (at most 0.5 V with 5 uA of pad leakage). "
            "100 ohm with 100 pF of cable: 10 ns.",
            "Pins 31 to 34 would put the SOM's own 1.8 V and 3.3 V on the cable: both links stay unfitted until a panel "
            "needs them."])
