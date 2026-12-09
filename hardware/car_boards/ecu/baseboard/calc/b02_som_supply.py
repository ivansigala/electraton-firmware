#!/usr/bin/env python3
"""Sheet 2, SOM supply: the numbers behind the values. Run with python3; it only prints.

Sources of the limits (files in refs/datasheets of the working folder):
  main buck     LM73606, SNVSAH5A: p. 5 to 8 (limits), p. 15 to 22 (equations 7, 10, 12, 18 to 21), p. 27 to 31
  inductors     cjiang FXL series rev. 7.0: p. 20 (FXL1040-4R7-M), p. 14 (FXL0630-4R7-M)
  load switch   TPS22965, SLVSBJ0F: p. 5 to 6, p. 17 (equation 1), p. 18
  radio buck    TPS62933, SLUSEA4D: p. 5 to 7, p. 30 to 32 (equations 15 to 20, Table 10-2)
  radio card    Embedded Artists 2EL M.2 data sheet PA4, p. 8 (3.15 to 3.46 V, 1.05 A peak)
  ADC           i.MX 93 data sheet IMX93IEC rev. 8, p. 16, p. 49
"""
PI = 3.14159265


def par(a, b):
    return a * b / (a + b)


def divider(vref, rt, rb, tol=0.01):
    """Output of a feedback divider: Vout = Vref x (1 + Rt / Rb). vref = (min, typ, max)."""
    lo = vref[0] * (1 + rt * (1 - tol) / (rb * (1 + tol)))
    hi = vref[2] * (1 + rt * (1 + tol) / (rb * (1 - tol)))
    return lo, vref[1] * (1 + rt / rb), hi


print("== 1. Main buck U201 LM73606: +12V_PROT -> +5V2_SOM")
VFB = (0.987, 1.006, 1.017)                   # feedback voltage over -40 to 125 C junction
RFBT, RFBB = 100e3, 24.3e3
lo, VOUT, hi = divider(VFB, RFBT, RFBB)
print(f"  R206 100 k, R207 24.3 k: {VOUT:.3f} V nominal, {lo:.2f} to {hi:.2f} V with the reference range and 1 % resistors")
print(f"  consumers: isolated supply module 4.75 to 5.25 V (top corner {hi:.2f} V is {1000 * (hi - 5.25):.0f} mV over, "
      f"before the drop in the load switch), CAN transceiver 4.5 to 5.5 V, load switch 5.7 V, TPS62933 30 V")
L, FSW, IOUT = 4.7e-6, 500e3, 5.0
ISAT, IHS_MAX = 10.4, 9.85
for vin in (9.0, 12.0, 16.0):
    d = VOUT / vin
    rip = (vin - VOUT) * d / (FSW * L)        # equation 26 solved for the ripple current
    print(f"  {vin:4.1f} V: duty {d:.2f}, ripple {rip:.2f} A = {100 * rip / 6:.0f} % of 6 A, peak {IOUT + rip / 2:.2f} A at 5 A load")
rip_w = (16.0 - hi) * (hi / 16.0) / (440e3 * L * 0.8)   # 16 V, 440 kHz, inductance 20 % low, output at its maximum
print(f"  worst case (16 V, 440 kHz, L -20 %): ripple {rip_w:.2f} A, peak {IOUT + rip_w / 2:.2f} A")
print(f"  inductor L201: saturation {ISAT} A rated, above the highest high-side limit {IHS_MAX} A; "
      f"heating current 7.5 A rated against 5 A")
print(f"  no subharmonic oscillation needs L >= Vout / (3.6 x fsw) = {1e6 * VOUT / (3.6 * FSW):.1f} uH (equation 27)")
rip12 = (12.0 - VOUT) * (VOUT / 12.0) / (FSW * L)
r = rip12 / 6.0
dp = 1 - VOUT / 12.0
for pct in (5, 10):
    # equation 28: Cout > [(r^2 / 12) x (1 + D') + D' x (1 + r)] / (fsw x r x dV / Iout), a full load step of Iout
    c = ((r * r / 12) * (1 + dp) + dp * (1 + r)) / (FSW * r * (pct / 100 * VOUT) / IOUT)
    print(f"  equation 28: {1e6 * c:.0f} uF effective for {pct} % undershoot on a 5 A step")
