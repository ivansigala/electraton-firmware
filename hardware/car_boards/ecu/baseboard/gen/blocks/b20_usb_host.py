"""Sheet 20: a USB-C host port on the SOM's second USB controller (USB2), for a device such as a camera, a modem or a
drive. Added on 2026-12-09 at the designer's request, beside the device port (sheet 13) and the debug port (sheet 14).

VBUS comes from its own buck from +12V_PROT, not from the SOM's 5.15 V: a device's input capacitance charged from the
SOM's rail at plug-in would make that rail dip. The buck is the M.2 socket's TPS62933 with an output of 5.09 V and the
6.8 uH inductor of the first carrier's 5.1 V rail, so the port adds no new kind of part but the socket's values.

A USB-C source must not drive VBUS before a device is attached. The buck is off at reset (USBH_VBUS_EN has a 100 k
pull-down); the SOM's ADC reads both CC pins through dividers, and software switches VBUS on when it sees a device's
5.1 k Rd on one of them, and off when it goes; a divider lets it read VBUS itself (vSafe0V before switching on, a
back-fed VBUS). 36 k to 3.3 V on each CC pin advertises default USB power (500 mA): the 7 A input fuse has no room
for more at 9 V. A second resistor per pin, not fitted, raises it to 1.5 A. The buck's own current limit (5.8 A
peak, then hiccup) is the protection against a short. If the enable pad cannot be driven, R2014 (not fitted) turns
VBUS on whenever the SOM is up.

Pin numbers: HRO TYPE-C-31-M-12 drawing; TI TPD4E05U06 (SLVSAC3) DQA package; TI TPS62933 (SLUSEA4D) p. 3 to 4.
Values: calc/b20_usb_host.py.
"""
from kit import NC, C, C0603, C1206, LED, R, TPT, add, block, group

B = block(20, "USB host: USB-C socket on USB2, VBUS from its own buck, switched on when a device is seen on CC")

USBC = "Connector:USB_C_Receptacle_USB2.0_16P"
USBC_FP = "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12"

# ---------------------------------------------------------------------- 20.1 socket, CC, protection
add("J2001", USBC, "USB HOST", USBC_FP,
    {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND",
     "A4": "USBH_VBUS", "A9": "USBH_VBUS", "B4": "USBH_VBUS", "B9": "USBH_VBUS",
     "A5": "USBH_CC1", "B5": "USBH_CC2", "A6": "USB2_DP", "B6": "USB2_DP", "A7": "USB2_DN", "B7": "USB2_DN",
     "A8": NC, "B8": NC}, B, mpn="TYPE-C-31-M-12", mfr="HRO (Korean Hroparts)", lcsc="C165948",
    spec="USB-C receptacle, USB 2.0 contacts only, 16 pins, 20 V and 5 A rated. The port is a source: it drives VBUS "
         "once a device is attached. D+ and D- of both rows are joined on the board, so the plug works either way up")
R("R2001", "36k", "USBH_CC1", "+3V3", B, lcsc="C43676", mpn="0402WGF3602TCE", mfr="UNI-ROYAL",
  spec="1%, 0402 (Rp: 36 k to 3.3 V advertises default USB power, 500 mA; USB Type-C table 4-24)")
R("R2002", "36k", "USBH_CC2", "+3V3", B, lcsc="C43676", mpn="0402WGF3602TCE", mfr="UNI-ROYAL",
  spec="1%, 0402 (Rp of the second CC pin)")
R("R2015", "18k", "USBH_CC1", "+3V3", B, dnp=True, lcsc="C25762", mpn="0402WGF1802TCE", mfr="UNI-ROYAL",
  spec="1%, 0402, not fitted: in parallel with R2001 it makes 12 k, which advertises 1.5 A. Fit with R2016 only if "
       "the input fuse is raised")
