"""Sheet 7: VE.Direct, the serial port of the battery monitor (Victron SmartShunt; 19200 baud; Linux LPUART8).

The SmartShunt's port is referenced to battery minus and has almost no protection of its own, so both lines cross
the barrier in a two-channel digital isolator. The port has its own ground, VED_GND, which is not joined to the
traction CAN's GND_ISO on this board: the SmartShunt's minus and the motor controller's minus sit on the two sides of
the shunt, and a board that joined them would carry part of the battery current past the shunt (decision of
2026-12-09). The isolator's pack side is meant to run from the port's own Power+ pin (Victron: 10 mA average), at
the SmartShunt's own logic level, through R710, which is fitted only after that pin has been measured (Victron
publishes neither its voltage nor the port's logic level). If the pin does not suit, the regulator from +5V_ISO and
the link R711 (both not fitted) give the first arrangement back.

Direction: VED_TX is the SOM's output (LPUART8 TX, pad GPIO_IO12), VED_RX its input (pad GPIO_IO13). Only the
receive path is fitted: the text frames come without being asked for.

The values are calculated in calc/b07_vedirect.py.
"""
from kit import C, R, TPT, add, block, flag, group, symbol

B = block(7, "VE.Direct: isolator on LPUART8 with its own pack-side ground, supplied by the port, protection, J_VED")

# KiCad's Isolator:ISO7721DWV has the same pin numbers but draws the supplies among the signal pins. This symbol puts
# side 1 on the left, side 2 on the right, supplies on top and grounds below. Pins from TI's SLLSEP3G, Table 5-1.
ISO7721 = symbol("ISO7721DWV", "U", "Package_SO:SOIC-8_7.5x5.85mm_P1.27mm", "",
                 "Digital isolator, one channel each way, outputs high by default, 8-pin wide body",
                 left=[("2", "OUTA", "output"), ("3", "INB", "input")],
                 right=[("7", "INA", "input"), ("6", "OUTB", "output")],
                 top=[("1", "VCC1", "power_in"), None, None, ("8", "VCC2", "power_in")],
                 bottom=[("4", "GND1", "power_in"), None, None, ("5", "GND2", "power_in")])

add("U701", ISO7721, "ISO7721DWVR", "Package_SO:SOIC-8_7.5x5.85mm_P1.27mm",
    {1: "+3V3", 2: "VED_RX_R", 3: "VED_TX_R", 4: "GND", 5: "VED_GND", 6: "VED_OUTB", 7: "VED_INA", 8: "+VED_ISO"}, B,
    mpn="ISO7721DWVR", mfr="Texas Instruments", lcsc="C2864013",
    spec="Digital isolator, channel A from side 2 to side 1, channel B the other way. Each side 2.25 to 5.5 V. An "
         "open input or an unpowered input side gives a high output, the idle level of a UART: never the F type, "
         "which gives low. Thresholds 0.3 and 0.7 of the input side's supply. 5000 V rms, 8.5 mm creepage. "
         "Pins 1 to 4 chassis side, 5 to 8 pack side; no copper on any layer under the body between the pin rows")

# SOM side (chassis)
R("R701", "33", "VED_TX", "VED_TX_R", B, spec="1%, 0402 (series resistor, placed at the SOM connector)")
R("R702", "33", "VED_RX_R", "VED_RX", B, spec="1%, 0402 (series resistor, placed at the SOM connector)")
TPT("TP701", "VED_RX_R", B)
C("C701", "100n", "+3V3", "GND", B, spec="at pins 1 and 4")
C("C702", "100n", "+VED_ISO", "VED_GND", B, spec="at pins 8 and 5")

# Pack side: series resistors, then the links that choose which connector pin is the SmartShunt's output
R("R703", "4k7", "VED_INA", "VED_SHUNT_TX", B,
  spec="1%, 0402. Limits the current into the input's protection diode to 0.4 mA if the SmartShunt drives 5 V while "
       "the isolator runs from 3.3 V")
R("R704", "100k", "VED_INA", "+VED_ISO", B, dnp=True,
  spec="1%, 0402. Not fitted: the open input already reads high. Position for a pull-up if an unplugged cable picks "
       "up noise")
R("R705", "1k", "VED_OUTB", "VED_SHUNT_RX", B, spec="1%, 0402 (protects the output against a wrong connection)")
R("R706", "0", "VED_SHUNT_TX", "VED_J3", B,
  spec="0 ohm link, 0402, fitted: the SmartShunt's output is on pin 3 (cable wired pin to pin)")
R("R707", "0", "VED_SHUNT_TX", "VED_J2", B, dnp=True,
  spec="0 ohm link, 0402. Not fitted. Fitted in place of R706 for a cable that crosses pins 2 and 3. Never both")
R("R708", "0", "VED_SHUNT_RX", "VED_J2", B, dnp=True,
  spec="0 ohm link, 0402. Not fitted: the board does not transmit to the SmartShunt. Fitted (with R706) to send "
       "commands: the SmartShunt's input is on pin 2")
R("R709", "0", "VED_SHUNT_RX", "VED_J3", B, dnp=True,
  spec="0 ohm link, 0402. Not fitted. The transmit link for a crossed cable (with R707). Never together with R706")
TPT("TP702", "VED_SHUNT_TX", B)
TPT("TP703", "VED_SHUNT_RX", B)

