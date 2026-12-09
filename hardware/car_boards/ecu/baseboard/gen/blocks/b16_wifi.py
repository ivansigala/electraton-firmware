"""Sheet 16: the M.2 Key E socket for the radio card.

The card is the Embedded Artists 2EL M.2 module, board revision A3 (Murata LBES5PL2EL, NXP IW612), the variant with
the printed antenna, 22 x 44 mm. Pin numbers, levels and directions are from its data sheet (revision PA4, pages 12
to 15); the pin names in the symbol are the card's.

Wired: Wi-Fi over SDIO on uSDHC3 at 1.8 V, the three control lines, the card's I/O expander on I2C1 at 1.8 V through
two links. Prepared and not fitted: the Bluetooth UART, through four 0 ohm links. No buffer is drawn in the UART:
the card's four UART pins are 1.8 V and the processor's pads for it (the JTAG pads, linked on sheet 14) are 1.8 V
too, so there is no level to translate; and a buffer could not isolate the unpowered card either, because the card
makes its 1.8 V itself and does not bring it to the socket. Not wired: USB, the slow clock (card revision A3 does
not use it), Bluetooth audio, the 802.15.4 SPI port.

Power-up order (software): raise M2_3V3_EN, wait 20 ms, raise M2_PD_N, then M2_WL_EN. The card wants its
power-down input low for at least 1 ms after the supply has reached its level.

Values: calc/b16_wifi.py. Part research: docs/parts.md section 5.
"""
from kit import C1206, NC, C, R, TPT, add, block, group, symbol

B = block(16, "Wi-Fi: M.2 Key E socket for the 2EL radio card, SDIO at 1.8 V, I2C links, Bluetooth option")

# Pins the card does not connect at all (data sheet: "Not connected"): USB, PCIe, LED, SIM and reserved pins.
_OPEN = {3: "USB_D+", 5: "USB_D-", 6: "LED_1#", 16: "LED_2#", 35: "PERp0", 37: "PERn0", 41: "PETp0", 43: "PETn0",
         47: "REFCLKp0", 49: "REFCLKn0", 52: "PERST0#", 53: "CLKREQ0#", 55: "PEWAKE0#", 59: "RSVD59", 61: "RSVD61",
         65: "RSVD65", 66: "UIM_SWP", 67: "RSVD67", 68: "UIM_PWR_SNK", 70: "UIM_PWR_SRC", 71: "RSVD71", 73: "RSVD73"}
# Pins the card does connect and this board leaves open: Bluetooth audio, 802.15.4 SPI, coexistence (all 1.8 V).
_UNUSED = {8: ("PCM_CLK", "bidirectional"), 10: ("PCM_SYNC", "bidirectional"), 12: ("PCM_OUT", "output"),
           14: ("PCM_IN", "input"), 38: ("SPI_MOSI", "input"), 40: ("SPI_MISO", "output"), 42: ("SPI_SCK", "input"),
           44: ("COEX3", "bidirectional"), 46: ("COEX_TXD", "bidirectional"), 48: ("COEX_RXD", "bidirectional"),
           62: ("~{ALERT}", "open_collector"), 64: ("SPI_SSEL", "input")}
_GND = [1, 7, 18, 33, 39, 45, 51, 57, 63, 69, 75]
_right = sorted([(n, name, "no_connect") for n, name in _OPEN.items()] + [(n, a, b) for n, (a, b) in _UNUSED.items()])
_SOCKET = symbol(
    "M2_KeyE_2EL", "J", "vcu:M2_KeyE_APCI0108-P001A", "",
    "M.2 Key E socket, 67 contacts; pin names of the Embedded Artists 2EL card, directions seen from the card",
    left=[("9", "SDIO_CLK", "input"), ("11", "SDIO_CMD", "bidirectional"), ("13", "SDIO_D0", "bidirectional"),
          ("15", "SDIO_D1", "bidirectional"), ("17", "SDIO_D2", "bidirectional"), ("19", "SDIO_D3", "bidirectional"),
          None,
          ("21", "~{SDIO_WAKE}", "open_collector"), ("23", "SDIO_RESET#=WL_EN", "input"),
          ("56", "W_DISABLE1#=PD_N", "input"),
          None,
          ("58", "I2C_SDA", "bidirectional"), ("60", "I2C_CLK", "input"),
          None,
          ("54", "W_DISABLE2#=BT_EN", "input"), ("20", "~{UART_WAKE}", "open_collector"),
          ("22", "UART_TXD", "output"), ("32", "UART_RXD", "input"), ("34", "UART_RTS", "output"),
          ("36", "UART_CTS", "input"), ("50", "SUSCLK", "input")],
    right=[(str(n), name, et) for n, name, et in _right],
    top=[("2", "3V3", "power_in"), ("4", "3V3", "power_in"), ("72", "3V3", "power_in"), ("74", "3V3", "power_in"), None],
    bottom=[(str(n), "GND", "power_in") for n in _GND] + [("MP", "MP", "passive")])

