"""Sheet 2: the supplies made on this board for the SOM and around it.

+12V_PROT -> U201 (LM73606, 5.15 V, 5 A design) -> +5V2_SOM: the SOM's input, always on with 12 V.
+5V2_SOM  -> U202 (TPS22965 load switch, enabled by the SOM's +3V3) -> +5V: on only when the SOM is up.
+5V2_SOM  -> U203 (TPS62933, 3.33 V, 3 A) -> +3V3_M2: the M.2 socket only, enabled by M2_3V3_EN, off by default.
+3V3      -> D201 -> VMEAS_3V3: the SOM's measurement supply, which closes the SOM's own supply switches.
Dividers and LEDs: +5V2_SOM to the ADC (V5_SENSE); LEDs on +5V2_SOM, +3V3 and +3V3_M2.

The values are calculated in calc/b02_som_supply.py. Pin numbers: LM73606 (SNVSAH5A) p. 3 to 4; TPS22965
(SLVSBJ0F) p. 4; TPS62933 (SLUSEA4D) p. 3 to 4.
"""
from kit import NC, C, C0603, C0805, C1206, LED, R, TPT, add, block, group, rng, symbol

B = block(2, "SOM supply: 5.15 V main buck, 5 V load switch, 3.3 V buck of the M.2 socket, VMEAS_3V3, rail LEDs")

# ---------------------------------------------------------------------------- 2.1 main buck
_GND = [("19", "AGND", "power_in")] + [(str(n), "PGND", "power_in") for n in (23, 24, 25, 26)] \
    + [(str(n), "NC", "passive") for n in (12, 13, 14, 15, 27, 28, 29, 30)] + [("31", "DAP", "power_in")]
LM73606 = symbol(
    "LM73606RNP", "U", "Package_DFN_QFN:Texas_RNP0030B_WQFN-30-1EP_4x6mm_P0.5mm_EP1.8x4.5mm_ThermalVias", "",
    "Synchronous buck converter 3.5 to 36 V, 6 A, WQFN-30. The NC pins have no internal connection and go to ground copper",
    left=[("20", "PVIN", "power_in"), ("21", "PVIN", "power_in"), ("22", "PVIN", "power_in"), None,
          ("18", "EN", "input"), ("17", "SYNC/MODE", "input"), ("9", "RT", "passive"), ("10", "SS/TRK", "passive")],
    right=[("6", "CBOOT", "passive"), ("1", "SW", "passive"), ("2", "SW", "passive"), ("3", "SW", "passive"),
           ("4", "SW", "passive"), ("5", "SW", "passive"), ("8", "BIAS", "passive"), ("11", "FB", "input"),
           ("16", "PGOOD", "open_collector"), ("7", "VCC", "power_out")],
    bottom=_GND)
_pins = {n: "BK_SW" for n in range(1, 6)}
_pins.update({6: "BK_BOOT", 7: "BK_VCC", 8: "BK_BIAS", 9: NC, 10: "BK_SS", 11: "BK_FB", 16: "BK_PGOOD", 17: "BK_MODE",
              18: "BK_EN", 19: "GND", 20: "+12V_PROT", 21: "+12V_PROT", 22: "+12V_PROT", 31: "GND"})
_pins.update({n: "GND" for n in (12, 13, 14, 15, 23, 24, 25, 26, 27, 28, 29, 30)})
add("U201", LM73606, "LM73606RNPR", "Package_DFN_QFN:Texas_RNP0030B_WQFN-30-1EP_4x6mm_P0.5mm_EP1.8x4.5mm_ThermalVias",
    _pins, B, mpn="LM73606RNPR", mfr="Texas Instruments", lcsc="C544826",
    spec="Buck 3.5 to 36 V in (42 V absolute, the TVS clamps at 29.2 V), 6 A, 500 kHz with RT open, internal "
         "compensation. Feedback 1.006 V (0.987 to 1.017 V). RT and SS/TRK must never be grounded, EN and SYNC/MODE "
         "never open, FB never open or grounded: the output would rise to the input. Pad and the eight NC pins on "
         "ground copper with vias: about 1.7 W at 5 A. LM73605RNPR (5 A) fits the same circuit")
