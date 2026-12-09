"""Sheet 7, VE.Direct: the calculated values. Run: python3 calc/b07_vedirect.py

Limits: ISO7721 (SLLSEP3G, sections 6.1, 6.3, 6.9 to 6.12), XC6206 (ETR0305_004b), PESD5V0L2BT (rev. 02), i.MX 93
data sheet rev. 8 Table 26. Victron publishes that a VE.Direct port is a 3.3 V or a 5 V UART at 19200 baud and
does not say which the SmartShunt is, so both are worked through. Each value has its formula in the comment above it.
"""


def p(text, value, unit):
    print(f"{text:<74}{value:>10} {unit}")


V3 = (3.135, 3.3, 3.465)             # +3V3 from the SOM, +-5 %
VISO5 = (4.83, 5.0, 5.22)            # +5V_ISO (calc/b06_pack_supply.py)
VISO3 = (3.3 * 0.98, 3.3, 3.3 * 1.02)  # +3V3_ISO: XC6206P332, +-2 %
BAUD = 19200

print("Pack-side supply of the isolator (JP701)")
p("+3V3_ISO min / nominal / max", f"{VISO3[0]:.2f}/{VISO3[1]:.2f}/{VISO3[2]:.2f}", "V")
# The fallback supply (U702, JP701, R711; not fitted). As delivered the isolator runs from the port's pin 4
# through R710, fitted after pin 4 is measured; the regulator lines below apply only to the fallback.
# isolator pack side: 1 mA typ with the input high (idle), 3.4 mA max with it low; regulator 1 uA typ, 3 uA max
i_max = 3.4e-3
p("load on the regulator, max", round(i_max * 1e3, 1), "mA")
# regulator dissipation = (highest input - lowest output) x load
pd = (VISO5[2] - VISO3[0]) * i_max
p("regulator dissipation, max (rating 250 mW)", round(pd * 1e3, 1), "mW")
# headroom = lowest input - highest output; the regulator is specified from output + 1.0 V
p("regulator headroom, min (specified from 1.0 V)", round(VISO5[0] - VISO3[2], 2), "V")
p("regulator input limit 6.0 V: margin", round(6.0 - VISO5[2], 2), "V")

print("\nReceive path: SmartShunt TX -> D701 -> R706 -> R703 -> INA")
# isolator input thresholds: high above 0.7 x its supply, low below 0.3 x its supply
for name, v in (("3.3 V (fallback, JP701 1-2)", VISO3), ("5 V (JP701 2-3)", VISO5)):
    p(f"pack side at {name}: a high must exceed", round(0.7 * v[2], 2), "V")
    p("    a low must stay under", round(0.3 * v[0], 2), "V")
# a 3.3 V port against the two settings (its high level is taken as 3.0 V or more: not published)
p("3.3 V port, pack side at 3.3 V: margin of a 3.0 V high", round(3.0 - 0.7 * VISO3[2], 2), "V")
p("3.3 V port, pack side at 5 V: a 3.3 V high misses the threshold by", round(0.7 * VISO5[2] - 3.3, 2), "V")
# a 5 V port with the pack side at 3.3 V: the input's protection diode conducts to the supply. Current in R703 =
# (5.25 V - (lowest supply + 0.3 V diode)) / R703 at -1 %. The pin's limit is supply + 0.5 V, which the diode holds
# at this current; the datasheet warns only against strongly driven inputs.
R703 = 4700
i_clamp = (5.25 - (VISO3[0] + 0.3)) / (R703 * 0.99)
p("5 V port, pack side at 3.3 V: current in R703 into the clamp, max", round(i_clamp * 1e3, 2), "mA")
p("    the isolator's own pack-side current, typ (takes the clamp current)", 1.0, "mA")
# input leakage 10 uA max in R703
p("drop in R703 at the input's leakage (10 uA)", round(10e-6 * R703 * 1e3), "mV")
# speed: R703 with the input (2 pF) and about 10 pF of track, against the bit time 1 / BAUD
p("time constant of R703 with 12 pF", round(R703 * 12e-12 * 1e9), "ns")
p("bit time at 19200 baud", round(1e6 / BAUD, 1), "us")
# open input (cable unplugged): the isolator's output goes high, the idle level; R704 is not needed

print("\nTransmit path (links not fitted): OUTB -> R705 -> R708 -> SmartShunt RX")
# output high = supply - 0.3 V at 2 mA (3.3 V) or supply - 0.4 V at 4 mA (5 V); low 0.3 / 0.4 V
p("output high, pack side at 3.3 V, min", round(VISO3[0] - 0.3, 2), "V")
p("output high, pack side at 5 V, min", round(VISO5[0] - 0.4, 2), "V")
# R705 limits the current if the line is shorted to GND_ISO or meets another output: supply / R705
p("current in R705 with the line shorted, pack side at 5 V, max (limit 15 mA)", round(VISO5[2] / 1000 * 1e3, 1), "mA")
# R705 with the diode's 75 pF
p("time constant of R705 with D701 (75 pF)", round(1000 * 75e-12 * 1e9), "ns")

print("\nSOM side (+3V3)")
# OUTA high = +3V3 - 0.3 V at 2 mA; the SOM pad reads high above 0.7 x its supply (the same rail)
p("OUTA high at +3V3 min", round(V3[0] - 0.3, 2), "V")
p("SOM input high threshold at +3V3 min, 0.7 x", round(0.7 * V3[0], 2), "V")
p("OUTA low, max / SOM input low threshold at +3V3 min, 0.3 x", f"0.30/{0.3 * V3[0]:.2f}", "V")
# VED_TX: SOM output high 0.8 x supply against the isolator's 0.7 x of the same supply
p("SOM output high 0.8 x against INB's 0.7 x of the same rail: margin", round(0.1 * V3[0], 2), "V")
p("current from +3V3, max", 3.4, "mA")

print("\nProtection D701")
# stand-off 5.0 V; clamp 26 V at the 8/20 us test current; the series resistors R703 and R705 stand between that and
# the isolator pins: current in R703 at 26 V = (26 - 3.3 - 0.3) / 4.7 k
p("stand-off voltage (a 5 V port idles at 5 V)", 5.0, "V")
p("current in R703 while D701 clamps at 26 V", round((26 - 3.6) / R703 * 1e3, 1), "mA")
p("capacitance per line, typ", 75, "pF")
