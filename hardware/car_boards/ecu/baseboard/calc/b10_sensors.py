#!/usr/bin/env python3
"""Sheet 10, sensors: the calculations behind the values around the IMU, the barometer, the magnetometer and the
connector of the GNSS module.

Run with plain python3. Every figure printed here is quoted in the sheet's group notes or in the part texts.
Sources: ICM-42688-P DS-000347 rev. 1.2, BMP581 DS004-13, BMM350 DS002-29 and its mounting instructions HS000-08,
XC6206 ETR0305_004b, MAX-M10S data sheet UBX-20035208 R08 and integration manual UBX-20053088 R05, the i.MX 93 data
sheet (pad pulls and thresholds). Capacitances of pads and tracks are estimates and are marked so.
"""
from math import pi

print("Sheet 10: sensors")

V33_MIN, V33, V33_MAX = 3.135, 3.3, 3.465      # the SOM's 3.3 V rail, taken as +/- 5 %
RPD_MIN, RPD_MAX = 24e3, 87e3                  # i.MX 93 pad pull-down at 3.3 V (pads are inputs with pull-down in reset)

# ---------------------------------------------------------------- I2C pull-ups (barometer bus, magnetometer bus)
RPU = 2200.0
print("\nI2C pull-ups, 2.2 k to +3V3 on BARO_SCL, BARO_SDA, MAG_SCL, MAG_SDA (the SOM has none on these pads)")
# sink current when a line is low: I = VDD / R
i_low = V33_MAX / RPU
print(f"  sink current with a line low: VDD / R = {i_low * 1e3:.2f} mA at {V33_MAX} V; the bus standard allows 3 mA, "
      "the BMM350 specifies its low level up to 2 mA")
# smallest resistor for 3 mA at 0.4 V, and for the BMM350's 2 mA at 0.23 VDDIO
print(f"  smallest value: (VDD - 0.4 V) / 3 mA = {(V33_MAX - 0.4) / 3e-3:.0f} ohm; for 2 mA at 0.23 VDD: "
      f"{(V33_MAX - 0.23 * V33_MAX) / 2e-3:.0f} ohm")
# bus capacitance, estimated: no figure for the SOM's part is published
parts = [("SoC pad (estimate)", 5), ("tracks and connector on the SOM (estimate)", 10),
         ("100 mm of track on this board at 1 pF/cm (estimate)", 10), ("sensor pin (estimate)", 5),
         ("test pad and two resistor pads", 3)]
cb = sum(c for _, c in parts)
for name, c in parts:
    print(f"    {name:52s} {c:3d} pF")
print(f"    estimated bus capacitance                            {cb:3d} pF; 50 pF is used as the design figure")
# rise time from 30 % to 70 %: t = 0.8473 R C
for c in (cb, 50, 100):
    print(f"  rise time 0.8473 R C with {c:3d} pF = {0.8473 * RPU * c * 1e-12 * 1e9:4.0f} ns")
for name, limit in (("100 kHz", 1000e-9), ("400 kHz", 300e-9), ("1 MHz", 120e-9)):
    print(f"  {name:8s} allows {limit * 1e9:4.0f} ns: bus capacitance up to {limit / (0.8473 * RPU) * 1e12:.0f} pF")
print("  the firmware runs these buses at 100 or 400 kHz: margin of a factor 3 at 400 kHz with 50 pF")
v_reset = V33 * RPD_MIN / (RPD_MIN + RPU)
print(f"  while the SOM is in reset its pads pull down with 24 to 87 k: the lines stay at {v_reset:.2f} V or more (high)")

# ---------------------------------------------------------------- IMU supply filter
R_IMU, C_IMU = 10.0, 2.2e-6 + 100e-9
I_IMU = 0.88e-3                                # A, gyroscope and accelerometer in low-noise mode (p. 13)
fc = 1 / (2 * pi * R_IMU * C_IMU)
print("\nIMU supply filter: 10 ohm from +3V3 into 2.2 uF + 100 nF at VDD (the capacitors are the datasheet's, table 10)")
print(f"  corner 1 / (2 pi R C) = {fc / 1e3:.1f} kHz; time constant {R_IMU * C_IMU * 1e6:.0f} us")
for f in (100e3, 384e3, 1e6):
    print(f"  ripple at {f / 1e3:4.0f} kHz is reduced {f / fc:4.0f} times; the datasheet's 10 mV peak-to-peak at VDD allows "
          f"{10 * f / fc:5.0f} mV on +3V3 there")
print(f"  drop at {I_IMU * 1e3:.2f} mA: {I_IMU * R_IMU * 1e3:.1f} mV")
print(f"  a step on +3V3 reaches VDD in 2.2 R C = {2.2 * R_IMU * C_IMU * 1e6:.0f} us (10 to 90 %): never faster than the "
      "10 us the datasheet sets as the shortest ramp; the longest allowed is 3 ms")
print("  VDDIO stays directly on +3V3 with 10 nF: the SPI levels are those of the SOM's pads")

