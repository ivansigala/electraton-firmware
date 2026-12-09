"""Sheet 8, isolated inputs: the calculated values of one channel. Run: python3 calc/b08_isolated_inputs.py

    input --R1--R2--|<|--+------+------+--- LED anode          +3V3 --R4--+-- collector --R5-- SOM pad
           20k  20k  DZ  R3     C1     D (reversed)                       C2
                    20 V 15k   100n                                       |
    GND_ISO -------------+------+------+--- LED cathode         GND ------+-- emitter

Requirement (specification of the earlier carrier, from the Victron notes): off below 15 V, on from 39 V, 70 V
continuous, at most 1 mA at 57 V. A BMS output is either open or about 1 V under the pack voltage.

Datasheet limits: TLP293 rev. 6.0 (tables p. 2 to 3, typical curves p. 6 to 7), MMSZ5250B (onsemi rev. 14),
1N4148W, i.MX 93 data sheet rev. 8 Table 26.
Assumed, because no datasheet gives it (as in the parts research of the earlier carrier, section 6.3):
  - zener voltage at 0.3 to 1.3 mA: between its 6.2 mA value and 1.0 V under it;
  - zener temperature coefficient +18 mV/K (0.09 %/K);
  - LED forward voltage at these currents, from the typical curve: 0.95 V (hot) to 1.25 V (cold);
  - saturated transfer ratio: the guaranteed 30 % (1 mA, 25 C) times 0.87 for 0.3 mA and times 0.8 for -20 C, both
    from the typical curves. No allowance for ageing.
"""


def p(text, value, unit):
    print(f"{text:<76}{value:>10} {unit}")


R12 = 40e3                           # R1 + R2
R3, R4, R5 = 15e3, 47e3, 33.0
C1, C2 = 100e-9, 22e-9
TOL = 0.01
V3 = (3.0, 3.3, 3.465)               # +3V3: the range the SoC's thresholds are specified for
TK = 0.018                           # V/K, zener
# temperature: (name, zener max at low current, zener min at low current, LED forward voltage, transfer ratio factor)
CORNERS = [("-20 C", 21.0 - TK * 45, 19.0 - 1.0 - TK * 45, 1.25, 0.8),
           ("25 C", 21.0, 19.0 - 1.0, 1.15, 1.0),
           ("85 C", 21.0 + TK * 60, 19.0 - 1.0 + TK * 60, 1.05, 1.0)]

print("Output side")
# a low needs the transistor to sink the pull-up current with 0.4 V or less across it (the condition of the
# guaranteed saturated transfer ratio): Ic = (highest +3V3 - 0.4 V) / (R4 - 1 %)
ic_need = (V3[2] - 0.4) / (R4 * (1 - TOL))
p("collector current for a low of 0.4 V", round(ic_need * 1e6, 1), "uA")
# the SOM pad reads low below 0.3 x its supply and high above 0.7 x
p("SOM input low threshold at +3V3 = 3.0 V", round(0.3 * V3[0], 2), "V")
p("margin of the 0.4 V low under it", round(0.3 * V3[0] - 0.4, 2), "V")
# typical low level: VCE(sat) 0.2 V typ at 0.2 mA / 1 mA
p("low level, typical", 0.2, "V")

print("\nOn: lowest input currents at 39 V (zener at its maximum, resistors +1 %)")
worst = None
for name, vz_hi, vz_lo, vf, k in CORNERS:
    # input current = (Vin - Vz - Vf) / (R1 + R2)
    i_in = (39 - vz_hi - vf) / (R12 * (1 + TOL))
    # LED current = input current - Vf / R3 (R3 at -1 %)
    i_f = i_in - vf / (R3 * (1 - TOL))
    # collector current available = LED current x 30 % x 0.87 x temperature factor
    ic = i_f * 0.30 * 0.87 * k
    p(f"{name}: input / LED current", f"{i_in*1e3:.2f}/{i_f*1e3:.2f}", "mA")
    p(f"{name}: collector current available, saturated", round(ic * 1e6, 1), "uA")
    worst = ic if worst is None else min(worst, ic)
p("smallest available / needed", f"{worst*1e6:.0f}/{ic_need*1e6:.0f}", "uA")
p("margin in the worst corner", round((worst / ic_need - 1) * 100), "%")

