#!/usr/bin/env python3
"""Pin allocation of the VCU base board on the SOM's four connectors.

ALLOC maps a net name of the SOM (the names of NXP's SOM schematic) to
(function on the base board, owner, net on the base board).
The connector pin numbers are NOT typed here: they are read from a pin list
(connector, pin, SOM net), so a typing error cannot move a signal. The pin list is the
first three columns of gen/data/som_pins.json, which this script also writes.

    python3 tools/pin_alloc.py gen/data/som_pins.json           prints the Markdown tables (specification section 5)
    python3 tools/pin_alloc.py gen/data/som_pins.json --check   exits 1 if a SOM net has no allocation
    python3 tools/pin_alloc.py gen/data/som_pins.json --json    the table as data; redirect to a new file, then replace the old one
"""
import json, sys, collections

NC = "not connected"
TP = "test pad only"
ALLOC = {
 # supplies
 "BB_VSYS_5V": ("5.2 V into the SOM", "power", "+5V2_SOM"),
 "GND": ("ground", "power", "GND"),
 "VDD_3V3": ("3.3 V from the SOM: all base-board logic", "power", "+3V3"),
 "VDD_1V8": ("1.8 V from the SOM: PHY I/O pull-ups, JTAG reference, M.2 signalling", "power", "+1V8"),
 "VSD2_3V3": ("microSD card supply, switched by the SOM", "power", "+3V3_SD"),
 "NVCC_SD2": ("reference of the card-detect pull-up (1.8 or 3.3 V)", "power", "NVCC_SD2"),
 "NVCC_GPIO": (TP, "-", "TP_NVCC_GPIO"),
 "NVCC_AON": (TP, "-", "TP_NVCC_AON"),
 "NVCC_BBSM_1V8": (TP, "-", "TP_NVCC_BBSM"),
 "VMEAS_3V3": ("3.3 V into the SOM's measurement circuit, from +3V3 through a Schottky; without it the SOM's supply switches stay open", "power", "VMEAS_3V3"),
 # consoles, boot straps 0 and 1
 "UART1_TXD": ("LPUART1 TX, Linux console, to the debug bridge through the buffer. BOOT strap 0", "Linux", "CON_A55_TX"),
 "UART1_RXD": ("LPUART1 RX, Linux console", "Linux", "CON_A55_RX"),
 "UART2_TXD": ("LPUART2 TX, M33 console, to the debug bridge through the buffer. BOOT strap 1 (10 k pull-up on the SOM)", "M33", "CON_M33_TX"),
 "UART2_RXD": ("LPUART2 RX, M33 console", "M33", "CON_M33_RX"),
 # I2C
 "I2C1_SDA": ("LPI2C1: amplifier control, RTC. Pull-ups are on the SOM", "Linux", "I2C1_SDA"),
 "I2C1_SCL": ("LPI2C1", "Linux", "I2C1_SCL"),
 "I2C2_SDA": ("the PMIC's bus: " + TP, "-", "TP_I2C2_SDA"),
 "I2C2_SCL": ("the PMIC's bus: " + TP, "-", "TP_I2C2_SCL"),
 "PMIC_SCLL": ("I2C1 at 1.8 V, to the M.2 card's I/O expander (pin 60) through a 0 ohm link", "Linux", "I2C1_SCL_1V8"),
 "PMIC_SDAL": ("I2C1 at 1.8 V, to the M.2 card's I/O expander (pin 58) through a 0 ohm link", "Linux", "I2C1_SDA_1V8"),
 "PMIC_SCLH": ("same node as I2C1_SCL on the SOM: " + NC, "-", ""),
 "PMIC_SDAH": ("same node as I2C1_SDA on the SOM: " + NC, "-", ""),
 # traction CAN on FlexCAN1, I2S on SAI1 (straps 2 and 3)
 "PDM_CLK": ("FlexCAN1 TX to the isolated transceiver (traction bus, can0)", "Linux", "CANA_TXD"),
 "PDM_DATA0": ("FlexCAN1 RX from the isolated transceiver", "Linux", "CANA_RXD"),
 "PDM_DATA1": ("VBUS enable of the USB host port (high = on, 100 k pull-down: off at reset)", "Linux", "USBH_VBUS_EN"),
 "SAI1_TXFS": ("SAI1 frame clock to the amplifier. BOOT strap 2", "Linux", "I2S_LRCLK"),
 "SAI1_TXC": ("SAI1 bit clock to the amplifier", "Linux", "I2S_BCLK"),
 "SAI1_TXD0": ("SAI1 data to the amplifier. BOOT strap 3", "Linux", "I2S_DOUT"),
 "SAI1_RXD0": ("VTX-port PHY reset (low = reset), through a link; the PHY starts on its own pull-up without it", "Linux", "ETH2_RST_N"),
 "WDOG_B": (TP, "-", "TP_WDOG_B"),
 # GPIO pads, 3.3 V
 "GPIO_IO00": ("LPI2C3 SDA, barometer", "M33", "BARO_SDA"),
 "GPIO_IO01": ("LPI2C3 SCL, barometer", "M33", "BARO_SCL"),
 "GPIO_IO02": ("LPI2C4 SDA, magnetometer", "M33", "MAG_SDA"),
 "GPIO_IO03": ("LPI2C4 SCL, magnetometer", "M33", "MAG_SCL"),
 "GPIO_IO04": ("LPUART6 TX to the VTX", "M33", "VTX_TX"),
 "GPIO_IO05": ("LPUART6 RX from the VTX", "M33", "VTX_RX"),
 "GPIO_IO06": ("amplifier power-down (low = off, pulled down)", "Linux", "AMP_PDN_N"),
 "GPIO_IO07": ("amplifier fault (low = fault, pulled up)", "Linux", "AMP_FAULT_N"),
 "GPIO_IO08": ("TPM6 channel 0: LVDS backlight PWM", "Linux", "LVDS_BL_PWM"),
 "GPIO_IO09": ("LVDS backlight and panel enable (pulled down)", "Linux", "LVDS_EN"),
 "GPIO_IO10": ("enable of the M.2 socket's 3.3 V buck (high = on, 100 k to ground)", "Linux", "M2_3V3_EN"),
 "GPIO_IO11": ("M.2 pin 56, the card's power-down input (high = card on, 100 k to ground); raised at least 1 ms after the 3.3 V is up", "Linux", "M2_PD_N"),
 "GPIO_IO12": ("LPUART8 TX to the SmartShunt through the isolator (link not fitted)", "Linux", "VED_TX"),
 "GPIO_IO13": ("LPUART8 RX, VE.Direct data from the SmartShunt", "Linux", "VED_RX"),
 "GPIO_IO14": ("LPUART3 TX to the GNSS receiver", "M33", "GNSS_RXD"),
 "GPIO_IO15": ("LPUART3 RX from the GNSS receiver", "M33", "GNSS_TXD"),
 "GPIO_IO16": ("isolated input 4 (controller key line), low = voltage present", "Linux", "ISO_IN4_N"),
 "GPIO_IO17": ("isolated input 5 (spare), low = voltage present", "Linux", "ISO_IN5_N"),
 "GPIO_IO18": ("LPSPI4 PCS0, IMU chip select", "M33", "IMU_CS_N"),
 "GPIO_IO19": ("LPSPI4 SIN, data from the IMU", "M33", "IMU_MISO"),
 "GPIO_IO20": ("LPSPI4 SOUT, data to the IMU", "M33", "IMU_MOSI"),
 "GPIO_IO21": ("LPSPI4 SCK", "M33", "IMU_SCK"),
 "GPIO_IO22": ("BMS Load disconnect, low = BMS output high = discharge allowed", "Linux", "BMS_LOAD_OK_N"),
 "GPIO_IO23": ("BMS Charge disconnect, low = BMS output high = charge allowed", "Linux", "BMS_CHG_OK_N"),
 "GPIO_IO24": ("BMS Pre-alarm, low = BMS output high = pre-alarm", "Linux", "BMS_PREALARM_N"),
 "GPIO_IO25": ("FlexCAN2 TX to the chassis transceiver (can1)", "Linux", "CANB_TXD"),
 "GPIO_IO26": ("IMU interrupt 1, through a link", "M33", "IMU_INT1"),
 "GPIO_IO27": ("FlexCAN2 RX from the chassis transceiver", "Linux", "CANB_RXD"),
 "GPIO_IO28": ("network-port PHY interrupt (low = active)", "Linux", "ETH_INT_N"),
 "GPIO_IO29": ("network-port PHY reset (low = reset, pulled down)", "Linux", "ETH_RST_N"),
 # microSD on uSDHC2
 "SD2_CLK": ("microSD clock", "Linux", "SD2_CLK"), "SD2_CMD": ("microSD command", "Linux", "SD2_CMD"),
 "SD2_DATA0": ("microSD data 0", "Linux", "SD2_DATA0"), "SD2_DATA1": ("microSD data 1", "Linux", "SD2_DATA1"),
 "SD2_DATA2": ("microSD data 2", "Linux", "SD2_DATA2"), "SD2_DATA3": ("microSD data 3", "Linux", "SD2_DATA3"),
 "SD2_NCD": ("microSD card detect (pull-up to NVCC_SD2)", "Linux", "SD2_CD_N"),
 # M.2 SDIO on uSDHC3, 1.8 V
 "SD3_CLK": ("M.2 SDIO clock, 1.8 V", "Linux", "M2_SDIO_CLK"), "SD3_CMD": ("M.2 SDIO command, 1.8 V, pull-up to +1V8", "Linux", "M2_SDIO_CMD"),
 "SD3_DATA0": ("M.2 SDIO data 0, 1.8 V, pull-up to +1V8", "Linux", "M2_SDIO_D0"), "SD3_DATA1": ("M.2 SDIO data 1, 1.8 V, pull-up to +1V8", "Linux", "M2_SDIO_D1"),
 "SD3_DATA2": ("M.2 SDIO data 2, 1.8 V, pull-up to +1V8", "Linux", "M2_SDIO_D2"), "SD3_DATA3": ("M.2 SDIO data 3, 1.8 V, pull-up to +1V8", "Linux", "M2_SDIO_D3"),
 # PMIC and control
 "PMIC_NINT": ("PMIC interrupt, open drain: pull-up to +1V8, to CLKO2 used as a GPIO (Linux's PMIC driver needs it)", "Linux", "PMIC_INT_N"),
 "PMIC_32K_OUT": (TP + " (the radio card, revision A3, needs no slow clock)", "-", "TP_PMIC_32K"),
 "PMIC_ON_REQ": (TP, "-", "TP_PMIC_ON_REQ"), "PMIC_STBY_REQ": (TP, "-", "TP_PMIC_STBY_REQ"),
 "ONOFF": ("on/off push button to ground (1.8 V backup domain)", "-", "ONOFF"),
 "SYS_NRST": ("reset push button to ground (PMIC cold reset)", "-", "SYS_NRST"),
 "POR_B": ("test pad and the debug header's reset pin through a diode (1.8 V)", "-", "POR_B"),
 # 1.8 V clock-out pads used as GPIO
 "CLKO01": ("M.2 pin 21, Wi-Fi wake to host (1.8 V open drain, 10 k to +1V8)", "Linux", "M2_WL_WAKE_N"),
 "CLKO02": ("PMIC interrupt input (1.8 V)", "Linux", "PMIC_INT_N"),
 "CLKO03": ("M.2 pin 23, Wi-Fi enable (1.8 V, high = on, 100 k to ground)", "Linux", "M2_WL_EN"),
 "CLKO04": ("RTC interrupt (open drain, pull-up to +1V8)", "Linux", "RTC_INT_N"),
 # JTAG, 1.8 V
 "JTAG_TDO": ("debug header; link option to the M.2 UART (LPUART5)", "debug", "JTAG_TDO"),
 "JTAG_TCK": ("debug header; link option to the M.2 UART", "debug", "JTAG_TCK"),
 "JTAG_TMS": ("debug header; link option to the M.2 UART", "debug", "JTAG_TMS"),
 "JTAG_TDI": ("debug header; link option to the M.2 UART", "debug", "JTAG_TDI"),
 # Ethernet 1, RGMII 1.8 V
 **{f"ENET1_{s}": (f"RGMII to the network port's PHY, 1.8 V", "Linux", f"ETH_{s}") for s in
    ("MDC", "MDIO", "TD0", "TD1", "TD2", "TD3", "TX_CTL", "TXC", "RD0", "RD1", "RD2", "RD3", "RX_CTL", "RXC")},
 **{f"ENET2_{s}": (f"RGMII to the VTX port's PHY, 1.8 V", "Linux", f"ETH2_{s}") for s in
    ("MDC", "MDIO", "TD0", "TD1", "TD2", "TD3", "TX_CTL", "TXC", "RD0", "RD1", "RD2", "RD3", "RX_CTL", "RXC")},
 # USB
 "USB1_DN": ("USB-C device port, D-", "Linux", "USB1_DN"), "USB1_DP": ("USB-C device port, D+", "Linux", "USB1_DP"),
 "USB1_ID": (TP, "-", "TP_USB1_ID"),
 "USB1_VBUS_3V3": ("3.3 V logic: high when the device port's VBUS is present", "Linux", "USB1_VBUS_DET"),
 "USB1_RXN": ("ends on a no-connect ball: " + NC, "-", ""), "USB1_RXP": ("ends on a no-connect ball: " + NC, "-", ""),
 "USB1_TXN": ("ends on a no-connect ball: " + NC, "-", ""), "USB1_TXP": ("ends on a no-connect ball: " + NC, "-", ""),
 "USB2_DN": ("USB-C host port, D-", "Linux", "USB2_DN"), "USB2_DP": ("USB-C host port, D+", "Linux", "USB2_DP"),
 "USB2_ID": (TP, "-", "TP_USB2_ID"),
 "USB2_VBUS_3V3": ("host port: reads its own VBUS through 68 k / 100 k", "Linux", "USB2_VBUS_DET"),
 # LVDS
 **{n: ("LVDS to the display connector, 100 ohm pair", "Linux", n) for n in
    ("LVDS_TX0_P", "LVDS_TX0_N", "LVDS_TX1_P", "LVDS_TX1_N", "LVDS_TX2_P", "LVDS_TX2_N", "LVDS_TX3_P", "LVDS_TX3_N", "LVDS_CLK_P", "LVDS_CLK_N")},
 # not used
 **{n: ("MIPI DSI, not used: " + NC, "-", "") for n in
    ("DSI_CLK_N", "DSI_CLK_P", "DSI_D0_N", "DSI_D0_P", "DSI_D1_N", "DSI_D1_P", "DSI_D2_N", "DSI_D2_P", "DSI_D3_N", "DSI_D3_P")},
 **{n: ("MIPI CSI, not used: " + NC, "-", "") for n in ("CSI_D0_P", "CSI_D0_N", "CSI_D1_P", "CSI_D1_N", "CSI_CLK_P", "CSI_CLK_N")},
 "CLKIN1": (NC + " (100 k to ground on the SOM)", "-", ""), "CLKIN2": (NC + " (100 k to ground on the SOM)", "-", ""),
 "TAMPER0": ("100 k to ground, as NXP's base board", "-", "TAMPER0"), "TAMPER1": ("100 k to ground, as NXP's base board", "-", "TAMPER1"),
 "ADC_IN0": ("12 V input voltage through a divider (1.8 V full scale)", "Linux", "VIN_SENSE"),
 "ADC_IN1": ("5.2 V rail through a divider", "Linux", "V5_SENSE"),
 "ADC_IN2": ("CC1 of the USB host port through a 150 k / 100 k divider: software sees a device attach", "Linux", "USBH_CC1_SENSE"),
 "ADC_IN3": ("CC2 of the USB host port through a 150 k / 100 k divider", "Linux", "USBH_CC2_SENSE"),
 "N115339742": ("unnamed net on the SOM: " + NC, "-", ""),
 # measurement connector
 "FT_SCL": (TP, "-", "TP_FT_SCL"), "FT_SDA": (TP, "-", "TP_FT_SDA"), "FT_IO_NINT": (TP, "-", "TP_FT_NINT"),
 "FT_IO_NRST": (TP, "-", "TP_FT_NRST"), "FT_EECLK": (NC, "-", ""), "FT_EEDATA": (NC, "-", ""), "FT_EECS": (NC, "-", ""),
 "NC": (NC, "-", ""),
}