C_SHEET, C_RAIL = 6 * 22e-6, 6 * 22e-6 + 2 * 10e-6 + 2 * 10e-6 + 10e-6
print(f"  fitted: 6 x 22 uF = {1e6 * C_SHEET:.0f} uF here, {1e6 * C_RAIL:.0f} uF on the whole rail (SOM connector, radio buck "
      f"and load switch inputs); TI's table asks for 88 uF after derating = {100 * 88e-6 / C_SHEET:.0f} % of the six")
for c in (88e-6, 132e-6, C_RAIL):
    fx = 24.16 / (VOUT * c)                   # equation 18
    print(f"  {1e6 * c:.0f} uF effective: crossover {fx / 1e3:.0f} kHz = fsw / {FSW / fx:.1f} (keep under fsw / 6), "
          f"ripple {1e3 * rip12 / (8 * FSW * c):.1f} mV from the capacitance")
print(f"  equation 29: ESR under {1e3 * dp / (FSW * 88e-6) * (1 / r + 0.5):.0f} mohm")
cff = 1 / (2 * PI * (24.16 / (VOUT * 88e-6))) / (RFBT * par(RFBT, RFBB)) ** 0.5     # equation 21
print(f"  feed-forward capacitor by equation 21: {1e12 * cff:.0f} pF; position C208 is not fitted (R206 is 100 k)")
for vin in (9.0, 12.0, 16.0):
    d = VOUT / vin
    print(f"  input at {vin:4.1f} V: {IOUT * (d * (1 - d)) ** 0.5:.2f} A rms in the input capacitors, "
          f"{1e3 * IOUT * d * (1 - d) / (FSW * 12e-6):.0f} mV ripple on 12 uF (2 x 10 uF at 60 %, assumed)")
print(f"  soft start: C204 22 nF x 1.006 V / 2 uA = {22e-9 * 1.006 / 2e-6 * 1e3:.1f} ms "
      f"({22e-9 * 1.006 / 2.2e-6 * 1e3:.1f} to {22e-9 * 1.006 / 1.8e-6 * 1e3:.1f} ms); "
      f"charging {1e6 * C_RAIL:.0f} uF in that time takes {1e3 * C_RAIL * VOUT / 11e-3:.0f} mA")
print("  enable: R201 100 k from +12V_PROT, on above 1.196 V (1.14 to 1.25 V) at the pin; leakage 200 nA x 100 k = 20 mV")
for rb in (20e3, 16.9e3):
    on = [v * (1 + 100e3 / rb) for v in (1.14, 1.196, 1.25)]
    print(f"  with R202 = {rb / 1e3:.1f} k fitted: on at {on[1]:.2f} V ({on[0]:.2f} to {on[2]:.2f} V), "
          f"off at {(1.196 - 0.1) * (1 + 100e3 / rb):.2f} V (equation 10)")
p_out = VOUT * IOUT
for i in (3.0, 5.0):
    d = VOUT / 12.0
    cond_typ = i * i * (d * 0.053 + (1 - d) * 0.031)
    cond_max = i * i * (d * 0.090 + (1 - d) * 0.055)
    print(f"  {i:.0f} A at 12 V: conduction loss {cond_typ:.2f} W typical, {cond_max:.2f} W with the maximum switch "
          f"resistances; inductor {i * i * 0.020:.2f} W (20 mohm maximum)")
loss = p_out / 0.92 - p_out
print(f"  5 A with 92 % assumed: {loss:.2f} W lost in all, {loss - 0.5:.2f} W of it in U201: "
      f"{(loss - 0.5) * 34.3:.0f} C above ambient with the JEDEC 34.3 C/W")
