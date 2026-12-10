# VCU base board for the i.MX 93 EVK SOM: specification

Written 2026-12-08 (plan Phase B0, item 2). It fixes the blocks, the nets, the use of
every pin of the SOM's four connectors and the field connectors. Part choices, pinouts
and values are in `parts.md` next to this file and, for the circuits carried over from
the FRDM carrier, in `../../rev_a/docs/parts.md`. Facts about the SOM are from
`../../docs/evk_som_reference.md`; twenty connector pins of that note were re-read from
NXP's netlist by hand on 2026-12-08 and agree.

**Approved by the designer on 2026-12-08.** Points still open are in section 8.

## 1. Requirements

1. Supply 9 to 16 V from the 12 V bank (negative = chassis), reverse-polarity and
   transient protected. Everything except the pack side of the barrier is referenced to
   chassis.
2. Every signal from the traction side (motor controller, SmartShunt, BMS) crosses an
   isolation barrier on this board: at least 4 mm between pack-side and chassis-side
   copper on every layer, no plane under it, parts that bridge it in wide-body packages.
   One exception, set by the part: the pads of the isolated supply module (about 3.6 mm).
3. The SOM is used as NXP built it: no change on it, no part of it replaced.
4. The M33 firmware keeps its ports: IMU on LPSPI4, GPS on LPUART3, VTX telemetry on
   LPUART6, magnetometer on LPI2C4, barometer on LPI2C3, console on LPUART2.
5. The motor controller's bus is `can0` (FlexCAN1, isolated, listen only by software);
   the chassis bus is `can1` (FlexCAN2).
6. **Boot straps:** `UART1_TXD`, `UART2_TXD`, `SAI1_TXFS` and `SAI1_TXD0` are sampled at
   reset. Nothing on the base board may drive or pull them then, except the boot-mode
   switch. Each reaches its load through a part that is high-impedance while the SOM's
   reset is active or while that part is unpowered.
7. **Sequencing:** logic that touches SoC pads is supplied from the SOM's own `+3V3` or
   `+1V8`, so it is never powered before the SOM. Parts with their own supply (the debug
   bridge) reach the SOM through a buffer supplied from `+3V3`.
8. Every part in stock at JLCPCB when the board is ordered, the SOM excepted (decision
   of 2026-12-08). Nothing finer than JLCPCB's standard process allows; the 0.4 mm
   connectors set the limit.
9. No time for a respin: anything uncertain gets a 0 ohm link, a test pad or an
   unpopulated alternative.

## 2. Supplies

| Rail | Made by | From | For | Notes |
|---|---|---|---|---|
| `+12V_IN` | `J_PDU` | the 12 V bank through the PDU | everything | 7 A fuse (the board draws 6 to 8 A at 9 V with every rail at its design maximum), ideal-diode controller, TVS, bulk: rev A `parts.md` section 1 |
| `+12V_PROT` | behind the protection | `+12V_IN` | the bucks and the amplifier | |
| `+5V2_SOM` | main buck, 5 A, set to 5.15 V (feedback 24.3 k in `parts.md` section 2) | `+12V_PROT` | the SOM (J801 pins 1 to 10), the M.2 buck, the 5 V switch | always on with 12 V, as on NXP's base board. 5.15 V and not NXP's 5.2 V keeps the isolated supply module inside its 4.75 to 5.25 V input range at nominal. The SOM itself can take at most 3 A through its ten supply pins. 2 x 10 uF at the connector pins |
| `+5V` | load switch | `+5V2_SOM` | chassis CAN transceiver, isolated supply module, LVDS backlight option | enabled by `+3V3`: on only when the SOM is up |
| `+3V3_M2` | buck, 3.3 V / 3 A | `+5V2_SOM` | the M.2 socket only (the card peaks at 1.05 A) | enabled by `M2_3V3_EN`, default off; `M2_PD_N` is raised at least 1 ms later |
| `+12V_VTX` | `+12V_PROT` through its own 3 A protection (fuse or switch, chosen in Phase B1 from stocked parts) | `+12V_PROT` | the VTX connector | the VTX is the Eachine Sphere Link (decision of 2026-12-08): 7 to 26 V by a retailer's listing, run from 15 V / 1.5 A in the test of 2026-10-04. There is no 5 V rail for the VTX any more. To be tried at 10.5 V before the order (section 8) |
| `+3V3` | the SOM (J803 pins 91 to 100) | | all 3.3 V logic on this board | budget to be fixed from the measured SOM current (section 8) |
| `+1V8` | the SOM (J801 pins 19 to 26) | | PHY I/O pull-ups, JTAG reference, 1.8 V pull-ups | |
| `+3V3_SD` | the SOM's card switch | | the microSD card | 400 mA limit |
| `VMEAS_3V3` | `+3V3` through a Schottky diode | | J901 pins 1 and 11 | must be present: it closes the SOM's supply switches |
| `+5V_ISO`, `+3V3_ISO` | isolated module and regulators | `+5V` | pack side: CAN transceiver bus side, VE.Direct isolator | as rev A `parts.md` sections 4 and 5 |
| `VBUS_DBG` | the debug USB-C port | the PC | the UART bridge only | never reaches the SOM |
| `USBH_VBUS` | buck, 5.09 V, default USB power (500 mA) advertised, 1.5 A as a not-fitted option | `+12V_PROT` | the USB host socket | off at reset; software switches it on when a device is seen on CC (sheet 20) |

Measured by the SOM's ADC: `+12V_PROT` and `+5V2_SOM` through dividers (1.8 V full scale).

## 3. Sheets and blocks

Sheet numbers are those of the plan's section 2 and of the schematic files. "rev A n"
points at the section of `../../rev_a/docs/parts.md` that holds the circuit.