# ---------------------------------------------------------------- SPI lines
print("\nIMU SPI lines")
print(f"  33 ohm at the source of SCK, MOSI (at the SOM) and MISO (at the sensor): with 15 pF, {33 * 15e-12 * 1e9:.1f} ns; "
      f"one period at the part's 24 MHz limit is {1e9 / 24e6:.0f} ns")

# ---------------------------------------------------------------- magnetometer: 1.8 V regulator
VOUT_MIN, VOUT, VOUT_MAX = 1.764, 1.8, 1.836   # XC6206P182, 2 % type (chart E-1)
I_NORM, I_AVG_MAX, I_PEAK = 0.35e-3, 0.75e-3, 20e-3   # BMM350: low-noise mode at 100 Hz; mounting instructions p. 16
print("\nMagnetometer supply +1V8_MAG: XC6206P182MR-G from +3V3")
print(f"  output {VOUT_MIN} to {VOUT_MAX} V; the BMM350 wants 1.72 to 1.98 V and breaks above 2.0 V")
print(f"  dissipation (Vin - Vout) I: normal {(V33 - VOUT) * I_NORM * 1e3:.2f} mW at {I_NORM * 1e3:.2f} mA; "
      f"worst average {(V33_MAX - VOUT_MIN) * I_AVG_MAX * 1e3:.2f} mW at {I_AVG_MAX * 1e3:.2f} mA; "
      f"during the {I_PEAK * 1e3:.0f} mA peaks (under 10 ms) {(V33_MAX - VOUT_MIN) * I_PEAK * 1e3:.0f} mW; limit 250 mW")
print(f"  load: {I_PEAK * 1e3:.0f} mA peak against 80 mA guaranteed (chart E-2, 1.8 V type)")
print(f"  headroom {V33_MIN - VOUT_MAX:.2f} V at the lowest +3V3; dropout at 30 mA is 0.39 V at most (chart E-4)")
print("  1 uF ceramic at the input and at the output; 100 nF at the sensor's VDD and VDDIO; 2.2 uF at CRST")
print(f"  VDDIO is +3V3 (allowed range 1.72 to 3.6 V, which is also the absolute maximum): {3.6 - V33_MAX:.3f} V "
      f"of margin at +5 %. The bus is at 3.3 V on both sides, so there is no level shifter")
print(f"  logic thresholds 0.3 and 0.7 VDDIO = {0.3 * V33:.2f} and {0.7 * V33:.2f} V; a low on the bus is under 0.4 V")

# ---------------------------------------------------------------- barometer
print("\nBarometer BMP581")
print("  SDO to ground through a 0 ohm link = address 0x46 (the link to +3V3, not fitted, gives 0x47); CSB to +3V3 = I2C")
print(f"  INT to a test pad with 100 k to ground: {V33 / 100e3 * 1e6:.0f} uA when the output is high")
print("  supply 260 uA at the peak; ramp between 0.01 and 10 ms (a faster rail would need 10 ohm in series)")

# ---------------------------------------------------------------- GNSS module connector
print("\nGNSS and compass module on J_GPS (Pixhawk GPS port, JST GH 10)")
V5 = 5.15                                      # V, +5V (the SOM's 5.15 V behind the load switch)
print(f"  supply: +5V = {V5} V through a 1 A fuse (0.075 ohm): {V5 - 0.2 * 0.075:.2f} V at 0.2 A; the module takes 4.7 to 5.2 V, under 0.2 A")
print(f"  3.3 V pin through 220 ohm (feeds the module's switch LED only): a short on the cable draws {V33 / 220 * 1e3:.0f} mA, "
      f"{V33 ** 2 / 220 * 1e3:.0f} mW in an 0402 rated 62 mW")
# RXD while the SOM is in reset: pad pull-down (24 k at the strongest) against the 4.7 k on this board
v = V33 * RPD_MIN / (RPD_MIN + 4.7e3)
print(f"  module RXD while the SOM is in reset, 4.7 k to +3V3: {v:.2f} V (a u-blox input is high above 0.68 x 3.3 = {0.68 * V33:.2f} V)")
print("  33 ohm in each of the four signal lines and a 0.42 pF protection diode on the cable side of it")
print("  I2C: receiver 0x42 and compass IST8310 0x0E on the barometer's bus (0x46), one pair of 2.2 k pull-ups")

# ---------------------------------------------------------------- load on +3V3
loads = [("IMU", 0.88), ("barometer, peak", 0.26), ("magnetometer through its regulator, average", 0.75),
         ("GNSS module's 3.3 V pin (switch LED)", 5.0),
         ("four I2C pull-ups, one line low a quarter of the time", 4 * 1.5 * 0.25)]
print("\nLoad of this sheet on +3V3")
for name, ma in loads:
    print(f"  {name:58s} {ma:5.2f} mA")
print(f"  sum                                                        {sum(m for _, m in loads):5.1f} mA "
      "(peaks: 20 mA magnetometer, 15 mA into a shorted 3.3 V pin of the GNSS connector)")
