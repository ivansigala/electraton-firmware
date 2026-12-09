#!/usr/bin/env python3
"""Sheet 1, power entry: the numbers behind the values. Run with python3; it only prints.

Sources of the limits (files in refs/datasheets of the working folder):
  fuse      Littelfuse 451/453 series, revised 2010-07-13, p. 1 to 2
  TVS       Littelfuse SMBJ series, p. 2
  MOSFET    AOD2610E rev. 2.0, p. 1 to 2
  ideal     LM74700-Q1, SNOSD17G, p. 5 to 7 and p. 17
  bulk      Panasonic FK series, p. 3 (EEEFK1V221P)
  ADC       i.MX 93 data sheet IMX93IEC rev. 8, p. 16 (Table 8), p. 22 (Table 11), p. 49 (Table 53)
  connector Molex PS-43650-001, p. 6 to 7
"""


def par(a, b):
    return a * b / (a + b)


print("== 1. Input current of the board, every rail at its design maximum")
VOUT, IOUT, EFF = 5.146, 5.0, 0.92            # main buck: sheet 2. Efficiency assumed, not read from a curve
P_AMP = 1.7 * 9.0                             # amplifier: 1.7 A at 9 V (parts research), taken as constant power
I_VTX = 3.0                                   # the VTX feed is fused at 3 A (sheet 11)
for vin in (9.0, 12.0, 16.0):
    i_buck = VOUT * IOUT / EFF / vin          # I = Pout / (efficiency x Vin)
    i_amp = P_AMP / vin
    tot = i_buck + i_amp + I_VTX
    print(f"  {vin:4.1f} V: buck {i_buck:.2f} A + amplifier {i_amp:.2f} A + VTX {I_VTX:.1f} A = {tot:.2f} A")
# what the loads can really take: the SOM 3 A (ten 0.3 A pins), the radio card 1.05 A peak at 3.33 V through a
# 90 % buck, 0.3 A on +5V; the VTX at the 22.5 W of the bench test (15 V, 1.5 A: the supply's setting, an upper bound)
i5 = 3.0 + 1.05 * 3.33 / 0.90 / VOUT + 0.3
for vin in (9.0, 12.0):
    real = VOUT * i5 / EFF / vin + P_AMP / vin + 22.5 / vin
    print(f"  {vin:4.1f} V, loads as they are known: {VOUT * i5 / EFF / vin:.2f} + {P_AMP / vin:.2f} + {22.5 / vin:.2f}"
          f" = {real:.2f} A  (5.15 V rail at {i5:.2f} A)")

print("== 2. Fuse F101, 0451007.MRL: 7 A, very fast acting")
R_F, I2T_F, I_F = 0.0090, 10.32, 7.0          # cold resistance (ohm), melting I2t (A2s), rating (A)
print("  carries 100 % for 4 h minimum, opens at 200 % within 5 s (25 C)")
for i in (6.0, 7.0, 7.8, 8.0):
    print(f"  {i:.1f} A = {100 * i / I_F:.0f} % of the rating; drop {1000 * i * R_F:.0f} mV, {i * i * R_F:.2f} W (cold resistance)")
# hot plug: the capacitors behind the ideal diode charge through its body diode. The energy lost in the series
# resistance equals the energy stored, so the pulse has I2t = C x V^2 / (2 x R)
C_BULK = 220e-6 + 2 * 220e-6 + 50e-6          # C103, the two at the amplifier (sheet 9, as rev A), ceramics
ESR = 0.16 / 3                                # three electrolytics of 0.16 ohm (100 kHz) in parallel
for v in (12.8, 16.0):
    for r_feed in (0.02, 0.05):
        i2t = C_BULK * v * v / (2 * (r_feed + ESR))
        print(f"  hot plug at {v} V, feed {1000 * r_feed:.0f} mohm + ESR {1000 * ESR:.0f} mohm: peak {v / (r_feed + ESR):.0f} A, "
              f"I2t {i2t:.2f} A2s = {100 * i2t / I2T_F:.0f} % of the melting I2t")

print("== 3. J_PDU: two supply circuits and two ground circuits of a 1 x 6 Micro-Fit header")
for i in (6.0, 8.0):
    print(f"  {i:.0f} A total = {i / 2:.1f} A per circuit; Molex, 6 circuits all loaded, wire to board, 30 C rise: "
          f"7 A with 18 AWG, 5.5 A with 20 AWG")

print("== 4. Ideal diode: Q101 AOD2610E, driven by U101 LM74700 (gate about 12 V above the source)")
RDS = {"typ 25 C": 0.0077, "max 25 C": 0.0095, "max 125 C": 0.0155}     # at 10 V gate
RTH = 50.0                                    # C/W junction to ambient, maximum, on 1 square inch of copper
for i in (4.0, 6.0, 8.0):
    row = ", ".join(f"{k}: {1000 * i * r:.0f} mV {i * i * r:.2f} W" for k, r in RDS.items())
    print(f"  {i:.0f} A: {row}")
p8 = 8.0 ** 2 * RDS["max 125 C"]
print(f"  8 A hot: {p8:.2f} W x {RTH:.0f} C/W = {p8 * RTH:.0f} C above ambient")
print(f"  regulation: the controller holds 20 mV up to {0.020 / RDS['typ 25 C']:.1f} A and fully enhances the gate above "
      f"{0.050 / RDS['typ 25 C']:.1f} A (50 mV)")
