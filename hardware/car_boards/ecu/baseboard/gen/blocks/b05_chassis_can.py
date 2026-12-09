"""Sheet 5: the chassis CAN bus (PDU, wired steering wheel option, 500 kbit/s; Linux can1 on FlexCAN2).

A plain transceiver on the SOM's own CAN controller: there is no SPI CAN controller on this board. The bus is
referenced to chassis ground, so nothing here crosses the isolation barrier. CANB_H and CANB_L leave the board on
J_PDU (sheet 1) together with the 12 V feed.

The values are calculated in calc/b05_chassis_can.py.
"""
from kit import C, R, TPT, add, block, group, symbol, R0603, R0805

B = block(5, "Chassis CAN: transceiver on FlexCAN2, termination behind a link, protection, bus to J_PDU")

# KiCad's Interface_CAN_LIN:TJA1051T-3 has the same pin numbers but draws VIO among the signal pins. This symbol puts
# the two supplies on top. Pins from NXP's data sheet rev. 9, Table 3.
XCVR = symbol("TJA1051T_3", "U", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "", "CAN transceiver with a pin for the I/O level",
              left=[("1", "TXD", "input"), ("4", "RXD", "output"), ("8", "S", "input")],
              right=[("7", "CANH", "bidirectional"), ("6", "CANL", "bidirectional"), None],
              top=[("5", "VIO", "power_in"), None, ("3", "VCC", "power_in")], bottom=[("2", "GND", "power_in")])

add("U501", XCVR, "TJA1051T/3", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    {1: "CANB_TXD_R", 2: "GND", 3: "+5V", 4: "CANB_RXD_R", 5: "+3V3", 6: "CANB_XCVR_L", 7: "CANB_XCVR_H", 8: "CANB_S"}, B,
    mpn="TJA1051T/3/1J", mfr="NXP", lcsc="C38695",
    spec="CAN transceiver. VCC 4.5 to 5.5 V (here +5V), I/O level from VIO 2.8 to 5.5 V (here +3V3). Bus pins stand "
         "+-58 V. 10 mA recessive, 70 mA dominant from +5V. TXD has a pull-up inside, S a pull-down (low = normal, "
         "high = silent). It leaves the bus when VCC or VIO is missing. Order the /3 type: the plain TJA1051T has no "
         "VIO pin")

R("R501", "33", "CANB_TXD", "CANB_TXD_R", B, spec="1%, 0402 (series resistor, placed at the SOM connector)")
R("R509", "4k7", "CANB_TXD_R", "+3V3", B,
  spec="1%, 0402 (TXD high = recessive while the SOM is in reset: its pad then pulls down with 24 to 87 k; "
       "0.84 x VIO at the strongest pull-down, the part needs 0.7 x VIO. Without it every boot puts a dominant pulse "
       "of up to 5 ms on the chassis bus)")
R("R502", "33", "CANB_RXD_R", "CANB_RXD", B, spec="1%, 0402 (series resistor, placed at the SOM connector)")
R("R503", "0", "CANB_S", "GND", B, spec="0 ohm link, 0402, fitted: S low = normal mode (transmit and receive)")
R("R504", "10k", "CANB_S", "+3V3", B, dnp=True,
  spec="1%, 0402. Not fitted. Fitted in place of R503: S high = silent, the node only listens")
TPT("TP501", "CANB_S", B)
C("C501", "100n", "+3V3", "GND", B, spec="at pin 5")
C("C502", "100n", "+5V", "GND", B, spec="at pin 3")

R("R505", "0", "CANB_XCVR_H", "CANB_H", B, fp=R0603,
  spec="0 ohm link, 0603, fitted: bridges winding 1-4 of L501. Left out when the choke is fitted")
R("R506", "0", "CANB_XCVR_L", "CANB_L", B, fp=R0603,
  spec="0 ohm link, 0603, fitted: bridges winding 2-3 of L501. Left out when the choke is fitted")
TPT("TP502", "CANB_XCVR_H", B)
TPT("TP503", "CANB_XCVR_L", B)
add("L501", "Device:L_Coupled_1423", "51uH", "vcu:L_CMC_TDK_ACT45B",
    {1: "CANB_XCVR_H", 4: "CANB_H", 2: "CANB_XCVR_L", 3: "CANB_L"}, B, mpn="ACT45B-510-2P-TL003", mfr="TDK",
    lcsc="C76584", dnp=True,
    spec="Common-mode choke 51 uH, 2800 ohm at 10 MHz, 1 ohm and 0.2 A per line. Not fitted: footprint only, "
         "bridged by R505 and R506. Windings 1-4 and 2-3")

add("JP501", "Jumper:SolderJumper_2_Bridged", "TERM", "Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm",
    {1: "CANB_H", 2: "CANB_TERM_H"}, B, in_bom=False,
    spec="Solder link, closed as made: this node terminates the bus. Cut it when the board is not at an end of the bus")
R("R507", "60R4", "CANB_TERM_H", "CANB_TERM_MID", B, fp=R0805, spec="1%, 0805, 0.125 W (half of the 120.8 ohm termination)")
R("R508", "60R4", "CANB_TERM_MID", "CANB_L", B, fp=R0805, spec="1%, 0805, 0.125 W (half of the 120.8 ohm termination)")
C("C503", "4n7", "CANB_TERM_MID", "GND", B, spec="centre of the split termination to ground: common-mode filter, 1.1 MHz")
TPT("TP504", "CANB_TERM_H", B)
TPT("TP505", "CANB_H", B)
TPT("TP506", "CANB_L", B)
add("D501", "Power_Protection:NUP2105L", "NUP2105L", "Package_TO_SOT_SMD:SOT-23", {1: "CANB_H", 2: "CANB_L", 3: "GND"}, B,
    mpn="NUP2105LT1G", mfr="onsemi", lcsc="C14486",
    spec="Bus diode pair: 24 V working voltage (above a 12 V system with a charger on it), 44 V at 8 A (8/20 us), "
         "inside the transceiver's +-58 V. 30 pF per line. Placed at J_PDU")

group(B, "5.1  Transceiver: FlexCAN2 of the SOM (can1), 5 V from +5V, I/O level from +3V3",
      ["U501", "R501", "R509", "R502", "R504", "TP501", "R503", "TP502", "R505", "TP503", "R506", "C501", "C502"],
      note=["From +5V: 10 mA recessive, 70 mA at most while driving a dominant bit. From +3V3: 0.5 mA at most.",
            "S low (R503 fitted) = normal. For a node that only listens, fit R504 and leave R503 out.",
            "Chassis side: referenced to GND. No part of this sheet touches the pack side."])
group(B, "5.2  Choke position (not fitted)", ["L501"],
      note=["Bridged by R505 and R506. To fit", "the choke, leave the two links out."])
group(B, "5.3  Termination behind a solder link, bus diode pair; the bus leaves on J_PDU pins 5 and 6 (sheet 1)",
      ["D501", "JP501", "TP505", "TP504", "R507", "C503", "R508", "TP506"],
      note=["2 x 60.4 ohm = 120.8 ohm across the bus, centre through 4.7 nF to GND (corner 1.1 MHz). 37 mW per resistor in a dominant bit.",
            "JP501 is closed as made; cut it if the board is not at an end of the bus."])
