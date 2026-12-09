"""Sheet 15, storage and clock: the calculated values.

    python3 calc/b15_storage_clock.py

Sources of the limits: i.MX 93 data sheet (pad pull-up, thresholds, leakage), the SD card interface's rules as quoted
in the parts research (pull-ups 10 to 100 kohm), Micro Crystal RV-3028-C7 application manual rev. 1.4, TI TPD4E05U06
data sheet, the reference note on the SOM (card supply switch 400 mA, pull-ups of I2C1).
"""
import math


def line(name, value, unit, note=""):
    print(f"  {name:<58} {value:>10} {unit:<6} {note}")


print("15.1 microSD socket")

# Pull-ups on CMD and DAT0 to DAT3. The card interface asks the host for 10 to 100 kohm. This board fits none: the
# SoC pads have a pull-up that Linux turns on for these five lines.
RPU_PAD_33 = (18e3, 37e3, 72e3)     # ohm, pad pull-up with a 3.3 V pad supply: min, typ, max
RPU_PAD_18 = (12e3, 22e3, 49e3)     # ohm, with a 1.8 V pad supply
REQ = (10e3, 100e3)                 # ohm, range asked for by the card interface
for name, r in (("pad pull-up, 3.3 V signalling", RPU_PAD_33), ("pad pull-up, 1.8 V signalling", RPU_PAD_18)):
    ok = REQ[0] <= r[0] and r[2] <= REQ[1]
    line(name, f"{r[0] / 1e3:.0f}..{r[2] / 1e3:.0f}", "kohm", "inside 10..100 kohm" if ok else "OUTSIDE 10..100 kohm")

# Card detect: switch to GND, R1507 to NVCC_SD2.
R_CD = 10e3
I_LEAK_PAD = 5e-6                   # A, pad input leakage, max
I_LEAK_ESD = 10e-9                  # A, protection array, max
for v in (3.3, 1.8):
    i_closed = v / R_CD             # I = V / R with the switch closed
    v_drop = R_CD * (I_LEAK_PAD + I_LEAK_ESD)       # V lost in the pull-up with the switch open
    v_high = v - v_drop
    vih = 0.7 * v                   # pad threshold, high
    line(f"card detect at NVCC_SD2 = {v} V: current, card in", f"{i_closed * 1e3:.2f}", "mA")
    line(f"card detect at NVCC_SD2 = {v} V: level, no card", f"{v_high:.2f}", "V", f"needs {vih:.2f} V: margin {v_high - vih:.2f} V")

# Card supply: C1501 + C1502 behind the SOM's 400 mA switch. Inrush I = C x V / t.
C_SD = 10e-6 + 100e-9
V_SD = 3.3
I_SW = 0.4                          # A, limit of the SOM's card switch
t_min = C_SD * V_SD / I_SW          # rise time at which the charging current equals the limit
line("capacitance on +3V3_SD on this board", f"{C_SD * 1e6:.1f}", "uF", "NXP's base board has 47 uF there")
line("rise time at which charging takes 400 mA", f"{t_min * 1e6:.0f}", "us", "the switch has a soft start; its time is not published")

# Capacitance the base board adds to a card line: track C = delay / impedance, plus the array.
TPD_MM = 6.0e-12                    # s/mm, delay of an outer-layer track on FR-4 (assumed)
Z0 = 50.0                           # ohm
LEN_MM = 80.0                       # mm, longest track expected from the SOM connector to the socket (assumed)
C_TRACK = TPD_MM / Z0 * LEN_MM
C_ESD = 0.5e-12                     # F, array, typ
C_LIMIT_HOST = 30e-12               # F, 40 pF on a line less 10 pF for the card (the card interface's figures)
line("track 80 mm at 50 ohm", f"{C_TRACK * 1e12:.1f}", "pF")
line("track + protection array", f"{(C_TRACK + C_ESD) * 1e12:.1f}", "pF", f"limit {C_LIMIT_HOST * 1e12:.0f} pF with the SoC pad and the SOM's track")

print("15.3 clock supply")

