"""Sheet 9: the engine-sound amplifier. A TAS5805M class-D amplifier takes I2S from the SOM's SAI1 and is set up
over I2C1 (address 0x2C). Its power stage runs from the protected 12 V, its logic from the SOM's 3.3 V. Channel A
drives the woofer, channel B the tweeter (the crossover is in software).

Two of the three I2S lines, I2S_LRCLK and I2S_DOUT, are boot straps of the SOM. They reach the amplifier through a
series resistor each and nothing else: no pull-up, no pull-down, no second load. The amplifier's inputs are
high-impedance CMOS inputs supplied from the SOM's own 3.3 V.

Values: calc/b09_audio.py. Circuit: the datasheet's stereo application with inductors (SLASEH5D, figure 8-2 and
table 8-4), parts as in the parts research (rev A section 9.2, base board section 13).
"""
from kit import C, C1206, R, TPT, add, block, group, symbol

B = block(9, "Audio: I2S amplifier TAS5805M on SAI1 and I2C1, output filters, speaker connectors")

# ---------------------------------------------------------------- 9.1 amplifier, logic side
# KiCad has Amplifier_Audio:TAS5805MPWP with the same pin numbers, but its DVDD and PVDD pins leave the top edge
# 2.54 mm apart and the two rail symbols would print over each other. Same pins here, further apart (datasheet
# SLASEH5D, table 5-1).
_FP = "Package_SO:TSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP3.4x9.7mm_Mask3.1x4.05mm_ThermalVias"
AMP = symbol("TAS5805MPWP", "U", _FP, "", "Stereo class-D amplifier, I2S input, I2C control, HTSSOP-28 with pad",
             left=[("12", "PDN", "input"), ("3", "ADR/FAULT", "bidirectional"), ("11", "SCL", "input"),
                   ("10", "SDA", "bidirectional"), None, ("6", "LRCLK", "input"), ("7", "SCLK", "input"),
                   ("8", "SDIN", "input"), ("9", "SDOUT", "output")],
             right=[("25", "BST_A+", "passive"), ("26", "OUT_A+", "output"), ("23", "OUT_A-", "output"),
                    ("22", "BST_A-", "passive"), None, ("18", "BST_B+", "passive"), ("17", "OUT_B+", "output"),
                    ("20", "OUT_B-", "output"), ("21", "BST_B-", "passive"), None, ("13", "AVDD", "power_out"),
                    ("4", "VR_DIG", "power_out")],
             top=[("2", "DVDD", "power_in"), None, None, None, ("15", "PVDD", "power_in"), ("16", "PVDD", "power_in"),
                  ("27", "PVDD", "power_in"), ("28", "PVDD", "power_in")],
             bottom=[("1", "DGND", "power_in"), ("5", "DGND", "power_in"), ("14", "AGND", "power_in"),
                     ("19", "PGND", "power_in"), ("24", "PGND", "power_in"), ("29", "PAD", "power_in")])
add("U901", AMP, "TAS5805M", _FP,
    {1: "GND", 2: "+3V3", 3: "AMP_ADR", 4: "AMP_VR_DIG", 5: "GND", 6: "I2S_LRCLK_R", 7: "I2S_BCLK_R", 8: "I2S_DOUT_R",
     9: "AMP_SDOUT", 10: "I2C1_SDA", 11: "I2C1_SCL", 12: "AMP_PDN_N", 13: "AMP_AVDD", 14: "GND",
     15: "+12V_PROT", 16: "+12V_PROT", 17: "AMP_OUT_BP", 18: "AMP_BST_BP", 19: "GND", 20: "AMP_OUT_BN",
     21: "AMP_BST_BN", 22: "AMP_BST_AN", 23: "AMP_OUT_AN", 24: "GND", 25: "AMP_BST_AP", 26: "AMP_OUT_AP",
     27: "+12V_PROT", 28: "+12V_PROT", 29: "GND"}, B,
    mpn="TAS5805MPWPR", mfr="Texas Instruments", lcsc="C478472",
    spec="Stereo class-D amplifier with I2S input and I2C control, HTSSOP-28 with exposed pad. PVDD 4.5 to 26.4 V "
         "(30 V absolute), DVDD 1.62 to 3.63 V, ambient -25 to +85 C. About 8 W per channel into 8 ohm at 12 V. "
         "No master clock: the bit clock is 32 or 64 times the sample rate. Silent until set to play over I2C. "
         "AVDD and VR_DIG are outputs of internal regulators: a capacitor each, nothing else. Pad to ground with vias")