_pins = {9: "M2_SDIO_CLK_R", 11: "M2_SDIO_CMD", 13: "M2_SDIO_D0", 15: "M2_SDIO_D1", 17: "M2_SDIO_D2", 19: "M2_SDIO_D3",
         21: "M2_WL_WAKE_N", 23: "M2_WL_EN", 56: "M2_PD_N", 58: "M2_I2C_SDA", 60: "M2_I2C_SCL",
         54: "M2_BT_EN", 20: "M2_BT_WAKE_N", 22: "M2_BT_CARD_TXD", 32: "M2_BT_CARD_RXD", 34: "M2_BT_CARD_RTS_N",
         36: "M2_BT_CARD_CTS_N", 50: "M2_SUSCLK", 2: "+3V3_M2", 4: "+3V3_M2", 72: "+3V3_M2", 74: "+3V3_M2", "MP": "GND"}
_pins.update({n: "GND" for n in _GND})
_pins.update({n: NC for n in list(_OPEN) + list(_UNUSED)})
add("J1601", _SOCKET, "M.2 Key E", "vcu:M2_KeyE_APCI0108-P001A", _pins, B,
    mpn="APCI0108-P001A", mfr="Lian Xin", lcsc="C7498141",
    spec="M.2 socket, Key E, 0.5 mm pitch, 67 contacts, height class 4.2 mm: the card has parts 1.5 mm high on both "
         "sides and its underside sits 2.4 mm above the board. 0.5 A per contact, 55 mohm, 25 insertions. Second "
         "source Foxconn AS0BC21-S40BE-7H (C410527), same land pattern. Footprint: KiCad's TE_M.2_E_2x38-1MP_P0.5mm "
         "with the locating hole at the pin 75 end made 1.6 mm. Nothing higher than 0.9 mm under the card; the last "
         "14 mm of the card (the antenna) overhang the board edge or lie over an area with no copper")

# --------------------------------------------------------------------------- Wi-Fi: SDIO and control
R("R1601", "0", "M2_SDIO_CLK", "M2_SDIO_CLK_R", B,
  spec="1%, 0402 (link at the SOM connector, as on NXP's base board. Place for 22 to 33 ohm if the clock overshoots)")
for i, name in enumerate(["CMD", "D0", "D1", "D2", "D3"]):
    R(f"R160{2 + i}", "47k", f"M2_SDIO_{name}", "+1V8", B,
      spec="1%, 0402 (the card asks the host for 10 to 100 kohm on the command and data lines. 47 kohm keeps the "
           "line 0.30 V above the input threshold with 5 uA of leakage; 100 kohm would leave 0.04 V)")
R("R1607", "10k", "M2_WL_WAKE_N", "+1V8", B,
  spec="1%, 0402 (pull-up of the card's open-drain wake output, 1.8 V: the value the card's data sheet names)")
R("R1608", "100k", "M2_WL_EN", "GND", B,
  spec="1%, 0402 (Wi-Fi stays off until software drives the line high. The pin is a 1.8 V input: the line comes "
       "from a 1.8 V pad, CCM_CLKO3)")
R("R1609", "100k", "M2_PD_N", "GND", B,
  spec="1%, 0402 (holds the card's power-down input low while its supply comes up: the card needs it low for 1 ms "
       "after the supply is at its level. The pin is a 3.3 V input)")
TPT("TP1601", "M2_WL_EN", B)
TPT("TP1602", "M2_PD_N", B)

# The card's I/O expander (PCAL6408A, address 0x20) on I2C1 at 1.8 V. The pull-ups (4.7 kohm to +1V8) are on the SOM.
R("R1610", "0", "I2C1_SDA_1V8", "M2_I2C_SDA", B,
  spec="1%, 0402 (link: remove both if the card, while its supply is off, loads the bus that the amplifier and "
       "the clock share)")
R("R1611", "0", "I2C1_SCL_1V8", "M2_I2C_SCL", B, spec="1%, 0402 (link, see R1610)")
TPT("TP1603", "I2C1_SDA_1V8", B)
TPT("TP1604", "M2_I2C_SDA", B)
TPT("TP1605", "I2C1_SCL_1V8", B)
TPT("TP1606", "M2_I2C_SCL", B)

group(B, "16.1  M.2 Key E socket: SDIO on uSDHC3 at 1.8 V, control lines, I2C links",
      ["J1601", "R1601", "R1602", "R1603", "R1604", "R1605", "R1606", "R1607", "R1608", "TP1601", "R1609", "TP1602",
       "R1610", "TP1603", "TP1604", "R1611", "TP1605", "TP1606"],
      note=["The card's expander (I2C1 at 1.8 V) answers only after software enables the PMIC's I2C level translator (CONFIG2, I2C_LT_EN; off after reset).",
            "SDIO pull-ups 47 kohm to +1V8 (card: 10 to 100 kohm): 1.56 V high with 5 uA leakage, threshold 1.26 V. "
            "Wake: 10 kohm, 0.18 mA. They feed 0.37 mA into a card without supply.",
            "Power-up, by software: M2_3V3_EN high; the supply rises in 5.5 ms (card: 0.04 to 100 ms); 20 ms later "
            "M2_PD_N high (card: low for 1 ms after the supply is up); then M2_WL_EN high.",
            "Pull-downs 100 kohm: at most 0.5 V with 5 uA of pad leakage. Pin 56 is a 3.3 V input, pins 21 and 23 are "
            "1.8 V. Pins with a cross are not used; the others on the right are open on the card."])

