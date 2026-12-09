"""Sheet 10: the sensors of the Cortex-M33 firmware. IMU ICM-42688-P on LPSPI4, barometer BMP581 on LPI2C3,
magnetometer BMM350 on LPI2C4 with its own 1.8 V regulator, GNSS receiver MAX-M10S on LPUART3 with the feed of an
active antenna. Everything runs from the SOM's +3V3, so no part here is powered before the SOM.

The SOM has no pull-ups on the two I2C buses: they are here, 2.2 k each. The magnetometer's core supply is 1.8 V;
its I/O supply is +3V3, so the bus needs no level shifter.

Values: calc/b10_sensors.py. Pin tables: the parts research (rev A section 10, base board section 14), compared with
the datasheets.
"""
from kit import NC, C, R, R1206, TPT, add, block, flag, group, symbol

B = block(10, "Sensors: IMU on SPI, barometer and magnetometer on I2C with their pull-ups, GNSS receiver and antenna feed")

C0603 = "Capacitor_SMD:C_0603_1608Metric"

# ---------------------------------------------------------------- 10.1 IMU
# ICM-42688-P, DS-000347 rev. 1.2, table 9 and figure 4 (p. 19), circuit figure 6 and table 10 (p. 20)
IMU = symbol("ICM-42688-P", "U", "Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y", "",
             "6-axis IMU, SPI, LGA-14 2.5 x 3 mm",
             left=[("12", "AP_CS", "input"), ("13", "AP_SCLK", "input"), ("14", "AP_SDI", "input"),
                   ("1", "AP_SDO", "output")],
             right=[("8", "VDD", "power_in"), None, ("4", "INT1", "output"), ("9", "INT2/FSYNC", "bidirectional"), None,
                    ("2", "RESV", "no_connect"), ("3", "RESV", "no_connect"), ("10", "RESV", "no_connect"),
                    ("11", "RESV", "no_connect")],
             top=[("5", "VDDIO", "power_in")],
             bottom=[("6", "GND", "power_in"), ("7", "RESV", "passive")])
add("U1001", IMU, "ICM-42688-P", "Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y",
    {1: "IMU_MISO_R", 2: NC, 3: NC, 4: "IMU_INT1_S", 5: "+3V3", 6: "GND", 7: "GND", 8: "IMU_VDD", 9: "IMU_FSYNC",
     10: NC, 11: NC, 12: "IMU_CS_N", 13: "IMU_SCK_R", 14: "IMU_MOSI_R"}, B,
    mpn="ICM-42688-P", mfr="TDK InvenSense", lcsc="C1850418",
    spec="6-axis IMU on LPSPI4, 4-wire SPI up to 24 MHz. VDD and VDDIO 1.71 to 3.6 V (4 V absolute), 0.88 mA, "
         "-40 to +85 C. Pin 1 is the sensor's data output, pin 14 its input. Pin 7 to ground, pins 2, 3, 10, 11 open. "
         "Keep away from the inductors, the amplifier and the mounting holes; no vias under it. The firmware was "
         "written for the ICM-42686-P: check its scale factors and identity value")
R("R1001", "10", "+3V3", "IMU_VDD", B,
  spec="1%, 0402 (supply filter with 2.3 uF: 6.9 kHz, 8.8 mV drop; also keeps the ramp slower than the 10 us minimum)")
C("C1001", "100n", "IMU_VDD", "GND", B, spec="VDD, pin 8 (datasheet C1)")
C("C1002", "2u2", "IMU_VDD", "GND", B, fp=C0603, spec="VDD, pin 8 (datasheet C2)")
C("C1003", "10n", "+3V3", "GND", B, spec="VDDIO, pin 5 (datasheet C3)")
TPT("TP1001", "IMU_VDD", B)
flag("IMU_VDD")
R("R1002", "33", "IMU_SCK", "IMU_SCK_R", B, spec="1%, 0402 (series resistor at the SOM connector)")
R("R1003", "33", "IMU_MOSI", "IMU_MOSI_R", B, spec="1%, 0402 (series resistor at the SOM connector)")
R("R1004", "33", "IMU_MISO_R", "IMU_MISO", B, spec="1%, 0402 (series resistor at the sensor, which drives this line)")
TPT("TP1002", "IMU_SCK_R", B)
TPT("TP1003", "IMU_MOSI_R", B)
TPT("TP1004", "IMU_MISO_R", B)
TPT("TP1005", "IMU_CS_N", B)
R("R1005", "0", "IMU_INT1_S", "IMU_INT1", B, spec="link, fitted: interrupt 1 to the SOM (GPIO_IO26)")
TPT("TP1006", "IMU_INT1_S", B)
TPT("TP1007", "IMU_INT1", B)
R("R1006", "0", "IMU_FSYNC", "GND", B,
  spec="link, fitted: pin 9 to ground, as the datasheet asks when FSYNC is not used. The firmware must not make "
       "INT2 an output while it is fitted")
