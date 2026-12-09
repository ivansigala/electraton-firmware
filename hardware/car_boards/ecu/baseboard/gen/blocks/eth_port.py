"""One gigabit Ethernet port: RGMII PHY RTL8211FDI-CG, its crystal, the jack with magnetics, protection.

A helper, not a sheet: importing it adds nothing. Sheets 12 and 19 call eth_port(), so the two ports are the same
circuit with other net names, another PHY address and, on sheet 19, links in the reset and interrupt lines.

Pin numbers: RTL8211F(I)/RTL8211FD(I) datasheet rev. 1.4, tables 1 to 9; HanRun HR911130A sheet rev. A; TI
TPD4E05U06 (SLVSBO7O) table 4-2; YXC YSX321SL series sheet. The values are worked out in calc/eth_port.py.
"""
from kit import C, NC, R, TPT, add, flag, group, symbol

QFN40 = "Package_DFN_QFN:QFN-40-1EP_5x5mm_P0.4mm_EP3.6x3.6mm"
JACK_FP = "vcu:RJ45_HanRun_HR911130A"

# RGMII receive pins, which are also the PHY's configuration straps: (PHY pin, RGMII name, strap name)
RX = [("27", "RXC", "PHYAD1"), ("26", "RX_CTL", "PHYAD2"), ("25", "RD0", "RXDLY"), ("24", "RD1", "TXDLY"),
      ("23", "RD2", "PLLOFF"), ("22", "RD3", "PHYAD0")]
TX = [("20", "TXC"), ("19", "TX_CTL"), ("18", "TD0"), ("17", "TD1"), ("16", "TD2"), ("15", "TD3")]


def _symbols():
    phy = symbol(
        "RTL8211FDI", "U", QFN40, "", "Gigabit Ethernet PHY, RGMII, 1.0 V core regulator (LDO type), QFN-40",
        left=[("20", "TXC", "input"), ("19", "TXCTL", "input"), ("18", "TXD0", "input"), ("17", "TXD1", "input"),
              ("16", "TXD2", "input"), ("15", "TXD3", "input"), None,
              ("27", "RXC/PHYAD1", "output"), ("26", "RXCTL/PHYAD2", "output"), ("25", "RXD0/RXDLY", "output"),
              ("24", "RXD1/TXDLY", "output"), ("23", "RXD2/PLLOFF", "output"), ("22", "RXD3/PHYAD0", "output"), None,
              ("13", "MDC", "input"), ("14", "MDIO", "bidirectional"), None,
              ("12", "PHYRSTB", "input"), ("31", "INTB/PMEB", "open_collector")],
        right=[("1", "MDIP0", "bidirectional"), ("2", "MDIN0", "bidirectional"), ("4", "MDIP1", "bidirectional"),
               ("5", "MDIN1", "bidirectional"), ("6", "MDIP2", "bidirectional"), ("7", "MDIN2", "bidirectional"),
               ("9", "MDIP3", "bidirectional"), ("10", "MDIN3", "bidirectional"), None,
               ("32", "LED0/CFG_EXT", "output"), ("33", "LED1/CFG_LDO0", "output"), ("34", "LED2/CFG_LDO1", "output"),
               None, ("39", "RSET", "passive"), ("35", "CLKOUT", "output"), None,
               ("36", "XTAL_IN", "input"), ("37", "XTAL_OUT", "output")],
        top=[("11", "AVDD33", "power_in"), ("40", "AVDD33", "power_in"), None, ("29", "DVDD33", "power_in"), None,
             ("28", "DVDD_RG", "power_out"), None, ("30", "LDO_OUT", "power_out"), ("21", "DVDD10", "power_in"),
             ("3", "AVDD10", "power_in"), ("8", "AVDD10", "power_in"), ("38", "AVDD10", "power_in")],
        bottom=[("41", "GND", "power_in")])
    jack = symbol(
        "HR911130A", "J", JACK_FP, "", "RJ45 jack with 1000Base-T magnetics and two LEDs, shielded, right angle",
        left=[("2", "MDI0+", "passive"), ("3", "MDI0-", "passive"), ("4", "MDI1+", "passive"), ("7", "MDI1-", "passive"),
              ("5", "MDI2+", "passive"), ("6", "MDI2-", "passive"), ("8", "MDI3+", "passive"), ("9", "MDI3-", "passive"),
              None, ("1", "CT", "passive"), None, ("11", "GREEN_A", "passive"), ("12", "GREEN_K", "passive"),
              ("14", "YELLOW_A", "passive")],
        right=[("10", "TERM", "passive"), ("SH", "SHIELD", "passive")],
        bottom=[("13", "YELLOW_K", "passive")])
    return phy, jack


