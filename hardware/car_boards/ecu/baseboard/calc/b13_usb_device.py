"""Sheet 13, USB device port: every calculated value. Plain python3: python3 calc/b13_usb_device.py

Sources of the limits: USB Type-C specification release 2.0 (tables 4-24, 4-25, 4-32 to 4-36); TI SN74LVC1G17
(SCES351Y) sections 5.1, 5.3, 5.5; Nexperia PESDxL2BT rev. 02 table 8; ST USBLC6-2 rev. 5 table 2; i.MX 93 data
sheet rev. 8 (absolute maximum of USB1_VBUS); the SOM's 52.3 k on that pin (evk_som_reference.md, section 2.7).
"""


def line(text, value, unit="", note=""):
    print(f"  {text:<66} {value:>8} {unit:<4} {note}")


print("1. CC resistors: 5.1 k, 1 % (a sink needs 5.1 k within 20 %, or within 10 % to read the host's current offer)")
RD = 5100
for rp, vp, what in ((56e3, 5.0, "default USB power, nominal"), (56e3 * 0.8, 5.5, "default, host at its high corner"),
                     (56e3 * 1.2, 4.75, "default, host at its low corner"), (22e3, 5.0, "1.5 A offer"), (10e3, 5.0, "3 A offer")):
    v = vp * RD / (rp + RD)                    # divider of the host's pull-up Rp and this board's Rd
    line(f"CC voltage, host Rp {rp / 1e3:.1f} k to {vp} V ({what})", f"{v:.2f}", "V")
line("a host takes the port as a device between", "0.25-1.5", "V", "(default power; up to 2.45 V for a 3 A host)")
line("error of the CC voltage from the 1 % resistor", "1", "%")

print("\n2. VBUS divider: VBUS - 10 k - clamp node - 68 k - input - 120 k - ground")
R1, R2, R3 = 10e3, 68e3, 120e3
k = R3 / (R1 + R2 + R3)                        # input / VBUS
kc = R3 / (R2 + R3)                            # input / clamp node
rth = (R1 + R2) * R3 / (R1 + R2 + R3)          # source resistance seen by the input
line("input / VBUS", f"{k:.3f}")
line("source resistance at the input", f"{rth / 1e3:.1f}", "k")
line("filter with 100 nF", f"{rth * 100e-9 * 1e3:.1f}", "ms")
line("current drawn from VBUS at 5 V", f"{5 / (R1 + R2 + R3) * 1e6:.0f}", "uA")
for v in (4.4, 5.0, 5.5):
    line(f"input at VBUS = {v} V", f"{v * k:.2f}", "V", "(5.5 V allowed, with or without supply)")
line("clamp node at VBUS = 5.0 V / 5.5 V", f"{5 * (R2 + R3) / (R1 + R2 + R3):.2f}/{5.5 * (R2 + R3) / (R1 + R2 + R3):.2f}", "V",
     "clamp stand-off 5 V, breakdown 7.0 V min; USBLC6 pin 5 breaks down at 6 V min")

print("\n3. Thresholds of the Schmitt buffer (supply = +3V3, taken as 3.0 to 3.465 V)")
# Datasheet: VT+ 1.48 to 1.92 V at 3 V and 2.19 to 2.74 V at 4.5 V; VT- 0.89 to 1.2 V at 3 V. Linear in between.
vtp_max = 1.92 + (3.465 - 3.0) / 1.5 * (2.74 - 1.92)
vtp_min = 1.48
vtn_min = 0.89
vtn_max = 1.2 + (3.465 - 3.0) / 1.5 * (1.97 - 1.2)
leak = 5e-6 * rth                              # input current 5 uA max into the divider's source resistance
tol = 1.02                                     # 1 % resistors, worst combination
line("VT+ max at 3.465 V (interpolated)", f"{vtp_max:.2f}", "V")
line("error from the input's 5 uA max", f"{leak:.2f}", "V")
von = (vtp_max + leak) / k * tol
voff = (vtn_min - leak) / k / tol
line("VBUS reported present at the latest above", f"{von:.2f}", "V", "a host gives 4.4 V or more (4.75 V on USB-C)")
line("VBUS reported present at the earliest above", f"{vtp_min / k:.2f}", "V")
line("VBUS reported gone at the latest below", f"{voff:.2f}", "V")
line("VBUS reported gone at the earliest below", f"{vtn_max / k:.2f}", "V")
import math
tau = (R1 + R2 + R3) * 1e-6                    # 1 uF on VBUS discharges through the divider
line("time to report 'gone' after unplugging, at most", f"{tau * math.log(5.5 / voff):.2f}", "s", "1 uF through 198 k")

print("\n4. A wrong charger: 20 V on VBUS")
line("input without a clamp, with the first values 68 k / 100 k", f"{20 * 100 / 168:.1f}", "V", "ABOVE the 6.5 V absolute maximum")
vcl = 8.2                                      # PESD5V0L2BT breakdown, max, at 5 mA
i = (20 - 7.0) / R1
line("current into the clamp", f"{i * 1e3:.1f}", "mA", "(breakdown is given at 5 mA)")
line("clamp node at most", f"{vcl:.1f}", "V")
line("buffer input at most (1 % resistors)", f"{vcl * kc * 1.01:.2f}", "V", "5.5 V allowed in operation, 6.5 V absolute")
line("dissipation in the 10 k", f"{(20 - 7.0) ** 2 / R1 * 1e3:.0f}", "mW", "0402: 62 mW")
line("dissipation in the clamp", f"{i * vcl * 1e3:.0f}", "mW")
line("1 uF capacitor on VBUS", 50, "V", "rated; the socket is rated 20 V")
line("error of the clamp's leakage (2 x 1 uA) in normal use", f"{2e-6 * R1 * 1e3:.0f}", "mV")

print("\n5. Output to the SOM")
line("USB1_VBUS_DET through 1 k against the SOM's 52.3 k", f"{3.3 * 52.3 / 53.3:.2f}", "V", "pin limit 3.95 V")
line("the same with +3V3 at 3.465 V", f"{3.465 * 52.3 / 53.3:.2f}", "V")
line("current into the unpowered buffer's input at 5.5 V", "10", "uA", "max: nothing reaches the SOM's rail")