C("C201", "10u", "+12V_PROT", "GND", B, fp=C1206, spec="input, at pins 20 to 26")
C("C202", "10u", "+12V_PROT", "GND", B, fp=C1206, spec="input, at pins 20 to 26")
C("C203", "470n", "+12V_PROT", "GND", B, fp=C0805, rating="50V X7R 0805", lcsc="C13967", mpn="CL21B474KBFNNNE",
  spec="input, the capacitor nearest to pins 22 and 23")
R("R201", "100k", "+12V_PROT", "BK_EN", B, spec="1%, 0402 (enable from the input: on with 12 V)")
R("R202", "20k", "BK_EN", "GND", B, dnp=True,
  spec="1%, 0402, not fitted: with R201 an input under-voltage lockout, on at 7.2 V and off at 6.6 V "
       "(16.9 k gives 8.3 V and 7.6 V)")
R("R203", "0", "BK_MODE", "GND", B, spec="0402 link: auto mode (pulse skipping at light load)")
R("R204", "10k", "BK_MODE", "BK_VCC", B, dnp=True,
  spec="1%, 0402, not fitted: fit it and remove R203 for forced PWM (constant frequency at light load)")
C("C204", "22n", "BK_SS", "GND", B, spec="soft start 11 ms: 22 nF x 1.006 V / 2 uA")
add("L201", "Device:L", "4u7", "Inductor_SMD:L_Changjiang_FXL1040", {1: "BK_SW", 2: "+5V2_SOM"}, B,
    mpn="FXL1040-4R7-M", mfr="cjiang", lcsc="C167230",
    spec="4.7 uH +/-20 % molded, 20 mohm maximum, saturation 10.4 A rated (above the 9.85 A switch limit), heating "
         "current 7.5 A rated, 11.5 x 10 x 4 mm. Ripple 1.25 A at 12 V, peak 5.7 A at 5 A load and 16 V")
C("C205", "470n", "BK_BOOT", "BK_SW", B, fp=C0603, rating="25V X7R 0603", lcsc="C1623", mpn="CL10B474KA8NNNC",
  spec="bootstrap, next to pins 5 and 6")
C("C206", "2u2", "BK_VCC", "GND", B, fp=C0603, spec="internal 3.3 V regulator; nothing else may load it")
R("R205", "0", "+5V2_SOM", "BK_BIAS", B,
  spec="0402 link (1 to 10 ohm if the output is noisy): supplies the internal regulator from the output. "
       "Own track from the output capacitors, not shared with R206")
C("C207", "1u", "BK_BIAS", "GND", B, fp=C0603, spec="at pin 8")
R("R206", "100k", "+5V2_SOM", "BK_FB", B, spec="1%, 0402 (feedback top; at pin 11)")
R("R207", "24k3", "BK_FB", "GND", B, mpn="0402WGF2432TCE", mfr="UNI-ROYAL",
  spec="1%, 0402 (feedback bottom: 1.006 V x (1 + 100 / 24.3) = 5.146 V; 4.97 to 5.29 V over tolerances). "
       "Order code not looked up, stock not checked. 24.0 k (C25769) gives 5.20 V")
C("C208", "47p", "BK_FB", "+5V2_SOM", B, dnp=True,
  spec="feed-forward position, not fitted: not needed with 100 k on top; the datasheet's equation gives 67 pF")
R("R208", "100k", "BK_PGOOD", "+3V3", B, spec="1%, 0402 (power good is open drain; reads low while the SOM is off)")
for _ref in rng("C", 209, 214):
    C(_ref, "22u", "+5V2_SOM", "GND", B, fp=C1206, spec="output")
C("C215", "470n", "+5V2_SOM", "GND", B, fp=C0805, rating="50V X7R 0805", lcsc="C13967", mpn="CL21B474KBFNNNE",
  spec="output, high-frequency")
