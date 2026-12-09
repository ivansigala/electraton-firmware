#!/usr/bin/env python3
"""Sheet 9, audio: the calculations behind the values of the TAS5805M circuit.

Run with plain python3. Every figure printed here is quoted in the sheet's group notes or in the part texts.
Sources: TAS5805M datasheet SLASEH5D (pages in the comments), the FXL0630 inductor table, the i.MX 93 data sheet
(pad pulls and thresholds, table of DC parameters), the EEEFK capacitor sheet.
"""
from math import log10, pi, sin, sqrt

print("Sheet 9: audio amplifier TAS5805M")

# ---------------------------------------------------------------- given
PVDD = [9.0, 12.0, 14.0, 16.0]   # V, the board's supply range; 12 V nominal, 16 V while the bank is charged
RSPK = 8.0                       # ohm, the speaker impedance the parts research assumes
L = 10e-6                        # H, FXL0630-100-M, one per output
DCR = 0.068                      # ohm max, same part
ISAT, IHEAT = 4.9, 3.8           # A, saturation and heating current (the lower pair of the table)
C = 0.68e-6                      # F, output to ground, one per output
RDS = 0.180                      # ohm typ, each output FET (p. 9)
OCP = 5.0                        # A typ, over-current threshold (p. 9)
FSW = 384e3                      # Hz, the lower of the two switching frequencies (768 kHz is the other)
THETA = 0.5                      # idle duty of BD modulation (p. 77)
IQ_PVDD = 0.0325                 # A, idle supply current in play, BD, 10 uH + 0.68 uF, at 13.5 V (p. 8)
IQ_DVDD = 0.018                  # A, logic supply in play (p. 8)
RTH = 29.1                       # K/W junction to ambient, JEDEC 4-layer board (p. 7)

# ---------------------------------------------------------------- output filter
# Each output has L in series and C to ground; the speaker sits between the two outputs. By symmetry each half
# sees half the speaker: a second-order low-pass with f0 = 1 / (2 pi sqrt(L C)) and Q = (R / 2) sqrt(C / L).
f0 = 1 / (2 * pi * sqrt(L * C))
print(f"\nOutput filter, {L * 1e6:.0f} uH + {C * 1e6:.2f} uF per output")
print(f"  cut-off f0 = 1 / (2 pi sqrt(L C)) = {f0 / 1e3:.1f} kHz")
for r in (8.0, 6.0, 4.0):
    q = (r / 2) * sqrt(C / L)
    # gain of the loaded filter at 20 kHz: 1 / sqrt((1 - x^2)^2 + (x / Q)^2), x = f / f0
    x = 20e3 / f0
    g = 1 / sqrt((1 - x * x) ** 2 + (x / q) ** 2)
    print(f"  {r:.0f} ohm speaker: Q = (R / 2) sqrt(C / L) = {q:.2f}; response at 20 kHz {20 * log10(g):+.2f} dB")
att = (FSW / f0) ** 2
print(f"  attenuation at {FSW / 1e3:.0f} kHz = (fsw / f0)^2 = {att:.0f} times ({20 * log10(att):.0f} dB); "
      f"at 768 kHz {20 * log10((768e3 / f0) ** 2):.0f} dB")
f0_low = 1 / (2 * pi * sqrt(L * 0.8 * C))
print(f"  with the capacitor 20 % low (tolerance and bias, not from a datasheet): f0 = {f0_low / 1e3:.1f} kHz")
print("  datasheet table 8-2 (p. 78), 384 kHz: BD modulation needs 4.7 uH up to 12 V and 10 uH above;")
print("  1SPW and hybrid need 10 uH up to 12 V and 15 uH above. So: BD modulation on this board (supply up to 16 V).")

