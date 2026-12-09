"""Sheet 4: the traction CAN bus (motor controller, CANopen, 500 kbit/s; Linux can0 on FlexCAN1).

The motor controller's bus is referenced to battery minus, so the transceiver is an isolated one: its logic side
runs from +3V3 against GND, its bus side from +5V_ISO against GND_ISO (sheet 6). The car only listens on this bus.
Listening is a setting of the Linux driver; the 0 ohm link R402 in the transmit line is the hardware way to make
sure of it.

Everything from the transceiver's pins 9 to 16 to the connector is pack side. The values are calculated in
calc/b04_traction_can.py.
"""
from kit import NC, C, R, TPT, add, block, group, symbol, R0603, R0805, C0805

B = block(4, "Traction CAN: isolated transceiver on FlexCAN1, transmit link, termination, protection, J_CANA")

# KiCad has no symbol of the ISO1042. Pins from the datasheet (SLLSF09F), 16-pin wide-body package DW.
# Pins 11 and 16 are not joined inside the package: both are wired to +5V_ISO.
ISO1042 = symbol("ISO1042DW", "U", "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm", "", "Isolated CAN transceiver, 16-pin wide body",
                 left=[("3", "TXD", "input"), ("5", "RXD", "output"), ("4", "NC", "no_connect"),
                       ("6", "NC", "no_connect"), ("7", "NC", "no_connect")],
                 right=[("13", "CANH", "bidirectional"), ("12", "CANL", "bidirectional"), None, None,
                        ("14", "NC", "no_connect")],
                 top=[("1", "VCC1", "power_in"), None, None, None, None, ("16", "VCC2", "power_in"),
                      ("11", "VCC2", "power_in")],
                 bottom=[("2", "GND1", "power_in"), ("8", "GND1", "power_in"), None, None, ("9", "GND2", "power_in"),
                         ("10", "GND2", "power_in"), ("15", "GND2", "power_in")])

add("U401", ISO1042, "ISO1042DWR", "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm",
    {1: "+3V3", 2: "GND", 3: "CANA_TXD_XCVR", 4: NC, 5: "CANA_RXD_R", 6: NC, 7: NC, 8: "GND",
     9: "GND_ISO", 10: "GND_ISO", 11: "+5V_ISO", 12: "CANA_XCVR_L", 13: "CANA_XCVR_H", 14: NC, 15: "GND_ISO",
     16: "+5V_ISO"}, B, mpn="ISO1042DWR", mfr="Texas Instruments", lcsc="C1848126",
    spec="Isolated CAN transceiver. Logic side 2.25 to 5.5 V (here +3V3), bus side 4.5 to 5.5 V (here +5V_ISO; it "
         "locks out below 4.45 V). Bus pins stand +-70 V to GND_ISO. 5000 V rms isolation, more than 8 mm creepage. "
         "The bus pins are high impedance when either supply is missing, so a dead board does not load the bus. "
         "It has no silent pin: R402 is the hardware transmit lock. Pins 1 to 8 chassis side, 9 to 16 pack side; "
         "no copper on any layer under the body between the pin rows")

# SOM side
R("R401", "33", "CANA_TXD", "CANA_TXD_R", B, spec="1%, 0402 (series resistor, placed at the SOM connector)")
R("R402", "0", "CANA_TXD_R", "CANA_TXD_XCVR", B,
  spec="0 ohm link, 0402, fitted. Removed: the node cannot transmit, not even an acknowledge bit; R403 then holds TXD "
       "recessive")
R("R403", "4k7", "CANA_TXD_XCVR", "+3V3", B,
  spec="1%, 0402 (TXD high = recessive while the SOM is in reset or R402 is out: against the pad's pull-down of 24 k "
       "at its strongest the pin sits at 0.84 x VCC1, above the 0.7 x VCC1 the part needs)")
R("R404", "33", "CANA_RXD_R", "CANA_RXD", B, spec="1%, 0402 (series resistor, placed at the SOM connector)")
TPT("TP401", "CANA_TXD_R", B)
TPT("TP402", "CANA_TXD_XCVR", B)
TPT("TP403", "CANA_RXD_R", B)
C("C401", "100n", "+3V3", "GND", B, spec="at pins 1 and 2")
C("C402", "100n", "+5V_ISO", "GND_ISO", B, spec="at pins 16 and 15, same layer, no via")
C("C403", "100n", "+5V_ISO", "GND_ISO", B, spec="at pins 11 and 10, same layer, no via")
C("C404", "4u7", "+5V_ISO", "GND_ISO", B, fp=C0805, spec="bulk at the bus-side supply pins, as the datasheet asks")

# Bus side: 0 ohm links in the place of the common-mode choke
R("R405", "0", "CANA_XCVR_H", "CANA_H", B, fp=R0603,
  spec="0 ohm link, 0603, fitted: bridges winding 1-4 of L401. Left out when the choke is fitted")