TPT("TP201", "+5V2_SOM", B)
TPT("TP202", "BK_PGOOD", B)
group(B, "2.1  Main buck: +12V_PROT (9 to 16 V) to +5V2_SOM, 5.15 V, 5 A design, 500 kHz",
      ["U201", "C201", "C202", "C203", "R201", "R202", "R203", "R204", "C204",
       "C205", "L201", "TP201", "C215"] + rng("C", 209, 214) + ["R205", "C207", "R206", "R207", "C208", "R208", "TP202", "C206"],
      nodes={"+12V_PROT", "+5V2_SOM"},
      note=["Vout = 1.006 V x (1 + R206 / R207) = 5.146 V; 4.97 to 5.29 V with the reference range and 1 % resistors.",
            "L201 4.7 uH: ripple 0.94 / 1.25 / 1.49 A at 9 / 12 / 16 V, peak 5.7 A at 5 A (6.1 A worst case); saturation 10.4 A, switch limit 9.85 A.",
            "Output 6 x 22 uF (88 uF effective asked for; crossover 53 kHz there). Soft start 11 ms. Input 2.5 A rms at 5 A; 3.1 A from 9 V."])

# ---------------------------------------------------------------------------- 2.2 load switch
TPS22965 = symbol("TPS22965DSG", "U", "Package_SON:Texas_DSG0008A_WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm", "",
                  "Load switch 0.8 to 5.7 V, 6 A, 16 mohm, adjustable rise time, output discharge, WSON-8",
                  left=[("1", "VIN", "power_in"), ("2", "VIN", "power_in"), ("4", "VBIAS", "power_in"), ("3", "ON", "input")],
                  right=[("8", "VOUT", "passive"), ("7", "VOUT", "passive"), None, ("6", "CT", "passive")],
                  bottom=[("5", "GND", "power_in"), ("9", "EP", "power_in")])
add("U202", TPS22965, "TPS22965DSGR", "Package_SON:Texas_DSG0008A_WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm",
    {1: "+5V2_SOM", 2: "+5V2_SOM", 3: "LS_ON", 4: "+5V2_SOM", 5: "GND", 6: "LS_CT", 7: "+5V", 8: "+5V", 9: "GND"}, B,
    mpn="TPS22965DSGR", mfr="Texas Instruments", lcsc="C122837",
    spec="Load switch, 16 mohm (25 mohm at 105 C), 6 A, 6 V absolute on every pin (the rail reaches 5.29 V). ON is "
         "high above 1.1 V and must not float. No current limit and no thermal shutdown: a short on +5V is limited "
         "only by the buck. Output discharged through 225 ohm when off. Not the TPS22965N (no discharge)")
C("C216", "10u", "+5V2_SOM", "GND", B, spec="at pins 1 and 2")
R("R209", "10k", "+3V3", "LS_ON", B, spec="1%, 0402 (the SOM's 3.3 V switches the rail on)")
R("R210", "100k", "LS_ON", "GND", B, spec="1%, 0402 (off while the SOM is unpowered; ON = 3.0 V with the SOM up)")
C("C217", "1n", "LS_CT", "GND", B, spec="rise time 2.1 ms: (0.38 x 1000 pF + 34) us/V x 5.15 V; the pin reaches 12 V")
C("C218", "10u", "+5V", "GND", B, spec="at pins 7 and 8; keep the total on +5V under what stands on +5V2_SOM")
TPT("TP203", "+5V", B)
group(B, "2.2  Load switch: +5V2_SOM to +5V, closed by the SOM's +3V3",
      ["U202", "C216", "R209", "R210", "C218", "TP203", "C217"], nodes={"+5V2_SOM", "+5V"},
      note=["+5V feeds the chassis CAN transceiver, the isolated supply module and the backlight option: nothing gets 5 V before the SOM is up.",
            "ON = +3V3 x 100 / 110 = 3.0 V (threshold 1.1 V). Rise 2.1 ms; inrush 97 mA into 50 uF. 16 mohm: 16 mV at 1 A."])