print(f"  power good: R208 100 k to +3V3 = {1e6 * 3.3 / 100e3:.0f} uA; low level {1e3 * 3.3 / 100e3 * 100:.1f} mV (100 ohm maximum)")

print("== 2. Load switch U202 TPS22965: +5V2_SOM -> +5V, enabled by +3V3")
RON = (0.016, 0.021, 0.025)                   # typical, maximum 25 C, maximum 105 C
von = 3.3 * 100e3 / (10e3 + 100e3)
print(f"  ON pin: 10 k / 100 k from +3V3 = {von:.2f} V (high above 1.1 V, low below 0.5 V, 5.7 V maximum)")
print(f"  switch closes when +3V3 passes {1.1 * 110 / 100:.2f} V at the latest and opens under {0.5 * 110 / 100:.2f} V at the latest")
sr = 0.38 * 1000 + 34                         # equation 1: slew rate in us/V with CT in pF, VBIAS = 5 V
t_rise = sr * VOUT * 1e-6                     # rise time 10 to 90 % = slew rate x input voltage
print(f"  C217 1 nF: slew {sr:.0f} us/V, rise 10 to 90 % at {VOUT:.2f} V: {t_rise * 1e3:.1f} ms "
      f"(table 1 of the datasheet: 1.98 ms at 5 V)")
for c in (10e-6, 25e-6, 50e-6, 100e-6):
    # I = C x dV/dt, with dV/dt = 0.8 x Vin / rise time
    print(f"  inrush with {1e6 * c:.0f} uF on +5V: I = C x 0.8 x Vin / t = {1e3 * c * 0.8 * VOUT / t_rise:.0f} mA")
for i in (0.5, 1.0, 2.0):
    print(f"  {i:.1f} A: drop {1e3 * i * RON[0]:.0f} mV typical, {1e3 * i * RON[2]:.0f} mV at 105 C; "
          f"{1e3 * i * i * RON[2]:.0f} mW, {i * i * RON[2] * 72.3:.1f} C rise")
print(f"  off: output discharged through 225 ohm; with 25 uF: time constant {225 * 25e-6 * 1e3:.1f} ms")
print(f"  rail at its maximum {hi:.2f} V against 6 V absolute and 5.7 V operating on every pin")

print("== 3. Radio buck U203 TPS62933: +5V2_SOM -> +3V3_M2")
VREF = (0.784, 0.800, 0.816)                  # -40 to 150 C junction
lo3, V3, hi3 = divider(VREF, 31.6e3, 10e3)
lo3n, _, hi3n = divider((0.788, 0.8, 0.812), 31.6e3, 10e3)
print(f"  R213 31.6 k, R214 10 k: {V3:.3f} V nominal, {lo3:.2f} to {hi3:.2f} V over all tolerances "
      f"({lo3n:.2f} to {hi3n:.2f} V with the 0 to 85 C reference); the card accepts 3.15 to 3.46 V")
L3, I3 = 4.7e-6, 3.0
for vin in (lo, VOUT, hi):
    d = V3 / vin
    rip = V3 / vin * (vin - V3) / (L3 * FSW)  # equation 15
    print(f"  input {vin:.2f} V: duty {d:.2f}, ripple {rip:.2f} A = {100 * rip / 3:.0f} % of 3 A "
          f"(10 % is the least, 20 to 60 % the usual), peak {I3 + rip / 2:.2f} A at 3 A, {1.05 + rip / 2:.2f} A at 1.05 A")
print("  inductor L202: saturation 7.5 A rated, above the highest high-side limit 5.8 A; heating current 5.5 A")
rip3 = V3 / VOUT * (VOUT - V3) / (L3 * FSW)
print(f"  output: 3 x 22 uF; TI's table: 40 uF effective typical, 15 uF minimum. Ripple with 40 uF: "
      f"{1e3 * rip3 / (8 * FSW * 40e-6):.1f} mV (equation 20)")
