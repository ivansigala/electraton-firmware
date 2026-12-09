"""Sheet 1: power entry. J_PDU, the 7 A fuse, the input TVS, the ideal diode against reverse polarity, bulk
capacitance, giving +12V_PROT; the divider to the SOM's ADC; the 12 V LED.

Power path: J_PDU pins 1, 2 (+12V_IN) -> F101 -> +12V_FUSED (TVS to ground) -> Q101 -> +12V_PROT. The MOSFET is
turned round compared with a switch: source to the battery, drain to the load, so that its body diode conducts
from the input to the load and blocks a reversed battery. U101 drives its gate.

The values are calculated in calc/b01_power_entry.py. Pin numbers: LM74700-Q1 (SNOSD17G) p. 3; AOD2610E
(rev. 2.0) p. 1; Molex SD-43650-006.
"""
from kit import C, C0603, C1206, LED, R, R1206, TPT, add, block, flag, group, symbol

B = block(1, "Power entry: J_PDU, 7 A fuse, TVS, ideal diode against reverse polarity, bulk; input voltage to the ADC")

# ---------------------------------------------------------------------------- 1.1 connector, fuse, TVS
add("J101", "Connector_Generic:Conn_01x06", "J_PDU", "Connector_Molex:Molex_Micro-Fit_3.0_43650-0615_1x06_P3.00mm_Vertical",
    {1: "+12V_IN", 2: "+12V_IN", 3: "GND", 4: "GND", 5: "CANB_H", 6: "CANB_L"}, B,
    mpn="43650-0615", mfr="Molex", lcsc="C505231",
    spec="Micro-Fit 3.0 header, 1 x 6, vertical, with pegs. Supply and chassis CAN from the PDU. Two circuits each for "
         "12 V and ground: 4 A per circuit at 8 A. Molex allows 7 A per circuit with 18 AWG wire and 5.5 A with "
         "20 AWG when all six are loaded: use 18 AWG for the four supply wires. The only 1 x 6 on the board")
add("F101", "Device:Fuse", "7A", "Fuse:Fuse_Littelfuse-NANO2-451_453", {1: "+12V_IN", 2: "+12V_FUSED"}, B,
    mpn="0451007.MRL", mfr="Littelfuse", lcsc="C99548",
    spec="7 A very fast acting, 125 V, 9.0 mohm cold, melting I2t 10.3 A2s, interrupts 300 A at 32 V DC. Protects "
         "the board's copper; a hard short on a battery is cleared by the PDU's fuse. Kept at 7 A by the designer's "
         "decision of 2026-12-09. With the USB host port at 500 mA the board draws 7.0 A at 9 V with the loads as "
         "known and 8.1 A with every rail at its design maximum (16 % over); 5.3 A at 12 V. Software switches the host "
         "port off when VIN_SENSE reads low")
add("D101", "Device:D_TVS", "SMBJ18CA", "Diode_SMD:D_SMB", {1: "+12V_FUSED", 2: "GND"}, B,
    mpn="SMBJ18CA", mfr="Littelfuse", lcsc="C83327",
    spec="600 W bidirectional TVS: stand-off 18 V, breakdown 20.0 to 22.1 V, clamp 29.2 V at 20.6 A. Bidirectional, "
         "so it stays off with the battery reversed. Placed before the MOSFET, behind the fuse")
TPT("TP101", "+12V_IN", B)
TPT("TP102", "+12V_FUSED", B)
TPT("TP104", "GND", B)
flag("+12V_FUSED")
group(B, "1.1  J_PDU: 12 V from the PDU and the chassis CAN bus; 7 A fuse, input TVS",
      ["J101", "TP101", "F101", "D101", "TP102", "TP104"], flip={"J101"},
      note=["Input 9 to 16 V. 7.0 A at 9 V with the loads as known, 8.1 A with every rail at its design maximum (host port at 0.5 A): 4 A per pin.",
            "F101: 7 A, 9 mohm, melting I2t 10.3 A2s; a hot plug costs about a tenth of that. D101 clamps at 29.2 V (20.6 A).",
            "CANB_H and CANB_L come from sheet 5, behind the bus protection."])

# ---------------------------------------------------------------------------- 1.2 ideal diode
NMOS = symbol("NMOS_TO252_inline", "Q", "Package_TO_SOT_SMD:TO-252-2", "",
              "N-channel MOSFET in TO-252, drawn in the power path: source left, drain (tab) right, gate below",
              left=[("3", "S", "passive")], right=[("2", "D", "passive")], bottom=[("1", "G", "input")])
add("Q101", NMOS, "AOD2610E", "Package_TO_SOT_SMD:TO-252-2", {1: "PE_GATE", 2: "+12V_PROT", 3: "+12V_FUSED"}, B,
    mpn="AOD2610E", mfr="Alpha & Omega", lcsc="C282428",
    spec="60 V N-channel, gate +/-20 V, threshold 1.4 to 2.4 V, 7.7 mohm typical and 9.5 mohm maximum at 10 V gate "
         "(15.5 mohm at 125 C). Source to the fuse, drain (tab) to the load. At 8 A: 0.6 W cold, 1.0 W hot, 50 C "
         "above ambient on 1 square inch of copper: give the tab that copper, with vias. Pad 1 gate, 2 tab, 3 source")
