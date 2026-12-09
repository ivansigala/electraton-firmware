"""Sheet 14: debug. A USB-C socket for a PC, a two-channel USB-UART bridge powered from that socket, a buffer
between the bridge and the SOM's two consoles, the 10-pin debug header, and the unfitted links that would put the
radio card's Bluetooth UART on the JTAG pads.

Two supplies meet here in any order: the PC's (VBUS_DBG, +3V3_DBG) and the SOM's (+3V3, +1V8). Only the buffer
touches both. The two console transmit lines of the SOM are boot straps: what makes sure nothing drives them is
written in the note of group 14.3.

Pin numbers: HRO TYPE-C-31-M-12 drawing; ST USBLC6-2 rev. 5 figure 1; Silicon Labs CP2105 rev. 1.1 table 7; TI
SN74AVC4T245 (SCES576I) table 4-1; ARM "Cortex-M Debug Connectors" (10-pin connector). Values: calc/b14_debug.py.
"""
from kit import NC, C, LED, R, TPT, add, block, flag, group, symbol

B = block(14, "Debug: USB-C socket, two-channel USB-UART bridge behind a buffer, 10-pin debug header, links to the M.2 UART")

USBC = "Connector:USB_C_Receptacle_USB2.0_16P"
USBC_FP = "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12"
SCHOTTKY = dict(mpn="NSR0320MW2T1G", mfr="onsemi", lcsc="C48192")
QFN24 = "Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm"
TSSOP16 = "Package_SO:TSSOP-16_4.4x5mm_P0.65mm"

# KiCad has both parts (Interface_USB:CP2105-F01-GM, Logic_LevelTranslator:SN74AVC4T245PW), with the same pin
# numbers. They are redrawn here because their supply pins stand where the sheet puts the reference text, and so
# that the buffer reads from the bridge (left) to the SOM (right).
CP2105 = symbol(
    "CP2105", "U", QFN24, "", "USB to dual UART bridge, QFN-24",
    left=[("3", "D+", "bidirectional"), ("4", "D-", "bidirectional"), None, ("8", "VBUS", "input"), None,
          ("9", "RST", "bidirectional")],
    right=[("13", "TXD_ECI", "output"), ("12", "RXD_ECI", "input"), ("11", "RTS_ECI", "output"), ("10", "CTS_ECI", "input"),
           ("15", "DTR_ECI/GPIO.0", "bidirectional"), ("14", "DSR_ECI/GPIO.1", "bidirectional"),
           ("16", "DCD_ECI/VPP", "passive"), ("17", "RI_ECI/SUSPEND", "bidirectional"), None,
           ("21", "TXD_SCI", "output"), ("20", "RXD_SCI", "input"), ("19", "RTS_SCI", "output"), ("18", "CTS_SCI", "input"),
           ("23", "DTR_SCI/GPIO.1", "bidirectional"), ("22", "DSR_SCI/GPIO.2", "bidirectional"),
           ("24", "DCD_SCI/GPIO.0", "bidirectional"), ("1", "RI_SCI/SUSPEND", "bidirectional")],
    top=[None, None, ("7", "REGIN", "power_in"), None, ("6", "VDD", "power_out"), ("5", "VIO", "power_in")],
    bottom=[("2", "GND", "power_in"), ("25", "EP", "power_in")])
AVC4T245 = symbol(
    "SN74AVC4T245", "U", TSSOP16, "", "4-bit dual-supply bus transceiver, two 2-bit sections, TSSOP-16",
    left=[("13", "1B1", "bidirectional"), ("12", "1B2", "bidirectional"), ("11", "2B1", "bidirectional"),
          ("10", "2B2", "bidirectional")],
    right=[("4", "1A1", "bidirectional"), ("5", "1A2", "bidirectional"), ("6", "2A1", "bidirectional"),
           ("7", "2A2", "bidirectional"), None, ("2", "1DIR", "input"), ("3", "2DIR", "input"), None,
           ("15", "1OE", "input"), ("14", "2OE", "input")],
    top=[None, ("16", "VCCB", "power_in"), None, ("1", "VCCA", "power_in")],
    bottom=[("8", "GND", "power_in"), ("9", "GND", "power_in")])