| Sheet | Groups on it |
|---|---|
| 1 Power entry | `J_PDU` supply pins, fuse, ideal diode, TVS, bulk (rev A 1); input voltage divider to the ADC |
| 2 SOM supply | main buck 5.2 V; 5 V load switch; M.2 buck 3.3 V; `VMEAS_3V3` diode; rail LEDs; 5.2 V divider to the ADC |
| 3 SOM connectors | the four receptacles; boot-mode switch (four poles, as NXP's: 1 k in series with every strap, 100 k to ground on bits 0, 2, 3 with 4.7 k to `+3V3` through the switch, 1 k to ground through the switch on bit 1); on/off and reset buttons; tamper pull-downs; test pads of every pin marked so in section 5 |
| 4 Traction CAN | isolated transceiver on `CANA_TXD` / `CANA_RXD`, split termination behind a link, bus protection, choke footprint, link in the transmit line (rev A 3, 8); `J_CANA` |
| 5 Chassis CAN | transceiver on `CANB_TXD` / `CANB_RXD`, 5 V from `+5V`, split termination behind a link, protection (rev A 7.2, 8); bus on `J_PDU` |
| 6 Pack-side supply | isolated module, its regulators and dummy load (rev A 4) |
| 7 VE.Direct | isolator whose pack side has its own ground `VED_GND` and runs from the port's Power+ pin, at the SmartShunt's own logic level; protection; `J_VED`. Fallback (not fitted): regulator from `+5V_ISO` and a link to `GND_ISO` |
| 8 Isolated inputs | five inputs, inverting (rev A 6), returned to their own ground `BMS_COM`; `J_BMS` |
| 9 Audio | I2S amplifier TAS5805M on SAI1 and I2C1, supplied from `+12V_PROT`, output filters, `J_SPK_W` and `J_SPK_T` (rev A 9.2 and `parts.md` section 13). The amplifier's I2S inputs are high-impedance, so the three lines go to it through series resistors only, with no pull on the two that are boot straps; its logic supply is `+3V3` |
| 10 Sensors | IMU ICM-42688-P, barometer, magnetometer with its 1.8 V regulator, connector for an external GNSS and compass module (`J_GPS`); I2C pull-ups (rev A 10) |
| 11 VTX | `+12V_VTX` behind its protection, `J_VTX` with the UART through series resistors and protection (rev A 5.3) |
| 12 Ethernet, network | RGMII PHY at 1.8 V on ENET1 (Linux `eqos`), address 1, crystal, straps, jack with magnetics, protection; reset on `ETH_RST_N`, interrupt on `ETH_INT_N` |
| 13 USB device | USB-C socket on USB1 for download and peripheral use (USB2 is the host port of sheet 20); 5.1 k on both CC pins; data-line protection; the VBUS-present circuit that gives `USB1_VBUS_DET` at 3.3 V. The port never powers the board |
| 14 Debug | second USB-C socket, two-channel UART bridge powered from that port, buffer supplied from `+3V3` between bridge and SOM; 10-pin debug header at 1.8 V with reset through a diode; links from the JTAG pads to the M.2 UART (not fitted) |
| 15 Storage and clock | microSD socket on uSDHC2 with protection and card detect; RTC on I2C1 with its cell |
| 16 Wi-Fi | M.2 Key E socket (4.2 mm class, 2.5 mm standoff) for the Embedded Artists 2EL card (IW612): SDIO on uSDHC3 with pull-ups to `+1V8`; `M2_PD_N`, `M2_WL_EN`, `M2_WL_WAKE_N`; the card's I/O expander on I2C1 at 1.8 V through links; Bluetooth enable (pin 54) pulled down with a test pad, Bluetooth UART through an unfitted buffer; no slow clock, no USB; supply `+3V3_M2` |
| 17 Field connectors | the Micro-Fit set of section 6, mounting holes, fiducials |
| 18 Display | LVDS connector with protection, backlight supply by link (`+5V` or `+12V_PROT`), `LVDS_EN`, `LVDS_BL_PWM` |
| 19 Ethernet, VTX | the same circuit and the same parts as sheet 12, on ENET2 (Linux `fec`), address 2, with its own crystal and jack. `ETH2_RST_N` reaches the PHY through a link; the PHY's interrupt stays on the board (its pad became the host port's VBUS enable), and Linux polls the link |
| 20 USB host | USB-C socket on USB2 as a host: 36 k Rp on each CC (default USB power; 18 k in parallel, not fitted, for 1.5 A), CC read by the SOM's `ADC_IN2` and `ADC_IN3` through 150 k / 100 k dividers, one protection diode per line; VBUS from its own TPS62933 buck from `+12V_PROT` (5.09 V), enabled by `USBH_VBUS_EN` (`PDM_DATA1`), off at reset |

Rules for every sheet: a series resistor at the SOM connector on every signal that
leaves for a field connector; a test pad on every supply rail and on both ends of every
link, except the series links of the microSD and SDIO lines, where a test pad would only
add a stub; LEDs on 12 V, 5.2 V, 3.3 V, M.2 3.3 V, VTX 12 V and isolated 5 V.

## 4. How the pads were allocated

- The 28 pads of the FRDM header keep the function the M33 firmware and the rev A
  specification gave them, so `firmware/ecu_firmware/DEVICETREE.md` still describes the
  M33's side. Changes: `GPIO_IO08` to `IO11` are free (no SPI CAN controller) and carry
  the display and radio control lines; `IO26` carries the IMU interrupt; `IO28` and
  `IO29`, which the FRDM header did not have, serve the network port's PHY.
- The second Ethernet port (for the VTX, decision of 2026-12-08) is on the pads named
  `ENET2_*`. Its PHY's reset uses `SAI1_RXD0` through a link; its interrupt stays on the
  board and Linux polls the link. `PDM_DATA1` enables the USB host port's VBUS (sheet 20,
  2026-12-09), with a not-fitted resistor that turns VBUS on whenever the SOM is up.
  Both pads are in the always-on domain, not boot straps; whether Linux can drive that
  domain while the M33 runs is not tried, hence the links and the fallback.
