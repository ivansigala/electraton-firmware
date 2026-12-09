"""Sheet 15: the microSD socket on uSDHC2 and the real-time clock on I2C1.

microSD: the six card lines pass 0 ohm links at the SOM connector (places for series resistors) and two protection
arrays at the socket. The card supply +3V3_SD is switched on the SOM. The card-detect switch closes to ground with a
card in; its pull-up goes to NVCC_SD2, the supply of the SoC pad, which drops to 1.8 V in the fast modes. The lines
have no pull-up on this board: the SoC's own pad pull-ups (12 to 72 kohm) are inside the 10 to 100 kohm the card
interface asks for, as on NXP's base board.

Clock: RV-3028-C7 with its crystal inside, on I2C1 (3.3 V, pull-ups on the SOM), address 0x52. Its supply is
filtered because the chip limits how fast its supply may rise and fall. A CR1220 cell keeps the time; the interrupt
is open drain and goes to a 1.8 V pad.

Values: calc/b15_storage_clock.py. Part research: docs/parts.md sections 9 and 10.
"""
from kit import C1206, NC, C, R, TPT, add, block, flag, group, symbol

B = block(15, "Storage and clock: microSD socket on uSDHC2 with protection, real-time clock with backup cell")

# --------------------------------------------------------------------------- microSD
_LINES = ["DATA2", "DATA3", "CMD", "CLK", "DATA0", "DATA1"]      # in the order of the socket's contacts 1, 2, 3, 5, 7, 8
for i, name in enumerate(_LINES, 1):
    clk = name == "CLK"
    R(f"R150{i}", "0", f"SD2_{name}", f"SD2_{name}_R", B,
      spec="1%, 0402 (link at the SOM connector, as on NXP's base board. "
           + ("Place for 22 ohm if the clock overshoots on the first board)" if clk else
              "Place for a series resistor)"))

add("J1501", "Connector:Micro_SD_Card_Det_Hirose_DM3AT", "microSD", "Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5",
    {1: "SD2_DATA2_R", 2: "SD2_DATA3_R", 3: "SD2_CMD_R", 4: "+3V3_SD", 5: "SD2_CLK_R", 6: "GND", 7: "SD2_DATA0_R",
     8: "SD2_DATA1_R", 9: "SD2_CD_N", 10: "GND", "SH": "GND"}, B,
    mpn="DM3AT-SF-PEJM5", mfr="Hirose", lcsc="C114218",
    spec="microSD socket, push-push, top mount, 0.5 A per contact, 10 000 insertions, -25 to +85 C. Pads 9 and 10 are "
         "the card-detect switch: open without a card, closed with one. Pad 10 and the cover are on GND, so "
         "SD2_CD_N reads low with a card in. Keep top-layer tracks and vias out of the three areas the land pattern "
         "marks under the body")
C("C1501", "10u", "+3V3_SD", "GND", B, spec="at pad 4 of the socket. No more than this: the SOM's switch gives 400 mA")
C("C1502", "100n", "+3V3_SD", "GND", B, spec="at pad 4 of the socket")
TPT("TP1501", "+3V3_SD", B)
R("R1507", "10k", "SD2_CD_N", "NVCC_SD2", B,
  spec="1%, 0402 (card-detect pull-up to the supply of the SoC pad, 1.8 or 3.3 V. 0.33 mA with a card in)")
TPT("TP1502", "NVCC_SD2", B)

_ESD = dict(mpn="TPD4E05U06DQAR", mfr="Texas Instruments", lcsc="C138714")
_ESD_SPEC = ("Four-line protection array, 0.5 pF per line, working voltage 5.5 V, breakdown 6.5 V min, leakage 10 nA "
             "max, IEC 61000-4-2 12 kV contact. Flow-through: pads 10, 9, 7, 6 have no internal connection and carry "
             "the net of the pad opposite (1, 2, 4, 5), so each track crosses the package in a straight line. ")