d3 = V3 / VOUT
print(f"  input: {I3 * (d3 * (1 - d3)) ** 0.5:.2f} A rms at 3 A, {1.05 * (d3 * (1 - d3)) ** 0.5:.2f} A rms at 1.05 A; "
      f"ripple on 2 x 10 uF at 3 A: {1e3 * I3 * d3 * (1 - d3) / (FSW * 20e-6):.0f} mV")
for i in (1.05, 3.0):
    print(f"  {i:.2f} A out: {V3 * i / 0.90 / VOUT:.2f} A from +5V2_SOM (90 % assumed)")
print(f"  soft start: C222 47 nF x 0.8 V / 5.5 uA = {47e-9 * 0.8 / 5.5e-6 * 1e3:.1f} ms "
      f"({47e-9 * 0.8 / 6.5e-6 * 1e3:.1f} to {47e-9 * 0.8 / 4.5e-6 * 1e3:.1f} ms); the card wants 40 us to 100 ms")
print(f"  enable: on above 1.21 V typical (1.28 V maximum), off under 1.17 V (1.1 V minimum), 5.5 V maximum; "
      f"pull-up current 0.7 uA x R211 100 k = {0.7e-6 * 100e3 * 1e3:.0f} mV when the SOM does not drive it")
print(f"  input under-voltage lockout: on at 3.6 V (3.8 V maximum), so the buck follows +5V2_SOM when it is enabled")

print("== 4. VMEAS_3V3 through D201 (Schottky, about 0.3 V at a few mA: no datasheet)")
print(f"  about {3.3 - 0.3:.1f} V at the SOM's J901; with R215 (0 ohm, not fitted) in place of the diode: 3.3 V")

print("== 5. Divider +5V2_SOM -> V5_SENSE (ADC_IN1)")
RT, RB = 47e3, 2.2e3
ratio = (RT + RB) / RB
r_lo = (RT * 0.99 + RB * 1.01) / (RB * 1.01)
r_hi = (RT * 1.01 + RB * 0.99) / (RB * 0.99)
print(f"  R216 47 k, R217 2.2 k: ratio {ratio:.2f} ({r_lo:.2f} to {r_hi:.2f}); source resistance {par(RT, RB):.0f} ohm (5 kohm maximum)")
for v in (lo, VOUT, hi, 12.0, 16.0):
    print(f"  {v:5.2f} V -> {v / ratio:.3f} V at the pin ({v / r_lo:.3f} V worst case), {4096 * v / ratio / 1.8:.0f} counts")
print(f"  SOM off, rail on: {hi / r_lo:.3f} V at the pin at most (limit 0.3 V); full scale {1.8 * ratio:.1f} V; "
      f"1 count = {1e3 * 1.8 * ratio / 4096:.1f} mV")
print(f"  with C230 100 nF: time constant {par(RT, RB) * 100e-9 * 1e3:.2f} ms; divider current {1e6 * VOUT / (RT + RB):.0f} uA")

print("== 6. LEDs (forward voltages from the listing: green about 3 V, red about 2 V; no datasheet)")
for name, v, vf in (("D202 green on +5V2_SOM", VOUT, 3.0), ("D203 red on +3V3", 3.3, 2.0), ("D204 red on +3V3_M2", V3, 2.0)):
    print(f"  {name}: ({v:.2f} - {vf:.1f}) / 1 k = {(v - vf):.1f} mA")

print("== 7. Load on +5V2_SOM against the 5 A design")
i_m2 = V3 * 1.05 / 0.90 / VOUT
print(f"  SOM 3.0 A (ten pins of 0.3 A) + radio buck {i_m2:.2f} A at the card's peak + 0.5 A on +5V = {3.0 + i_m2 + 0.5:.2f} A")