TPT("TP1008", "IMU_FSYNC", B)
group(B, "10.1  IMU ICM-42688-P on LPSPI4",
      ["U1001", "TP1005", "R1002", "TP1002", "R1003", "TP1003", "R1004", "TP1004", "R1001", "C1001", "C1002", "TP1001",
       "R1005", "TP1006", "TP1007", "R1006", "TP1008", "C1003"],
      note=["VDD through 10 ohm into 2.2 uF + 100 nF: corner 1 / (2 pi R C) = 6.9 kHz, 55 times less ripple at 384 kHz, 8.8 mV drop.",
            "The datasheet allows 10 mV of supply noise and a ramp of 0.01 to 3 ms; the filter alone gives 51 us.",
            "33 ohm at the source of each fast line. Pin 1 (SDO) is the sensor's output = IMU_MISO."])

# ---------------------------------------------------------------- 10.2 barometer
# BMP581, BST-BMP581-DS004-13, table 28 and figure 23 (p. 46), I2C connection figure 26 (p. 48)
BARO = symbol("BMP581", "U", "vcu:BMP581_LGA-10_2x2mm_P0.5mm", "", "Barometer, I2C, LGA-10 2 x 2 mm",
              left=[None, ("2", "SCK", "input"), ("4", "SDI", "bidirectional"), None],
              right=[None, ("7", "INT", "output"), ("5", "SDO", "bidirectional"), None],
              top=[None, ("10", "VDD", "power_in"), ("1", "VDDIO", "power_in"), ("6", "CSB", "input"), None],
              bottom=[None, ("3", "VSS", "power_in"), ("8", "VSS", "power_in"), ("9", "VSS", "power_in"), None])
add("U1002", BARO, "BMP581", "vcu:BMP581_LGA-10_2x2mm_P0.5mm",
    {1: "+3V3", 2: "BARO_SCL", 3: "GND", 4: "BARO_SDA", 5: "BARO_ADDR", 6: "+3V3", 7: "BARO_INT", 8: "GND", 9: "GND",
     10: "+3V3"}, B, mpn="BMP581", mfr="Bosch Sensortec", lcsc="C5362283",
    spec="Barometer on LPI2C3, address 0x46 (SDO low). VDD 1.71 to 3.6 V, VDDIO 1.08 to 3.6 V (4.3 V absolute), "
         "260 uA peak, -40 to +85 C. CSB to VDDIO selects I2C. The port hole is on top: nothing may cover it, no "
         "coating, no cleaner. Footprint from the datasheet's figure 32: pads 0.325 x 0.30 mm, no copper and no vias "
         "under the part")
C("C1011", "100n", "+3V3", "GND", B, spec="VDD, pin 10")
C("C1012", "100n", "+3V3", "GND", B, spec="VDDIO, pin 1")
R("R1011", "2k2", "BARO_SCL", "+3V3", B, spec="1%, 0402 (I2C pull-up: 1.5 mA, 93 ns rise with 50 pF)")
R("R1012", "2k2", "BARO_SDA", "+3V3", B, spec="1%, 0402 (I2C pull-up: 1.5 mA, 93 ns rise with 50 pF)")
TPT("TP1011", "BARO_SCL", B)
TPT("TP1012", "BARO_SDA", B)
R("R1013", "0", "BARO_ADDR", "GND", B, spec="link, fitted: SDO low = address 0x46, the one the firmware uses")
R("R1014", "0", "BARO_ADDR", "+3V3", B, dnp=True, spec="link, not fitted: SDO high = address 0x47. Never fit both")
TPT("TP1014", "BARO_ADDR", B)
R("R1015", "100k", "BARO_INT", "GND", B, spec="1%, 0402 (the interrupt pin never floats, whatever the firmware sets)")
TPT("TP1013", "BARO_INT", B)
group(B, "10.2  Barometer BMP581 on LPI2C3, with the bus pull-ups",
      ["U1002", "R1011", "TP1011", "R1012", "TP1012", "R1015", "TP1013", "R1013", "R1014", "TP1014", "C1011", "C1012"],
      note=["Pull-ups 2.2 k: 1.5 mA with a line low (3 mA allowed). Rise time 0.8473 R C = 93 ns with an estimated 50 pF;",
            "400 kHz allows 300 ns (161 pF), 100 kHz 1000 ns. The SOM has no pull-ups on this bus.",
            "Address 0x46 by the link to ground. CSB high = I2C."])