def main():
    conn = json.load(open(sys.argv[1]))
    if isinstance(conn, list):      # gen/data/som_pins.json: rows [connector, pin, SOM net, ...]
        rows, conn = conn, {}
        for r in rows:
            conn.setdefault(r[0], {})[str(r[1])] = r[2]
    unknown = sorted({n for d in conn.values() for n in d.values()} - set(ALLOC))
    if unknown:
        print("SOM nets with no allocation:", unknown, file=sys.stderr); sys.exit(1)
    if "--json" in sys.argv:        # for gen/blocks/b03_som_connectors.py: [connector, pin, SOM net, base-board net, use]
        rows = [[ref, int(k), v, ALLOC[v][2], ALLOC[v][0]] for ref in ("J801", "J802", "J803", "J901")
                for k, v in sorted(conn[ref].items(), key=lambda kv: int(kv[0]))]
        json.dump(rows, sys.stdout, indent=0); return
    if "--check" in sys.argv:
        print("all", sum(len(d) for d in conn.values()), "pins allocated"); return
    for ref in ("J801", "J802", "J803", "J901"):
        d = {int(k): v for k, v in conn[ref].items()}
        print(f"\n### {ref} ({len(d)} pins)\n\n| Pins | SOM net | Use on the base board | Owner | Base-board net |\n|---|---|---|---|---|")
        groups = collections.OrderedDict()
        for p in sorted(d): groups.setdefault(d[p], []).append(p)
        for net, pins in groups.items():
            f, o, b = ALLOC[net]
            pl = ", ".join(map(str, pins)) if len(pins) <= 4 else f"{pins[0]} to {pins[-1]}" if pins == list(range(pins[0], pins[-1] + 1)) else ", ".join(map(str, pins))
            print(f"| {pl} | `{net}` | {f} | {o} | {'`' + b + '`' if b else ''} |")

if __name__ == "__main__":
    main()