# I2S from SAI1: one series resistor per line, placed at the SOM connector
R("R901", "33", "I2S_BCLK", "I2S_BCLK_R", B, spec="1%, 0402 (series resistor at the SOM connector, bit clock)")
R("R902", "33", "I2S_LRCLK", "I2S_LRCLK_R", B,
  spec="1%, 0402 (series resistor at the SOM connector. Boot strap 2: no pull-up, pull-down or other load on this net)")
R("R903", "33", "I2S_DOUT", "I2S_DOUT_R", B,
  spec="1%, 0402 (series resistor at the SOM connector. Boot strap 3: no pull-up, pull-down or other load on this net)")
TPT("TP901", "I2S_BCLK_R", B)
TPT("TP902", "I2S_LRCLK_R", B)
TPT("TP903", "I2S_DOUT_R", B)
TPT("TP904", "AMP_SDOUT", B)
TPT("TP906", "I2C1_SCL", B)
TPT("TP907", "I2C1_SDA", B)

# Address strap and fault output share pin 3
R("R904", "4k7", "AMP_ADR", "+3V3", B,
  spec="1%, 0402 (address strap: 4.7 k to DVDD = I2C address 0x2C; it is also the pull-up of the fault line)")
R("R905", "1k", "AMP_ADR", "AMP_FAULT_N", B,
  spec="1%, 0402 (to the SOM's input. Software turns pin 3 into the fault output after start-up; 1 k limits the "
       "current if the pad is driven by mistake. The pad's pull-down must be off before AMP_PDN_N is raised)")
TPT("TP905", "AMP_ADR", B)
R("R906", "10k", "AMP_PDN_N", "GND", B,
  spec="1%, 0402 (keeps the amplifier in shut-down until Linux raises the line)")

# Logic supply and the two internal regulators
C("C901", "4u7", "+3V3", "GND", B, fp="Capacitor_SMD:C_0805_2012Metric", spec="DVDD, pin 2")
C("C902", "100n", "+3V3", "GND", B, spec="DVDD, at pin 2")
C("C903", "1u", "AMP_AVDD", "GND", B, fp="Capacitor_SMD:C_0603_1608Metric", spec="AVDD, internal 5 V regulator, pin 13")
C("C904", "1u", "AMP_VR_DIG", "GND", B, fp="Capacitor_SMD:C_0603_1608Metric",
  spec="VR_DIG, internal 1.5 V regulator, pin 4")

# Bootstrap capacitors, each output to its BST pin
for ref, out in (("C905", "AP"), ("C906", "AN"), ("C907", "BP"), ("C908", "BN")):
    C(ref, "220n", f"AMP_BST_{out}", f"AMP_OUT_{out}", B, fp="Capacitor_SMD:C_0603_1608Metric",
      spec="bootstrap, 0.22 uF as the datasheet asks; it only sees the gate supply")

group(B, "9.1  I2S amplifier TAS5805M: SAI1, I2C1 at address 0x2C, power-down and fault",
      ["U901", "R906", "R904", "R905", "TP905", "TP906", "TP907", "R902", "TP902", "R901", "TP901", "R903", "TP903", "TP904",
       "C905", "C906", "C907", "C908", "C903", "C904", "C901", "C902"],
      note=["I2S_LRCLK and I2S_DOUT are boot straps of the SOM: 33 ohm in series and nothing else, no pull-up or pull-down.",
            "The inputs leak 10 uA at most: 0.47 V into the strap network, below the 0.99 V threshold. DVDD is the SOM's +3V3.",
            "Pin 3: 4.7 k to +3V3 = address 0x2C, then fault output by register (low = fault). PDN: 10 k to ground = off."])