add("U1501", "Power_Protection:TPD4E05U06DQA", "TPD4E05U06", "Package_SON:USON-10_2.5x1.0mm_P0.5mm",
    {1: "SD2_DATA2_R", 10: "SD2_DATA2_R", 2: "SD2_DATA3_R", 9: "SD2_DATA3_R", 4: "SD2_CMD_R", 7: "SD2_CMD_R",
     5: "SD2_CLK_R", 6: "SD2_CLK_R", 3: "GND", 8: "GND"}, B,
    spec=_ESD_SPEC + "At the socket, on contacts 1, 2, 3 and 5", **_ESD)
add("U1502", "Power_Protection:TPD4E05U06DQA", "TPD4E05U06", "Package_SON:USON-10_2.5x1.0mm_P0.5mm",
    {1: "SD2_DATA0_R", 10: "SD2_DATA0_R", 2: "SD2_DATA1_R", 9: "SD2_DATA1_R", 4: "SD2_CD_N", 7: "SD2_CD_N",
     5: NC, 6: NC, 3: "GND", 8: "GND"}, B,
    spec=_ESD_SPEC + "At the socket, on contacts 7, 8 and 9 (card detect); one line is spare", **_ESD)

group(B, "15.1  microSD socket on uSDHC2: links at the SOM, card supply, card detect",
      ["J1501", "R1501", "R1502", "R1503", "R1504", "R1505", "R1506", "C1501", "C1502", "TP1501", "R1507", "TP1502"],
      note=["Card lines: 0 ohm at the SOM connector, 50 ohm tracks, no pull-up here (SoC pad pull-ups 12 to 72 kohm; the card "
            "interface asks for 10 to 100 kohm).",
            "Card detect: switch to GND, 10 kohm to NVCC_SD2 (1.8 or 3.3 V with the card's signalling): 0.33 mA closed, "
            "50 mV lost to 5 uA of pad leakage when open.",
            "+3V3_SD is switched on the SOM, 400 mA limit: 10 uF + 100 nF only (charging stays under 400 mA for any rise "
            "slower than 83 us)."])
group(B, "15.2  Protection arrays at the socket (flow-through)", ["U1501", "U1502"],
      note=["0.5 pF per line. A track of 80 mm and the array add about 10 pF to a line; host and tracks may have 30 pF.",
            "Arrays follow the order of the socket's contacts: U1501 on 1, 2, 3, 5 and U1502 on 7, 8, 9."])

# --------------------------------------------------------------------------- real-time clock
# KiCad's own symbol Timer_RTC:RV-3028-C7 has the same pin numbers. It is redrawn here only because the reference
# text collides with the number of pin 7 when the drawing code places that symbol.
_RTC = symbol("RV-3028-C7", "U", "Package_SON:MicroCrystal_C7_SON-8_1.5x3.2mm_P0.9mm", "",
              "Real-time clock module with crystal and backup switch, I2C",
              left=[("3", "SCL", "input"), ("4", "SDA", "bidirectional"), ("8", "EVI", "input")],
              right=[("2", "~{INT}", "open_collector"), ("1", "CLKOUT", "output")],
              top=[("7", "VDD", "power_in"), ("6", "VBACKUP", "power_in")], bottom=[("5", "VSS", "power_in")])
add("U1503", _RTC, "RV-3028-C7", "Package_SON:MicroCrystal_C7_SON-8_1.5x3.2mm_P0.9mm",
    {1: "RTC_CLKOUT", 2: "RTC_INT_N", 3: "I2C1_SCL", 4: "I2C1_SDA", 5: "GND", 6: "RTC_VBAT", 7: "RTC_VDD",
     8: "RTC_EVI"}, B,
    mpn="RV-3028-C7 32.768kHz 1ppm TA QC", mfr="Micro Crystal", lcsc="C3019759",
    spec="Real-time clock with the crystal inside and a backup switch. I2C address 0x52, up to 400 kHz above 2.0 V. "
         "45 nA timekeeping; 115 nA typ, 180 nA max at 25 C from the cell. Supply slew rate limits: 2.5 V/ms "
         "rising, 2.2 V/ms falling. Inputs at most VDD + 0.3 V. As delivered the backup switch is off: software "
         "sets the level switching mode (2.0 V) once and stores it in the chip. Pin 1 gives 32.768 kHz from the "
         "first power-up until software turns it off")
