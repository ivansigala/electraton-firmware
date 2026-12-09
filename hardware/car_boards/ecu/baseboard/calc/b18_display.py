"""Sheet 18, display: the calculated values.

    python3 calc/b18_display.py

Sources of the limits: Littelfuse 466 series data sheet (0466001.NRHF: 1 A, 63 V, 0.075 ohm cold, 80 mV at rated
current, 50 A interrupting, 25 % re-rating for continuous use), HCTL PZ200 drawing (1.5 A per pin), TI TPD4E05U06
data sheet (0.5 pF per line, 5.5 V working voltage), i.MX 93 data sheet (pad leakage 5 uA). No panel is chosen:
the panel's own currents and thresholds are not known.
"""


def line(name, value, unit, note=""):
    print(f"  {name:<58} {value:>10} {unit:<6} {note}")


print("18.1 panel and backlight supply (the same path twice)")
# Path: rail -> solder link -> fuse -> three header pins. The smallest rating sets what the load may draw.
I_FUSE = 1.0                        # A, rated current of F1801 / F1802
RERATE = 0.75                       # continuous use: 25 % re-rating asked for by the fuse's data sheet
I_CONT = I_FUSE * RERATE
I_PINS = 3 * 1.5                    # A, three header pins of 1.5 A
# The solder bridge: a blob over a gap of about 0.3 mm between pads 1.5 mm wide. Taken as 0.1 mm thick, which is
# less than any real bridge. R = rho x length / area. No data sheet exists for a solder bridge: this is an estimate.
RHO_SOLDER = 0.13e-6                # ohm m, tin-silver-copper solder (typical figure, not from a data sheet here)
r_bridge = RHO_SOLDER * 0.3e-3 / (1.5e-3 * 0.1e-3)
p_bridge = I_FUSE ** 2 * r_bridge
line("fuse rating", f"{I_FUSE:.2f}", "A")
line("fuse, continuous", f"{I_CONT:.2f}", "A", "the smallest rating in the path = the link's rating in use")
line("three header pins", f"{I_PINS:.1f}", "A", f"factor {I_PINS / I_FUSE:.1f} above the fuse")
line("solder bridge, resistance (estimate)", f"{r_bridge * 1e3:.2f}", "mohm")
line("solder bridge, heat at 1 A", f"{p_bridge * 1e3:.2f}", "mW", "no limit in practice; the 1.0 x 1.5 mm pads and the track are")
for name, v in (("+5V", 5.0), ("+12V_PROT at 9 V", 9.0), ("+12V_PROT at 12 V", 12.0), ("+12V_PROT at 16 V", 16.0)):
    line(f"power available from {name}", f"{v * I_CONT:.1f}", "W", "continuous")
V_DROP = 0.080                      # V across the fuse at rated current (data sheet, nominal)
R_COLD = 0.075                      # ohm
line("drop in the fuse at 1 A", f"{V_DROP * 1e3:.0f}", "mV", f"cold resistance {R_COLD * 1e3:.0f} mohm")
line("fuse voltage rating against the highest supply", f"{63 / 16:.1f}", "x", "63 V part, 16 V supply")
# Track width for 1 A: outer layer, 35 um copper, 10 K rise, IPC-2221: I = 0.048 x dT^0.44 x A^0.725 (A in mil^2).
W_MM = 0.5
area_mil2 = (W_MM / 0.0254) * 1.378             # width in mil x thickness in mil (35 um = 1.378 mil)
i_track = 0.048 * 10 ** 0.44 * area_mil2 ** 0.725
line("0.5 mm track, 35 um, 10 K rise", f"{i_track:.1f}", "A", "IPC-2221, outer layer")
# Charging the capacitors behind the link when the rail comes up: I = C x dV/dt.
C_OUT = 10e-6 + 100e-9
line("capacitance behind each fuse", f"{C_OUT * 1e6:.1f}", "uF")
line("charging current if the rail rises in 2.2 ms (+5V)", f"{C_OUT * 5.15 / 2.2e-3 * 1e3:.0f}", "mA",
     "rise time of the 5 V load switch, sheet 2")

print("18.2 protection arrays on the LVDS pairs")
C_LINE = 0.5e-12                    # F per line
Z_ODD = 50.0                        # ohm, each line of a 100 ohm pair
tau = Z_ODD * C_LINE / 2            # the line sees the source and the load side in parallel: 25 ohm
F_PIX = 80e6                        # Hz, about the pixel clock of the SoC's largest LVDS format, 1366 x 768 at 60 Hz;
                                    # seven bits per clock
t_bit = 1 / (7 * F_PIX)
line("time constant added per line", f"{Z_ODD * C_LINE * 1e12:.0f}", "ps", f"50 ohm x 0.5 pF; {tau * 1e12:.1f} ps with both ends terminated")
line("bit time at an 80 MHz pixel clock", f"{t_bit * 1e9:.2f}", "ns", f"{t_bit / (Z_ODD * C_LINE):.0f} time constants")
line("LVDS line voltage against the working voltage", "1.6", "V", "common mode 1.2 V + 0.4 V swing; array works to 5.5 V")

print("18.3 enable and backlight PWM")
R_S = 100.0
R_PD = 100e3
I_LEAK = 5e-6
C_CABLE = 100e-12                   # F, cable and panel input (assumed)
line("level while the SoC pad does not drive, at most", f"{R_PD * I_LEAK:.2f}", "V", "100 kohm x 5 uA")
line("current in a pull-down with the line high", f"{3.3 / R_PD * 1e6:.0f}", "uA")
line("edge time constant, 100 ohm x 100 pF", f"{R_S * C_CABLE * 1e9:.0f}", "ns")
F_PWM = 20e3                        # Hz, a usual backlight PWM frequency
line("smallest step of an 8-bit PWM at 20 kHz", f"{1 / F_PWM / 256 * 1e9:.0f}", "ns", "the edge is 20 times faster")
line("pad current into a short on the cable, at most", f"{3.3 / R_S * 1e3:.0f}", "mA", "limited by the 100 ohm")