# ---------------------------------------------------------------- 9.2 power-stage supply
for ref, pins in (("C911", "15 and 16"), ("C912", "27 and 28")):
    add(ref, "Device:C_Polarized", "220u", "Capacitor_SMD:CP_Elec_8x10", {1: "+12V_PROT", 2: "GND"}, B,
        mpn="EEEFK1V221P", mfr="Panasonic", lcsc="C178562",
        spec=f"35V aluminium, 8 x 10.2 mm, 0.16 ohm, 600 mA ripple (bulk at PVDD pins {pins}; the datasheet's list has 390 uF)")
for ref, pins in (("C913", "15 and 16"), ("C914", "15 and 16"), ("C915", "27 and 28"), ("C916", "27 and 28")):
    C(ref, "10u", "+12V_PROT", "GND", B, fp=C1206, spec=f"PVDD pins {pins}; two per side in place of one 22 uF")
C("C917", "100n", "+12V_PROT", "GND", B, spec="at PVDD pins 15 and 16")
C("C918", "100n", "+12V_PROT", "GND", B, spec="at PVDD pins 27 and 28")
group(B, "9.2  Power-stage supply from +12V_PROT: one set at each pair of PVDD pins",
      ["C911", "C913", "C914", "C917", "C912", "C915", "C916", "C918"],
      note=["Both channels at the clipping limit into 8 ohm: 8.0 W each and 1.44 A at 12 V, 14.2 W each and 1.92 A at 16 V.",
            "Dissipation in the amplifier 1.2 W at 12 V (34 K over ambient at 29.1 K/W), 1.9 W at 16 V. Idle 33 mA."])

# ---------------------------------------------------------------- 9.3 output filters and connectors
_SPK = [("J901", "J_SPK_W", "woofer", "A", "W", ("L901", "L902"), ("C921", "C922")),
        ("J902", "J_SPK_T", "tweeter", "B", "T", ("L903", "L904"), ("C923", "C924"))]
_refs = []
for jref, jname, what, ch, s, ls, cs in _SPK:
    add(jref, "Connector_Generic:Conn_01x02", jname,
        "Connector_Molex:Molex_Micro-Fit_3.0_43045-0212_2x01_P3.00mm_Vertical",
        {1: f"SPK_{s}_P", 2: f"SPK_{s}_N"}, B, mpn="43045-0212", mfr="Molex", lcsc="C293362",
        spec=f"Micro-Fit 3.0 header, 2 x 1, vertical: 1 = {what} plus, 2 = {what} minus (channel {ch}). 8 A per "
             "circuit. Both speaker connectors have the same shape: mark them on the silkscreen. Neither pin is ground: "
             "the outputs are bridge-tied")
    _refs.append(jref)
    for lref, cref, pol in ((ls[0], cs[0], "P"), (ls[1], cs[1], "N")):
        add(lref, "Device:L", "10u", "Inductor_SMD:L_Changjiang_FXL0630",
            {1: f"AMP_OUT_{ch}{pol}", 2: f"SPK_{s}_{pol}"}, B, mpn="FXL0630-100-M", mfr="cjiang", lcsc="C167223",
            spec="10 uH shielded, 7.0 x 6.6 x 3.0 mm, 68 mohm, saturation 4.9 A, heating current 3.8 A. The datasheet's "
                 "value for BD modulation above 12 V at 384 kHz; peak here 2.4 A at 16 V")
        C(cref, "680n", f"SPK_{s}_{pol}", "GND", B, fp="Capacitor_SMD:C_0805_2012Metric",
          spec="output filter, with 10 uH: 61 kHz")
        _refs += [lref, cref]
group(B, "9.3  Output filters and speaker connectors (channel A = woofer, channel B = tweeter)", _refs,
      note=["Each output: 10 uH in series, 680 nF to ground. f0 = 1 / (2 pi sqrt(L C)) = 61 kHz; with 8 ohm Q = (R / 2) sqrt(C / L) = 1.04",
            "(+0.5 dB at 20 kHz), with 4 ohm Q = 0.52. 32 dB down at 384 kHz. Use BD modulation: 10 uH is its value up to 16 V.",
            "Peak inductor current 2.4 A at 16 V (saturation 4.9 A, over-current threshold 5 A). Speakers of 6 ohm or more."])
