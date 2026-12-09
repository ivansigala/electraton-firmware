"""Sheet 4, traction CAN: the calculated values. Run: python3 calc/b04_traction_can.py

Limits are from the datasheets named in docs/parts.md of the earlier carrier (ISO1042: SLLSF09F; NUP2105L: rev. 5;
ACT45B: 2022-10-24). Each value has its formula in the comment above it.
"""
from math import pi

BITRATE = 500e3                      # bit/s, the motor controller's bus
V3 = (3.135, 3.3, 3.465)             # +3V3 from the SOM, +-5 %
VISO = (4.83, 5.0, 5.22)             # +5V_ISO over the tolerances of the module and of its input (calc/b06_pack_supply.py)


def p(text, value, unit):
    print(f"{text:<66}{value:>10} {unit}")


print("Supply (ISO1042, electrical characteristics)")
# logic side, VCC1: 2.4 mA typ, 3.5 mA max with TXD low; 2.1 mA max recessive
p("logic side from +3V3, maximum", 3.5, "mA")
# bus side, VCC2: recessive 2.8 typ / 4.1 max; dominant into 60 ohm 43 typ / 73.4 max
p("bus side from +5V_ISO, recessive typ / max", "2.8 / 4.1", "mA")
p("bus side from +5V_ISO, dominant typ / max", "43 / 73.4", "mA")
# A listening node sends one dominant bit per frame it hears (the acknowledge). A frame with 8 data bytes is about
# 111 bits, so the average at 100 % bus load is 4.1 + (73.4 - 4.1) / 111.
avg = 4.1 + (73.4 - 4.1) / 111
p("bus side, average while acknowledging at 100 % bus load, max", round(avg, 1), "mA")
# undervoltage lockout of the bus side: releases at 4.45 V at most. Margin = lowest +5V_ISO - 4.45
p("margin of +5V_ISO over the lockout release (4.45 V)", round(VISO[0] - 4.45, 2), "V")
# upper limit 5.5 V. Margin = 5.5 - highest +5V_ISO
p("margin of +5V_ISO under the 5.5 V limit", round(5.5 - VISO[2], 2), "V")

print("\nTransmit line")
# R403 pulls TXD to +3V3. Current the SOM pad sinks for a dominant bit = V3 / R403
R403 = 10e3
p("current in R403 when the SOM drives TXD low, max", round(V3[2] / R403 * 1e3, 2), "mA")
# with R402 out, TXD sits at +3V3 minus the pin's leakage (1 uA max) in R403: 10 mV. Threshold high = 0.7 x VCC1
p("TXD with R402 out: drop in R403 at 1 uA", round(1e-6 * R403 * 1e3, 1), "mV")
# R401 + R402 with the pin's 3 pF: time constant = 33 ohm x 3 pF
p("time constant of R401 with the pin capacitance (3 pF)", round(33 * 3e-12 * 1e9, 2), "ns")
# loop delay TXD to RXD 215 ns max, against the bit time 1 / BITRATE
p("bit time at 500 kbit/s", round(1e9 / BITRATE), "ns")
p("loop delay of the transceiver, max", 215, "ns")
# dominant time-out 1.2 ms min: 11 dominant bits in a row must fit, so bit rate >= 11 / 1.2 ms
p("lowest usable bit rate (dominant time-out 1.2 ms)", round(11 / 1.2e-3 / 1e3, 1), "kbit/s")

print("\nTermination (R407, R408, C405 behind JP401)")
R = 60.4
# across the bus: R407 + R408
p("termination across the bus", round(2 * R, 1), "ohm")
# with the 120 ohm at the other end of the bus: parallel
p("bus load with 120 ohm at the far end", round(2 * R * 120 / (2 * R + 120), 1), "ohm")
# dominant differential voltage 1.5 to 3.0 V into 50 to 65 ohm. Each resistor sees half: P = (VOD / 2)^2 / R
p("power per resistor in a dominant bit, VOD = 3.0 V", round((3.0 / 2) ** 2 / R * 1e3, 1), "mW")
# worst case, this node alone on the bus and the driver at its open-load limit of 5 V
p("power per resistor, VOD = 5 V (no other termination)", round((5.0 / 2) ** 2 / R * 1e3), "mW")
p("rating of an 0805 resistor", 125, "mW")
# common-mode corner of the split termination: the two halves in parallel with C405
C405 = 4.7e-9
p("common-mode corner 1 / (2 pi (R / 2) C405)", round(1 / (2 * pi * R / 2 * C405) / 1e6, 2), "MHz")

print("\nProtection and choke position")
# NUP2105L: working voltage 24 V, breakdown 26.2 V min, clamp 44 V max at 8 A. ISO1042 bus pins: +-70 V
p("clamp voltage at 8 A (8/20 us), max", 44, "V")
p("margin to the transceiver's 70 V", 70 - 44, "V")
# capacitance on each bus line at this node: diode 30 pF max + transceiver 30 pF max (bus pin to ground)
p("capacitance per bus line at this node, max", 30 + 30, "pF")
# choke, if fitted: 1.0 ohm per line, two lines in the loop; share of the 60 ohm bus load
p("choke resistance in the loop if fitted", 2.0, "ohm")
p("share of the bus load (60 ohm)", round(2.0 / 60.2 * 100, 1), "%")
# A bus wire shorted to pack plus (16 cells at 3.65 V) is above the diode pair's 24 V working voltage: it conducts.
p("pack voltage at the end of charge, 16 x 3.65 V", round(16 * 3.65, 1), "V")
print("  -> a bus wire on pack plus is outside what the diode pair stands; the transceiver alone would survive it (70 V)")
