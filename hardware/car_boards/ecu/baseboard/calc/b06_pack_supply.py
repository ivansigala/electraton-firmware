"""Sheet 6, pack-side supply: the calculated values. Run: python3 calc/b06_pack_supply.py

Module data: EVISUN IF_S-1WR3 sheet V1.0 and YLPTEC IF_S-1WR3 sheet (IF0505S-1WR3). Consumers: ISO1042 (SLLSF09F),
ISO7721 (SLLSEP3G), XC6206 (ETR0305_004b). Each value has its formula in the comment above it.
"""


def p(text, value, unit):
    print(f"{text:<70}{value:>12} {unit}")


print("Input: the +5V rail against the module's 4.75 to 5.25 V")
# main buck (sheet 2): 1.006 V x (1 + 100k / 24.3k); reference 0.987 to 1.017 V, resistors 1 %
lo = 0.987 * (1 + 99e3 / 24.543e3)
no = 1.006 * (1 + 100e3 / 24.3e3)
hi = 1.017 * (1 + 101e3 / 24.057e3)
p("+5V2_SOM min / nominal / max", f"{lo:.2f}/{no:.2f}/{hi:.2f}", "V")
# load switch TPS22965: 16 mohm typical, 25 mohm at most (hot). Current through it: the module 0.17 A (below), the
# chassis transceiver 70 mA, a display backlight if one is linked to +5V (1 A allowed for here).
# Link R601 (0 ohm 1206, 50 mohm at most) carries the module's 0.17 A.
drop = 0.025 * (0.17 + 0.07 + 1.0) + 0.05 * 0.17
p("drop in the load switch at 1.24 A and in R601, max", round(drop * 1e3), "mV")
vin = (lo - drop, no - 0.016 * 0.13, hi)
p("+5V at the module min / nominal / max", f"{vin[0]:.2f}/{vin[1]:.2f}/{vin[2]:.2f}", "V")
p("margin over the module's 4.75 V", round(vin[0] - 4.75, 2), "V")
p("above the module's 5.25 V at the top tolerance corner", round(vin[2] - 5.25, 2), "V")

print("\nOutput voltage")
# accuracy +-3 % at full load; load regulation +-2 % from 10 to 100 % load is inside that figure at light load;
# line regulation +-0.25 % per 1 % of input change, counted from the nominal 5.0 V
line_hi = 0.25 * (vin[2] - 5.0) / 5.0 * 100          # % of output for the highest input
line_lo = 0.25 * (5.0 - vin[0]) / 5.0 * 100
vo = (5.0 * (1 - 0.03 - line_lo / 100), 5.0, 5.0 * (1 + 0.03 + line_hi / 100))
p("line regulation share at the highest / lowest input", f"+{line_hi:.2f}/-{line_lo:.2f}", "%")
p("+5V_ISO min / nominal / max", f"{vo[0]:.2f}/{vo[1]:.2f}/{vo[2]:.2f}", "V")
p("limits of the consumers: ISO1042 4.5 to 5.5 V, XC6206 input 6.0 V", "", "")
p("margin under 5.5 V", round(5.5 - vo[2], 2), "V")
p("margin over the ISO1042 lockout release, 4.45 V", round(vo[0] - 4.45, 2), "V")

print("\nLoad on +5V_ISO (every pack-side consumer)")
# dummy load: three 560 ohm 1 % in parallel
r = 560 / 3
i_dum = (vo[0] / (r * 1.01), 5.0 / r, vo[2] / (r * 0.99))
p("dummy load R602 || R603 || R604", round(r, 1), "ohm")
p("dummy load current min / nominal / max", f"{i_dum[0]*1e3:.1f}/{i_dum[1]*1e3:.1f}/{i_dum[2]*1e3:.1f}", "mA")
# LED D601 through R605 = 2.2 k: (V - VF) / R, VF 2.0 to 3.2 V (the listing gives no closer figure)
i_led = ((vo[0] - 3.2) / 2222, (5.0 - 2.9) / 2200, (vo[2] - 2.0) / 2178)
p("LED current min / nominal / max", f"{i_led[0]*1e3:.1f}/{i_led[1]*1e3:.1f}/{i_led[2]*1e3:.1f}", "mA")
# ISO1042 bus side: recessive 2.8 typ (no minimum given: counted as 0), dominant 73.4 max
i_can = (0.0, 2.8e-3, 73.4e-3)
p("ISO1042 bus side min counted / idle typ / max", "0/2.8/73.4", "mA")
# ISO7721 pack side with its regulator (1 uA typ, 3 uA max): input high 1 typ, input low 3.4 max; minimum counted as 0
i_iso = (0.0, 1.0e-3, 3.4e-3 + 3e-6)
p("ISO7721 pack side and regulator min counted / idle typ / max", "0/1.0/3.4", "mA")
i_min = i_dum[0] + i_led[0]
i_idle = i_dum[1] + i_led[1] + i_can[1] + i_iso[1]
i_max = i_dum[2] + i_led[2] + i_can[2] + i_iso[2]
p("total, guaranteed minimum (dummy load and LED only)", round(i_min * 1e3, 1), "mA")
p("total, idle (bus recessive)", round(i_idle * 1e3, 1), "mA")
p("total, maximum (transceiver driving a dominant bit)", round(i_max * 1e3, 1), "mA")
p("module minimum load (10 % of 200 mA)", 20, "mA")
p("margin of the guaranteed minimum over 20 mA", round(i_min * 1e3 - 20, 1), "mA")
p("module maximum load", 200, "mA")
p("share of the 200 mA at the maximum", round(i_max / 0.2 * 100), "%")
p("output power at the maximum (rated 1 W)", round(i_max * vo[2], 2), "W")
# the isolated inputs of sheet 8 take nothing from +5V_ISO: each is powered by its own signal

print("\nDummy load resistors")
# P = V^2 / R per resistor, highest output voltage, lowest resistance
pr = vo[2] ** 2 / (560 * 0.99)
p("power per 560 ohm resistor, max", round(pr * 1e3), "mW")
p("share of the 0805 rating (125 mW)", round(pr / 0.125 * 100), "%")
# YLPTEC asks for a resistor rated five times its load; EVISUN gives no such rule
p("rating / load (YLPTEC asks for 5)", round(0.125 / pr, 1), "x")

print("\nInput current of the module")
# Efficiency at full load 66 % min (EVISUN). At the maximum load: Pin = Pout / 0.66.
pin_max = i_max * vo[2] / 0.66
p("input power at the maximum load", round(pin_max, 2), "W")
p("input current at the maximum load, lowest input voltage", round(pin_max / vin[0], 2), "A")
# Idle: an estimate, Pout / 0.66 plus the no-load input (10 mA max at 5 V, YLPTEC), since the efficiency at light
# load is not given.
pin_idle = i_idle * 5.0 / 0.66 + 0.010 * 5.0
p("input current idle (estimate)", round(pin_idle / no * 1e3), "mA")

print("\nCapacitors")
# both makers: 4.7 uF at the input, 10 uF at a 5 V output; largest capacitive load 2400 uF
p("on +5V_ISO: C602 10 uF, C404 4.7 uF, C402, C403, C703 (sheets 4, 7)", round(10 + 4.7 + 0.1 + 0.1 + 1.0, 1), "uF")
p("largest capacitive load the module starts into", 2400, "uF")