# ---------------------------------------------------------------------- 14.1 socket
add("J1401", USBC, "USB DEBUG", USBC_FP,
    {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND",
     "A4": "VBUS_DBG", "A9": "VBUS_DBG", "B4": "VBUS_DBG", "B9": "VBUS_DBG",
     "A5": "DBG_CC1", "B5": "DBG_CC2", "A6": "DBG_USB_DP", "B6": "DBG_USB_DP", "A7": "DBG_USB_DN", "B7": "DBG_USB_DN",
     "A8": NC, "B8": NC}, B, mpn="TYPE-C-31-M-12", mfr="HRO (Korean Hroparts)", lcsc="C165948",
    spec="USB-C receptacle, USB 2.0 contacts only, 16 pins. For a PC only: the bridge behind it takes 5.25 V at most "
         "(5.8 V absolute), so a charger that puts out more than 5 V destroys it")
R("R1401", "5k1", "DBG_CC1", "GND", B, lcsc="C25905", mpn="0402WGF5101TCE", mfr="UNI-ROYAL",
  spec="1%, 0402 (Rd: without it a USB-C host does not switch VBUS on)")
R("R1402", "5k1", "DBG_CC2", "GND", B, lcsc="C25905", mpn="0402WGF5101TCE", mfr="UNI-ROYAL",
  spec="1%, 0402 (Rd of the second CC pin)")
TPT("TP1401", "VBUS_DBG", B)
add("U1401", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
    {1: "DBG_USB_DP", 6: "DBG_USB_DP", 3: "DBG_USB_DN", 4: "DBG_USB_DN", 2: "GND", 5: "VBUS_DBG"}, B,
    mpn="USBLC6-2SC6", mfr="STMicroelectronics", lcsc="C7519",
    spec="ESD protection of the data pair and of VBUS at the socket: 3.5 pF max a line, 15 kV air. Pads 1 and 6 are "
         "one node, 3 and 4 the other: the pair enters on 1 and 3 and leaves on 6 and 4")
group(B, "14.1  USB-C socket for the PC (debug only) and its protection", ["J1401", "R1401", "R1402", "TP1401", "U1401"],
      note=["VBUS_DBG feeds the bridge and nothing else: it never reaches the SOM.",
            "5.1 k on each CC pin. 90 ohm pair to the bridge."])

# ---------------------------------------------------------------------- 14.2 bridge
add("U1402", CP2105, "CP2105", QFN24,
    {1: NC, 2: "GND", 3: "DBG_USB_DP", 4: "DBG_USB_DN", 5: "+3V3_DBG", 6: "+3V3_DBG", 7: "VBUS_DBG", 8: "VBUS_DBG",
     9: "DBG_RST_N", 10: NC, 11: NC, 12: "DBG_A55_TO_PC", 13: "DBG_A55_FROM_PC", 14: NC, 15: NC, 16: NC, 17: NC, 18: NC,
     19: NC, 20: "DBG_M33_TO_PC", 21: "DBG_M33_FROM_PC", 22: NC, 23: NC, 24: NC, 25: "GND"}, B,
    mpn="CP2105-F01-GMR", mfr="Silicon Labs", lcsc="C109102",
    spec="USB to two UARTs, no crystal, bus powered: its regulator makes 3.45 V (3.3 to 3.6 V, 100 mA) on pin 6 from "
         "VBUS on pin 7. Takes 18.5 mA. Enhanced interface (pins 12, 13; the first serial port on the PC) = Linux "
         "console; standard interface (pins 20, 21) = Cortex-M33 console; both do 115200 baud. Inputs have weak "
         "pull-ups. Pin 16 open: only used for programming the chip's one-time memory")