# ---------------------------------------------------------------- 10.3 magnetometer and its regulator
# BMM350, BST-BMM350-DS002-29, chapter 6 (p. 23): balls seen from the marking side
MAG = symbol("BMM350", "U", "vcu:BMM350_WLCSP-9_1.28x1.28mm_P0.4mm", "", "Magnetometer, I2C, WLCSP-9, 0.4 mm pitch",
             left=[None, ("A3", "SCK", "input"), ("A2", "SDA", "bidirectional"), None, None],
             right=[("C1", "VDD", "power_in"), None, ("A1", "INT", "output"), ("C2", "CRST", "passive"), None],
             top=[("B3", "VDDIO", "power_in")],
             bottom=[None, ("B1", "GND", "power_in"), ("B2", "ADSEL", "input"), ("C3", "BYPASS", "passive"), None])
add("U1003", "Regulator_Linear:XC6206PxxxMR", "XC6206P182MR", "Package_TO_SOT_SMD:SOT-23-3",
    {1: "GND", 2: "+1V8_MAG", 3: "+3V3"}, B, mpn="XC6206P182MR-G", mfr="Torex", lcsc="C2831490",
    spec="1.8 V regulator for the magnetometer's core, SOT-23 (1 = ground, 2 = output, 3 = input). Output 1.764 to "
         "1.836 V, input up to 6 V, 80 mA, 1 uA own current. Dissipation 1.3 mW average, 34 mW in the sensor's 20 mA "
         "peaks, of 250 mW")
C("C1021", "1u", "+3V3", "GND", B, spec="regulator input")
C("C1022", "1u", "+1V8_MAG", "GND", B, spec="regulator output")
TPT("TP1021", "+1V8_MAG", B)
R("R1023", "0", "+1V8", "+1V8_MAG", B, dnp=True,
  spec="link, not fitted: the SOM's 1.8 V in place of the regulator. Fit only with U1003 removed")
add("U1004", MAG, "BMM350", "vcu:BMM350_WLCSP-9_1.28x1.28mm_P0.4mm",
    {"A1": "MAG_INT", "A2": "MAG_SDA", "A3": "MAG_SCL", "B1": "GND", "B2": "GND", "B3": "+3V3", "C1": "+1V8_MAG",
     "C2": "MAG_CRST", "C3": "GND"}, B, mpn="BMM350", mfr="Bosch Sensortec", lcsc="C17225907",
    spec="Magnetometer on LPI2C4, address 0x14 (ADSEL low, routed from the centre ball straight to ball B1). "
         "VDD 1.72 to 1.98 V, 2.0 V ABSOLUTE: never on +3V3. VDDIO 1.72 to 3.6 V (3.6 V absolute). 0.35 mA, peaks of "
         "20 mA. WLCSP-9, 0.4 mm pitch, pads 0.25 mm. Place it as far from the amplifier outputs, the inductors and "
         "the 12 V input as the board allows; no steel or nickel near it; calibrate in the car with everything "
         "running")
C("C1023", "100n", "+1V8_MAG", "GND", B, spec="VDD, ball C1")
C("C1024", "100n", "+3V3", "GND", B, spec="VDDIO, ball B3")
C("C1025", "2u2", "MAG_CRST", "GND", B,
  spec="CRST, ball C2: pulses of 400 mA for under 1 us, so right at the balls C2 and B1. Bosch names Samsung "
       "CL05A225KO5NQN and Taiyo Yuden MSASL105SB5225KFNA01; this is the stocked type of the same size and value")