R("R2016", "18k", "USBH_CC2", "+3V3", B, dnp=True, lcsc="C25762", mpn="0402WGF1802TCE", mfr="UNI-ROYAL",
  spec="1%, 0402, not fitted: the 1.5 A option of the second CC pin, with R2015")
add("U2001", "Power_Protection:TPD4E05U06DQA", "TPD4E05U06", "Package_SON:USON-10_2.5x1.0mm_P0.5mm",
    {1: "USB2_DP", 10: "USB2_DP", 2: "USB2_DN", 9: "USB2_DN", 4: "USBH_CC1", 7: "USBH_CC1", 5: "USBH_CC2",
     6: "USBH_CC2", 3: "GND", 8: "GND"}, B, mpn="TPD4E05U06DQAR", mfr="Texas Instruments", lcsc="C138714",
    spec="Four-line protection array at the socket, 0.5 pF per line, working voltage 5.5 V. Flow-through: pads 10, "
         "9, 7, 6 carry the net of the pad opposite (1, 2, 4, 5)")
R("R2003", "150k", "USBH_CC1", "USBH_CC1_SENSE", B, spec="1%, 0402 (CC1 divider, upper part)")
R("R2004", "100k", "USBH_CC1_SENSE", "GND", B, spec="1%, 0402 (CC1 divider, lower part: the ADC sees 0.4 x CC1)")
C("C2001", "10n", "USBH_CC1_SENSE", "GND", B, spec="at the ADC pin: 0.6 ms with the divider")
R("R2005", "150k", "USBH_CC2", "USBH_CC2_SENSE", B, spec="1%, 0402 (CC2 divider, upper part)")
R("R2006", "100k", "USBH_CC2_SENSE", "GND", B, spec="1%, 0402 (CC2 divider, lower part)")
C("C2002", "10n", "USBH_CC2_SENSE", "GND", B, spec="at the ADC pin")
group(B, "20.1  USB-C host socket: Rp for default USB power (1.5 A option), CC read by the SOM's ADC, protection",
      ["J2001", "R2001", "R2015", "R2003", "R2004", "C2001", "R2002", "R2016", "R2005", "R2006", "C2002", "U2001"],
      note=["36 k: CC open 2.88 V, ADC 1.15 V.  Device (Rd 5.1 k): 0.40 V, ADC 0.16 V.  Active cable (Ra 1 k): 0.09 V, ADC 0.04 V.",
            "Software: VBUS on when one CC reads 0.08 to 0.30 V at the ADC (a device), off when both read above 0.8 V.",
            "USB2_DP / USB2_DN: 90 ohm pair straight to the SOM. ADC full scale 1.8 V; another source on CC gives 1.56 V at most."])

# ---------------------------------------------------------------------- 20.2 VBUS buck
add("U2002", "Regulator_Switching:TPS62933", "TPS62933DRLR", "Package_TO_SOT_SMD:SOT-583-8",
    {1: NC, 2: "USBH_VBUS_EN", 3: "+12V_PROT", 4: "GND", 5: "USBH_SW", 6: "USBH_BST", 7: "USBH_SS", 8: "USBH_FB"}, B,
    mpn="TPS62933DRLR", mfr="Texas Instruments", lcsc="C3200405",
    spec="Buck 3.8 to 30 V in, 3 A, 500 kHz with RT open, feedback 0.800 V (0.784 to 0.816 V). EN on above 1.21 V, "
         "6 V absolute, internal 0.7 uA pull-up: R2007 holds it off. Same part as the M.2 socket's buck")
C("C2003", "10u", "+12V_PROT", "GND", B, fp=C1206, spec="input, at pins 3 and 4")
C("C2004", "10u", "+12V_PROT", "GND", B, fp=C1206, spec="input, at pins 3 and 4")
C("C2005", "100n", "+12V_PROT", "GND", B, fp=C0603, spec="input, directly across pins 3 and 4")
R("R2007", "100k", "USBH_VBUS_EN", "GND", B, spec="1%, 0402 (VBUS off until software sees a device on CC)")
R("R2014", "10k", "+3V3", "USBH_VBUS_EN", B, dnp=True,
  spec="1%, 0402, not fitted: the way out if the always-on pad cannot be driven. Fitted, VBUS is on whenever the "
       "SOM is up (3.0 V on EN; 0.33 mA if the pad still drives low). Not compliant, but a working port for a fixed device")
