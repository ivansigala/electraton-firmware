"""Sheet 13: the USB device port (USB1 of the SOM): serial download and peripheral use.

The port is a sink that takes no power: its VBUS only tells the SOM that a host is there. The SOM's input for that
(USB1_VBUS_DET) is 3.3 V logic with an absolute maximum of 3.95 V, so VBUS goes through a divider into a Schmitt
buffer supplied from +3V3. A clamp in the divider keeps the buffer's input legal with 20 V on the connector.

Pin numbers: HRO TYPE-C-31-M-12 drawing (contact table); ST USBLC6-2 (Doc ID 11265 rev. 5) figure 1; TI SN74LVC1G17
(SCES351Y) DCK package; Nexperia PESDxL2BT series rev. 02 table 2. Values: calc/b13_usb_device.py.
"""
from kit import NC, C, R, TPT, add, block, group

B = block(13, "USB device: USB-C socket on USB1 for download and peripheral use, VBUS detection at 3.3 V")

USBC = "Connector:USB_C_Receptacle_USB2.0_16P"
USBC_FP = "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12"

# ---------------------------------------------------------------------- 13.1 socket and data-line protection
add("J1301", USBC, "USB DEVICE", USBC_FP,
    {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND",
     "A4": "VBUS_DEV", "A9": "VBUS_DEV", "B4": "VBUS_DEV", "B9": "VBUS_DEV",
     "A5": "USBD_CC1", "B5": "USBD_CC2", "A6": "USB1_DP", "B6": "USB1_DP", "A7": "USB1_DN", "B7": "USB1_DN",
     "A8": NC, "B8": NC}, B, mpn="TYPE-C-31-M-12", mfr="HRO (Korean Hroparts)", lcsc="C165948",
    spec="USB-C receptacle, USB 2.0 contacts only, 16 pins, 20 V and 5 A rated. The port is a device: it never drives "
         "VBUS. D+ and D- of both rows are joined on the board, so the plug works either way up")
R("R1301", "5k1", "USBD_CC1", "GND", B, lcsc="C25905", mpn="0402WGF5101TCE", mfr="UNI-ROYAL",
  spec="1%, 0402 (Rd: tells the host that a device is attached. One for each CC pin, never shared)")
R("R1302", "5k1", "USBD_CC2", "GND", B, lcsc="C25905", mpn="0402WGF5101TCE", mfr="UNI-ROYAL",
  spec="1%, 0402 (Rd of the second CC pin: a cable connects only one of the two)")
C("C1301", "1u", "VBUS_DEV", "GND", B, fp="Capacitor_SMD:C_0603_1608Metric",
  spec="the only load on VBUS besides the divider; a sink may have 1 to 10 uF")
TPT("TP1301", "VBUS_DEV", B)
add("U1301", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
    {1: "USB1_DP", 6: "USB1_DP", 3: "USB1_DN", 4: "USB1_DN", 2: "GND", 5: "USBD_VBUS_LIM"}, B,
    mpn="USBLC6-2SC6", mfr="STMicroelectronics", lcsc="C7519",
    spec="ESD protection of the data pair at the socket: 3.5 pF max a line, 15 kV air. Pads 1 and 6 are one node, "
         "3 and 4 the other: the pair enters on 1 and 3 and leaves on 6 and 4. Pin 5 (clamp, 6 V min) sits behind the "
         "10 k of group 13.2 and not on VBUS, so 20 V on the socket does not destroy the part")
group(B, "13.1  USB-C socket (device only) and protection of the data pair", ["J1301", "R1301", "R1302", "C1301", "TP1301", "U1301"],
      note=["5.1 k on each CC pin: 0.42 V on CC from a host's 56 k, inside the 0.25 to 1.5 V a host takes as a device.",
            "USB1_DP / USB1_DN: 90 ohm pair straight to the SOM, no series parts. Nothing on this board is fed from VBUS_DEV."])

# ---------------------------------------------------------------------- 13.2 VBUS present
R("R1303", "10k", "VBUS_DEV", "USBD_VBUS_LIM", B,
  spec="1%, 0402 (limits the current into the clamp: 1.3 mA and 17 mW with 20 V on the socket)")
add("D1301", "Device:D_TVS_Dual_AAC", "PESD5V0L2BT", "Package_TO_SOT_SMD:SOT-23", {1: "USBD_VBUS_LIM", 2: "USBD_VBUS_LIM", 3: "GND"},
    B, mpn="PESD5V0L2BT,215", mfr="Nexperia", lcsc="C12324",
    spec="clamp behind the 10 k: stand-off 5 V (1 uA max a diode), breakdown 7.0 to 8.2 V. Both diodes in parallel. "
         "It bounds the buffer's input at 5.3 V when a wrong charger puts 20 V on the socket")
C("C1302", "100n", "USBD_VBUS_LIM", "GND", B, spec="at pin 5 of the USBLC6")
R("R1304", "68k", "USBD_VBUS_LIM", "USBD_VBUS_DIV", B, spec="1%, 0402 (divider, upper part)")
R("R1305", "120k", "USBD_VBUS_DIV", "GND", B, spec="1%, 0402 (divider, lower part: the input sees 0.606 x VBUS)")
C("C1303", "100n", "USBD_VBUS_DIV", "GND", B, spec="4.7 ms with the divider's 47 k")
add("U1302", "74xGxx:74LVC1G17", "SN74LVC1G17", "Package_TO_SOT_SMD:SOT-353_SC-70-5",
    {1: NC, 2: "USBD_VBUS_DIV", 3: "GND", 4: "USBD_VBUS_Y", 5: "+3V3"}, B,
    mpn="SN74LVC1G17DCKR", mfr="Texas Instruments", lcsc="C10425",
    spec="Schmitt buffer, SC-70. Supplied from +3V3, so its output is high only while the SOM is up. Input allowed up "
         "to 5.5 V with or without supply (6.5 V absolute), 10 uA max into it with the supply off: the cable cannot "
         "feed the SOM. Switches high at 1.48 to 1.92 V, low at 0.89 to 1.2 V (3 V supply)")
C("C1304", "100n", "+3V3", "GND", B, spec="at pin 5")
R("R1306", "1k", "USBD_VBUS_Y", "USB1_VBUS_DET", B,
  spec="1%, 0402 (3.24 V on the SOM's pin against its 52.3 k, as from NXP's circuit; the pin's limit is 3.95 V)")
TPT("TP1302", "USB1_VBUS_DET", B)
group(B, "13.2  VBUS present: divider with clamp, Schmitt buffer at 3.3 V, to the SOM",
      ["R1303", "D1301", "C1302", "U1302", "R1304", "R1305", "C1303", "R1306", "TP1302", "C1304"], nodes={"VBUS_DEV"},
      note=["Input = 0.606 x VBUS: 3.03 V at 5 V, 3.33 V at 5.5 V. Reported present above 4.06 V at the latest, gone below 1.06 V (all tolerances).",
            "20 V on the socket: D1301 holds its node at 8.2 V or less, the buffer's input at 5.3 V (5.5 V allowed).",
            "Without the clamp 20 V would give 12 V at an input rated 6.5 V absolute."])