- `ADC_IN2` and `ADC_IN3` read the host port's CC pins; `USB2_VBUS_3V3` reads its VBUS.
- In this section and in section 5, J801, J802, J803 and J901 are the SOM's connectors
  (on this board J301 to J304), not the board's own J801 (`J_BMS`) or J901 (a speaker).
- FlexCAN1 is on `PDM_CLK` / `PDM_BIT_STREAM0`. That excludes the MQS audio output on
  the same pads, which is why the sound is I2S.
- SAI1 carries the amplifier. SAI3 would collide with the IMU's SPI port.
- LPI2C1 (pull-ups on the SOM) carries the amplifier's control port and the RTC.
  LPI2C2 is the PMIC's bus and is left alone.
- The four clock-out pads are 1.8 V and are used as GPIO, as NXP does: Wi-Fi wake, PMIC
  interrupt, Wi-Fi enable, RTC interrupt.
- The JTAG pads go to the debug header. The M.2 socket's UART (NXP uses LPUART5 on
  these pads for Bluetooth) is reachable through links that are not fitted until the
  radio module's interface is known.

## 5. Use of every SOM connector pin

Generated by `../tools/pin_alloc.py` from NXP's SOM netlist (connector, pin, net); the
script fails if a net has no entry, so all 272 pins are covered. Do not edit the tables
by hand: change the script and regenerate.

### J801 (80 pins)