C("C1401", "1u", "VBUS_DBG", "GND", B, fp="Capacitor_SMD:C_0603_1608Metric", spec="at pin 7, regulator input")
C("C1402", "2u2", "+3V3_DBG", "GND", B, fp="Capacitor_SMD:C_0603_1608Metric", spec="at pin 6, regulator output (1 to 5 uF asked for)")
C("C1403", "100n", "+3V3_DBG", "GND", B, spec="at pins 5 and 6")
TPT("TP1402", "+3V3_DBG", B)
R("R1403", "4k7", "DBG_RST_N", "+3V3_DBG", B, spec="1%, 0402 (reset pull-up; optional by the datasheet, fitted for noise immunity)")
TPT("TP1403", "DBG_RST_N", B)
R("R1404", "1k", "+3V3_DBG", "DBG_LED_A", B, spec="1%, 0402 (1.5 mA in the LED)")
LED("D1403", "red", "DBG_LED_A", B, "lit while the debug socket is powered from a PC")
group(B, "14.2  USB-UART bridge, powered from the debug socket",
      ["U1402", "C1401", "R1403", "TP1403", "C1402", "C1403", "TP1402", "R1404", "D1403"], nodes={"+3V3_DBG"},
      note=["+3V3_DBG is the bridge's own 3.45 V: bridge 18.5 mA, LED 1.5 mA of its 100 mA.",
            "It supplies the bridge side of the buffer and nothing else. Never join it to +3V3."])

# ---------------------------------------------------------------------- 14.3 buffer
add("U1403", AVC4T245, "SN74AVC4T245", TSSOP16,
    {1: "+3V3", 2: "+3V3", 3: "GND", 4: "CON_A55_TX", 5: "CON_M33_TX", 6: "CON_A55_RX", 7: "CON_M33_RX", 8: "GND", 9: "GND",
     10: "DBG_M33_FROM_PC", 11: "DBG_A55_FROM_PC", 12: "DBG_M33_TO_PC", 13: "DBG_A55_TO_PC", 14: "DBG_OE_N", 15: "DBG_OE_N",
     16: "+3V3_DBG"}, B, mpn="SN74AVC4T245PWR", mfr="Texas Instruments", lcsc="C81461",
    spec="Two 2-bit sections between the SOM's supply (A side, pin 1) and the bridge's (B side, pin 16), 1.2 to 3.6 V "
         "each. With either supply at 0 V every pin is high impedance (5 uA max). No bus hold. Section 1 has its "
         "direction pin wired to +3V3: A to B only, so pins 4 and 5 (the SOM's two boot-strap lines) are always "
         "inputs. Section 2 runs B to A")
C("C1404", "100n", "+3V3", "GND", B, spec="at pin 1")
C("C1405", "100n", "+3V3_DBG", "GND", B, spec="at pin 16")
R("R1405", "4k7", "CON_A55_RX", "+3V3", B,
  spec="1%, 0402 (holds the Linux console input idle while no PC is connected and the buffer is off. 4.7 k and not "
       "100 k: it must win against the pad's own pull-down, 24 k at worst)")
R("R1406", "4k7", "CON_M33_RX", "+3V3", B, spec="1%, 0402 (the same for the Cortex-M33 console input)")
R("R1407", "0", "DBG_OE_N", "GND", B, spec="1%, 0402 (link: buffer enabled. Remove it and fit the 10 k to switch the buffer off)")
R("R1408", "10k", "DBG_OE_N", "+3V3", B, dnp=True, spec="1%, 0402 (output enable high = all pins high impedance)")
TPT("TP1404", "DBG_OE_N", B)
group(B, "14.3  Buffer between the bridge (+3V3_DBG) and the SOM's consoles (+3V3)",
      ["U1403", "R1405", "R1406", "R1407", "R1408", "TP1404", "C1405", "C1404"],
      note=["CON_A55_TX and CON_M33_TX are boot straps. They only meet inputs of section 1, whose direction pin is tied to +3V3:",
            "it cannot drive them, in reset or later. Debug socket unpowered, or SOM off: every pin of the buffer is high impedance.",
            "Leakage 5 uA max: 0.23 V on strap 0 (limit 0.99 V), 0.04 V on strap 1. Levels: both sides 3.3 V logic (calc)."])

