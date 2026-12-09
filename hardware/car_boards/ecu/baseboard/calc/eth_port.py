"""Calculations of one Ethernet port (sheets 12 and 19 are the same circuit). Plain python3.

Called by b12_ethernet_network.py and b19_ethernet_vtx.py; run one of those. Sources of the limits: RTL8211F(I) /
RTL8211FD(I) datasheet rev. 1.4, the i.MX 93 data sheet rev. 8 (GPIO DC parameters), the HanRun HR911130A sheet,
the YXC YSX321SL series sheet.
"""


def line(text, value, unit="", note=""):
    print(f"  {text:<68} {value:>9} {unit:<6} {note}")


def port(name, prefix, addr, links):
    print(f"== {name}: nets {prefix}_*, PHY address {addr}")

    # ---- 1. Straps on the receive pins
    print("\n1. Straps (read at power-up and at reset)")
    bits = {"PHYAD2": (addr >> 2) & 1, "PHYAD1": (addr >> 1) & 1, "PHYAD0": addr & 1, "PLLOFF": 0, "TXDLY": 1, "RXDLY": 1,
            "CFG_EXT": 0, "CFG_LDO1": 1, "CFG_LDO0": 0}
    line("PHYAD2..0", f"{bits['PHYAD2']}{bits['PHYAD1']}{bits['PHYAD0']}", "", f"address {addr} (0 is the broadcast address)")
    line("TXDLY, RXDLY", "1, 1", "", "the PHY delays TXC and RXC by 2 ns each: Linux phy-mode rgmii-id")
    line("PLLOFF", 0, "", "PLL keeps running with the cable unplugged")
    line("CFG_EXT, CFG_LDO1..0", "0, 10", "", "pads supplied by the PHY's regulator, set to 1.8 V")
    # A strap at 1 fights the pull-down of the SOM's pad, which is on while the SOM is in reset.
    # V = V18 * Rpd / (Rpd + Rstrap); the PHY reads a 1 above 1.2 V (VIH at 1.8 V)
    v18_min, v18 = 1.62, 1.8
    for rs in (4700, 2200):
        for rpd, what in ((13e3, "pad pull-down at its minimum"), (23e3, "typical"), (48e3, "maximum")):
            v = (v18_min if rpd == 13e3 else v18) * rpd / (rpd + rs)
            line(f"strap at 1 through {rs / 1e3:.1f} k, pad {rpd / 1e3:.0f} k ({what})", f"{v:.2f}", "V",
                 "ok" if v >= 1.2 else "BELOW the 1.2 V the PHY needs")
    line("chosen for a strap at 1", "2k2", "", "4.7 k (the datasheet's example) misses 1.2 V in the worst corner")
    line("current in a 2.2 k strap when the PHY drives low", f"{v18 / 2200 * 1e3:.2f}", "mA")
    line("strap at 0", "4k7", "", "to ground, with the pad's pull-down in parallel")

    # ---- 2. Series resistors in the receive lines
    print("\n2. Series resistor at the PHY's six RGMII outputs (RXC, RX_CTL, RD0 to RD3)")
    # Line: this board (estimated 25 to 45 mm) plus 25 to 34 mm on the SOM, 6.8 ps/mm in FR-4.
    for mm in (50, 80):
        t = mm * 6.8e-3
        line(f"one-way delay of {mm} mm", f"{t:.2f}", "ns", f"round trip {2 * t:.2f} ns against an edge of 0.75 ns or less")
    # Source termination of an open-ended 50 ohm line: first step at the far end = 2 * Z0 / (Z0 + Rdrv + Rs) of the
    # supply; above 1 it is overshoot. The receiver needs 0.7 of the supply (1.26 V).
    z0 = 50
    print("  first step at the SOM, as a fraction of 1.8 V (above 1.00 = overshoot), by driver resistance:")
    print("    Rs      10 ohm   25 ohm   50 ohm   70 ohm")
    for rs in (0, 22, 33):
        print(f"    {rs:>2}    " + "".join(f"{2 * z0 / (z0 + rd + rs):9.2f}" for rd in (10, 25, 50, 70)))
    for rs in (22, 33):
        line(f"with {rs} ohm the first step reaches 0.7 up to a driver of", f"{2 * z0 / 0.7 - z0 - rs:.0f}", "ohm")
    line("chosen", 22, "ohm", "the PHY's driver resistance is not in its datasheet")
    line("delay into 5 pF of pad and track", f"{22 * 5e-12 * 1e9:.2f}", "ns", "small against the 1 ns set-up and hold margins")
    print("  The transmit lines are driven by the SOM: no part on this board; set the pad's drive strength in the device tree.")

    # ---- 3. Crystal
    print("\n3. Crystal, 25 MHz, load 12 pF")
    cl = 12.0
    for stray in (2.0, 3.0, 4.5):
        c = 2 * (cl - stray)
        line(f"capacitors for a stray of {stray} pF across the crystal", f"{c:.0f}", "pF", "C = 2 x (CL - stray)")
    c = 18.0
    for stray in (2.0, 3.0, 4.5):
        line(f"load with 18 pF and {stray} pF stray", f"{c / 2 + stray:.1f}", "pF", f"{c / 2 + stray - cl:+.1f} pF from 12 pF")
    # pulling: S = C1 / (2 * (C0 + CL)^2); C1 (motional) is not on the sheet: 3.5 fF assumed, C0 = 1.5 pF (3 pF max)
    c1, c0 = 3.5e-15, 1.5e-12
    s = c1 / (2 * (c0 + cl * 1e-12) ** 2) * 1e-12 * 1e6
    line("pulling near 12 pF (C1 = 3.5 fF assumed)", f"{s:.1f}", "ppm/pF")
    err = 1.25 * s
    line("frequency error from 1.25 pF of load error", f"{err:.0f}", "ppm")
    line("budget: 10 (25 C) + 20 (temperature) + 3 (first year) + load", f"{10 + 20 + 3 + err:.0f}", "ppm", "limit 50 ppm")
    # drive level: P = ESR * (2 pi f (CL + C0) Vrms)^2
    import math
    for vpp in (1.0, 2.0, 3.0):
        i = 2 * math.pi * 25e6 * (cl * 1e-12 + c0) * vpp / (2 * math.sqrt(2))
        line(f"drive level at {vpp:.0f} V peak to peak, ESR 50 ohm", f"{50 * i * i * 1e6:.0f}", "uW", "crystal limit 200 uW")

    # ---- 4. LEDs of the jack
    print("\n4. LEDs of the jack through 510 ohm (forward voltage 1.8 to 2.8 V)")
    for vf in (1.8, 2.1, 2.8):
        line(f"current at {vf} V forward voltage", f"{(3.3 - vf) / 510 * 1e3:.1f}", "mA", "I = (3.3 - Vf) / 510")

    # ---- 5. Reset, interrupt, MDIO
    print("\n5. Reset, interrupt, management")
    line("reset low time, wait before the first register access", "10, 50", "ms", "NXP's device tree uses 10 and 80 ms")
    if links:
        for rpd in (24e3, 87e3):
            v = 3.3 * rpd / (rpd + 10e3)
            line(f"reset pin with 10 k up and the pad's pull-down of {rpd / 1e3:.0f} k", f"{v:.2f}", "V",
                 "the PHY runs (2.0 V needed)" if v >= 2.0 else "PHY HELD IN RESET")
    else:
        line("current in the 10 k pull-down when the SOM drives high", f"{3.3 / 10e3 * 1e3:.2f}", "mA")
    line("MDIO pull-up 1.5 k: current when low", f"{1.8 / 1500 * 1e3:.1f}", "mA")
    line("MDIO rise time constant with 20 pF", f"{1500 * 20e-12 * 1e9:.0f}", "ns", "clock 2.5 to 5 MHz")
    line("interrupt pull-up 4.7 k: current when low", f"{3.3 / 4700 * 1e3:.2f}", "mA")

    # ---- 6. Supply current
    print("\n6. Supply current of this port")
    phy_idle = 90e-3 / 3.3                      # datasheet: 90 mW with the cable unplugged, PLL running
    phy_run = 0.30                              # ESTIMATE: no operating current in the datasheet
    small = 2 * (3.3 - 1.8) / 510 + 3 * 3.3 / 4700 + 3.3 / 10e3    # two LEDs, three 3.3 V pull resistors, reset pull
    line("PHY, cable unplugged (90 mW in the datasheet)", f"{phy_idle * 1e3:.0f}", "mA", "from +3V3")
    line("PHY, gigabit link: ESTIMATE", f"{phy_run * 1e3:.0f}", "mA", "from +3V3; the datasheet only asks for a 1 A source")
    line("LEDs, pull resistors, at most", f"{small * 1e3:.0f}", "mA", "from +3V3")
    line("dissipation in the PHY at the estimate", f"{3.3 * phy_run:.1f}", "W", "linear regulators: all of it is heat")
    line("from +1V8: MDIO pull-up only, while the line is low", f"{1.8 / 1500 * 1e3:.1f}", "mA")
    line("shield: 1 M parallel 1 nF", f"{1e6 * 1e-9 * 1e3:.0f}", "ms")
    return phy_idle + small, phy_run + small, 1.8 / 1500


def total(ports=2):
    idle, run, v18 = port_quiet()
    print("\n== Both ports together (the SOM supplies +3V3 and +1V8)")
    line("+3V3, both cables unplugged", f"{ports * idle * 1e3:.0f}", "mA")
    line("+3V3, both ports with a gigabit link: ESTIMATE", f"{ports * run * 1e3:.0f}", "mA",
         "above the 500 mA the specification allows this board")
    line("+1V8, at most", f"{ports * v18 * 1e3:.1f}", "mA")
    print("  NXP's base board feeds two PHYs of this family from the same rail of the SOM (3 A converter).")
    print("  Measure the PHY current on the first board; a 100 Mbit/s link on the VTX port would draw less.")


def port_quiet():
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        return port("", "", 1, False)


if __name__ == "__main__":
    print("Run b12_ethernet_network.py or b19_ethernet_vtx.py.")