R("R1511", "220", "+3V3", "RTC_VDD", B,
  spec="1%, 0402 (with C1511 it limits the slew rate of the clock's supply to 0.7 V/ms; drops 9 mV at the 40 uA "
       "of an I2C transfer)")
C("C1511", "22u", "RTC_VDD", "GND", B, fp=C1206,
  spec="slew-rate limiter with R1511: 4.8 ms. 22 uF and not 10 uF keeps a factor of two to the limit with the "
       "capacitor at -30 %")
C("C1512", "100n", "RTC_VDD", "GND", B, spec="at pin 7")
TPT("TP1511", "RTC_VDD", B)
flag("RTC_VDD")
R("R1512", "1k", "RTC_CELL", "RTC_VBAT", B,
  spec="1%, 0402 (the manual asks for 100 to 1000 ohm in series with a primary cell: a solder bridge between the "
       "supply pins then draws 3 mA at most. Drops 0.2 mV at the backup current)")
C("C1513", "100n", "RTC_VBAT", "GND", B, spec="at pin 6")
flag("RTC_VBAT")
add("BT1501", "Device:Battery_Cell", "CR1220", "vcu:BatteryHolder_MYOUNG_BS-12-B3AA003", {1: "RTC_CELL", 2: "GND"}, B,
    mpn="BS-12-B3AA003", mfr="MYOUNG", lcsc="C964723",
    spec="Holder for a CR1220 lithium cell, 3 V (the cell is bought separately and put in by hand). Pad 1 = plus = "
         "the side clip, the right pad in the drawing's top view; pad 2 = minus, the left pad. Contact 30 mohm, "
         "-25 to +85 C. With 35 mAh the cell covers the clock for more than ten years of power-off time")
TPT("TP1512", "RTC_CELL", B)
R("R1513", "10k", "RTC_EVI", "GND", B, spec="1%, 0402 (the event input is not used and must not float)")
R("R1514", "10k", "RTC_INT_N", "+1V8", B,
  spec="1%, 0402 (pull-up of the open-drain interrupt to the supply of its SoC pad, CCM_CLKO4: 0.18 mA when low)")
TPT("TP1513", "RTC_CLKOUT", B)
TPT("TP1514", "I2C1_SCL", B)        # a place to probe I2C1, which also carries the amplifier's control port
TPT("TP1515", "I2C1_SDA", B)

group(B, "15.3  Clock supply: slew-rate limiter, backup cell",
      ["R1511", "C1511", "C1512", "TP1511", "BT1501", "TP1512", "R1512", "C1513"], nodes={"+3V3", "RTC_VDD"},
      note=["Limits of the chip: 2.5 V/ms rising, 2.2 V/ms falling. 220 ohm x 22 uF = 4.8 ms: 0.68 V/ms, 0.97 V/ms "
            "with the capacitor at -30 %.",
            "Backup: 115 nA typ, 180 nA max at 25 C. CR1220, 35 mAh: 35 years at 115 nA, 12 years at 330 nA; the "
            "cell's shelf life ends it first.",
            "1 kohm in series with the cell (manual: 100 to 1000 ohm): 3 mA into a short, 0.2 mV lost in normal use."])
group(B, "15.4  Real-time clock RV-3028-C7 on I2C1, address 0x52",
      ["U1503", "TP1514", "TP1515", "R1513", "R1514", "TP1513"],
      note=["I2C1 is 3.3 V with 4.7 kohm pull-ups on the SOM. The interrupt is open drain: 10 kohm to +1V8, 0.18 mA, "
            "24 mV when low.",
            "CLKOUT gives 32.768 kHz at 3.3 V after power-up; nothing uses it (test pad). Software turns it off."])
