#!/usr/bin/env python3
"""Sheet 11, VTX: the numbers behind the values. Run with python3; it only prints.

Sources of the limits (files in refs/datasheets of the working folder):
  fuse       Littelfuse 451/453 series, revised 2010-07-13, p. 1 to 2
  ESD diode  Nexperia PESDxL2BT series rev. 02, p. 1 to 3
  connector  Molex PS-43650-001, p. 6 to 7
  processor  i.MX 93 data sheet IMX93IEC rev. 8, p. 16 (pin voltage and ESD rating)
The VTX itself (Eachine Sphere Link) has no datasheet here: 7 to 26 V from a retailer's listing, and the bench
test ran it from a supply set to 15 V and 1.5 A.
"""

print("== 1. Fuse F1101, 0451003.MRL: 3 A, very fast acting, +12V_PROT -> +12V_VTX")
R_F, I2T_F, I_F = 0.0227, 1.650, 3.0          # cold resistance (ohm), melting I2t (A2s), rating (A)
P_VTX = 15.0 * 1.5                            # upper bound: the bench supply's setting
for v in (9.0, 10.5, 12.0, 16.0):
    i = P_VTX / v                             # a switching load: constant power
    print(f"  {v:4.1f} V: at most {i:.2f} A = {100 * i / I_F:.0f} % of the rating; drop {1e3 * i * R_F:.0f} mV")
print(f"  at 3 A: drop {1e3 * 3 * R_F:.0f} mV, {9 * R_F:.2f} W (cold resistance); carries 100 % for 4 h, opens at 200 % within 5 s")
print(f"  behind the 7 A input fuse (melting I2t 10.32 A2s): {10.32 / I2T_F:.1f} x the I2t of this one, so this one opens first")
# plugging the VTX into a live board charges its input capacitor through this fuse: I2t = C x V^2 / (2 x R)
for c in (47e-6, 100e-6, 470e-6):
    for r in (0.1, 0.3):
        i2t = c * 16.0 ** 2 / (2 * r)
        print(f"  hot plug at 16 V, {1e6 * c:.0f} uF in the VTX, {1e3 * r:.0f} mohm of fuse, cable and ESR: "
              f"I2t {i2t:.3f} A2s = {100 * i2t / I2T_F:.0f} % of the melting I2t")
print("  J_VTX carries the 3 A on one circuit: Molex allows 5.5 A with 20 AWG wire when six circuits are loaded")

print("== 2. LED D1101 on +12V_VTX through R1101 4.7 k (green, about 3 V: listing, no datasheet)")
for v in (9.0, 12.0, 16.0):
    i = (v - 3.0) / 4.7e3
    print(f"  {v:4.1f} V: {1e3 * i:.1f} mA, {1e3 * i * i * 4.7e3:.0f} mW in R1101")

print("== 3. UART lines: 100 ohm in series (R1102, R1103), PESD5V0L2BT at the connector")
R_S, C_D, C_CABLE = 100.0, 75e-12, 100e-12    # series resistor, diode capacitance, 1 m of cable (assumed)
tau = R_S * (C_D + C_CABLE)
print(f"  edge: {R_S:.0f} ohm x ({1e12 * C_D:.0f} pF + {1e12 * C_CABLE:.0f} pF) = {1e9 * tau:.1f} ns; "
      f"one bit at 921600 baud is {1e9 / 921600:.0f} ns, so the edge takes {100 * 2.2 * tau * 921600:.0f} % of it")
print(f"  diode: 5 V stand-off (the lines are 3.3 V), clamp 26 V at its 13 A surge rating, 30 kV contact discharge")
print(f"  current into the SOM pad while the diode clamps: (26 V - 3.6 V) / {R_S:.0f} ohm = {(26 - 3.6) / R_S * 1e3:.0f} mA "
      f"for the length of the discharge (tens of ns); the pad's own rating is 1 kV human body model")
print(f"  a VTX that drives 5 V on its TX line would put (5 - 3.6) / {R_S:.0f} ohm = {(5 - 3.6) / R_S * 1e3:.0f} mA "
      f"into the pad's clamp: the level must be 3.3 V")
print(f"  R1104 100 k from VTX_RX to +3V3: {3.3 / 100e3 * 1e6:.0f} uA; holds the receive line at idle with no VTX plugged in")