R("R1021", "2k2", "MAG_SCL", "+3V3", B, spec="1%, 0402 (I2C pull-up: 1.5 mA, 93 ns rise with 50 pF)")
R("R1022", "2k2", "MAG_SDA", "+3V3", B, spec="1%, 0402 (I2C pull-up: 1.5 mA, within the 2 mA of the sensor's output)")
TPT("TP1022", "MAG_SCL", B)
TPT("TP1023", "MAG_SDA", B)
TPT("TP1024", "MAG_INT", B)
group(B, "10.3  Magnetometer BMM350 on LPI2C4, its 1.8 V regulator and the bus pull-ups",
      ["C1021", "U1003", "C1022", "C1023", "TP1021", "R1023", "U1004", "R1021", "TP1022", "R1022", "TP1023", "TP1024",
       "C1025", "C1024"],
      note=["Core supply 1.8 V (1.72 to 1.98 V, 2.0 V absolute) from its own regulator: (3.47 - 1.76 V) x 0.75 mA = 1.3 mW, 34 mW at 20 mA.",
            "VDDIO = +3V3, so the bus is at 3.3 V on both sides: no level shifter. Pull-ups 2.2 k as on the barometer's bus.",
            "Address 0x14 (ADSEL to ground). 2.2 uF at CRST, nothing else on that ball."])

# ---------------------------------------------------------------- 10.4 GNSS receiver
# MAX-M10S, data sheet UBX-20035208 R08, table 10 (p. 9). KiCad has RF_GPS:MAX-M10S with the same pin numbers, but
# it puts VCC_RF, V_IO and V_BCKP on the top edge, where only labels can be attached and three of them would touch.
# V_BCKP is a supply input; it is typed passive here because it stays open (a test pad only).
GNSS = symbol("MAX-M10S", "U", "RF_GPS:ublox_MAX", "", "GNSS receiver, UART, LCC-18",
              left=[("7", "V_IO", "power_in"), None, ("3", "RXD", "input"), ("2", "TXD", "output"), None,
                    ("5", "EXTINT", "input"), ("9", "RESET_N", "input"), ("18", "SAFEBOOT_N", "input"), None,
                    ("16", "SDA", "bidirectional"), ("17", "SCL", "input"), ("15", "VIO_SEL", "input")],
              right=[("11", "RF_IN", "input"), None, ("14", "VCC_RF", "power_out"), None, ("13", "LNA_EN", "output"),
                     ("4", "TIMEPULSE", "output"), None, ("6", "V_BCKP", "passive")],
              top=[("8", "VCC", "power_in")],
              bottom=[None, ("1", "GND", "power_in"), ("10", "GND", "power_in"), ("12", "GND", "power_in"), None])
add("U1005", GNSS, "MAX-M10S", "RF_GPS:ublox_MAX",
    {1: "GND", 2: "GNSS_TXD_R", 3: "GNSS_RXD_R", 4: "GNSS_TIMEPULSE", 5: "GNSS_EXTINT", 6: "GNSS_VBCKP", 7: "GNSS_VIO",
     8: "+3V3", 9: "GNSS_RESET_N", 10: "GND", 11: "GNSS_RF_IN", 12: "GND", 13: "GNSS_LNA_EN", 14: "GNSS_VCC_RF",
     15: NC, 16: NC, 17: NC, 18: "GNSS_SAFEBOOT_N"}, B, mpn="MAX-M10S-00B", mfr="u-blox", lcsc="C4153167",
    spec="GNSS receiver on LPUART3, 9600 baud at delivery. VCC 1.76 to 3.6 V (no more than 0.2 ohm in series), V_IO "
         "2.7 to 3.6 V with VIO_SEL open and never above VCC, 13 mA acquiring, 100 mA inrush, -40 to +85 C. TXD (pin "
         "2) goes to the net GNSS_TXD, which is the SOM's input. TIMEPULSE low at start-up means safe boot. SDA, SCL "
         "and VIO_SEL stay open. 50 ohm line to the antenna connector, solid ground under the module")
R("R1031", "0", "+3V3", "GNSS_VIO", B,
  spec="link, fitted. V_IO may rise no faster than 25 us/V (3.3 V in 82 us) or the module can be damaged: if the "
       "SOM's 3.3 V is found faster, fit 10 ohm here (100 us with C1031)")
C("C1031", "10u", "GNSS_VIO", "GND", B, spec="V_IO, pin 7")
C("C1032", "100n", "GNSS_VIO", "GND", B, spec="V_IO, at pin 7")
TPT("TP1031", "GNSS_VIO", B)
flag("GNSS_VIO")
C("C1033", "10u", "+3V3", "GND", B, spec="VCC, pin 8: the 100 mA inrush")
C("C1034", "100n", "+3V3", "GND", B, spec="VCC, at pin 8")
R("R1032", "33", "GNSS_RXD", "GNSS_RXD_R", B, spec="1%, 0402 (series resistor at the SOM connector; SOM output)")
R("R1033", "4k7", "GNSS_RXD_R", "+3V3", B,
  spec="1%, 0402 (holds the module's RXD high, 2.8 V, against the SOM pad's pull-down while the SOM is in reset)")