# Connector and protection
add("J701", "Connector_Generic:Conn_01x04", "J_VED", "Connector_JST:JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical",
    {1: "VED_GND", 2: "VED_J2", 3: "VED_J3", 4: "VED_J4"}, B, mpn="B4B-PH-K-S(LF)(SN)", mfr="JST", lcsc="C131334",
    spec="JST PH header, 4 positions, 2.0 mm, top entry: the connector of the VE.Direct port. Pin order as Victron "
         "gives it: 1 GND, 2 RX (into the SmartShunt), 3 TX (out of it), 4 Power +. Which end of the SmartShunt's "
         "socket is pin 1 and whether Victron's cable crosses 2 and 3 are to be checked on the real parts; R706 to "
         "R709 cover both cables. Pack-side connector")
add("D701", "Device:D_TVS_Dual_AAC", "PESD5V0L2BT", "Package_TO_SOT_SMD:SOT-23", {1: "VED_J3", 2: "VED_J2", 3: "VED_GND"}, B,
    mpn="PESD5V0L2BT,215", mfr="Nexperia", lcsc="C12324",
    spec="Two bidirectional ESD diodes to a common pin, 5 V stand-off, 75 pF per line. No diode to a supply rail, so "
         "it suits a 3.3 V and a 5 V port alike. At the connector, before the series resistors")
TPT("TP704", "VED_J2", B)
TPT("TP705", "VED_J3", B)
TPT("TP706", "VED_J4", B)

# Pack-side supply of the isolator
R("R710", "10", "VED_J4", "+VED_ISO", B, dnp=True,
  spec="1%, 0402, NOT FITTED as delivered. Fit it once pin 4 (TP706) has been measured on the real SmartShunt: it "
       "must be 2.5 to 5.5 V and equal to the high level of its TX line (TP705). Victron publishes neither; the "
       "isolator's supply pins take 6 V at most. The isolator draws about 1 mA, the port gives 10 mA average")
C("C705", "1u", "+VED_ISO", "VED_GND", B, spec="supply filter with R710")
R("R711", "0", "VED_GND", "GND_ISO", B, dnp=True,
  spec="0402 link, not fitted. Fitted only together with U702 and JP701 2-3 or 1-2, if the port's Power+ pin cannot "
       "supply the isolator: it then joins this port's ground to the traction CAN's, as the first design did")
add("U702", "Regulator_Linear:XC6206PxxxMR", "XC6206P332MR", "Package_TO_SOT_SMD:SOT-23-3",
    {1: "GND_ISO", 2: "+3V3_ISO", 3: "+5V_ISO"}, B, mpn="XC6206P332MR-G", mfr="Torex", lcsc="C5446", dnp=True,
    spec="3.3 V regulator, +-2 %, input up to 6.0 V, 1 uA of its own. Load here 3.4 mA at most: 7 mW of its 250 mW. "
         "Pin order 1 ground, 2 output, 3 input: other SOT-23 regulators differ")
C("C703", "1u", "+5V_ISO", "GND_ISO", B, dnp=True, spec="regulator input (fallback, not fitted)")
C("C704", "1u", "+3V3_ISO", "GND_ISO", B, dnp=True, spec="regulator output (fallback, not fitted)")
TPT("TP707", "+3V3_ISO", B)
add("JP701", "Jumper:SolderJumper_3_Open", "3V3 / 5V", "Jumper:SolderJumper-3_P1.3mm_Open_RoundedPad1.0x1.5mm",
    {1: "+3V3_ISO", 2: "+VED_ISO", 3: "+5V_ISO"}, B, in_bom=False,
    spec="Solder link, three pads, open as made: the fallback supply from the traction side's +5V_ISO, 1-2 for "
         "3.3 V, 2-3 for 5 V, only with U702 and R711 fitted. Never both")
TPT("TP708", "+VED_ISO", B)
flag("+VED_ISO")

group(B, "7.1  Isolator between LPUART8 of the SOM and the SmartShunt's port; links for the two possible cables; protection",
      ["U701", "R702", "TP701", "R701", "R704", "R703", "TP702", "R706", "R707", "R705", "TP703", "R708", "R709",
       "D701", "C701", "C702"],
      note=["Receive (fitted): J_VED pin 3 - R706 - R703 - INA - OUTA - VED_RX. Transmit (not fitted): VED_TX - INB - OUTB - R705 - R708 - pin 2. "
            "A cable that crosses pins 2 and 3: R707 and R709 instead.",
            "The pack side runs at the port's own level, so its thresholds (0.3 and 0.7 of that level) suit the port's output.",
            "U701 bridges the barrier: pins 1 to 4 chassis side, 5 to 8 pack side. Pack-side and chassis-side copper stay 4 mm apart "
            "on every layer; none under the body."])
group(B, "7.2  J_VED (pack side, its own ground VED_GND)", ["J701", "TP704", "TP705", "TP706"],
      note=["1 VED_GND, 2 RX (into the SmartShunt), 3 TX (out of it), 4 Power + (supplies the isolator's pack side).",
            "D701 sits at this connector. VED_GND is joined to no other ground on this board."])
group(B, "7.3  Pack-side supply of the isolator: from the port's Power+ pin; fallback from +5V_ISO (not fitted)",
      ["R710", "C705", "TP708", "R711", "U702", "C703", "C704", "TP707", "JP701"],
      note=["Power+ (pin 4) - R710 10 ohm - +VED_ISO. R710 is fitted after pin 4 has been measured: 2.5 to 5.5 V, equal to TX's high level.",
            "The port gives 10 mA average (Victron), the isolator's pack side about 1 mA.",
            "Fallback if pin 4 gives nothing: fit U702, C703, C704, R711, close JP701 1-2 (3.3 V) or 2-3 (5 V), remove R710."])
