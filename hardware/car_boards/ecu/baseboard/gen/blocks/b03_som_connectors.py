"""Sheet 3: the four board-to-board connectors of the SOM, the boot-mode switch, the buttons.

The connector pins are not typed here. gen/data/som_pins.json lists, for every pin of the SOM's J801, J802, J803
and J901, the SOM's net and the net on this board; tools/pin_alloc.py writes it (docs/baseboard_spec.md section 5 is
the same table for reading). The receptacle on this board has the pin numbers of the SOM connector it mates with.

Series resistors of signals that leave for a field connector are drawn on the sheet of that function, and are
placed at these connectors on the board.
"""
import json
import os

from kit import NC, C, R, TPT, add, block, group, symbol

B = block(3, "SOM connectors: the four receptacles of the i.MX 93 EVK SOM, boot-mode switch, buttons, test pads")

_ROWS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "som_pins.json")))
# reference on this board, SOM connector, positions, receptacle, order code, footprint
_CONN = [
    ("J301", "J801", 80, "DF40C-80DS-0.4V(51)", "C312960", "Connector_Hirose_DF40:Hirose_DF40C-80DS-0.4V_2x40_P0.4mm"),
    ("J302", "J802", 80, "DF40C-80DS-0.4V(51)", "C312960", "Connector_Hirose_DF40:Hirose_DF40C-80DS-0.4V_2x40_P0.4mm"),
    ("J303", "J803", 100, "DF40C-100DS-0.4V(51)", "C597931", "Connector_Hirose_DF40:Hirose_DF40C-100DS-0.4V_2x50_P0.4mm"),
    ("J304", "J901", 12, "DF40B-12DS-0.4V(58)", "C3641147", "Connector_Hirose_DF40:Hirose_DF40B-12DS-0.4V_2x06-1MP_P0.4mm"),
]
_TITLE = {
    "J801": "supply into the SOM, 1.8 V out, both Ethernet ports, JTAG, clock outputs, I2C",
    "J802": "LVDS, USB, microSD, buttons, tamper (MIPI and the second USB are not used)",
    "J803": "the GPIO pads, consoles, CAN 1, I2S, SDIO of the radio card, ADC, 3.3 V out",
    "J901": "the SOM's measurement supply (must be fed) and its unused test interface",
}

_tp = 0
_groups = {}
for ref, som, n, mpn, code, fp in _CONN:
    rows = {pin: (snet, bnet) for c, pin, snet, bnet, use in _ROWS if c == som}
    assert sorted(rows) == list(range(1, n + 1)), som
    odd = [(str(p), rows[p][0], "passive") for p in range(1, n + 1, 2)]
    even = [(str(p), rows[p][0], "passive") for p in range(2, n + 1, 2)]
    mp = [("MP", "MP", "passive")] if som == "J901" else []
    lib = symbol("SOM_" + som, "J", fp, "", f"Receptacle mating the SOM's {som}; pin names are the SOM's nets",
                 left=odd, right=even, bottom=mp, pin_len=2 if n > 99 else 1)
    pins = {p: (bnet or NC) for p, (snet, bnet) in rows.items()}
    if mp:
        pins["MP"] = "GND"
    add(ref, lib, f"SOM {som}", fp, pins, B, mpn=mpn, mfr="Hirose", lcsc=code,
        spec=f"Receptacle 0.4 mm, {n} positions, 1.5 mm mated height, 0.3 A per contact, 30 mating cycles. "
             f"Mates the SOM's {som}; pad n = SOM pin n. Position and rotation from the SOM's layout: see the board files")
    refs = [ref]
    for p in sorted(rows):
        bnet = rows[p][1]
        if bnet.startswith("TP_") and not any(x == bnet for x in _groups.get("tp", [])):
            _tp += 1
            TPT(f"TP3{_tp:02d}", bnet, B)
            _groups.setdefault("tp", []).append(bnet)
            refs.append(f"TP3{_tp:02d}")
    _groups[som] = refs

# Decoupling at the connector pins (bottom side, under the receptacles)
C("C301", "10u", "+5V2_SOM", "GND", B, spec="at J301 pins 1 to 10")
C("C302", "10u", "+5V2_SOM", "GND", B, spec="at J301 pins 1 to 10")
C("C303", "10u", "+3V3", "GND", B, spec="at J303 pins 91 to 100")
C("C304", "100n", "+3V3", "GND", B, spec="at J303 pins 91 to 100")
C("C305", "10u", "+1V8", "GND", B, spec="at J301 pins 19 to 26")
C("C306", "100n", "+1V8", "GND", B, spec="at J301 pins 19 to 26")

group(B, "3.1  J301 mates the SOM's J801: " + _TITLE["J801"], _groups["J801"] + ["C301", "C302", "C305", "C306"],
      note=["Pins 1 to 10 take the 5.15 V supply: at most 3 A through the ten pins (0.3 A each).",
            "The Ethernet, JTAG and clock-output pads are 1.8 V. Pin names inside the symbol are the SOM's own net names."])