R("R1034", "33", "GNSS_TXD_R", "GNSS_TXD", B, spec="1%, 0402 (series resistor at the module, which drives this line)")
TPT("TP1032", "GNSS_RXD_R", B)
TPT("TP1033", "GNSS_TXD_R", B)
TPT("TP1034", "GNSS_EXTINT", B)
TPT("TP1035", "GNSS_RESET_N", B)
TPT("TP1036", "GNSS_SAFEBOOT_N", B)
TPT("TP1037", "GNSS_LNA_EN", B)
TPT("TP1038", "GNSS_TIMEPULSE", B)
TPT("TP1039", "GNSS_VBCKP", B)                 # V_BCKP is left open, as the manual asks when no backup supply is fitted
add("D1001", "Device:LED", "green", "LED_SMD:LED_0603_1608Metric", {1: "GNSS_TIMEPULSE", 2: "GNSS_PPS_LED"}, B,
    mpn="KT-0603G", mfr="KENTO", lcsc="C12624",
    spec="Time pulse, lit while the pin is low. Anode to +3V3, never to ground: a load to ground would hold "
         "TIMEPULSE low at start-up (safe boot)")
R("R1038", "1k", "+3V3", "GNSS_PPS_LED", B, spec="1%, 0402 (LED current 0.4 mA; the pin sinks 4 mA)")
group(B, "10.4  GNSS receiver MAX-M10S on LPUART3",
      ["U1005", "R1031", "C1031", "C1032", "TP1031", "R1033", "R1032", "TP1032", "R1034", "TP1033", "TP1034", "TP1035",
       "TP1036", "TP1037", "TP1038", "D1001", "R1038", "TP1039", "C1033", "C1034"],
      note=["GNSS_RXD is the SOM's output (LPUART3 TX) and goes to the module's RXD; the module's TXD goes to GNSS_TXD.",
            "V_IO ramp limit 25 us/V: link R1031 takes 10 ohm if the SOM's rail is faster. V_BCKP is open (test pad): cold start.",
            "The time pulse LED hangs from +3V3: a low on TIMEPULSE at start-up would mean safe boot."])

# ---------------------------------------------------------------- 10.5 antenna feed
for ref in ("R1035", "R1036"):
    R(ref, "47", "GNSS_VCC_RF", "GNSS_ANT_BIAS", B, fp=R1206,
      spec="1%, 1206, 0.25 W (two in parallel = 23.5 ohm: a shorted antenna cable draws 136 mA, 0.22 W each)")
C("C1035", "10n", "GNSS_ANT_BIAS", "GND", B, spec="RF ground of the bias feed (u-blox C14)")
TPT("TP1040", "GNSS_ANT_BIAS", B)
add("L1001", "Device:L", "27n", "Inductor_SMD:L_0402_1005Metric", {1: "GNSS_ANT_BIAS", 2: "GNSS_RF"}, B,
    mpn="LQG15HS27NJ02D", mfr="Murata", lcsc="C12669",
    spec="NOT VERIFIED: rated current and self-resonance (no datasheet in the folder). 27 nH 5 %, 0402, the bias "
         "inductor of u-blox's reference design (L3), which names this Murata series")
R("R1037", "0", "GNSS_RF_IN", "GNSS_RF", B,
  spec="in the RF line; the position takes a 47 pF C0G instead (u-blox C18). Not needed: the module has its own DC block")
add("J1001", "Connector:Conn_Coaxial", "GNSS antenna", "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical",
    {1: "GNSS_RF", 2: "GND"}, B, mpn="U.FL-R-SMT-1(80)", mfr="Hirose", lcsc="C88374",
    spec="U.FL receptacle for the active antenna's pigtail: centre = RF with 3.2 V bias, both side pads ground. A "
         "few tens of matings; the pigtail needs strain relief in the car")
group(B, "10.5  GNSS antenna feed: bias for an active antenna, connector",
      ["J1001", "L1001", "C1035", "TP1040", "R1035", "R1036", "R1037"],
      note=["VCC_RF = VCC - 0.1 V = 3.2 V. Limit 2 x 47 ohm = 23.5 ohm: shorted cable 136 mA (pin limit 250 mA), 0.22 W per resistor.",
            "Antenna at 15 mA sees 2.85 V; one that needs 2.7 V may draw 21 mA. 27 nH and 10 nF keep the signal out of the supply."])