# ---------------------------------------------------------------- output power, supply current, dissipation
# Largest sine before clipping: Vpk = PVDD * R / (R + 2 Rds + 2 DCR); P = Vpk^2 / (2 R) per channel.
# Conduction loss per channel = Irms^2 * (2 Rds) in the amplifier and Irms^2 * (2 DCR) in the two inductors.
# Supply current = (2 P + losses) / PVDD + idle current. Switching losses beyond the idle current are not in the
# datasheet's tables and are not counted.
print(f"\nBoth channels driven with a sine to the clipping limit, {RSPK:.0f} ohm")
print("  PVDD   Vpk    P/ch   Ipk    Irms   I supply  P amp   dT (29.1 K/W)  P inductor")
rows = {}
for v in PVDD:
    vpk = v * RSPK / (RSPK + 2 * RDS + 2 * DCR)
    p = vpk * vpk / (2 * RSPK)
    ipk = vpk / RSPK
    irms = ipk / sqrt(2)
    p_amp = 2 * irms ** 2 * 2 * RDS + IQ_PVDD * v + IQ_DVDD * 3.3
    p_ind = irms ** 2 * DCR
    i_sup = (2 * p + 2 * irms ** 2 * (2 * RDS + 2 * DCR)) / v + IQ_PVDD
    rows[v] = (p, i_sup, p_amp)
    print(f"  {v:4.0f} V {vpk:5.2f} V {p:5.1f} W {ipk:5.2f} A {irms:5.2f} A {i_sup:6.2f} A  {p_amp:5.2f} W  {p_amp * RTH:5.0f} K"
          f"        {p_ind * 1e3:4.0f} mW each")
print("  check against the datasheet: 12 V into 8 ohm gives about 8 W at 1 % distortion (figure 6-15), "
      f"calculated {rows[12.0][0]:.1f} W")
print(f"  driven into clipping (10 % distortion) the power is about 1.25 times higher: {1.25 * rows[12.0][0]:.0f} W per channel "
      f"at 12 V, supply current about {1.25 * rows[12.0][1]:.1f} A")
print(f"  the fuse budget of the specification counts 1.7 A for the amplifier; 16 V at the clipping limit takes {rows[16.0][1]:.2f} A")
print(f"  logic supply: {IQ_DVDD * 1e3:.0f} mA from +3V3 while playing, 5.5 uA in shut-down")

# ---------------------------------------------------------------- peak currents against the limits
print("\nPeak currents (limits: over-current threshold 5 A typ, inductor saturation 4.9 A)")
for v in (12.0, 16.0):
    # p. 77 (1): Ipeak at power-up = PVDD sqrt(C / L) sin(theta / (fsw sqrt(L C)))
    i_up = v * sqrt(C / L) * sin(THETA / (FSW * sqrt(L * C)))
    # p. 77 (2): Ipeak in hard clipping = PVDD (1 - theta) / (fsw L)
    i_clip = v * (1 - THETA) / (FSW * L)
    # ripple at idle: dI = PVDD D (1 - D) / (L fsw), D = 0.5
    ripple = v * 0.25 / (L * FSW)
    i_load = v * RSPK / (RSPK + 2 * RDS + 2 * DCR) / RSPK
    print(f"  {v:.0f} V: power-up {i_up:.2f} A, hard clipping {i_clip:.2f} A, full sine {i_load:.2f} A plus half the ripple "
          f"{ripple / 2:.2f} A = {i_load + ripple / 2:.2f} A")
print("  lowest speaker impedance by the over-current threshold: Vpk / 5 A = "
      f"{12.0 / OCP:.1f} ohm at 12 V, {16.0 / OCP:.1f} ohm at 16 V (the datasheet's table says 6 ohm)")

# ---------------------------------------------------------------- bootstrap and decoupling against the datasheet
print("\nBootstrap and decoupling against the datasheet (8.1.1 p. 77, table 8-4 p. 81)")
for what, ti, here in [
        ("bootstrap, each output to its BST pin", "0.22 uF, 50 V X7R 0603", "220 nF 25 V X7R 0603 (the capacitor only sees the gate supply)"),
        ("PVDD bulk, one per pin pair", "390 uF 35 V electrolytic", "220 uF 35 V, 0.16 ohm, 600 mA ripple at 100 kHz"),
        ("PVDD ceramic, one set per pin pair", "22 uF 35 V", "2 x 10 uF 50 V 1206 (the 12 V rail takes 50 V parts)"),
        ("PVDD high frequency, at the pins", "0.1 uF 50 V 0402", "100 nF 50 V X7R 0402"),
        ("DVDD", "4.7 uF 10 V + 0.1 uF", "4.7 uF 25 V 0805 + 100 nF"),
        ("AVDD (5 V regulator output)", "1 uF 16 V", "1 uF 50 V 0603"),
        ("VR_DIG (1.5 V regulator output)", "1 uF 16 V", "1 uF 50 V 0603")]:
    print(f"  {what:38s} TI: {ti:26s} here: {here}")