add("U101", "Power_Management:LM74700", "LM74700QDBVRQ1", "Package_TO_SOT_SMD:SOT-23-6",
    {1: "PE_VCAP", 2: "GND", 3: "+12V_FUSED", 4: "+12V_PROT", 5: "PE_GATE", 6: "+12V_FUSED"}, B,
    mpn="LM74700QDBVRQ1", mfr="Texas Instruments", lcsc="C2941042",
    spec="Ideal-diode controller, -65 to +65 V at the anode. Holds 20 mV across the MOSFET at light load, enhances "
         "it fully above 50 mV, and turns it off within 0.75 us when the current reverses. Enable tied to the "
         "anode: always on. The 8-pin package of the same part has another pin order: order the DBV part")
C("C101", "100n", "+12V_FUSED", "GND", B, fp=C0603, spec="at U101's anode pin; the controller asks for 22 nF or more")
C("C102", "100n", "PE_VCAP", "+12V_FUSED", B, fp=C0603,
  spec="charge pump capacitor between VCAP and ANODE, never to ground; 91 x the MOSFET's input capacitance. "
       "Away from the MOSFET's heat")
R("R101", "0", "+12V_FUSED", "+12V_PROT", B, fp=R1206, dnp=True,
  spec="0 ohm 1206, not fitted: bridges the MOSFET on the bench if the controller misbehaves. With it fitted "
       "the board has no reverse-polarity protection")
add("C103", "Device:C_Polarized", "220u 35V", "Capacitor_SMD:CP_Elec_8x10", {1: "+12V_PROT", 2: "GND"}, B,
    mpn="EEEFK1V221P", mfr="Panasonic", lcsc="C178562",
    spec="220 uF 35 V aluminium, 105 C, 0.16 ohm and 600 mA rms at 100 kHz. Hold-up behind the ideal diode and "
         "damping for the main buck's input, placed near that buck. Carries about 0.4 A rms of its ripple. "
         "The amplifier has its own two on sheet 9. Any 8 x 10 mm, 35 V, 220 to 330 uF part fits")
C("C105", "10u", "+12V_PROT", "GND", B, fp=C1206, spec="at the MOSFET's drain")
C("C106", "100n", "+12V_PROT", "GND", B, fp=C0603, spec="at U101's cathode pin; the controller asks for 100 nF or more")
TPT("TP103", "+12V_PROT", B)
TPT("TP105", "PE_GATE", B)
group(B, "1.2  Reverse-polarity protection: ideal-diode controller with an N-channel MOSFET in the positive line",
      ["Q101", "C101", "R101", "C103", "C105", "C106", "TP103", "U101", "C102", "TP105"], nodes={"+12V_PROT"},
      note=["Q101: 9.5 mohm maximum (15.5 mohm hot). At 8 A: 76 mV and 0.61 W cold, 0.99 W hot = 50 C rise on 1 square inch of copper.",
            "Battery reversed: the gate stays at the source, the body diode blocks; at most 45 V across Q101 (60 V) and U101 (75 V).",
            "Gate about 12 V above the source in full conduction (15 V limit of U101, 20 V of Q101). R101 is a bench bypass, not fitted."])

# ---------------------------------------------------------------------------- 1.3 input voltage to the ADC
R("R102", "120k", "+12V_PROT", "VIN_SENSE", B,
  spec="1%, 0402 (divider top; with R103 the ratio is 55.5, so the pin stays under 0.3 V with the SOM off)")
R("R103", "2k2", "VIN_SENSE", "GND", B, spec="1%, 0402 (divider bottom; source resistance 2.2 k, the ADC allows 5 k)")
C("C104", "100n", "VIN_SENSE", "GND", B, spec="at the SOM connector; 0.22 ms with the divider, feeds the ADC's sample capacitor")
group(B, "1.3  Input voltage to the SOM's ADC (ADC_IN0)", ["R102", "R103", "C104"], nodes={"+12V_PROT"},
      note=["VIN_SENSE = +12V_PROT / 55.5 (54.5 to 56.7 with 1 % parts): 0.216 V at 12 V, 0.288 V at 16 V, 0.53 V at the TVS clamp.",
            "ADC pin: 0 V to VDDA (1.71 V minimum) when measuring; 0.3 V at most while the SOM is off. That last limit sets the ratio.",
            "1 count (12 bit, 1.8 V) = 24 mV at the input. Source 2.2 k (limit 5 k); 0.22 ms with C104."])

# ---------------------------------------------------------------------------- 1.4 LED
R("R104", "4k7", "+12V_PROT", "PE_LED_12V", B, spec="1%, 0402 (1.9 mA at 12 V, 2.8 mA and 36 mW at 16 V)")
LED("D103", "green", "PE_LED_12V", B, "12 V present behind the protection")
group(B, "1.4  LED: 12 V present", ["R104", "D103"], nodes={"+12V_PROT"},
      note=["(12 V - about 3 V) / 4.7 k = 1.9 mA; 1.3 mA at 9 V."])
