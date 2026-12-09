"""Sheet 5, chassis CAN: the calculated values. Run: python3 calc/b05_chassis_can.py

Limits are from NXP's TJA1051 data sheet rev. 9 (Table 1, Table 7, Table 8) and onsemi's NUP2105L sheet rev. 5.
Each value has its formula in the comment above it.
"""
from math import pi

BITRATE = 500e3
V3 = (3.135, 3.3, 3.465)             # +3V3 from the SOM, +-5 %


def p(text, value, unit):
    print(f"{text:<66}{value:>10} {unit}")


print("Supply rail +5V at the transceiver")
# main buck: 1.006 V x (1 + 100k / 24.3k), reference 0.987 to 1.017 V, resistors 1 %
lo = 0.987 * (1 + 99e3 / 24.543e3)
no = 1.006 * (1 + 100e3 / 24.3e3)
hi = 1.017 * (1 + 101e3 / 24.057e3)
p("+5V2_SOM min / nominal / max", f"{lo:.2f}/{no:.2f}/{hi:.2f}", "V")
# load switch TPS22965: 25 mohm at most, hot. Current through it: this transceiver 70 mA, the isolated module 0.16 A
# (sheet 6), a display backlight if one is linked to +5V (1 A allowed for here).
drop = 0.025 * (0.07 + 0.16 + 1.0)
p("drop in the load switch at 1.23 A, max", round(drop * 1e3), "mV")
p("+5V min / max", f"{lo - drop:.2f}/{hi:.2f}", "V")
# TJA1051: VCC 4.5 to 5.5 V
p("margin over the 4.5 V minimum", round(lo - drop - 4.5, 2), "V")
p("margin under the 5.5 V maximum", round(5.5 - hi, 2), "V")
p("current from +5V, recessive typ / max", "5 / 10", "mA")
p("current from +5V, dominant typ / max", "50 / 70", "mA")
p("current from +3V3 (VIO), max", 0.5, "mA")

print("\nLogic side")
# thresholds follow VIO: high above 0.7 x VIO, low below 0.3 x VIO; the SOM pad drives 0.8 x and 0.2 x its supply
p("input high threshold at +3V3 max, 0.7 x VIO", round(0.7 * V3[2], 2), "V")
p("SOM output high at +3V3 max, 0.8 x supply", round(0.8 * V3[2], 2), "V")
# S: pull-down inside, 10 uA at most when high. With R504 (10 k) fitted in place of R503: drop = 10 uA x 10 k
p("drop in R504 when it holds S high", round(10e-6 * 10e3, 2), "V")
p("S level then, at +3V3 min (threshold 0.7 x VIO = 2.19 V)", round(V3[0] - 0.1, 2), "V")
# TXD: pull-up inside, 260 uA at most when driven low; drop in R501 = 260 uA x 33 ohm
p("drop in R501 when the SOM drives TXD low", round(260e-6 * 33 * 1e3, 1), "mV")
p("bit time at 500 kbit/s", round(1e9 / BITRATE), "ns")
p("loop delay TXD to RXD, max", 250, "ns")
# dominant time-out 0.3 ms min; the data sheet states the lowest bit rate that follows from it
p("lowest usable bit rate (data sheet, section 7.2.1)", 20, "kbit/s")

print("\nTermination (R507, R508, C503 behind JP501)")
R = 60.4
p("termination across the bus", round(2 * R, 1), "ohm")
p("bus load with 120 ohm at the far end", round(2 * R * 120 / (2 * R + 120), 1), "ohm")
# dominant differential voltage 1.5 to 3 V at 45 to 65 ohm. Each resistor sees half: P = (VOD / 2)^2 / R
p("power per resistor in a dominant bit, VOD = 3.0 V", round((3.0 / 2) ** 2 / R * 1e3, 1), "mW")
p("power per resistor, VOD = 5 V (no other termination)", round((5.0 / 2) ** 2 / R * 1e3), "mW")
p("rating of an 0805 resistor", 125, "mW")
C503 = 4.7e-9
p("common-mode corner 1 / (2 pi (R / 2) C503)", round(1 / (2 * pi * R / 2 * C503) / 1e6, 2), "MHz")

print("\nProtection and choke position")
# NUP2105L: working voltage 24 V, clamp 44 V max at 8 A. TJA1051: +-58 V. The board's supply range ends at 16 V.
p("working voltage over the highest supply voltage (16 V)", 24 - 16, "V")
p("clamp voltage at 8 A (8/20 us), max", 44, "V")
p("margin to the transceiver's 58 V", 58 - 44, "V")
# per line: diode 30 pF max, transceiver common-mode input 20 pF max
p("capacitance per bus line at this node, max", 30 + 20, "pF")
p("choke resistance in the loop if fitted", 2.0, "ohm")
