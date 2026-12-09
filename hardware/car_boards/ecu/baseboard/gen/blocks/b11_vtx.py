"""Sheet 11: the video transmitter (VTX). +12V_VTX from +12V_PROT through its own 3 A fuse, and J_VTX with the
telemetry UART (LPUART6 of the Cortex-M33).

The VTX is fed with the board's 12 V: there is no 5 V converter for it. Its Ethernet port is on sheet 19.
J_VTX: 1 +12V_VTX, 2 GND, 3 VTX_TX (out of the SOM), 4 VTX_RX (into the SOM). Each UART line has its series
resistor at the SOM connector and the ESD diode at J_VTX.

The values are calculated in calc/b11_vtx.py. Pin numbers: PESDxL2BT (rev. 02) p. 2; Molex SD-43650-006.
"""
from kit import C, C0603, C1206, LED, R, TPT, add, block, group

B = block(11, "VTX: +12V_VTX behind a 3 A fuse, J_VTX with the telemetry UART and its protection")

# ---------------------------------------------------------------------------- 11.1 supply of the VTX
add("F1101", "Device:Fuse", "3A", "Fuse:Fuse_Littelfuse-NANO2-451_453", {1: "+12V_PROT", 2: "+12V_VTX"}, B,
    mpn="0451003.MRL", mfr="Littelfuse",
    spec="3 A very fast acting, 125 V, 22.7 mohm cold, melting I2t 1.65 A2s: the 3 A element of the input fuse's "
         "series, same footprint. Order code not looked up, stock not checked. Opens before the 7 A input fuse "
         "(a sixth of its I2t), so a short in the VTX cable does not take the board down")
C("C1101", "10u", "+12V_VTX", "GND", B, fp=C1206, spec="at J_VTX")
C("C1102", "100n", "+12V_VTX", "GND", B, fp=C0603, spec="at J_VTX")
TPT("TP1101", "+12V_VTX", B)
R("R1101", "4k7", "+12V_VTX", "VTX_LED", B, spec="1%, 0402 (1.9 mA at 12 V, 2.8 mA and 36 mW at 16 V)")
LED("D1101", "green", "VTX_LED", B, "VTX supply present behind its fuse")
group(B, "11.1  +12V_VTX: the board's protected 12 V through a 3 A fuse",
      ["F1101", "TP1101", "C1101", "C1102", "R1101", "D1101"], nodes={"+12V_PROT", "+12V_VTX"},
      note=["The VTX (7 to 26 V by its listing) sees the board's input: 9 to 16 V, 29 V in a transient. No 5 V rail for it.",
            "F1101: 3 A, 22.7 mohm = 68 mV at 3 A, melting I2t 1.65 A2s. Bench supply of the VTX was set to 15 V, 1.5 A: at most 2.5 A at 9 V."])

# ---------------------------------------------------------------------------- 11.2 connector and UART
add("J1101", "Connector_Generic:Conn_01x04", "J_VTX", "Connector_Molex:Molex_Micro-Fit_3.0_43650-0415_1x04_P3.00mm_Vertical",
    {1: "+12V_VTX", 2: "GND", 3: "VTX_TX_R", 4: "VTX_RX_R"}, B,
    mpn="43650-0415", mfr="Molex", lcsc="C293547",
    spec="Micro-Fit 3.0 header, 1 x 4, vertical, with pegs: the only 1 x 4 on the board. Pin 3 is the SOM's "
         "transmit line (to the VTX's receive input), pin 4 its receive line. 3 A on one circuit; Molex allows "
         "5.5 A with 20 AWG wire when six circuits are loaded")
R("R1102", "100", "VTX_TX", "VTX_TX_R", B, spec="1%, 0402 (series resistor of LPUART6 TX, placed at the SOM connector)")
R("R1103", "100", "VTX_RX", "VTX_RX_R", B, spec="1%, 0402 (series resistor of LPUART6 RX, placed at the SOM connector)")
R("R1104", "100k", "VTX_RX", "+3V3", B,
  spec="1%, 0402 (holds the receive line at idle when no VTX is plugged in; supplied by the SOM, GPIO_IO05 is no boot strap)")
add("D1102", "Device:D_TVS_Dual_AAC", "PESD5V0L2BT", "Package_TO_SOT_SMD:SOT-23",
    {1: "VTX_TX_R", 2: "VTX_RX_R", 3: "GND"}, B, mpn="PESD5V0L2BT,215", mfr="Nexperia", lcsc="C12324",
    spec="Two bidirectional ESD diodes to a common pin: 5 V stand-off, 75 pF, clamp 26 V, 30 kV contact discharge. "
         "No diode to a supply rail, so a line cannot feed a rail. At J_VTX, between the connector and the series "
         "resistors. Pins 1 and 2 the lines, 3 common")
group(B, "11.2  J_VTX: 12 V and the telemetry UART (LPUART6, 3.3 V), series resistors at the SOM, ESD diodes at the connector",
      ["J1101", "R1102", "R1103", "R1104", "D1102"],
      note=["VTX_TX leaves the SOM, VTX_RX enters it. 100 ohm with 175 pF (diode and 1 m of cable): 18 ns, 4 % of a bit at 921600 baud.",
            "During a discharge the diode clamps at 26 V and the resistor limits the current into the SOM pad to 0.22 A.",
            "The VTX's UART must be 3.3 V: 5 V on pin 4 would push 14 mA into the pad's clamp."])
