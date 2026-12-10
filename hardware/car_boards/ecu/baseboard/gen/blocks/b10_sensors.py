"""Sheet 10: the sensors of the Cortex-M33 firmware. IMU ICM-42688-P on LPSPI4, barometer BMP581 on LPI2C3,
magnetometer BMM350 on LPI2C4 with its own 1.8 V regulator, and the connector of an external GNSS and compass module
(LPUART3, and the barometer's bus). The sensors run from the SOM's +3V3 and the module from +5V, which is on only
with the SOM, so no part here is powered before the SOM.

The SOM has no pull-ups on the two I2C buses: they are here, 2.2 k each. The magnetometer's core supply is 1.8 V;
its I/O supply is +3V3, so the bus needs no level shifter.

Values: calc/b10_sensors.py. Pin tables: the parts research (rev A section 10, base board section 14), compared with
the datasheets.
"""
from kit import ESD1, NC, C, R, TPT, add, block, flag, group, symbol

B = block(10, "Sensors: IMU on SPI, barometer and magnetometer on I2C with their pull-ups, connector of the GNSS module")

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

# ---------------------------------------------------------------- 10.4 GNSS module connector
# The receiver is not on the board: an external GNSS and compass module (u-blox M10 with patch antenna and IST8310,
# Pixhawk "GPS" port) plugs in here. Pin allocation of J3 of NXP's sensor expansion board (SM10B-GHS-TB), which the
# firmware was brought up on: 1 5 V, 2 host TX, 3 host RX, 4 SCL, 5 SDA, 6 safety switch, 7 switch LED, 8 3.3 V,
# 9 buzzer, 10 ground.
add("J1002", "Connector_Generic_MountingPin:Conn_01x10_MountingPin", "J_GPS",
    "Connector_JST:JST_GH_SM10B-GHS-TB_1x10-1MP_P1.25mm_Horizontal",
    {1: "GPS_5V", 2: "GNSS_RXD_R", 3: "GNSS_TXD_R", 4: "GPS_SCL", 5: "GPS_SDA", 6: NC, 7: NC, 8: "GPS_3V3", 9: NC,
     10: "GND", "MP": "GND"}, B, mpn="SM10B-GHS-TB(LF)(SN)", mfr="JST", lcsc="C2683602",
    spec="JST GH header, 10 positions, 1.25 mm, side entry, SMD, 1 A per contact: the GPS port of Pixhawk-style "
         "modules. 1 = 5 V out, 2 = the SOM's transmit line (module RX), 3 = the SOM's receive line (module TX), "
         "4 = SCL, 5 = SDA, 8 = 3.3 V out, 10 = ground; 6, 7 and 9 (safety switch, its LED, buzzer) are open. Plug "
         "GHR-10V-S")
add("F1001", "Device:Fuse", "1A", "Fuse:Fuse_1206_3216Metric", {1: "+5V", 2: "GPS_5V"}, B,
    mpn="0466001.NRHF", mfr="Littelfuse", lcsc="C151135",
    spec="Fuse 1 A, 63 V, very fast, 1206, 0.075 ohm cold: protects the cable; the +5V rail has no current limit of "
         "its own. The module takes less than 0.2 A")
C("C1031", "2u2", "GPS_5V", "GND", B, fp=C0603, spec="at connector pin 1, as on the reference board")
flag("GPS_5V")
R("R1031", "220", "+3V3", "GPS_3V3", B,
  spec="1%, 0402 (feeds only the module's switch LED; a short on the cable draws 15 mA, 50 mW)")
flag("GPS_3V3")
R("R1032", "33", "GNSS_RXD", "GNSS_RXD_R", B, spec="1%, 0402 (series resistor at the SOM connector; SOM output)")
R("R1033", "4k7", "GNSS_RXD_R", "+3V3", B,
  spec="1%, 0402 (holds the module's RXD high against the SOM pad's pull-down while the SOM is in reset)")
R("R1034", "33", "GNSS_TXD_R", "GNSS_TXD", B, spec="1%, 0402 (series resistor at the connector; the module drives this line)")
R("R1035", "33", "BARO_SCL", "GPS_SCL", B, spec="1%, 0402 (series resistor at the connector)")
R("R1036", "33", "BARO_SDA", "GPS_SDA", B, spec="1%, 0402 (series resistor at the connector)")
for _ref, _net in (("D1001", "GNSS_RXD_R"), ("D1002", "GNSS_TXD_R"), ("D1003", "GPS_SCL"), ("D1004", "GPS_SDA")):
    ESD1(_ref, _net, B, "At the GPS connector, on the cable side of the series resistor")
group(B, "10.4  GNSS and compass module connector (Pixhawk GPS port) on LPUART3 and LPI2C3",
      ["J1002", "F1001", "C1031", "R1031", "R1032", "R1033", "R1034", "R1035", "R1036",
       "D1001", "D1002", "D1003", "D1004"],
      note=["GNSS_RXD is the SOM's output (LPUART3 TX) and goes to pin 2, the module's receive line; pin 3 goes to GNSS_TXD.",
            "The module's I2C (receiver 0x42, compass IST8310 0x0E) shares the barometer's bus (0x46): its 2.2 k pull-ups serve both.",
            "Supply: +5V (5.15 V, on with the SOM) through a 1 A fuse. Module: 4.7 to 5.2 V, less than 0.2 A."])