# the 220 uF capacitors at audio frequencies: Z = 1 / (2 pi f C), two in parallel
for f in (100.0, 1000.0):
    print(f"  two 220 uF in parallel at {f:.0f} Hz: {1 / (2 * pi * f * 440e-6):.2f} ohm")
print("  so the bass current comes from the 12 V bank and its wiring, not from these capacitors")

# ---------------------------------------------------------------- the address strap and the fault line
# Pin 3 reads the pull-up to DVDD as the I2C address (table 7-5 p. 41): 4.7 k = 0x2C. After that software can make
# the pin the fault output (register 0x61 = 0x0B, then 0x60 = 0x01).
RADR, RSER = 4700.0, 1000.0
RPD_MIN, RPD_MAX, RPU_MIN = 24e3, 87e3, 18e3     # i.MX 93 pad pulls at 3.3 V
VDD = 3.3
print("\nAddress strap and fault line")
print(f"  {RADR / 1e3:.1f} k to +3V3 = address 0x2C (15 k = 0x2D, 47 k = 0x2E, 120 k = 0x2F)")
v_strap = VDD * (RPD_MIN + RSER) / (RADR + RPD_MIN + RSER)
print(f"  with the SOM pad still in its reset state (pull-down, 24 k at the strongest) the pin sits at "
      f"{v_strap:.2f} V = {100 * v_strap / VDD:.0f} % of DVDD: the pad's pull-down must be off before AMP_PDN_N is raised")
# fault active: the pin drives low, VOL <= 20 % of DVDD at 2 mA (p. 8)
vol = 0.2 * VDD
i_low = (VDD - vol) / RADR
v_pad = vol + (VDD - vol) * RSER / (RPU_MIN + RSER)
print(f"  fault low: the pin sinks {i_low * 1e3:.2f} mA (rated at 2 mA), at most {vol:.2f} V; at the pad with its strongest "
      f"pull-up {v_pad:.2f} V, below the 0.99 V low threshold")
print(f"  a wrongly driven pad meets {RSER:.0f} ohm: {VDD / RSER * 1e3:.1f} mA at most")

# ---------------------------------------------------------------- boot straps
# I2S_LRCLK and I2S_DOUT are read at reset. The amplifier's inputs may leak 10 uA (p. 8); the pad pull-down is 87 k
# at the weakest and the boot-switch network of sheet 3 puts 1 k + 100 k to ground beside it.
ILEAK = 10e-6
r_par = RPD_MAX * 101e3 / (RPD_MAX + 101e3)
print("\nBoot straps I2S_LRCLK and I2S_DOUT")
print(f"  10 uA input current into 87 k parallel 101 k = {ILEAK * r_par:.2f} V; into the pad's 87 k alone {ILEAK * RPD_MAX:.2f} V; "
      "low threshold 0.99 V")
print("  series resistors only (33 ohm), no pull on this sheet; the amplifier's logic supply is the SOM's own +3V3")
# 33 ohm with the input and track capacitance
print(f"  33 ohm with 15 pF of track and input: {33 * 15e-12 * 1e9:.2f} ns, against a bit clock period of "
      f"{1e9 / (48e3 * 64):.0f} ns at 48 kHz x 64")

# ---------------------------------------------------------------- power-down line
RPDN = 10e3
print("\nAMP_PDN_N")
print(f"  10 k to ground holds the amplifier off until Linux drives the line; driven high it takes {VDD / RPDN * 1e3:.2f} mA")
print("  start-up order (p. 45): supplies, PDN high, 5 ms, clocks, I2C set-up, 5 ms, play")