# --------------------------------------------------------------------------- Bluetooth option, not fitted
R("R1612", "100k", "M2_BT_EN", "GND", B,
  spec="1%, 0402 (Bluetooth stays off: no pad of the SOM is given to this pin. To try Bluetooth, wire the test "
       "pad to +3V3; the pin is a 3.3 V input)")
TPT("TP1607", "M2_BT_EN", B)
R("R1613", "10k", "M2_BT_WAKE_N", "+3V3", B, dnp=True,
  spec="1%, 0402 (not fitted. Pull-up of the card's Bluetooth wake output, 3.3 V open drain; the line goes to a "
       "test pad only)")
TPT("TP1608", "M2_BT_WAKE_N", B)
# Names from the processor: TXD and RTS_N leave the processor, RXD and CTS_N enter it. Card pin 22 sends, 32 receives,
# 34 is the card's RTS output, 36 its CTS input.
_UART = [("R1614", "M2_BT_CARD_TXD", "M2_BT_RXD", "card pin 22 sends to the processor's receive pad"),
         ("R1615", "M2_BT_TXD", "M2_BT_CARD_RXD", "the processor's transmit pad to card pin 32"),
         ("R1616", "M2_BT_CARD_RTS_N", "M2_BT_CTS_N", "card pin 34, its RTS output, to the processor's CTS pad"),
         ("R1617", "M2_BT_RTS_N", "M2_BT_CARD_CTS_N", "the processor's RTS pad to card pin 36, its CTS input")]
_tp = 9
_bt = ["R1612", "TP1607", "R1613", "TP1608"]
for ref, a, b, what in _UART:
    R(ref, "0", a, b, B, dnp=True,
      spec=f"1%, 0402 (not fitted. Bluetooth UART link, 1.8 V on both sides: {what})")
    TPT(f"TP16{_tp:02d}", a, B)
    TPT(f"TP16{_tp + 1:02d}", b, B)
    _bt += [ref, f"TP16{_tp:02d}", f"TP16{_tp + 1:02d}"]
    _tp += 2
TPT("TP1617", "M2_SUSCLK", B)
_bt.append("TP1617")
group(B, "16.2  Bluetooth option, not fitted: enable, wake, UART links at 1.8 V, slow-clock pad", _bt,
      note=["The card's UART pins and the processor's pads for them (JTAG pads, sheet 14) are both 1.8 V: links, no buffer. "
            "A buffer could not isolate the unpowered card: its 1.8 V is not on the socket.",
            "M2_BT_EN has no SOM pad: 100 kohm to GND keeps Bluetooth off. Pin 50 (slow clock) is not used by card "
            "revision A3: pad only."])

# --------------------------------------------------------------------------- supply and standoff
C("C1601", "10u", "+3V3_M2", "GND", B, spec="at pins 2 and 4")
C("C1602", "100n", "+3V3_M2", "GND", B, spec="at pins 2 and 4")
C("C1603", "10u", "+3V3_M2", "GND", B, spec="at pins 72 and 74")
C("C1604", "100n", "+3V3_M2", "GND", B, spec="at pins 72 and 74")
C("C1605", "22u", "+3V3_M2", "GND", B, fp=C1206,
  spec="bulk at the socket for the card's 1.05 A peak: with it the rail holds 3.15 V at the card from the lowest "
       "set point of the converter with a third to spare")
TPT("TP1618", "+3V3_M2", B)
add("H1601", "Mechanical:MountingHole_Pad", "M.2 M2x2.5", "vcu:Standoff_SMTSO2025CTJ", {1: "GND"}, B,
    mpn="SMTSO2025CTJ", mfr="Sinhoo", lcsc="C2916321",
    spec="Reflow standoff M2 x 2.5 mm, brass, tin plated: body 5.56 mm, pilot 3.60 x 1.53 mm in a plated hole. On "
         "the socket's centre line, 28.25 mm from the line through its two locating holes. It is the card's ground "
         "connection: M2 screw with a head of 5 mm or more. Same land pattern as the SOM's standoffs")
group(B, "16.3  Card supply +3V3_M2 at the socket, card standoff",
      ["C1601", "C1602", "C1603", "C1604", "C1605", "TP1618", "H1601"],
      note=["Card: 3.15 to 3.46 V, 1.05 A peak. Four supply contacts of 0.5 A; 20 mV lost in the contacts at the peak.",
            "The converter (sheet 2) gives 3.25 to 3.41 V. A 1.05 A step may then dip 80 mV: 65 uF effective needed, "
            "87 uF there (66 uF at the converter, 42 uF here, less 20 %)."])