print(f"  controller dead, body diode only: about 0.8 to 1 V x 8 A = {0.8 * 8:.0f} to {1.0 * 8:.0f} W: not for continuous use")
print(f"  VCAP capacitor 100 nF = {100e-9 / 1100e-12:.0f} x the MOSFET's input capacitance (10 x is asked for)")
print(f"  battery reversed at 16 V with the bulk still charged to 16 V: {16 + 16} V across the MOSFET (60 V) "
      f"and the controller (75 V); with the TVS clamping at -29.2 V: {29.2 + 16:.1f} V")

print("== 5. TVS D101 SMBJ18CA against what hangs on +12V_PROT")
print("  stand-off 18.0 V (service maximum 16 V), breakdown 20.0 to 22.1 V, clamp 29.2 V at 20.6 A (10/1000 us)")
for name, lim in (("LM73606 PVIN, absolute", 42.0), ("LM74700 ANODE, absolute", 65.0), ("bulk capacitor", 35.0),
                  ("ceramic capacitors", 50.0)):
    print(f"  {name}: {lim:.0f} V, margin {lim - 29.2:.1f} V")

print("== 6. Bulk capacitor C103 (220 uF, 0.16 ohm, 600 mA rms at 100 kHz) beside the main buck's ceramics")
for vin in (9.0, 12.0, 16.0):
    d = VOUT / vin
    irms = IOUT * (d * (1 - d)) ** 0.5        # rms ripple current drawn by a buck: Iout x sqrt(D x (1 - D))
    xc = 1 / (2 * 3.14159 * 500e3 * 12e-6)    # 2 x 10 uF 50 V, about 60 % left at 12 V (assumed), at 500 kHz
    share = xc / (xc ** 2 + 0.16 ** 2) ** 0.5   # share of the ripple current that the electrolytic takes
    print(f"  {vin:4.1f} V: buck input ripple {irms:.2f} A rms; ceramics {1000 * xc:.0f} mohm against 160 mohm: "
          f"{share * irms:.2f} A rms in C103")
e = 0.5 * C_BULK * (12.0 ** 2 - 9.0 ** 2)
print(f"  hold-up from 12 V to 9 V with {1e6 * C_BULK:.0f} uF: {1000 * e:.0f} mJ = {1000 * e / 28:.1f} ms at 28 W "
      f"(the ideal diode blocks the way back)")

print("== 7. Divider +12V_PROT -> VIN_SENSE (ADC_IN0)")
RT, RB, TOL = 120e3, 2.2e3, 0.01
VDDA_MIN, VDDA = 1.71, 1.80
ratio = (RT + RB) / RB
r_hi = (RT * (1 + TOL) + RB * (1 - TOL)) / (RB * (1 - TOL))
r_lo = (RT * (1 - TOL) + RB * (1 + TOL)) / (RB * (1 + TOL))
print(f"  R102 {RT / 1e3:.0f} k, R103 {RB / 1e3:.1f} k: ratio {ratio:.2f} ({r_lo:.2f} to {r_hi:.2f} with 1 % parts)")
print("  ADC pin limits: 0 V to VDDA (1.71 to 1.89 V) when measuring; -0.3 V to supply + 0.3 V absolute,")
print("  which is 0.3 V while the SOM is off and 12 V is present; source resistance 5 kohm maximum")
for v in (9.0, 12.0, 14.4, 16.0, 29.2):
    print(f"  {v:5.1f} V -> {v / ratio:.3f} V at the pin ({v / r_lo:.3f} V worst case), {4096 * v / ratio / VDDA:.0f} counts")
print(f"  SOM off: the pin stays under 0.3 V up to {0.3 * r_lo:.1f} V at the input (worst case)")
print(f"  full scale {VDDA * ratio:.0f} V; 1 count = {1000 * VDDA * ratio / 4096:.1f} mV at the input")
rth = par(RT, RB)
print(f"  source resistance {rth:.0f} ohm; with C104 100 nF: time constant {1e3 * rth * 100e-9:.2f} ms, "
      f"corner {1 / (2 * 3.14159 * rth * 100e-9):.0f} Hz")
print(f"  divider current at 12 V: {1e6 * 12 / (RT + RB):.0f} uA; R102 dissipates {1e3 * (16 * RT / (RT + RB)) ** 2 / RT:.1f} mW at 16 V")
# the sample capacitor (7 pF) takes its charge from C104: droop per sample = 7 pF / 100 nF of the reading
print(f"  droop per sample {1e6 * 7e-12 / 100e-9:.0f} ppm = {4096 * 7e-12 / 100e-9:.2f} count at full scale; "
      f"error at 1 kHz sampling {1e6 * 1000 * 7e-12 * 0.3 * rth:.1f} uV (f x C x V x R)")
print("  for comparison, 100 k / 4.7 k (ratio 22.3) would give twice the resolution but 0.54 V on the pin of a "
      f"switched-off SOM at 12 V: {12 / ((100e3 + 4.7e3) / 4.7e3):.2f} V")

print("== 8. LED D103 on +12V_PROT through R104 4.7 k (green, about 3 V: listing, no datasheet)")
for v in (9.0, 12.0, 16.0):
    i = (v - 3.0) / 4.7e3
    print(f"  {v:4.1f} V: {1000 * i:.1f} mA, {1000 * i * i * 4.7e3:.0f} mW in R104 (0402)")