# Slew rate of RTC_VDD behind R1511 / C1511. A step on +3V3 gives the steepest slope at the start: dV/dt = V / (R C).
R_F = 220.0
C_F = 22e-6
V = 3.3
SLEW_RISE_MAX = 2.5                 # V/ms, VDD rising, 1.1 to 3.6 V
SLEW_FALL_MAX = 2.2                 # V/ms, VDD falling
for name, c in (("nominal", C_F), ("capacitor at -30 % (tolerance and DC bias)", C_F * 0.7)):
    tau = R_F * c
    slew = V / tau / 1e3            # V/ms
    line(f"time constant, {name}", f"{tau * 1e3:.2f}", "ms")
    line(f"steepest slope, {name}", f"{slew:.2f}", "V/ms",
         f"limits {SLEW_RISE_MAX} rising, {SLEW_FALL_MAX} falling: factor {SLEW_FALL_MAX / slew:.1f}")
slew_10u = V / (R_F * 10e-6 * 0.7) / 1e3
line("for comparison: 10 uF at -30 %", f"{slew_10u:.2f}", "V/ms", "too close to 2.2 V/ms, hence 22 uF")
I_I2C = 40e-6                       # A, supply current during an I2C transfer at 3 V, max
line("drop in R1511 during an I2C transfer", f"{R_F * I_I2C * 1e3:.1f}", "mV")
# While RTC_VDD lags behind +3V3 the bus pull-ups (4.7 kohm on the SOM) push current into SCL and SDA.
R_BUS = 4.7e3
i_pin = (V - 0.3) / R_BUS           # worst case: pin clamped 0.3 V above an empty RTC_VDD
t_lag = R_F * C_F * math.log(V / 0.3)   # until RTC_VDD is within 0.3 V of +3V3
line("current into SCL or SDA while RTC_VDD lags", f"{i_pin * 1e3:.2f}", "mA", "rating 10 mA")
line("for at most", f"{t_lag * 1e3:.0f}", "ms", "after a step on +3V3")

# Backup cell. Life = capacity / current; the clock runs from the cell only while the board is off.
CAP = 35e-3 * 3600                  # C, CR1220 nominal 35 mAh (typical for the size; no cell data sheet read)
for name, i in (("typ, 25 C", 115e-9), ("max, 25 C", 180e-9), ("330 nA, the limit over temperature", 330e-9)):
    years = CAP / i / 3600 / 24 / 365
    line(f"cell life at {name}", f"{years:.0f}", "years")
R_CELL = 1e3
line("drop in R1512 at 180 nA", f"{R_CELL * 180e-9 * 1e3:.2f}", "mV")
line("cell current into a short behind R1512", f"{3.0 / R_CELL * 1e3:.0f}", "mA")
V_TH = (1.8, 2.0, 2.2)              # V, backup switch-over threshold in level switching mode
line("switch-over to the cell when RTC_VDD falls below", f"{V_TH[0]}..{V_TH[2]}", "V")

print("15.4 clock signals")
# Interrupt: open drain, R1514 to +1V8, into the SoC pad CCM_CLKO4.
R_INT = 10e3
V18 = 1.8
i_int = V18 / R_INT
R_ON = 0.4 / 3e-3                   # ohm, from the output's limit 0.4 V at 3 mA
v_low = i_int * R_ON
v_high = V18 - R_INT * (I_LEAK_PAD + 0.5e-6)        # pad leakage and the output's own 0.5 uA
line("interrupt pull-up current when low", f"{i_int * 1e3:.2f}", "mA")
line("interrupt low level", f"{v_low * 1e3:.0f}", "mV", f"pad reads low below {0.3 * V18:.2f} V")
line("interrupt high level", f"{v_high:.2f}", "V", f"pad reads high above {0.7 * V18:.2f} V")
line("rise time constant with 30 pF", f"{R_INT * 30e-12 * 1e6:.1f}", "us")
# Event input: R1513 to GND.
line("event input level with 0.5 uA leakage", f"{10e3 * 0.5e-6 * 1e3:.0f}", "mV", f"reads low below {0.2 * 3.3:.2f} V")