print("\nOff")
# below 15 V the zener passes its leakage only (0.1 uA max at 15 V): voltage on the LED = leakage x R3
p("LED voltage at 15 V input", round(0.1e-6 * R3 * 1e3, 1), "mV")
# the optocoupler is off (10 uA collector current at most) with 0.7 V or less on the LED: current in R3 then
p("leakage of an open BMS output that leaves the LED under 0.7 V", round(0.7 / (R3 * 1.01) * 1e6), "uA")
# high level with the off-state current of 10 uA: +3V3 - 10 uA x R4, against the pad's 0.7 x supply
p("high level with 10 uA off-state current, +3V3 = 3.0 V", round(V3[0] - 10e-6 * R4 * 1.01, 2), "V")
p("SOM input high threshold at +3V3 = 3.0 V", round(0.7 * V3[0], 2), "V")
# dark current that still gives a high: 0.3 x supply / R4
p("dark current tolerated", round(0.3 * V3[0] / (R4 * 1.01) * 1e6, 1), "uA")
p("dark current of the datasheet at 48 V: 25 C max / 85 C typ / 85 C max", "0.08/2/50", "uA")
# typical switching point: LED current for 66 uA at a typical transfer ratio of 150 %, plus the current in R3
i_sw = ic_need / 1.5 + 1.05 / R3
p("typical switching point: (44 uA + 70 uA) x 40 k + 19.5 V + 1.05 V", round(i_sw * R12 + 19.5 + 1.05, 1), "V")

print("\nHighest input currents (zener at its minimum and cold, LED 0.95 V, resistors -1 %)")
vz_min = CORNERS[0][2]
for vin in (57, 70):
    i = (vin - vz_min - 0.95) / (R12 * (1 - TOL))
    p(f"input current at {vin} V", round(i * 1e3, 2), "mA")
i70 = (70 - vz_min - 0.95) / (R12 * (1 - TOL))
p("limit at 57 V (Charge disconnect sources 10 mA for all its loads)", 1.0, "mA")

print("\nDissipation at 70 V")
# each series resistor: I^2 x 20 k; voltage across it I x 20 k
p("each 20 k resistor (1206: 250 mW, 200 V)", f"{i70**2*20e3*1e3:.0f} mW/{i70*20e3:.0f}", "V")
# zener: its highest voltage x the current
p("zener (500 mW)", round((21.0 + TK * 60) * i70 * 1e3), "mW")
p("LED current (limit 50 mA)", round((i70 - 0.95 / R3) * 1e3, 2), "mA")
# reversed input, -70 V: the zener and the clamp diode conduct forwards (0.7 V each)
i_rev = (70 - 1.4) / (R12 * (1 - TOL))
p("input at -70 V: current", round(i_rev * 1e3, 2), "mA")
p("input at -70 V: each 20 k resistor", round(i_rev ** 2 * 20e3 * 1e3), "mW")
p("input at -70 V: LED reverse voltage (limit 5 V), 1N4148W at 1.7 mA", 0.75, "V")
# pull-up: +3V3^2 / R4
p("pull-up R4 while the output is low", round(V3[2] ** 2 / R4 * 1e3, 2), "mW")

print("\nTime constants")
# input: C1 charges through R1 + R2 in parallel with R3
tau_in = R12 * R3 / (R12 + R3) * C1
p("input filter (R1 + R2) || R3 x C1", round(tau_in * 1e3, 2), "ms")
# when the input goes away C1 discharges through R3 until the LED is dark
p("input release R3 x C1", round(R3 * C1 * 1e3, 2), "ms")
# output: C2 charges through R4 when the transistor opens; the pad reads high at 0.7 x: t = 1.2 x R4 x C2
tau_out = R4 * C2
p("output rise R4 x C2", round(tau_out * 1e3, 2), "ms")
p("time to the pad's high threshold, 1.2 x R4 x C2", round(1.2 * tau_out * 1e3, 2), "ms")
# R5 (33 ohm) is the series resistor at the SOM connector; against R4 it does not change a level: 33 / 47 k
p("share of R5 in the low level", round(R5 / R4 * 100, 2), "%")

print("\nLoad on the BMS")
# typical current per input at a pack voltage of 52 V (output about 51 V): (51 - 19.5 - 1.1) / 40 k
i52 = (51 - 19.5 - 1.1) / R12
p("each input at a 52 V pack, typical", round(i52 * 1e3, 2), "mA")
p("the three BMS inputs together", round(3 * i52 * 1e3, 1), "mA")