group(B, "3.2  J302 mates the SOM's J802: " + _TITLE["J802"], _groups["J802"])
group(B, "3.3  J303 mates the SOM's J803: " + _TITLE["J803"], _groups["J803"] + ["C303", "C304"],
      note=["GPIO pads are 3.3 V; SD3 (the radio card) is 1.8 V. Pins 1, 5, 12 and 16 are boot straps (group 3.5):",
            "nothing may drive or pull them while the SOM is in reset."])
group(B, "3.4  J304 mates the SOM's J901: " + _TITLE["J901"], _groups["J901"],
      note=["VMEAS_3V3 on pins 1 and 11 closes the SOM's supply switches: without it the SOM does not start."])

# Boot-mode switch, as on NXP's base board: 1 k from each strap pad to its switch node.
add("SW301", "Switch:SW_DIP_x04", "BOOT", "Button_Switch_SMD:SW_DIP_SPSTx04_Slide_KingTek_DSHP04TS_W7.62mm_P1.27mm",
    {1: "BOOT0", 8: "BOOT0_H", 2: "BOOT1", 7: "BOOT1_L", 3: "BOOT2", 6: "BOOT2_H", 4: "BOOT3", 5: "BOOT3_H"}, B,
    mpn="DSHP04TSGET", mfr="YE", lcsc="C40736",
    spec="4 x SPST slide switch, 1.27 mm. Pole n joins pads n and 9 - n (from the footprint; check one part with a "
         "meter). Poles 1, 3, 4 closed = bit 1; pole 2 closed = bit 0")
for bit, net in enumerate(["CON_A55_TX", "CON_M33_TX", "I2S_LRCLK", "I2S_DOUT"]):
    k = 311 + 3 * bit
    R(f"R{k}", "1k", net, f"BOOT{bit}", B, spec="1%, 0402 (keeps the switch circuit off the signal)")
    if bit == 1:
        R(f"R{k + 1}", "1k", "BOOT1_L", "GND", B, spec="1%, 0402 (pole 2 closed: 0.55 V on the pad against the SOM's 10 k)")
    else:
        R(f"R{k + 1}", "100k", f"BOOT{bit}", "GND", B)
        R(f"R{k + 2}", "4k7", f"BOOT{bit}_H", "+3V3", B, spec="1%, 0402 (pole closed: 2.57 V on the pad, worst case)")
    TPT(f"TP35{bit}", f"BOOT{bit}", B)
group(B, "3.5  Boot-mode switch on the four strap pads (read once, at reset)",
      ["SW301", "R311", "R312", "R313", "TP350", "R314", "R315", "TP351", "R317", "R318", "R319", "TP352",
       "R320", "R321", "R322", "TP353"],
      note=["Bits 3 2 1 0.  All poles open: 0010 = eMMC (normal).  Pole 1 closed: 0011 = microSD.",
            "Poles 1 and 2 closed: 0001 = USB download on the device port.  Pole 4 closed as well: the Cortex-M33 starts first.",
            "Pad thresholds 0.99 V and 2.31 V; pad pull-down 24 to 87 k. Closed pole 1, 3 or 4: 2.57 V worst case."])

add("SW302", "Switch:SW_Push", "ON/OFF", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", {1: "ONOFF", 2: "GND"}, B,
    mpn="TS-1187A-B-A-B", mfr="XKB", lcsc="C318884", spec="Tactile switch. ONOFF is in the SOM's 1.8 V backup domain "
    "(100 k pull-up on the SOM): nothing at 3.3 V may touch it")
C("C311", "100p", "ONOFF", "GND", B)
add("SW303", "Switch:SW_Push", "RESET", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", {1: "SYS_NRST", 2: "GND"}, B,
    mpn="TS-1187A-B-A-B", mfr="XKB", lcsc="C318884", spec="Tactile switch. SYS_NRST is the PMIC's reset input: 1.8 V, "
    "100 k pull-up inside the PMIC, 50 ms debounce, so hold the button longer than that")
C("C312", "100p", "SYS_NRST", "GND", B)
R("R331", "100k", "TAMPER0", "GND", B)
R("R332", "100k", "TAMPER1", "GND", B)
R("R333", "100k", "USB2_VBUS_DET", "GND", B, spec="1%, 0402 (the second USB port is not used)")
R("R334", "0", "ADC_IN2", "GND", B, spec="link: an unused ADC input is tied to ground (i.MX 93 data sheet, table 4)")
R("R335", "0", "ADC_IN3", "GND", B, spec="link: an unused ADC input is tied to ground; remove it to use the input")
group(B, "3.6  On/off and reset buttons (1.8 V lines, no pull-up on this board), unused inputs tied down",
      ["SW302", "C311", "SW303", "C312", "R331", "R332", "R333", "R334", "R335"])

for n in range(1, 5):
    add(f"H30{n}", "Mechanical:MountingHole_Pad", "SOM M2", "vcu:Standoff_SMTSO2015CTJ", {1: "GND"}, B,
        mpn="SMTSO2015CTJ", mfr="Sinhoo", lcsc="C2916320",
        spec="Reflow standoff M2 x 1.5 mm under one of the SOM's four holes (53.34 mm square)")
group(B, "3.7  The SOM's four M2 standoffs, 1.5 mm high", ["H301", "H302", "H303", "H304"])