| Pins | SOM net | Use on the base board | Owner | Base-board net |
|---|---|---|---|---|
| 1 to 10 | `BB_VSYS_5V` | 5.2 V into the SOM | power | `+5V2_SOM` |
| 11, 12, 13, 14, 15, 16, 17, 18, 28, 30, 35, 36, 45, 46, 52, 55, 62, 65, 71, 72 | `GND` | ground | power | `GND` |
| 19 to 26 | `VDD_1V8` | 1.8 V from the SOM: PHY I/O pull-ups, JTAG reference, M.2 signalling | power | `+1V8` |
| 27 | `PMIC_SCLL` | I2C1 at 1.8 V, to the M.2 card's I/O expander (pin 60) through a 0 ohm link | Linux | `I2C1_SCL_1V8` |
| 29 | `PMIC_SDAL` | I2C1 at 1.8 V, to the M.2 card's I/O expander (pin 58) through a 0 ohm link | Linux | `I2C1_SDA_1V8` |
| 31 | `PMIC_SCLH` | same node as I2C1_SCL on the SOM: not connected | - |  |
| 32 | `PMIC_NINT` | PMIC interrupt, open drain: pull-up to +1V8, to CLKO2 used as a GPIO (Linux's PMIC driver needs it) | Linux | `PMIC_INT_N` |
| 33 | `PMIC_SDAH` | same node as I2C1_SDA on the SOM: not connected | - |  |
| 34 | `PMIC_32K_OUT` | test pad only (the radio card, revision A3, needs no slow clock) | - | `TP_PMIC_32K` |
| 37 | `ENET1_MDC` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_MDC` |
| 38 | `ENET1_TD3` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_TD3` |
| 39 | `ENET1_MDIO` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_MDIO` |
| 40 | `ENET1_TD2` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_TD2` |
| 41 | `ENET1_RD3` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_RD3` |
| 42 | `ENET1_TD1` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_TD1` |
| 43 | `ENET1_RD2` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_RD2` |
| 44 | `ENET1_TD0` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_TD0` |
| 47 | `ENET1_RD1` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_RD1` |
| 48 | `ENET1_TX_CTL` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_TX_CTL` |
| 49 | `ENET1_RD0` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_RD0` |
| 50 | `ENET1_TXC` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_TXC` |
| 51 | `ENET1_RX_CTL` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_RX_CTL` |
| 53 | `ENET1_RXC` | RGMII to the network port's PHY, 1.8 V | Linux | `ETH_RXC` |
| 54 | `ENET2_MDC` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_MDC` |
| 56 | `ENET2_MDIO` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_MDIO` |
| 57 | `ENET2_RD3` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_RD3` |
| 58 | `ENET2_TD3` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_TD3` |
| 59 | `ENET2_RD2` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_RD2` |
| 60 | `ENET2_TD2` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_TD2` |
| 61 | `ENET2_RD1` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_RD1` |
| 63 | `ENET2_RD0` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_RD0` |
| 64 | `ENET2_TD1` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_TD1` |
| 66 | `ENET2_TD0` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_TD0` |
| 67 | `ENET2_RX_CTL` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_RX_CTL` |
| 68 | `ENET2_TX_CTL` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_TX_CTL` |
| 69 | `ENET2_RXC` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_RXC` |
| 70 | `ENET2_TXC` | RGMII to the VTX port's PHY, 1.8 V | Linux | `ETH2_TXC` |
| 73 | `CLKO04` | RTC interrupt (open drain, pull-up to +1V8) | Linux | `RTC_INT_N` |
| 74 | `JTAG_TDO` | debug header; link option to the M.2 UART (LPUART5) | debug | `JTAG_TDO` |
| 75 | `CLKO03` | M.2 pin 23, Wi-Fi enable (1.8 V, high = on, 100 k to ground) | Linux | `M2_WL_EN` |
| 76 | `JTAG_TCK` | debug header; link option to the M.2 UART | debug | `JTAG_TCK` |
| 77 | `CLKO02` | PMIC interrupt input (1.8 V) | Linux | `PMIC_INT_N` |
| 78 | `JTAG_TMS` | debug header; link option to the M.2 UART | debug | `JTAG_TMS` |
| 79 | `CLKO01` | M.2 pin 21, Wi-Fi wake to host (1.8 V open drain, 10 k to +1V8) | Linux | `M2_WL_WAKE_N` |
| 80 | `JTAG_TDI` | debug header; link option to the M.2 UART | debug | `JTAG_TDI` |

### J802 (80 pins)

| Pins | SOM net | Use on the base board | Owner | Base-board net |
|---|---|---|---|---|
| 1, 2, 7, 8, 13, 14, 19, 20, 25, 26, 31, 32, 37, 38, 43, 44, 48, 49, 54, 55, 60, 65, 66, 70, 71, 76, 79 | `GND` | ground | power | `GND` |
| 3 | `DSI_CLK_N` | MIPI DSI, not used: not connected | - |  |
| 4 | `LVDS_TX3_P` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_TX3_P` |
| 5 | `DSI_CLK_P` | MIPI DSI, not used: not connected | - |  |
| 6 | `LVDS_TX3_N` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_TX3_N` |
| 9 | `DSI_D0_N` | MIPI DSI, not used: not connected | - |  |
| 10 | `LVDS_TX2_P` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_TX2_P` |
| 11 | `DSI_D0_P` | MIPI DSI, not used: not connected | - |  |
| 12 | `LVDS_TX2_N` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_TX2_N` |
| 15 | `DSI_D1_N` | MIPI DSI, not used: not connected | - |  |
| 16 | `LVDS_CLK_P` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_CLK_P` |
| 17 | `DSI_D1_P` | MIPI DSI, not used: not connected | - |  |
| 18 | `LVDS_CLK_N` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_CLK_N` |
| 21 | `DSI_D2_N` | MIPI DSI, not used: not connected | - |  |
| 22 | `LVDS_TX1_P` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_TX1_P` |
| 23 | `DSI_D2_P` | MIPI DSI, not used: not connected | - |  |
| 24 | `LVDS_TX1_N` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_TX1_N` |
| 27 | `DSI_D3_N` | MIPI DSI, not used: not connected | - |  |
| 28 | `LVDS_TX0_P` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_TX0_P` |
| 29 | `DSI_D3_P` | MIPI DSI, not used: not connected | - |  |
| 30 | `LVDS_TX0_N` | LVDS to the display connector, 100 ohm pair | Linux | `LVDS_TX0_N` |
| 33 | `CSI_D1_P` | MIPI CSI, not used: not connected | - |  |
| 34 | `USB1_RXN` | ends on a no-connect ball: not connected | - |  |
| 35 | `CSI_D1_N` | MIPI CSI, not used: not connected | - |  |
| 36 | `USB1_RXP` | ends on a no-connect ball: not connected | - |  |
| 39 | `CSI_D0_P` | MIPI CSI, not used: not connected | - |  |
| 40 | `USB1_TXN` | ends on a no-connect ball: not connected | - |  |
| 41 | `CSI_D0_N` | MIPI CSI, not used: not connected | - |  |
| 42 | `USB1_TXP` | ends on a no-connect ball: not connected | - |  |
| 45 | `CSI_CLK_P` | MIPI CSI, not used: not connected | - |  |
| 46 | `USB1_VBUS_3V3` | 3.3 V logic: high when the device port's VBUS is present | Linux | `USB1_VBUS_DET` |
| 47 | `CSI_CLK_N` | MIPI CSI, not used: not connected | - |  |
| 50 | `USB1_DN` | USB-C device port, D- | Linux | `USB1_DN` |
| 51 | `N115339742` | unnamed net on the SOM: not connected | - |  |
| 52 | `USB1_DP` | USB-C device port, D+ | Linux | `USB1_DP` |
| 53 | `NVCC_BBSM_1V8` | test pad only | - | `TP_NVCC_BBSM` |
| 56 | `USB1_ID` | test pad only | - | `TP_USB1_ID` |
| 57 | `POR_B` | test pad and the debug header's reset pin through a diode (1.8 V) | - | `POR_B` |
| 58 | `USB2_VBUS_3V3` | host port: reads its own VBUS through 68 k / 100 k | Linux | `USB2_VBUS_DET` |
| 59 | `TAMPER1` | 100 k to ground, as NXP's base board | - | `TAMPER1` |
| 61 | `TAMPER0` | 100 k to ground, as NXP's base board | - | `TAMPER0` |
| 62 | `USB2_DN` | USB-C host port, D- | Linux | `USB2_DN` |
| 63 | `PMIC_ON_REQ` | test pad only | - | `TP_PMIC_ON_REQ` |
| 64 | `USB2_DP` | USB-C host port, D+ | Linux | `USB2_DP` |
| 67 | `CLKIN1` | not connected (100 k to ground on the SOM) | - |  |
| 68 | `USB2_ID` | test pad only | - | `TP_USB2_ID` |
| 69 | `CLKIN2` | not connected (100 k to ground on the SOM) | - |  |
| 72 | `ADC_IN0` | 12 V input voltage through a divider (1.8 V full scale) | Linux | `VIN_SENSE` |
| 73 | `PMIC_STBY_REQ` | test pad only | - | `TP_PMIC_STBY_REQ` |
| 74 | `ADC_IN1` | 5.2 V rail through a divider | Linux | `V5_SENSE` |
| 75 | `ONOFF` | on/off push button to ground (1.8 V backup domain) | - | `ONOFF` |
| 77 | `SYS_NRST` | reset push button to ground (PMIC cold reset) | - | `SYS_NRST` |
| 78 | `ADC_IN2` | CC1 of the USB host port through a 150 k / 100 k divider: software sees a device attach | Linux | `USBH_CC1_SENSE` |
| 80 | `ADC_IN3` | CC2 of the USB host port through a 150 k / 100 k divider | Linux | `USBH_CC2_SENSE` |

### J803 (100 pins)

| Pins | SOM net | Use on the base board | Owner | Base-board net |
|---|---|---|---|---|
| 1 | `UART1_TXD` | LPUART1 TX, Linux console, to the debug bridge through the buffer. BOOT strap 0 | Linux | `CON_A55_TX` |
| 2 | `I2C1_SDA` | LPI2C1: amplifier control, RTC. Pull-ups are on the SOM | Linux | `I2C1_SDA` |
| 3 | `UART1_RXD` | LPUART1 RX, Linux console | Linux | `CON_A55_RX` |
| 4 | `I2C1_SCL` | LPI2C1 | Linux | `I2C1_SCL` |
| 5 | `UART2_TXD` | LPUART2 TX, M33 console, to the debug bridge through the buffer. BOOT strap 1 (10 k pull-up on the SOM) | M33 | `CON_M33_TX` |
| 6 | `I2C2_SDA` | the PMIC's bus: test pad only | - | `TP_I2C2_SDA` |
| 7 | `UART2_RXD` | LPUART2 RX, M33 console | M33 | `CON_M33_RX` |
| 8 | `I2C2_SCL` | the PMIC's bus: test pad only | - | `TP_I2C2_SCL` |
| 9, 10, 19, 20, 29, 30, 39, 40, 49, 50, 57, 60, 67, 68, 75, 76, 81, 82, 83, 84, 85, 86, 87, 88 | `GND` | ground | power | `GND` |
| 11 | `PDM_CLK` | FlexCAN1 TX to the isolated transceiver (traction bus, can0) | Linux | `CANA_TXD` |
| 12 | `SAI1_TXFS` | SAI1 frame clock to the amplifier. BOOT strap 2 | Linux | `I2S_LRCLK` |
| 13 | `PDM_DATA0` | FlexCAN1 RX from the isolated transceiver | Linux | `CANA_RXD` |
| 14 | `SAI1_TXC` | SAI1 bit clock to the amplifier | Linux | `I2S_BCLK` |
| 15 | `PDM_DATA1` | VBUS enable of the USB host port (high = on, 100 k pull-down: off at reset) | Linux | `USBH_VBUS_EN` |
| 16 | `SAI1_TXD0` | SAI1 data to the amplifier. BOOT strap 3 | Linux | `I2S_DOUT` |
| 17 | `WDOG_B` | test pad only | - | `TP_WDOG_B` |
| 18 | `SAI1_RXD0` | VTX-port PHY reset (low = reset), through a link; the PHY starts on its own pull-up without it | Linux | `ETH2_RST_N` |
| 21 | `GPIO_IO05` | LPUART6 RX from the VTX | M33 | `VTX_RX` |
| 22 | `GPIO_IO00` | LPI2C3 SDA, barometer | M33 | `BARO_SDA` |
| 23 | `GPIO_IO04` | LPUART6 TX to the VTX | M33 | `VTX_TX` |
| 24 | `GPIO_IO01` | LPI2C3 SCL, barometer | M33 | `BARO_SCL` |
| 25 | `GPIO_IO07` | amplifier fault (low = fault, pulled up) | Linux | `AMP_FAULT_N` |
| 26 | `GPIO_IO03` | LPI2C4 SCL, magnetometer | M33 | `MAG_SCL` |
| 27 | `GPIO_IO06` | amplifier power-down (low = off, pulled down) | Linux | `AMP_PDN_N` |
| 28 | `GPIO_IO02` | LPI2C4 SDA, magnetometer | M33 | `MAG_SDA` |
| 31 | `GPIO_IO09` | LVDS backlight and panel enable (pulled down) | Linux | `LVDS_EN` |
| 32 | `GPIO_IO11` | M.2 pin 56, the card's power-down input (high = card on, 100 k to ground); raised at least 1 ms after the 3.3 V is up | Linux | `M2_PD_N` |
| 33 | `GPIO_IO08` | TPM6 channel 0: LVDS backlight PWM | Linux | `LVDS_BL_PWM` |
| 34 | `GPIO_IO10` | enable of the M.2 socket's 3.3 V buck (high = on, 100 k to ground) | Linux | `M2_3V3_EN` |
| 35 | `GPIO_IO13` | LPUART8 RX, VE.Direct data from the SmartShunt | Linux | `VED_RX` |
| 36 | `GPIO_IO18` | LPSPI4 PCS0, IMU chip select | M33 | `IMU_CS_N` |
| 37 | `GPIO_IO12` | LPUART8 TX to the SmartShunt through the isolator (link not fitted) | Linux | `VED_TX` |
| 38 | `GPIO_IO19` | LPSPI4 SIN, data from the IMU | M33 | `IMU_MISO` |
| 41 | `GPIO_IO15` | LPUART3 RX from the GNSS module on `J_GPS` | M33 | `GNSS_TXD` |
| 42 | `GPIO_IO14` | LPUART3 TX to the GNSS module on `J_GPS` | M33 | `GNSS_RXD` |
| 43 | `GPIO_IO16` | isolated input 4 (controller key line), low = voltage present | Linux | `ISO_IN4_N` |
| 44 | `GPIO_IO17` | isolated input 5 (spare), low = voltage present | Linux | `ISO_IN5_N` |
| 45 | `GPIO_IO22` | BMS Load disconnect, low = BMS output high = discharge allowed | Linux | `BMS_LOAD_OK_N` |
| 46 | `GPIO_IO21` | LPSPI4 SCK | M33 | `IMU_SCK` |
| 47 | `GPIO_IO24` | BMS Pre-alarm, low = BMS output high = pre-alarm | Linux | `BMS_PREALARM_N` |
| 48 | `GPIO_IO20` | LPSPI4 SOUT, data to the IMU | M33 | `IMU_MOSI` |
| 51 | `GPIO_IO25` | FlexCAN2 TX to the chassis transceiver (can1) | Linux | `CANB_TXD` |
| 52 | `GPIO_IO23` | BMS Charge disconnect, low = BMS output high = charge allowed | Linux | `BMS_CHG_OK_N` |
| 53 | `GPIO_IO26` | IMU interrupt 1, through a link | M33 | `IMU_INT1` |
| 54 | `GPIO_IO27` | FlexCAN2 RX from the chassis transceiver | Linux | `CANB_RXD` |
| 55 | `NVCC_SD2` | reference of the card-detect pull-up (1.8 or 3.3 V) | power | `NVCC_SD2` |
| 56 | `GPIO_IO28` | network-port PHY interrupt (low = active) | Linux | `ETH_INT_N` |
| 58 | `GPIO_IO29` | network-port PHY reset (low = reset, pulled down) | Linux | `ETH_RST_N` |
| 59 | `SD2_DATA2` | microSD data 2 | Linux | `SD2_DATA2` |
| 61 | `SD2_DATA3` | microSD data 3 | Linux | `SD2_DATA3` |
| 62 | `SD3_CLK` | M.2 SDIO clock, 1.8 V | Linux | `M2_SDIO_CLK` |
| 63 | `SD2_CMD` | microSD command | Linux | `SD2_CMD` |
| 64 | `SD3_CMD` | M.2 SDIO command, 1.8 V, pull-up to +1V8 | Linux | `M2_SDIO_CMD` |
| 65 | `SD2_CLK` | microSD clock | Linux | `SD2_CLK` |
| 66 | `SD3_DATA0` | M.2 SDIO data 0, 1.8 V, pull-up to +1V8 | Linux | `M2_SDIO_D0` |
| 69 | `SD2_DATA0` | microSD data 0 | Linux | `SD2_DATA0` |
| 70 | `SD3_DATA1` | M.2 SDIO data 1, 1.8 V, pull-up to +1V8 | Linux | `M2_SDIO_D1` |
| 71 | `SD2_DATA1` | microSD data 1 | Linux | `SD2_DATA1` |
| 72 | `SD3_DATA2` | M.2 SDIO data 2, 1.8 V, pull-up to +1V8 | Linux | `M2_SDIO_D2` |
| 73 | `SD2_NCD` | microSD card detect (pull-up to NVCC_SD2) | Linux | `SD2_CD_N` |
| 74 | `SD3_DATA3` | M.2 SDIO data 3, 1.8 V, pull-up to +1V8 | Linux | `M2_SDIO_D3` |
| 77, 78, 79, 80 | `VSD2_3V3` | microSD card supply, switched by the SOM | power | `+3V3_SD` |
| 89 | `NVCC_GPIO` | test pad only | - | `TP_NVCC_GPIO` |
| 90 | `NVCC_AON` | test pad only | - | `TP_NVCC_AON` |
| 91 to 100 | `VDD_3V3` | 3.3 V from the SOM: all base-board logic | power | `+3V3` |

### J901 (12 pins)

| Pins | SOM net | Use on the base board | Owner | Base-board net |
|---|---|---|---|---|
| 1, 11 | `VMEAS_3V3` | 3.3 V into the SOM's measurement circuit, from +3V3 through a Schottky; without it the SOM's supply switches stay open | power | `VMEAS_3V3` |
| 2, 12 | `GND` | ground | power | `GND` |
| 3 | `FT_SCL` | test pad only | - | `TP_FT_SCL` |
| 4 | `FT_IO_NINT` | test pad only | - | `TP_FT_NINT` |
| 5 | `FT_SDA` | test pad only | - | `TP_FT_SDA` |
| 6 | `FT_IO_NRST` | test pad only | - | `TP_FT_NRST` |
| 7 | `FT_EECLK` | not connected | - |  |
| 8 | `NC` | not connected | - |  |
| 9 | `FT_EEDATA` | not connected | - |  |
| 10 | `FT_EECS` | not connected | - |  |

## 6. Field connectors

Molex Micro-Fit 3.0, one shape per function so no two can be swapped, except the two
speaker connectors, which are alike. Pack-side connectors sit together on one edge
inside the pack-side area; the speaker connectors away from it.

| Connector | Shape | Pins |
|---|---|---|
| `J_PDU` | 1 x 6 | 1, 2 `+12V_IN`; 3, 4 GND; 5 `CANB_H`; 6 `CANB_L` |
| `J_VTX` | 1 x 4 | 1 `+12V_VTX`; 2 GND; 3 `VTX_TX`; 4 `VTX_RX` |
| `J_CANA` | 2 x 2 | 1 `CANA_H`; 2 `CANA_L`; 3 `GND_ISO`; 4 not connected |
| `J_BMS` | 2 x 3 | 1 Load disconnect; 2 Charge disconnect; 3 Pre-alarm; 4 input 4; 5 input 5; 6 `BMS_COM` |
| `J_SPK_W`, `J_SPK_T` | 2 x 1 each | 1 +; 2 - |
| `J_GPS` | JST GH, 10, side entry | the GPS port of Pixhawk-style modules (pin allocation of J3 of NXP's sensor expansion board): 1 `GPS_5V` (5 V out, 1 A fuse); 2 LPUART3 TX (module RX); 3 LPUART3 RX (module TX); 4 SCL and 5 SDA of LPI2C3 (the barometer's bus); 6, 7, 9 open (safety switch, its LED, buzzer); 8 3.3 V through 220 ohm; 10 GND |
| `J_VED` | JST PH, 4 | as the SmartShunt's socket: 1 `VED_GND`; 2 RX into the SmartShunt; 3 TX out of it; 4 Power+ (supplies the isolator's pack side) |

Other connectors: two RJ45 (network and VTX, marked on the silkscreen), USB-C device, USB-C host, USB-C debug, microSD, M.2 Key E with
its standoff, LVDS header, 10-pin debug header, the four SOM
receptacles. With 12 V and the two bucks on `J_PDU`'s two supply pins the feed is up to
about 8 A at 9 V: the pin rating and the fuse value are settled in `parts.md`.

## 7. Mechanics

1. The SOM (73.74 x 61.11 mm) sits on the top side on its four receptacles, about 1.5 mm
   above the board, held by four M2 standoffs on a 53.34 mm square. The receptacle
   positions are taken from NXP's SOM layout to 0.01 mm and checked against the mating
   pads of NXP's base board; they are placed by script and locked.
2. Under the SOM the top side carries nothing taller than the gap allows; the SOM has
   about a hundred small parts on its own bottom side. Default: no parts under the SOM
   on the top side except the receptacles; decoupling for the connector pins on the
   bottom side.
3. Board outline, mounting holes and connector edges are fixed with the placement
   study in Phase B2; target 130 x 100 mm or less. Pack side on one short edge; both Ethernet jacks,
   both USB-C and microSD on one long edge; `J_PDU`, `J_VTX` and the speakers on the other.
4. The M.2 card lies beside the SOM. The card in hand is
   the variant with the printed antenna: 22 x 44 mm. The socket
   therefore sits so that the last 14 mm of the card overhang a board edge (preferred)
   or lie over an area with no copper and no parts, with 7.5 mm free above and below
   and no metal within 5 mm of the antenna. That edge carries no connector, standoff
   or cable next to the antenna. Nothing taller than 0.9 mm under the card.
   Layout finding (2026-12-09): beside the SOM the card fits only upright at the upper
   right with the antenna over the top edge. The standoff's pad must be on the board, so
   about 10.5 mm overhang and the first 3.5 mm of the antenna lie over the card's own
   ground screw, with nothing else there.
5. The SOM's connectors are rated for 30 mating cycles in total. Moving the SOM between
   NXP's base board and this one is counted and kept to a minimum.

## 8. Open points

1. The main buck is 5.2 V / 5 A (decided 2026-12-08). How much `+3V3` and `+1V8` the
   base board may draw from the SOM is still not known: the 3.3 V load of this board is
   kept under 500 mA, and a measurement on the EVK would settle it.
2. (Closed.) Hirose DF40: 1.5 mm mated height, 0.3 A per contact and the land pattern
   are confirmed from Hirose's catalogue (`parts.md` section 1). Pin 1 and the numbering
   are NXP's, from the two layouts. Still open: whether JLCPCB's assembly places the
   0.4 mm receptacles and the reflow standoffs.
9. (Closed 2026-12-08.) The radio card is the variant with the printed antenna,
   22 x 44 mm (section 7, item 4).
10. (Closed 2026-12-08.) The video link is digital: the Eachine Sphere Link, the unit
   of the test of 2026-10-04. The analogue transmitter and the audio pin are dropped;
   `J_VTX` stays at 4 pins and carries 12 V in place of 5 V.
11. (Closed 2026-12-09.) The Sphere Link has a normal Ethernet port, reached through its
   own adapter: the standard RJ45 jack with magnetics of sheet 19 fits, with a patch
   cable.
12. Bench check before the order: the Sphere Link on 10.5 V with the current limit at
   3 A, transmitting, without rebooting (the runbook records reboots on a weak supply).
13. The second PHY adds to the load on the SOM's `+3V3` (with point 1).
3. (Closed 2026-12-08.) The radio card is the Embedded Artists 2EL M.2 module, rev A3,
   on the Murata LBES5PL2EL (NXP IW612). Wi-Fi uses SDIO on uSDHC3 at 1.8 V; Bluetooth
   would use the UART links, which stay unfitted; the card does not use the socket's USB
   pins, which stay wired to USB2 for another card. The pins this card needs, its enable
   polarity and its supply current are taken from Embedded Artists' datasheet in
   `parts.md`.
4. (Closed.) `SYS_NRST` is a 1.8 V input with its pull-up inside the PMIC: the reset
   button shorts it to ground, nothing else is fitted (`parts.md` section 11).
5. (Closed.) The amplifier needs no buffer on its I2S lines (`parts.md` section 13).
6. Layer count (4 or 6) and the price, from the cost check.
7. (Closed 2026-12-08.) The VTX has its own Ethernet port, on ENET2 (sheet 19).
8. Carried over: BMS output bench test, SmartShunt VE.Direct level, the hot-leakage
   margin of the isolated inputs, the 12 V bank size.

## 9. Cost check against USD 500 (estimate of 2026-12-08, not a quote)

Basis: JLCPCB's published assembly fees as read on 2026-12-07
(`../../docs/frdm_reference.md` section 6.3), the part prices in the two `parts.md`
files, and a part count that is itself an estimate until the generator produces the BOM.

| Line | Basis | USD |
|---|---|---|
| Assembly set-up and stencil, both sides | 51.12 + 16.42 | 68 |
| Feeder loading | 1.53 per different part; 150 to 170 different parts expected (the FRDM carrier's schematic had 129 BOM lines, and this board has seven more blocks) | 230 to 260 |
| Joints, fixtures, packing | about 2500 surface-mount and 120 through-hole joints per board, 2 boards | 35 to 45 |
| Parts for 2 boards | 90 to 120 per board from the listed prices, before minimum order quantities | 180 to 240 |
| 5 bare boards, about 130 x 100 mm, ENIG | **no published figure was read**: 40 to 80 at 4 layers, 90 to 150 at 6 layers, from memory of JLCPCB's price list | 40 to 150 |
| Shipping and import tax | not included | |
| **Total** | 4 layers / 6 layers | **about 550 to 690 / 600 to 760** |

**The estimate does not fit USD 500.** The feeder fee is the largest line and depends
only on how many different parts the board has, not on how many pieces. Ways down, in
order of effect:

1. Fewer different parts: one resistor and capacitor value wherever two are close, one
   LED type, one ESD array type (already done for Ethernet, microSD and LVDS). A target
   of 110 different parts saves USD 60 to 90.
2. Leave whole optional blocks unpopulated on the first two boards and fit them by hand
   if wanted: LVDS connector and its protection, RTC and cell, the Bluetooth buffer, the
   debug header. Each block removes three to six different parts.
3. Through-hole connectors soldered by the team: removes the through-hole labour and
   about ten different parts from the assembly order (they are still bought).
4. Four layers if the routing study allows it.
5. More budget: about USD 700 covers the board as specified, before shipping and tax.

Changes of 2026-12-08, late (not worked into the table): the limit was set aside for
now (a working board first, cost cut afterwards from the real BOM). The second
Ethernet port adds about USD 7 of parts per board and no new different part, since it
repeats the first port's parts. Dropping the VTX's 5 V buck removes one regulator and
one different part (its 6.8 uH inductor).

A live quote needs the BOM and the Gerbers, so it comes later. Until then this table is
the cost check, and the choice among the ways down is the designer's.

## 10. Nets between sheets

The nets at the SOM's connectors are in section 5, the rails in section 2, the field
connectors in section 6. This section fixes the rest: the names of nets that run between
two sheets, and which sheet holds a circuit where that could be argued.

| Net | Made on | Used on | What it is |
|---|---|---|---|
| `CANB_H`, `CANB_L` | 5 Chassis CAN | 1 Power entry (`J_PDU` pins 5, 6) | the chassis bus, after the protection |
| `+5V_ISO`, `GND_ISO` | 6 Pack-side supply | 4 (7 only in the fallback) | the isolated 5 V and its return: the traction CAN's pack-side domain |
| `VED_GND`, `BMS_COM` | 7, 8 | 7, 8 | the grounds of the VE.Direct port and of the BMS inputs, each its own pack-side domain |
| `M2_BT_TXD`, `M2_BT_RXD`, `M2_BT_RTS_N`, `M2_BT_CTS_N` | 14 Debug (links from the JTAG pads, not fitted) | 16 Wi-Fi | LPUART5 for the card's Bluetooth, 1.8 V, named from the processor: `TXD` and `RTS_N` leave the processor, `RXD` and `CTS_N` enter it |
| `POR_B` | SOM (sheet 3) | 14 Debug | the debug header's reset pin, through a diode; test pad on sheet 14 |
| `I2C1_SCL`, `I2C1_SDA` (3.3 V) | SOM, pull-ups on the SOM | 9 Audio, 15 Storage and clock | amplifier control and RTC |
| `I2C1_SCL_1V8`, `I2C1_SDA_1V8` | SOM | 16 Wi-Fi | the card's I/O expander, through links |

| Circuit | Sheet |
|---|---|
| `J_PDU` (supply and chassis CAN pins) | 1 |
| Divider of `+12V_PROT` to `VIN_SENSE` | 1 |
| Divider of `+5V2_SOM` to `V5_SENSE`; the `VMEAS_3V3` diode; the `+5V` load switch; the `+3V3_M2` buck with `M2_3V3_EN` | 2 |
| Boot-mode switch, buttons, tamper and `USB2_VBUS_DET` pull-downs, test pads of unused SOM pins, SOM standoffs | 3 |
| `J_CANA` 4; `J_VED` 7; `J_BMS` 8; `J_SPK_W`, `J_SPK_T` 9; `J_VTX` 11 | as given |
| Pull-ups of `BARO_*`, `MAG_*` (the SOM has none on those buses) | 10 |
| An LED on a rail | the sheet that makes the rail |
| Board mounting holes, fiducials | 17 |

A series resistor at the SOM connector is drawn on the sheet that uses the signal; its
far side is named with the suffix `_R` (`VTX_TX` at the SOM, `VTX_TX_R` after the
resistor).

## 11. The three pack-side domains (decision of 2026-12-09)

The traction CAN, the VE.Direct port and the BMS inputs all refer to the traction pack's
minus, but not to the same point: the SmartShunt measures in the negative line, so its own
minus and the motor controller's minus sit on the two sides of the shunt, and the BMS's
minus may sit on either. A board that joined them would carry part of the battery current
past the shunt, through its own copper and the signal cables.

The board therefore has three pack-side grounds, joined to nothing and to each other only
through a link that is not fitted:

| Domain | Ground | Supplied by | Parts across the barrier |
|---|---|---|---|
| Traction CAN | `GND_ISO` (`J_CANA` pin 3) | the DC-DC module U601 | U401, U601 |
| VE.Direct | `VED_GND` (`J_VED` pin 1) | the port's own Power+ pin | U701 |
| BMS inputs | `BMS_COM` (`J_BMS` pin 6) | the BMS's outputs (the optocouplers need no supply on this side) | U811 to U851 |

Each domain keeps 4 mm from the chassis side on every layer and 1 mm from the other two.
`gen/barrier_check.py` derives the nets of each domain from the circuit data and fails if a
fitted part joins a domain to the chassis side or to another domain; `gen/project.py`
turns the three lists into net classes and clearance rules.

In the car the traction pack stays isolated from the chassis (rule 17.1.3); the chassis
is the 12 V system's negative.

## 12. What software must do (from the schematic and its review)

1. Enable the PMIC's I2C level translator (PCA9451A register CONFIG2, `I2C_LT_EN`; off
   after reset) before talking to the radio card's expander on `I2C1_SCL_1V8` /
   `I2C1_SDA_1V8`.
2. Mux `CCM_CLKO1` (`M2_WL_WAKE_N`) and `CCM_CLKO2` (`PMIC_INT_N`) as GPIO inputs before
   enabling their interrupts: out of reset they are clock outputs.
3. Leave the five pads of the BMS inputs without pull-up or pull-down (the board has 47 k
   pull-ups); release the pull-down of `AMP_FAULT_N` before raising `AMP_PDN_N` (the pad
   is also the amplifier's address strap).
4. USB host port: switch VBUS on (`USBH_VBUS_EN`) only when an ADC input reads a device's
   Rd on CC1 or CC2 and `USB2_VBUS_DET` reads below 0.8 V; switch it off when the device
   goes, and when `VIN_SENSE` shows the 12 V bank low (the 7 A input fuse).
5. Radio card: `M2_3V3_EN` first, `M2_PD_N` at least 1 ms later, then `M2_WL_EN`.
6. The VTX port's PHY has no interrupt line: poll its link.
7. The traction CAN interface is listen-only by software (and by removing R402).