# ---------------------------------------------------------------------- 14.4 debug header
add("J1402", "Connector:Conn_ARM_JTAG_SWD_10", "DEBUG 1.8V", "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical_SMD",
    {1: "DBG_VTREF", 2: "JTAG_TMS", 3: "GND", 4: "JTAG_TCK", 5: "GND", 6: "JTAG_TDO", 7: NC, 8: "JTAG_TDI", 9: "GND",
     10: "DBG_NRESET"}, B, mpn="FTSH-105-01-L-DV-K-TR", mfr="Samtec", lcsc="C448647",
    spec="NOT VERIFIED: the land pattern and which way the keying shroud faces (Samtec's footprint drawing is not in "
         "the references; try a cable before the order). Cortex debug connector, 2 x 5, 1.27 mm, shrouded, the part "
         "NXP fits. The pads are 1.8 V: the probe takes its level from pin 1")
add("D1402", "Device:D_Schottky", "NSR0320", "Diode_SMD:D_SOD-323", {1: "DBG_VTREF", 2: "+1V8"}, B,
    spec="NOT VERIFIED: forward voltage (no datasheet in the references; 20 V, 1 A from the listing). Reference "
         "voltage for the probe; the diode keeps a probe from feeding +1V8", **SCHOTTKY)
flag("DBG_VTREF")
R("R1409", "10k", "JTAG_TMS", "+1V8", B, spec="1%, 0402 (as on NXP's board)")
R("R1410", "10k", "JTAG_TDI", "+1V8", B, spec="1%, 0402 (as on NXP's board)")
add("D1401", "Device:D_Schottky", "NSR0320", "Diode_SMD:D_SOD-323", {1: "DBG_NRESET", 2: "POR_B"}, B,
    spec="NOT VERIFIED: forward voltage at 18 uA (no datasheet in the references). The probe can pull POR_B low "
         "through it and cannot drive it high. A Schottky is needed: POR_B must come below 0.54 V", **SCHOTTKY)
TPT("TP1405", "POR_B", B)
group(B, "14.4  Debug header, 10 pins, 1.8 V; reset through a diode",
      ["J1402", "D1401", "TP1405", "R1409", "R1410", "D1402"],
      note=["POR_B has 100 k to 1.8 V on the SOM: 18 uA through D1401 when the probe pulls low.",
            "POR_B then sits at the probe's low level plus the diode's drop and must stay below 0.54 V (0.3 x 1.8 V).",
            "JTAG_TCK has 10 k to ground on the SOM. An unpowered probe may hold reset low: unplug it."])

# ---------------------------------------------------------------------- 14.5 links to the M.2 socket's UART
# LPUART5 on the JTAG pads (alternate function 6): TX on TDO, RX on TDI, RTS on TMS, CTS on TCK.
for i, (jtag, bt, what) in enumerate([("JTAG_TDO", "M2_BT_TXD", "LPUART5 TX, to the card"),
                                      ("JTAG_TDI", "M2_BT_RXD", "LPUART5 RX, from the card"),
                                      ("JTAG_TMS", "M2_BT_RTS_N", "LPUART5 RTS, to the card"),
                                      ("JTAG_TCK", "M2_BT_CTS_N", "LPUART5 CTS, from the card")]):
    R(f"R14{11 + i}", "0", jtag, bt, B, dnp=True,
      spec=f"1%, 0402 (link, not fitted: {what}. With the four links fitted the debug header is lost)")
    TPT(f"TP14{6 + i:02d}", bt, B)
group(B, "14.5  Links from the JTAG pads to the Bluetooth UART of the M.2 socket (not fitted)",
      ["R1411", "TP1406", "R1412", "TP1407", "R1413", "TP1408", "R1414", "TP1409"],
      note=["The JTAG pads can be LPUART5 at 1.8 V: TDO = TX, TDI = RX, TMS = RTS, TCK = CTS.",
            "Fit all four only when the radio card's Bluetooth is wanted and the debug header is given up."])