def eth_port(B, n, P, addr, name, links, soc_port, int_to_som=True):
    """Add one port to sheet `n` (block title B). P = net prefix ("ETH" or "ETH2"), addr = PHY address (1 to 7),
    name = what the jack is marked with, links = True puts 0 ohm links between the PHY's reset and interrupt pins and
    the SOM (the PHY then also works with the links removed), soc_port = the SOM's pad group, for the texts,
    int_to_som = False leaves the interrupt on the PHY side only, with its pull-up and a test pad (Linux polls)."""
    assert 1 <= addr <= 7, "address 0 is the broadcast address"
    PHY, JACK = _symbols()

    def ref(kind, i):
        return f"{kind}{n}{i:02d}"

    v33a, v10, v18 = f"{P}_AVDD33", f"{P}_VDD10", f"{P}_VDD18"
    rst_phy = f"{P}_PHY_RST_N" if links else f"{P}_RST_N"
    int_phy = f"{P}_PHY_INT_N" if links else f"{P}_INT_N"
    mdi = [f"{P}_MDI{i}_{s}" for i in range(4) for s in "PN"]          # MDI0_P, MDI0_N, MDI1_P, ...

    # ------------------------------------------------------------------ PHY
    pins = {1: mdi[0], 2: mdi[1], 4: mdi[2], 5: mdi[3], 6: mdi[4], 7: mdi[5], 9: mdi[6], 10: mdi[7],
            3: v10, 8: v10, 38: v10, 21: v10, 30: v10, 11: v33a, 40: v33a, 29: "+3V3", 28: v18, 41: "GND",
            12: rst_phy, 13: f"{P}_MDC", 14: f"{P}_MDIO", 31: int_phy,
            32: f"{P}_LED0", 33: f"{P}_LED1", 34: f"{P}_LED2", 35: f"{P}_CLKOUT", 36: f"{P}_XI", 37: f"{P}_XO",
            39: f"{P}_RSET"}
    pins.update({pin: f"{P}_{sig}" for pin, sig in TX})
    pins.update({pin: f"{P}_PHY_{sig}" for pin, sig, strap in RX})
    add(ref("U", 1), PHY, "RTL8211FDI-CG", QFN40, pins, B, mpn="RTL8211FDI-CG", mfr="Realtek", lcsc="C692886",
        spec=f"Gigabit PHY on the SOM's {soc_port} pads, RGMII at 1.8 V, address {addr}. -40 to 85 C. The type with LDO "
             "regulators: 1.0 V core on pin 30 (no inductor) and 1.8 V for the RGMII pads on pin 28. 3.3 V supply 2.97 to "
             "3.63 V, rise time 0.5 to 100 ms. Second source RTL8211FD-CG (0 to 70 C). Not the F / FI types: they need "
             "an inductor on pin 30")

    # Receive lines: strap at the PHY pin, then 22 ohm, then the SOM. A strap is read at power-up and at reset.
    strap = {"PHYAD0": addr & 1, "PHYAD1": (addr >> 1) & 1, "PHYAD2": (addr >> 2) & 1, "PLLOFF": 0, "TXDLY": 1, "RXDLY": 1}
    why = {"PHYAD0": "address bit 0", "PHYAD1": "address bit 1", "PHYAD2": "address bit 2",
           "PLLOFF": "0 = the PLL keeps running while the cable is unplugged",
           "TXDLY": "1 = the PHY delays TXC by 2 ns", "RXDLY": "1 = the PHY delays RXC by 2 ns"}
    rx_refs = []
    for i, (pin, sig, st) in enumerate(RX, 1):
        R(ref("R", i), "22", f"{P}_PHY_{sig}", f"{P}_{sig}", B, lcsc="C25092", mpn="0402WGF220JTCE", mfr="UNI-ROYAL",
          spec="1%, 0402 (source termination of a line the PHY drives, placed at the PHY: see the group note)")
        if strap[st]:
            R(ref("R", 6 + i), "2k2", f"{P}_PHY_{sig}", v18, B,
              spec=f"1%, 0402 (strap {st} = 1: {why[st]}. 2.2 k and not 4.7 k: the SOM's pad pulls down with 13 to "
                   "48 k while it is in reset, and the PHY needs 1.2 V)")
        else:
            R(ref("R", 6 + i), "4k7", f"{P}_PHY_{sig}", "GND", B, spec=f"1%, 0402 (strap {st} = 0: {why[st]})")
        rx_refs += [ref("R", 6 + i), ref("R", i)]

    R(ref("R", 13), "1k5", f"{P}_MDIO", "+1V8", B, lcsc="C25867", mpn="0402WGF1501TCE", mfr="UNI-ROYAL",
      spec="1%, 0402 (MDIO pull-up, the value the PHY's datasheet asks for; 1.2 mA when the line is low)")
    R(ref("R", 14), "10k", rst_phy, "GND", B, dnp=links,
      spec="1%, 0402 (holds the PHY in reset until software releases it)" if not links else
           "1%, 0402 (position for holding the PHY in reset; not fitted: this PHY must start without the SOM's pad)")
    R(ref("R", 15), "10k", rst_phy, "+3V3", B, dnp=not links,
      spec="1%, 0402 (the PHY starts by itself, on its power-on reset)" if links else
           "1%, 0402 (position for letting the PHY start by itself, as on NXP's board; fit this or the pull-down)")
    R(ref("R", 16), "4k7", int_phy, "+3V3", B, spec="1%, 0402 (INTB is open drain, low = interrupt)")
    R(ref("R", 17), "2k49", f"{P}_RSET", "GND", B, lcsc="C25884", mpn="0402WGF2491TCE", mfr="UNI-ROYAL",
      spec="1%, 0402 (reference resistor. The value is NXP's on the EVK base board; the PHY's datasheet gives none)")
    R(ref("R", 18), "4k7", f"{P}_LED0", "GND", B, spec="1%, 0402 (strap CFG_EXT = 0: the RGMII pads run from the PHY's own regulator)")
    R(ref("R", 19), "4k7", f"{P}_LED0", "+3V3", B, dnp=True,
      spec="1%, 0402 (CFG_EXT = 1, pads supplied from +1V8: fit this, remove the 4.7 k to ground, then fit the link to +1V8)")
    TPT(ref("TP", 4), f"{P}_LED0", B)
    R(ref("R", 20), "4k7", f"{P}_LED1", "GND", B,
      spec="1%, 0402 (strap CFG_LDO0 = 0; with CFG_LDO1 = 1 the pad supply is 1.8 V. A pin strapped low drives its LED high)")
    R(ref("R", 21), "510", f"{P}_LED1", f"{P}_LED_Y_A", B, lcsc="C25123", mpn="0402WGF5100TCE", mfr="UNI-ROYAL",
      spec="1%, 0402 (yellow LED of the jack, link at 100 Mbit/s: about 2 mA)")
    R(ref("R", 22), "4k7", f"{P}_LED2", "+3V3", B,
      spec="1%, 0402 (strap CFG_LDO1 = 1. A pin strapped high drives its LED low)")
    TPT(ref("TP", 5), f"{P}_CLKOUT", B)      # 125 MHz after reset: the place to measure the crystal frequency
    phy_refs = [ref("U", 1)] + rx_refs + [ref("R", 13), ref("R", 15), ref("R", 14)]
    if links:
        R(ref("R", 28), "0", f"{P}_RST_N", rst_phy, B, spec="1%, 0402 (link: remove it if Linux cannot drive this pad)")
        if int_to_som:
            R(ref("R", 29), "0", f"{P}_INT_N", int_phy, B, spec="1%, 0402 (link: without it Linux polls the PHY)")
        TPT(ref("TP", 6), rst_phy, B)
        TPT(ref("TP", 7), f"{P}_RST_N", B)
        TPT(ref("TP", 8), int_phy, B)
        phy_refs += [ref("TP", 6), ref("R", 28), ref("TP", 7), ref("R", 16), ref("TP", 8)]
        if int_to_som:
            TPT(ref("TP", 9), f"{P}_INT_N", B)
            phy_refs += [ref("R", 29), ref("TP", 9)]
    else:
        phy_refs += [ref("R", 16)]
    phy_refs += [ref("R", 18), ref("R", 19), ref("TP", 4), ref("R", 20), ref("R", 21), ref("R", 22), ref("R", 17),
                 ref("TP", 5)]
    bits = f"{strap['PHYAD2']}{strap['PHYAD1']}{strap['PHYAD0']}"
    note = [f"Straps, read at reset: PHYAD2..0 = {bits} (address {addr}); TXDLY = RXDLY = 1: the PHY delays both clocks by 2 ns "
            '(phy-mode "rgmii-id");',
            "CFG_EXT = 0, CFG_LDO1..0 = 10: pads at 1.8 V from the PHY. A strap at 1 takes 2.2 k: 1.39 V against the "
            "SOM pad's 13 k pull-down (1.2 V needed).",
            "22 ohm at the PHY's outputs: first step at the SOM 0.7 x 1.8 V or more for any driver up to 71 ohm. "
            "Reset: low for 10 ms, then 50 ms." + (
                f" Without the two links the PHY starts on R{n}15 and Linux polls it." if links else "")]
    group(B, f"{n}.1  PHY: RGMII to the SOM ({soc_port}), management, straps, LED outputs", phy_refs, note=note)

    # ------------------------------------------------------------------ supplies of the PHY
    add(ref("FB", 1), "Device:FerriteBead", "120R 2A", "Inductor_SMD:L_0603_1608Metric", {1: "+3V3", 2: v33a}, B,
        mpn="BLM18PG121SN1D", mfr="Murata", lcsc="C14709",
        spec="120 ohm at 100 MHz, 2 A, 0.05 ohm, 0603. Feeds the analogue 3.3 V pins, as on NXP's board; with the "
             "capacitors behind it it also slows the edge the PHY sees when +3V3 comes up")
    C(ref("C", 3), "10u", v33a, "GND", B, spec="behind the bead")
    C(ref("C", 4), "100n", v33a, "GND", B, spec="at pin 11")
    C(ref("C", 5), "100n", v33a, "GND", B, spec="at pin 40")
    TPT(ref("TP", 1), v33a, B)
    flag(v33a)
    C(ref("C", 6), "100n", "+3V3", "GND", B, spec="at pin 29")
    C(ref("C", 7), "1u", v10, "GND", B, spec="output capacitor of the 1.0 V regulator, at pin 30 (the datasheet asks for 0.1 uF or more)")
    for i, pin in enumerate((30, 21, 3, 8, 38)):
        C(ref("C", 8 + i), "100n", v10, "GND", B, spec=f"at pin {pin}")
    TPT(ref("TP", 2), v10, B)
    C(ref("C", 13), "1u", v18, "GND", B, spec="output capacitor of the 1.8 V pad regulator, at pin 28")
    C(ref("C", 14), "100n", v18, "GND", B, spec="at pin 28")
    R(ref("R", 25), "0", v18, "+1V8", B, dnp=True,
      spec="1%, 0402 (link for supplying the RGMII pads from the SOM's 1.8 V. Never fit it while CFG_EXT is 0: "
           "it would join two regulators)")
    TPT(ref("TP", 3), v18, B)
    group(B, f"{n}.2  PHY supplies: 3.3 V analogue behind a bead, 1.0 V core and 1.8 V pads from the PHY's own regulators",
          [ref("FB", 1), ref("C", 3), ref("C", 4), ref("C", 5), ref("TP", 1), ref("C", 6),
           ref("C", 7)] + [ref("C", 8 + i) for i in range(5)] + [ref("TP", 2),
           ref("C", 13), ref("C", 14), ref("R", 25), ref("TP", 3)],
          nodes={v33a, v10, v18},
          note=["All of the PHY's current comes from +3V3: about 0.3 A with a gigabit link (estimate: the datasheet has no figure),",
                "27 mA with the cable unplugged. The 1.0 V and 1.8 V rails feed this PHY only. +3V3 must rise in 0.5 to 100 ms."])

    # ------------------------------------------------------------------ crystal
    add(ref("Y", 1), "Device:Crystal_GND24", "25MHz 12pF", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
        {1: f"{P}_XI", 2: "GND", 3: f"{P}_XO_X", 4: "GND"}, B, mpn="X322525MOB4SI", mfr="YXC", lcsc="C9006",
        spec="25 MHz fundamental, load 12 pF, 10 ppm at 25 C, 20 ppm over -40 to 85 C, 3 ppm a year, ESR 50 ohm max "
             "(the PHY's limit), drive 0.2 mW max. Pads 1 and 3 crystal, 2 and 4 lid. The PHY wants 50 ppm in total. The 12 pF "
             "is from the distributor's listing, not from the maker's sheet")
    C(ref("C", 1), "18p", f"{P}_XI", "GND", B, rating="50V C0G 0402",
      spec="load capacitor: 18 / 2 + 3 pF of pins and pads = 12 pF (15 pF, C1548, if the measured frequency is low)")
    C(ref("C", 2), "18p", f"{P}_XO_X", "GND", B, rating="50V C0G 0402", spec="load capacitor, as the other one")
    R(ref("R", 24), "0", f"{P}_XO_X", f"{P}_XO", B,
      spec="1%, 0402 (place for a series resistor if the measured drive level is above the crystal's 0.2 mW)")
    group(B, f"{n}.3  25 MHz crystal of the PHY", [ref("Y", 1), ref("C", 1), ref("C", 2), ref("R", 24)],
          note=["Load 12 pF = 18 pF / 2 + 3 pF stray (estimate). 1 pF of error pulls about 10 ppm.",
                "Budget 10 + 20 + 3 ppm (crystal) + 12 ppm (load) = 45 of 50 ppm.",
                "Check on the first board: 125 MHz on the CLKOUT pad."])

    # ------------------------------------------------------------------ line side
    for k in (0, 1):
        a = mdi[4 * k:4 * k + 4]                                       # two pairs per array
        add(ref("U", 2 + k), "Power_Protection:TPD4E05U06DQA", "TPD4E05U06", "Package_SON:USON-10_2.5x1.0mm_P0.5mm",
            {1: a[0], 10: a[0], 2: a[1], 9: a[1], 4: a[2], 7: a[2], 5: a[3], 6: a[3], 3: "GND", 8: "GND"}, B,
            mpn="TPD4E05U06DQAR", mfr="Texas Instruments", lcsc="C138714",
            spec="ESD array for two pairs, at the jack: 0.5 pF a line, 5.5 V working, breakdown 6.5 V min, 12 kV "
                 "contact. Pads 6, 7, 9, 10 have no connection inside and carry the net of the pad they face, so each "
                 "track crosses the package in a straight line")
    add(ref("J", 1), JACK, f"HR911130A {name}", JACK_FP,
        {2: mdi[0], 3: mdi[1], 4: mdi[2], 7: mdi[3], 5: mdi[4], 6: mdi[5], 8: mdi[6], 9: mdi[7], 1: f"{P}_CT",
         10: f"{P}_SHIELD", "SH": f"{P}_SHIELD", 11: f"{P}_LED_G_A", 12: f"{P}_LED2", 14: f"{P}_LED_Y_A", 13: "GND"}, B,
        mpn="HR911130A", mfr="HanRun", lcsc="C54408",
        spec=f'RJ45 with 1000Base-T magnetics, marked "{name}" on the silkscreen. Isolation 1500 V rms. Four 1:1 '
             "transformers; the cable-side centre taps go through 75 ohm each and 1000 pF / 2 kV to pin 10. LEDs 1.8 to "
             "2.8 V, 20 mA max, green left and yellow right seen from the front. 0 to 70 C (listing). Through hole, "
             "13.5 mm high. The footprint is to be tried on a real jack before the order")
    C(ref("C", 15), "220n", f"{P}_CT", "GND", B, fp="Capacitor_SMD:C_0603_1608Metric",
      spec="PHY-side centre taps to ground. No supply on them: the PHY's line driver is voltage mode")
    R(ref("R", 23), "510", f"{P}_LED_G_A", "+3V3", B, lcsc="C25123", mpn="0402WGF5100TCE", mfr="UNI-ROYAL",
      spec="1%, 0402 (green LED of the jack, link at 1000 Mbit/s, driven low by PHY pin 34: about 2 mA)")
    R(ref("R", 26), "1M", f"{P}_SHIELD", "GND", B, fp="Resistor_SMD:R_0603_1608Metric", lcsc="C22935",
      mpn="0603WAF1004T5E", mfr="UNI-ROYAL", spec="1%, 0603 (bleeds static charge from the jack's shield and cable terminations)")
    C(ref("C", 16), "1n", f"{P}_SHIELD", "GND", B, fp="Capacitor_SMD:C_1206_3216Metric", lcsc="C9196",
      mpn="1206B102K202NT", rating="2kV X7R 1206", spec="shield to ground for high frequencies, as on NXP's board")
    R(ref("R", 27), "0", f"{P}_SHIELD", "GND", B, fp="Resistor_SMD:R_0603_1608Metric", dnp=True,
      spec="1%, 0603 (position for tying the shield straight to ground)")
    group(B, f'{n}.4  Line side: protection at the jack, jack "{name}" with magnetics and LEDs, shield',
          [ref("U", 2), ref("U", 3), ref("J", 1), ref("C", 15), ref("R", 23), ref("R", 26), ref("C", 16), ref("R", 27)],
          note=["100 ohm pairs from the PHY through the arrays to the jack. LEDs through 510 ohm: 1.0 to 2.9 mA.",
                "Green = link at 1000 Mbit/s, yellow = link at 100 Mbit/s, both blink on traffic."])