TPT("TP2002", "USBH_VBUS_EN", B)
C("C2006", "47n", "USBH_SS", "GND", B, fp=C0603, spec="soft start 6.8 ms: 47 nF x 0.8 V / 5.5 uA")
R("R2008", "0", "USBH_BST", "USBH_BSTC", B, spec="0402 link in series with the bootstrap capacitor")
C("C2007", "100n", "USBH_BSTC", "USBH_SW", B, spec="bootstrap, next to pins 5 and 6")
add("L2001", "Device:L", "6u8", "Inductor_SMD:L_Changjiang_FXL0630", {1: "USBH_SW", 2: "USBH_VBUS"}, B,
    mpn="FXL0630-6R8-M", mfr="cjiang", lcsc="C167221",
    spec="6.8 uH +/-20 % molded, 7.0 x 6.6 x 3.0 mm, the first carrier's 5.1 V inductor. Ripple 0.86 A from 12 V, "
         "1.02 A from 16 V; peak 2.0 A at the advertised 1.5 A")
R("R2009", "53k6", "USBH_VBUS", "USBH_FB", B, spec="1%, 0402 (feedback top: 0.8 V x (1 + 53.6 / 10) = 5.09 V)")
R("R2010", "10k", "USBH_FB", "GND", B, spec="1%, 0402 (feedback bottom)")
C("C2008", "22u", "USBH_VBUS", "GND", B, fp=C1206, spec="output")
C("C2009", "22u", "USBH_VBUS", "GND", B, fp=C1206, spec="output, at the socket")
C("C2010", "100n", "USBH_VBUS", "GND", B, spec="output, high-frequency, at the socket")
TPT("TP2001", "USBH_VBUS", B)
R("R2011", "1k", "USBH_VBUS", "USBH_LED", B, spec="1%, 0402 (about 2 mA through the LED at 5.1 V)")
LED("D2001", "green", "USBH_LED", B, spec="VBUS of the host port is on")
R("R2012", "2k2", "USBH_VBUS", "GND", B,
  spec="1%, 0402 (bleeder: the buck has no output discharge; 44 uF fall below 0.8 V within 0.2 s; 2.3 mA, 12 mW)")
R("R2013", "68k", "USBH_VBUS", "USB2_VBUS_DET", B,
  spec="1%, 0402 (with R333 100 k on sheet 3: 0.595 x VBUS on USB2_VBUS_3V3, 3.03 V at 5.09 V, 3.14 V at 5.28 V; "
       "the pin takes 3.95 V. Software checks vSafe0V before switching on and sees a back-fed VBUS)")
group(B, "20.2  VBUS buck: +12V_PROT to USBH_VBUS, 5.09 V, enabled by USBH_VBUS_EN (off at reset)",
      ["U2002", "C2003", "C2004", "C2005", "R2007", "TP2002", "C2006", "R2008", "C2007", "L2001", "TP2001", "C2008",
       "C2009", "C2010", "R2009", "R2010", "R2011", "D2001", "R2012", "R2013", "R2014"], nodes={"+12V_PROT", "USBH_VBUS"},
      note=["Vout = 0.8 V x (1 + R2009 / R2010) = 5.09 V; 4.90 to 5.28 V over all tolerances (USB allows 4.75 to 5.5 V).",
            "0.5 A out is 0.24 A from 12 V, 0.31 A from 9 V. Short circuit: the buck limits at 5.8 A peak and restarts in hiccup.",
            "USBH_VBUS_EN is the SOM's PDM_DATA1 pad (3.3 V, always-on domain). VBUS is read back on USB2_VBUS_DET."])
