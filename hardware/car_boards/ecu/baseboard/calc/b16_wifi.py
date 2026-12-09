"""Sheet 16, Wi-Fi: the calculated values.

    python3 calc/b16_wifi.py

Sources of the limits: Embedded Artists 2EL / 2DL M.2 module data sheet, revision PA4 (supply 3.15 to 3.46 V, peak
1050 mA, rise time 40 us to 100 ms, power-down input low for 1 ms after the supply is up, pull-ups 10 to 100 kohm on
the SDIO command and data lines, 10 kohm on the wake output); i.MX 93 data sheet (pad thresholds, leakage, pad
pull-up); the socket's drawing (0.5 A and 55 mohm per contact); TI TPS62933 data sheet (soft start, equation 21 for
the output capacitance); docs/parts.md section 3 for the converter's values on sheet 2.
"""


def line(name, value, unit, note=""):
    print(f"  {name:<58} {value:>10} {unit:<6} {note}")


V18 = 1.8
I_LEAK_PAD = 5e-6                   # A, SoC pad input leakage, max
VIH = 0.7 * V18                     # V, SoC pad reads high above this
VIL = 0.3 * V18

print("16.1 SDIO and control lines")
# Pull-ups R1602 to R1606 on CMD and D0 to D3, to +1V8. High level of an undriven line = V - R x leakage.
REQ = (10e3, 100e3)                 # ohm, the card's requirement on the host
for r in (47e3, 100e3):
    v_high = V18 - r * I_LEAK_PAD
    line(f"line level with {r / 1e3:.0f} kohm and 5 uA of leakage", f"{v_high:.2f}", "V",
         f"threshold {VIH:.2f} V: margin {v_high - VIH:.2f} V" + ("  (chosen)" if r == 47e3 else "  (not chosen)"))
R_PU = 47e3
line("pull-up 47 kohm inside the card's 10 to 100 kohm", "yes" if REQ[0] <= R_PU <= REQ[1] else "NO", "")
for name, rpad in (("min", 12e3), ("typ", 22e3), ("max", 49e3)):
    par = R_PU * rpad / (R_PU + rpad)           # with the pad's own pull-up switched on as well
    line(f"47 kohm with the pad pull-up on as well ({name})", f"{par / 1e3:.1f}", "kohm")
line("current per line when driven low", f"{V18 / R_PU * 1e6:.0f}", "uA")
# Wake output of the card: open drain, R1607 to +1V8.
R_WAKE = 10e3
line("wake pull-up current when low", f"{V18 / R_WAKE * 1e3:.2f}", "mA")
line("wake high level with 5 uA of leakage", f"{V18 - R_WAKE * I_LEAK_PAD:.2f}", "V", f"threshold {VIH:.2f} V")
# With +3V3_M2 off and the SOM on, the pull-ups can feed the card through its input protection.
i_feed = 5 * V18 / R_PU + V18 / R_WAKE
line("current into a card without supply, at most", f"{i_feed * 1e3:.2f}", "mA", "five pull-ups and the wake pull-up")
# Pull-downs R1608 (M2_WL_EN), R1609 (M2_PD_N), R1612 (M2_BT_EN): level while the SoC pad does not drive.
R_PD = 100e3
line("pull-down level with 5 uA of pad leakage, at most", f"{R_PD * I_LEAK_PAD:.2f}", "V",
     "matters only with the card's supply on; software drives the pads by then")
line("current in R1608 with M2_WL_EN high (1.8 V)", f"{V18 / R_PD * 1e6:.0f}", "uA")
line("current in R1609 with M2_PD_N high (3.3 V)", f"{3.3 / R_PD * 1e6:.0f}", "uA")

print("16.1 power-up times (the sequence is software)")
# The converter of +3V3_M2 (sheet 2): soft start t = C x Vref / I.
C_SS = 47e-9
V_REF = 0.8
I_SS = 5.5e-6
t_ss = C_SS * V_REF / I_SS                      # 0 to 100 %
t_rise = 0.8 * t_ss                             # 10 to 90 %
RISE_MIN, RISE_MAX = 40e-6, 100e-3              # s, the card's limits for the supply rise (10 to 90 %)
line("soft start of +3V3_M2, 0 to 100 %", f"{t_ss * 1e3:.1f}", "ms")
line("supply rise, 10 to 90 %", f"{t_rise * 1e3:.1f}", "ms",
     f"card: {RISE_MIN * 1e6:.0f} us to {RISE_MAX * 1e3:.0f} ms: " + ("inside" if RISE_MIN <= t_rise <= RISE_MAX else "OUTSIDE"))