# ---------------------------------------------------------------------------- 2.3 buck of the M.2 socket
add("U203", "Regulator_Switching:TPS62933", "TPS62933DRLR", "Package_TO_SOT_SMD:SOT-583-8",
    {1: NC, 2: "M2_3V3_EN", 3: "+5V2_SOM", 4: "GND", 5: "M2B_SW", 6: "M2B_BST", 7: "M2B_SS", 8: "M2B_FB"}, B,
    mpn="TPS62933DRLR", mfr="Texas Instruments", lcsc="C3200405",
    spec="Buck 3.8 to 30 V in, 3 A, 500 kHz with RT open, feedback 0.800 V (0.784 to 0.816 V). EN on above 1.21 V, "
         "6 V absolute, with an internal 0.7 uA pull-up: R211 holds it off. SS must not float. Plain TPS62933 only: "
         "the P and O types have another function on pin 7")
C("C219", "10u", "+5V2_SOM", "GND", B, spec="input, at pins 3 and 4")
C("C220", "10u", "+5V2_SOM", "GND", B, spec="input, at pins 3 and 4")
C("C221", "100n", "+5V2_SOM", "GND", B, spec="input, directly across pins 3 and 4")
R("R211", "100k", "M2_3V3_EN", "GND", B, spec="1%, 0402 (rail off until software raises GPIO_IO10; 0.07 V from the pin's own pull-up)")
C("C222", "47n", "M2B_SS", "GND", B, fp=C0603, spec="soft start 6.8 ms: 47 nF x 0.8 V / 5.5 uA")
R("R212", "0", "M2B_BST", "M2B_BSTC", B, spec="0402 link in series with the bootstrap capacitor (up to 10 ohm slows the switch edge)")
C("C223", "100n", "M2B_BSTC", "M2B_SW", B, spec="bootstrap, next to pins 5 and 6")
add("L202", "Device:L", "4u7", "Inductor_SMD:L_Changjiang_FXL0630", {1: "M2B_SW", 2: "+3V3_M2"}, B,
    mpn="FXL0630-4R7-M", mfr="cjiang", lcsc="C167220",
    spec="4.7 uH +/-20 % molded, 33 mohm maximum, saturation 7.5 A rated (above the 5.8 A switch limit), heating "
         "current 5.5 A rated, 7.0 x 6.6 x 3.0 mm. Ripple 0.50 A from 5.15 V, peak 3.25 A at 3 A")
R("R213", "31k6", "+3V3_M2", "M2B_FB", B, lcsc="C11463", mpn="0402WGF3162TCE", mfr="UNI-ROYAL",
  spec="1%, 0402 (feedback top: 0.8 V x (1 + 31.6 / 10) = 3.33 V; 3.21 to 3.45 V over tolerances)")
R("R214", "10k", "M2B_FB", "GND", B, spec="1%, 0402 (feedback bottom, the datasheet's value)")
C("C224", "10p", "M2B_FB", "+3V3_M2", B, rating="50V C0G 0402", dnp=True, spec="feed-forward position, not fitted")
for _ref in rng("C", 225, 227):
    C(_ref, "22u", "+3V3_M2", "GND", B, fp=C1206, spec="output")
C("C228", "100n", "+3V3_M2", "GND", B, spec="output, high-frequency")
TPT("TP204", "+3V3_M2", B)
group(B, "2.3  Buck of the M.2 socket: +5V2_SOM to +3V3_M2, 3.33 V, 3 A, enabled by M2_3V3_EN (off by default)",
      ["U203", "C219", "C220", "C221", "R211", "C222", "R212", "C223", "L202", "TP204", "C225", "C226", "C227", "C228",
       "R213", "R214", "C224"], nodes={"+5V2_SOM", "+3V3_M2"},
      note=["Vout = 0.8 V x (1 + R213 / R214) = 3.33 V; 3.21 to 3.45 V over all tolerances; the card accepts 3.15 to 3.46 V.",
            "L202 4.7 uH: ripple 0.50 A (17 % of 3 A), peak 3.25 A at 3 A; saturation 7.5 A, switch limit 5.8 A. Soft start 6.8 ms.",
            "The card peaks at 1.05 A = 0.75 A from +5V2_SOM. Software raises M2_PD_N at least 1 ms after this rail is up."])

