"""Sheet 14, debug: every calculated value. Plain python3: python3 calc/b14_debug.py

Sources of the limits: Silicon Labs CP2105 rev. 1.1 tables 1 to 5; TI SN74AVC4T245 (SCES576I) sections 5.1, 5.3,
5.5 and table 7-1; i.MX 93 data sheet rev. 8, table 26 (GPIO DC parameters); the SOM's resistors on the strap and
reset lines (evk_som_reference.md, section 2.7); sheet 3's boot-mode switch network.
"""


def line(text, value, unit="", note=""):
    print(f"  {text:<70} {value:>9} {unit:<4} {note}")


print("1. Supply of the bridge (from the PC, through the debug socket)")
i_bridge, i_pullup = 18.5e-3, 0.228e-3
i_led = (3.45 - 2.0) / 1000                    # red LED, about 2 V, through 1 k from 3.45 V
i_buf = 16e-6                                  # buffer supply current, max
total = i_bridge + i_pullup + i_led + i_buf
line("bridge, USB pull-up, LED, buffer", f"{total * 1e3:.1f}", "mA", "of the regulator's 100 mA and the port's 100 mA")
line("regulator output +3V3_DBG", "3.3-3.6", "V", "3.45 V typical; buffer allows 3.6 V, 4.6 V absolute")
line("regulator input (VBUS)", "3.0-5.25", "V", "5.8 V absolute: this socket is for a PC, not for a charger")
line("CC resistors", "5k1", "", "as on sheet 13: 0.42 V on CC from a host's 56 k")

print("\n2. Logic levels through the buffer")
for va in (3.0, 3.3, 3.465):
    # SOM side, supply VCCA = +3V3. SOM pads: VOH 0.8 x supply, VOL 0.2 x supply, VIH 0.7 x, VIL 0.3 x.
    line(f"+3V3 = {va} V: SOM output high / buffer needs", f"{0.8 * va:.2f}/2.00", "V")
    line(f"+3V3 = {va} V: SOM output low / buffer allows", f"{0.2 * va:.2f}/0.80", "V", "at the pad's rated load; near 0 V into an input")
    line(f"+3V3 = {va} V: buffer output high / SOM needs", f"{va - 0.2:.2f}/{0.7 * va:.2f}", "V")
    line(f"+3V3 = {va} V: buffer output low / SOM allows", f"0.20/{0.3 * va:.2f}", "V")
for vb in (3.3, 3.45, 3.6):
    # bridge side, supply VCCB = VIO of the bridge: bridge VIH 0.7 x VIO, VIL 0.6 V; VOH VIO - 0.2 V at 3 mA, VOL 0.4 V
    line(f"+3V3_DBG = {vb} V: buffer output high / bridge needs", f"{vb - 0.2:.2f}/{0.7 * vb:.2f}", "V")
    line(f"+3V3_DBG = {vb} V: bridge output high / buffer needs", f"{vb - 0.2:.2f}/2.00", "V")
line("buffer or bridge output low / the other side allows", "0.2-0.4/0.6", "V")

print("\n3. The two boot-strap lines (CON_A55_TX = strap 0, CON_M33_TX = strap 1)")
print("  They reach pins 4 and 5 of the buffer: section 1, direction pin tied to +3V3 = A to B, so these pins are")
print("  inputs whenever the buffer works, and high impedance when either supply is at 0 V. Leakage 5 uA max.")
leak = 5e-6
r0 = 1 / (1 / 87e3 + 1 / 101e3)                # strap 0: pad pull-down (24 to 87 k) parallel 1 k + 100 k of the switch
line("strap 0: resistance to ground, at most", f"{r0 / 1e3:.1f}", "k")
line("strap 0: lifted by the leakage, at most", f"{leak * r0:.2f}", "V", "read as 0 below 0.99 V")
for rpd in (24e3, 87e3):
    r1 = 1 / (1 / 10e3 + 1 / rpd)              # strap 1: 10 k up on the SOM against the pad's pull-down
    v = 3.3 * rpd / (rpd + 10e3)
    line(f"strap 1: level with a pad pull-down of {rpd / 1e3:.0f} k (the SOM's own parts)", f"{v:.2f}", "V", "read as 1 above 2.31 V")
    line("          shifted by the leakage, at most", f"{leak * r1:.3f}", "V")
print("  With the pull-down at its minimum the SOM's own margin on strap 1 is 0.02 V: that is NXP's circuit, not")
print("  this board's. The buffer's typical leakage is 0.5 uA (0.004 V).")

print("\n4. Console inputs of the SOM while the buffer is off (no PC connected)")
for rpu in (100e3, 10e3, 4.7e3):
    v = 3.3 * 24e3 / (24e3 + rpu)              # pull-up against the pad's pull-down at its minimum, 24 k
    line(f"pull-up {rpu / 1e3:.1f} k against a pad pull-down of 24 k", f"{v:.2f}", "V", "ok" if v >= 2.31 + 0.1 else "NOT a safe high (2.31 V needed)")
line("current when the buffer drives the line low", f"{3.3 / 4.7e3 * 1e3:.2f}", "mA", "the buffer drives 12 mA")

print("\n5. Debug header")
i_por = 1.8 / 100e3                            # the SOM's 100 k from POR_B to 1.8 V
line("current through the reset diode when the probe pulls low", f"{i_por * 1e6:.0f}", "uA")
vil = 0.3 * 1.8
line("POR_B must come below (0.3 x 1.8 V)", f"{vil:.2f}", "V", "0.50 V with the supply at 1.65 V")
for vol in (0.1, 0.2):
    line(f"diode drop allowed with the probe's low level at {vol} V", f"{vil - vol:.2f}", "V", "at 18 uA")
line("a silicon diode (1N4148W: 0.715 V max at 1 mA, estimated 0.45 V here)", "no", "", "hence a Schottky")
line("Schottky drop at 18 uA", "0.1-0.2", "V", "EXPECTED for this class of part; not from a datasheet")
line("probe reference: 1.8 V less the diode's drop", "1.5-1.7", "V", "the probe's outputs follow it")
line("SOM's JTAG inputs need (0.7 x 1.8 V)", f"{0.7 * 1.8:.2f}", "V")
line("pull-ups on TMS and TDI: current when low", f"{1.8 / 10e3 * 1e3:.2f}", "mA")
print("  Links to the M.2 UART (LPUART5, alternate function 6 of the JTAG pads), all four not fitted:")
for jtag, fn, net in (("JTAG_TDO", "TX", "M2_BT_TXD"), ("JTAG_TDI", "RX", "M2_BT_RXD"), ("JTAG_TMS", "RTS", "M2_BT_RTS_N"),
                      ("JTAG_TCK", "CTS", "M2_BT_CTS_N")):
    print(f"    {jtag:<9} LPUART5 {fn:<4} {net}")
