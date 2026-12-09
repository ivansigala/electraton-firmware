"""Sheet 20, USB host port: the values of the CC dividers, the Rp resistors and the VBUS buck. Plain python3."""
V33 = (3.135, 3.3, 3.465)            # +3V3 from the SOM, +-5 %
RP = 36e3                            # Rp to 3.3 V: default USB power (table 4-24: 36 k to 3.3 V; 12 k = 1.5 A, the option)
RTOP, RBOT = 150e3, 100e3            # CC divider into the ADC (1.8 V full scale)
RD, RA = 5.1e3, 1.0e3                # a device's Rd; an active cable's Ra


def par(a, b):
    return a * b / (a + b)


k = RBOT / (RTOP + RBOT)             # ADC = k x CC
load = RTOP + RBOT
print(f"divider ratio {k:.3f}, load on CC {load / 1e3:.0f} k")
for name, rx in (("open", None), ("device Rd 5.1 k", RD), ("active cable Ra 1 k", RA)):
    for v in V33:
        r_low = load if rx is None else par(load, rx)                 # what pulls CC down
        cc = v * r_low / (RP + r_low)
        print(f"  {name:20s} +3V3 {v:.3f} V: CC {cc:.2f} V, ADC {cc * k:.2f} V")
# another source on the socket by mistake: its Rp (22 k to 5 V, the worst common case) against ours
cc = (5.0 / 22e3 + V33[2] / RP) / (1 / 22e3 + 1 / RP + 1 / load)
print(f"another source (22 k to 5 V) attached: CC {cc:.2f} V, ADC {cc * k:.2f} V (full scale 1.8 V)")
print(f"RC at the ADC: {par(RTOP, RBOT) * 10e-9 * 1e3:.2f} ms")

# VBUS buck
VREF = (0.784, 0.8, 0.816)
R1, R2 = 53.6e3, 10e3
lo = VREF[0] * (1 + R1 * 0.99 / (R2 * 1.01))
hi = VREF[2] * (1 + R1 * 1.01 / (R2 * 0.99))
print(f"VBUS {0.8 * (1 + R1 / R2):.3f} V nominal, {lo:.2f} to {hi:.2f} V over tolerances (USB: 4.75 to 5.5 V)")
L, F = 6.8e-6, 500e3
for vin in (9.0, 12.0, 16.0):
    vo = 0.8 * (1 + R1 / R2)
    ripple = vo * (1 - vo / vin) / (L * F)
    print(f"  Vin {vin:4.1f} V: ripple {ripple:.2f} A, peak at 1.5 A {1.5 + ripple / 2:.2f} A, "
          f"input current at 0.5 A {vo * 0.5 / 0.9 / vin:.2f} A, at 1.5 A {vo * 1.5 / 0.9 / vin:.2f} A (90 %)")
print(f"soft start {47e-9 * 0.8 / 5.5e-6 * 1e3:.1f} ms; LED {(5.09 - 2.9) / 1e3 * 1e3:.1f} mA (green, about 2.9 V)")

# VBUS read back on USB2_VBUS_3V3 (pin limit 3.95 V) and the bleeder
for v in (5.09, 5.28):
    print(f"VBUS {v} V -> USB2_VBUS_DET {v * 100 / 168:.2f} V")
print(f"bleeder 2.2 k: {5.09 / 2.2:.1f} mA; 44 uF from 5.09 V to 0.8 V in {2.2e3 * 44e-6 * 1.85:.2f} s")