# ---------------------------------------------------------------------------- 2.4 VMEAS_3V3
add("D201", "Device:D_Schottky", "NSR0320MW2T1G", "Diode_SMD:D_SOD-323", {2: "+3V3", 1: "VMEAS_3V3"}, B,
    mpn="NSR0320MW2T1G", mfr="onsemi", lcsc="C48192",
    spec="NOT VERIFIED: no datasheet in the references; 20 V, 1 A Schottky in SOD-323 by the listing, and pad 1 = "
         "cathode is the library's convention. The diode type and its place are those of NXP's base board: anode on "
         "+3V3, cathode on VMEAS_3V3")
R("R215", "0", "+3V3", "VMEAS_3V3", B, dnp=True,
  spec="0402 link across D201, not fitted: gives the SOM the full 3.3 V if the diode's drop turns out to matter")
C("C229", "100n", "VMEAS_3V3", "GND", B, spec="at J304 pins 1 and 11")
TPT("TP205", "VMEAS_3V3", B)
TPT("TP206", "+3V3", B)
group(B, "2.4  VMEAS_3V3: the SOM's measurement supply, from its own +3V3 through a Schottky diode",
      ["D201", "R215", "C229", "TP205", "TP206"], nodes={"+3V3", "VMEAS_3V3"},
      note=["Without VMEAS_3V3 on J304 pins 1 and 11 the SOM's supply switches stay open and it does not start.",
            "About 3.0 V behind the diode, as on NXP's base board. R215 is the bypass, not fitted."])

# ---------------------------------------------------------------------------- 2.5 5.15 V rail to the ADC
R("R216", "47k", "+5V2_SOM", "V5_SENSE", B,
  spec="1%, 0402 (divider top; with R217 the ratio is 22.4, so the pin stays under 0.3 V while the SOM is off)")
R("R217", "2k2", "V5_SENSE", "GND", B, spec="1%, 0402 (divider bottom; source resistance 2.1 k, the ADC allows 5 k)")
C("C230", "100n", "V5_SENSE", "GND", B, spec="at the SOM connector; 0.21 ms with the divider")
group(B, "2.5  +5V2_SOM to the SOM's ADC (ADC_IN1)", ["R216", "R217", "C230"], nodes={"+5V2_SOM"},
      note=["V5_SENSE = +5V2_SOM / 22.4 (21.9 to 22.8 with 1 % parts): 0.230 V at 5.15 V; 1 count = 9.8 mV.",
            "At most 0.24 V on the pin while the SOM is off and the rail is on (limit 0.3 V). Source 2.1 k (limit 5 k)."])

# ---------------------------------------------------------------------------- 2.6 LEDs, test pads
R("R218", "1k", "+5V2_SOM", "LED_5V2", B, spec="1%, 0402 (2.1 mA)")
LED("D202", "green", "LED_5V2", B, "SOM supply present")
R("R219", "1k", "+3V3", "LED_3V3", B, spec="1%, 0402 (1.3 mA from the SOM's 3.3 V)")
LED("D203", "red", "LED_3V3", B, "SOM is up (red: a green LED is dim at 3.3 V)")
R("R220", "1k", "+3V3_M2", "LED_3V3_M2", B, spec="1%, 0402 (1.3 mA)")
LED("D204", "red", "LED_3V3_M2", B, "M.2 socket powered")
TPT("TP207", "+1V8", B)
TPT("TP208", "GND", B)
group(B, "2.6  LEDs on +5V2_SOM, +3V3 and +3V3_M2; test pads of the SOM's 1.8 V and of ground",
      ["R218", "D202", "R219", "D203", "R220", "D204", "TP207", "TP208"], nodes={"+5V2_SOM", "+3V3", "+3V3_M2"},
      note=["Green on 5.15 V: (5.15 - 3.0) / 1 k = 2.1 mA. Red on 3.3 V: (3.3 - 2.0) / 1 k = 1.3 mA."])