R("R406", "0", "CANA_XCVR_L", "CANA_L", B, fp=R0603,
  spec="0 ohm link, 0603, fitted: bridges winding 2-3 of L401. Left out when the choke is fitted")
TPT("TP404", "CANA_XCVR_H", B)
TPT("TP405", "CANA_XCVR_L", B)
add("L401", "Device:L_Coupled_1423", "51uH", "vcu:L_CMC_TDK_ACT45B",
    {1: "CANA_XCVR_H", 4: "CANA_H", 2: "CANA_XCVR_L", 3: "CANA_L"}, B, mpn="ACT45B-510-2P-TL003", mfr="TDK",
    lcsc="C76584", dnp=True,
    spec="Common-mode choke 51 uH, 2800 ohm at 10 MHz, 1 ohm and 0.2 A per line. Not fitted: footprint only, "
         "bridged by R405 and R406. Windings 1-4 and 2-3. Pack-side part")

# Bus: termination behind a solder link, diode pair, connector
add("JP401", "Jumper:SolderJumper_2_Bridged", "TERM", "Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm",
    {1: "CANA_H", 2: "CANA_TERM_H"}, B, in_bom=False,
    spec="Solder link, closed as made: this node terminates the bus. Cut it when the board is not at an end of the bus")
R("R407", "60R4", "CANA_TERM_H", "CANA_TERM_MID", B, fp=R0805, spec="1%, 0805, 0.125 W (half of the 120.8 ohm termination)")
R("R408", "60R4", "CANA_TERM_MID", "CANA_L", B, fp=R0805, spec="1%, 0805, 0.125 W (half of the 120.8 ohm termination)")
C("C405", "4n7", "CANA_TERM_MID", "GND_ISO", B, spec="centre of the split termination to GND_ISO: common-mode filter, 1.1 MHz")
TPT("TP406", "CANA_TERM_H", B)
TPT("TP407", "CANA_H", B)
TPT("TP408", "CANA_L", B)
add("D401", "Power_Protection:NUP2105L", "NUP2105L", "Package_TO_SOT_SMD:SOT-23", {1: "CANA_H", 2: "CANA_L", 3: "GND_ISO"}, B,
    mpn="NUP2105LT1G", mfr="onsemi", lcsc="C14486",
    spec="Bus diode pair: 24 V working voltage, breakdown 26.2 to 32 V, 44 V at 8 A (8/20 us), 30 pF per line. "
         "Placed at the connector. Order this maker's part: others sell different clamp voltages under the same name")
add("J401", "Connector_Generic:Conn_02x02_Top_Bottom", "J_CANA", "Connector_Molex:Molex_Micro-Fit_3.0_43045-0412_2x02_P3.00mm_Vertical",
    {1: "CANA_H", 2: "CANA_L", 3: "GND_ISO", 4: NC}, B, mpn="43045-0412", mfr="Molex", lcsc="C277721",
    spec="Micro-Fit 3.0 header, 2 x 2, vertical. 1 CAN high, 2 CAN low (one row, for the twisted pair), 3 GND_ISO = "
         "battery minus at the controller, 4 not connected. The only 2 x 2 on the board. Plug 43025-0400 (C122417). "
         "Pack-side connector")

group(B, "4.1  Isolated transceiver: FlexCAN1 of the SOM (can0) to the bus side, with the link that locks transmit",
      ["U401", "R403", "TP402", "R402", "TP401", "R401", "TP403", "R404", "TP404", "R405", "TP405", "R406",
       "C401", "C402", "C403", "C404"],
      note=["R402 fitted: Linux decides (listen-only mode). R402 removed: no transmit in hardware; R403 holds TXD recessive.",
            "Bus side from +5V_ISO: 2.8 mA recessive, up to 73 mA while driving a dominant bit. Logic side 3.5 mA from +3V3.",
            "U401 bridges the barrier: pins 1 to 8 chassis side, 9 to 16 pack side. Pack-side and chassis-side copper stay 4 mm apart; none under the body."])
group(B, "4.2  Choke position (not fitted)", ["L401"],
      note=["Bridged by R405 and R406. To fit", "the choke, leave the two links out."])
group(B, "4.3  Termination behind a solder link, bus diode pair, J_CANA (all pack side)",
      ["D401", "J401", "TP407", "JP401", "TP406", "R407", "C405", "R408", "TP408"],
      note=["2 x 60.4 ohm = 120.8 ohm across the bus, centre through 4.7 nF to GND_ISO (corner 1.1 MHz). 37 mW per resistor in a dominant bit.",
            "JP401 is closed as made; cut it if the board is not at an end of the bus.",
            "J_CANA: 1 CANA_H, 2 CANA_L, 3 GND_ISO (battery minus at the controller), 4 not connected."])