T_PD_LOW = 1e-3                                 # s, power-down input low after the supply is at its level
T_WAIT = 20e-3                                  # s, wait in software between M2_3V3_EN and M2_PD_N
line("M2_PD_N must stay low after the supply is up for", f"{T_PD_LOW * 1e3:.0f}", "ms")
line("wait in software from M2_3V3_EN to M2_PD_N", f"{T_WAIT * 1e3:.0f}", "ms",
     f"soft start + 1 ms = {(t_ss + T_PD_LOW) * 1e3:.1f} ms: factor {T_WAIT / (t_ss + T_PD_LOW):.1f}")
line("M2_WL_EN after M2_PD_N", "-", "", "no time in the card's data sheet: raise it after M2_PD_N")

print("16.3 card supply")
I_PEAK = 1.05                       # A, the card's peak (start-up calibration)
V_CARD_MIN, V_CARD_MAX = 3.15, 3.46
V_RAIL_MIN, V_RAIL_NOM, V_RAIL_MAX = 3.25, 3.33, 3.41       # V, converter set point with its tolerances
N_SUP, N_GND = 4, 11                # contacts on 3.3 V and on GND
I_CONTACT = 0.5                     # A per contact
R_CONTACT = 0.055                   # ohm per contact, max
line("supply contacts: rating", f"{N_SUP * I_CONTACT:.1f}", "A", f"peak {I_PEAK} A: factor {N_SUP * I_CONTACT / I_PEAK:.1f}")
v_contact = I_PEAK * (R_CONTACT / N_SUP + R_CONTACT / N_GND)        # supply and return contacts in series
line("drop in the contacts at the peak", f"{v_contact * 1e3:.0f}", "mV")
line("highest rail against the card's maximum", f"{V_CARD_MAX - V_RAIL_MAX:.2f}", "V", "margin")
dv = V_RAIL_MIN - v_contact - V_CARD_MIN        # what a load step may take from the lowest set point
line("dip allowed from the lowest set point", f"{dv * 1e3:.0f}", "mV")
# Output capacitance for a load step, TI's equation 21:
#   C >= dI / (fsw x dV x K) x ((1 - D) x (1 + K) + K^2 / 12 x (2 - D)),  K = inductor ripple / rated current
V_IN = 5.15
F_SW = 500e3
L = 4.7e-6
I_RATED = 3.0
D = V_RAIL_NOM / V_IN
ripple = V_RAIL_NOM * (1 - D) / (L * F_SW)
K = ripple / I_RATED
c_need = I_PEAK / (F_SW * dv * K) * ((1 - D) * (1 + K) + K ** 2 / 12 * (2 - D))
C_CONV = 3 * 22e-6                  # F, at the converter (sheet 2, parts research section 3)
C_HERE = 2 * 10e-6 + 22e-6 + 2 * 100e-9         # F, C1601 to C1605
DERATE = 0.8                        # tolerance and DC bias of 25 V parts at 3.3 V (assumed, no capacitor data read)
c_have = (C_CONV + C_HERE) * DERATE
c_without = (C_CONV + C_HERE - 22e-6) * DERATE
line("inductor ripple from 5.15 V", f"{ripple:.2f}", "A", f"K = {K:.3f}, duty {D:.2f}")
line("capacitance needed for a 1.05 A step", f"{c_need * 1e6:.0f}", "uF", "effective")
line("capacitance on the rail, less 20 %", f"{c_have * 1e6:.0f}", "uF", f"factor {c_have / c_need:.2f}")
line("the same without C1605 (22 uF)", f"{c_without * 1e6:.0f}", "uF", f"factor {c_without / c_need:.2f}: too close, hence C1605")
dv_nom = V_RAIL_NOM - v_contact - V_CARD_MIN
c_nom = I_PEAK / (F_SW * dv_nom * K) * ((1 - D) * (1 + K) + K ** 2 / 12 * (2 - D))
line("needed from the nominal set point (3.33 V)", f"{c_nom * 1e6:.0f}", "uF", f"factor {c_have / c_nom:.1f}")
line("charge to start the rail: C x V / soft start", f"{(C_CONV + C_HERE) * V_RAIL_NOM / t_ss * 1e3:.0f}", "mA")
