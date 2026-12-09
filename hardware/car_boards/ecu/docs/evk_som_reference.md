# MCIMX93-EVK system-on-module: reference for a custom base board

Written 2026-12-08 from NXP's design packages for the i.MX 93 EVK (11x11 mm package):
`MCIMX93-SOM.zip` and `MCIMX93-BB.zip`, with `IMX93-IBIS.zip` and `IMX93-BSDL.zip` used
only to settle supply domains and no-connect balls. Facts and measurements only; nothing
of NXP's drawings or files is reproduced. Where a statement is an inference it says so,
and section 9 lists what could not be verified.

**The five things to know before drawing anything**

1. The SOM has four board-to-board connectors, not three. Besides the two 80-pin and the
   100-pin Hirose DF40C plugs there is a 12-pin one (J901) for NXP's power-measurement
   circuit, and a base board that leaves it unpowered leaves the SOM's five supply
   switches open, so the SoC core is fed through a 1 ohm resistor (section 2.5).
2. The base board supplies one rail, 5 V on J801 pins 1 to 10. The SOM makes everything
   else and gives 3.3 V and 1.8 V back.
3. Pin n of each SOM plug mates with pin n of the receptacle on NXP's base board. Checked
   net by net and pad by pad (section 4.1).
4. ENET1, ENET2, uSDHC3, the four clock-output pads and JTAG are 1.8 V. The GPIO_IO pads,
   UART1/2, I2C1/2, SAI1 and PDM are 3.3 V. The microSD pads switch between the two.
5. There is no Wi-Fi, no Ethernet PHY, no USB connector, no debug connector and no boot
   switch on the SOM. Four boot straps sit on UART1_TXD, UART2_TXD, SAI1_TXFS and
   SAI1_TXD0, and whatever the base board hangs on those four pins can change the boot
   mode.

## 0. Sources and method

| Tag | Source | How it was read |
|---|---|---|
| S-NET | `SCH-51943_B4.zip`: `pstxnet.dat`, `pstxprt.dat`, `pstchip.dat` (Allegro netlist of the SOM, written by OrCAD Capture's PSTWRITER 17.4 on 2024-11-13) | Parsed with a Python script: net -> (reference, pin number, pin name) |
| S-BOM | `BOM-51943_B4.xls`, and `SCH-51943_B4.BOM` inside the schematic archive | The `.xls` was decoded with an own BIFF reader; fitted/not fitted comes from its `ASSY_OPT` column |
| S-PDF | `SPF-51943_B4.pdf` (14 sheets), `DNP-51943_B4.pdf` (assembly drawings, both sides) | `pdftotext -layout`, and `pdftoppm` renders read page by page |
| S-BRD | `LAY-51943_B3.brd` (Cadence Allegro) | Imported with KiCad 10.0.8 (`kicad-cli pcb import`) into a scratch file, read with `pcbnew`: outline, footprints, pads, nets, drill, text on the drawing layers |
| B-BRD | `LAY-51961_B6.brd` (base board) | Same. The base-board package has no netlist files, so its netlist here is the pad-to-net table of this import |
| B-BOM | `BOM-51961_B6.xls` | As S-BOM |
| B-PDF | `SPF-51961_B6.pdf` (19 sheets), `DNP-51961_B6.pdf`, `STK-51961.pdf` (the fabricator's stack-up and impedance sheet, inside `GRB-51961_B6.zip`) | As S-PDF |
| IBIS | `imx93_306fccsp_11x11_121.ibs` | `[Pin]` and `[Pin Mapping]` parsed: the pull-up reference of each ball is its I/O supply |
| BSDL | `MX93_306FCCSP_11x11.bsdl` | Only to confirm the four no-connect balls |
| MUX | `imx-env/linux-imx/arch/arm64/boot/dts/freescale/imx93-pinfunc.h` | Parsed: pad -> function -> mux mode |
| DTS | `imx93-11x11-evk.dts` in the same folder | Read for how NXP's software uses the pads |

Not read: the OrCAD `.DSN`/`.opj` design files (binary), the Gerber artwork (`.art`), the
drill files and the IPC-D-356 netlists. They were not needed once the `.brd` files
imported.

Coordinates in this note are in millimetres, Y up, **seen from the top (component) side
of the board**. Because the SOM lies on the base board face up, the same view applies to
both boards with no mirroring. The origin used is the centre of the SOM mounting hole
nearest the SOM's lower-left corner (`BH803` on the SOM, `BH204` under it on NXP's base
board).

## 1. What the packages contain

| | SOM (`MCIMX93-SOM.zip`) | Base board (`MCIMX93-BB.zip`) |
|---|---|---|
| Board name and number | MCIMX93-SOM, 51943 (fabrication part 170-51943) | MCIMX93-BB, 51961 (170-51961) |
| Schematic | SCH/SPF-51943 **rev B4**, 2024-11-13, 14 sheets. B4 changes notes only, the circuit is B3 | SCH/SPF-51961 **rev B6**, 2024-11-13, 19 sheets. B6 changes notes only |
| Layout | LAY-51943 **rev B3** (last change 2024-04-24). There is no B4 layout; the assembly drawing is labelled B4 over the B3 artwork | LAY-51961 **rev B6** |
| Copper layers | 6: TOP, L2_GND_1, L3_INT_1, L4_PWR, L5_GND_2, BOTTOM | 8: TOP, L2_GND1, L3_IN1, L4_POWER_1, L5_POWER_2, L6_IN2, L7_GND2, BOTTOM |
| Outline | 73.74 x 61.11 mm | 189.07 x 127.00 mm |
| Files | BOM `.xls`; assembly drawing PDF; schematic PDF; schematic archive (OrCAD `.DSN`/`.opj`, Allegro netlist, text BOM); layout `.brd` (twice, identical: loose and inside `LAY-51943_B3.zip`); Gerber archive (RS-274X `.art`, drill, IPC-D-356) | BOM `.xls`; assembly drawing PDF; schematic PDF; OrCAD `.DSN`/`.opj` (no netlist export); layout `.brd`; Gerber archive, which also holds the stack-up sheet |
| Tools | OrCAD Capture for the schematic, Cadence Allegro for the board | the same |

The EVK as sold is assembly 51960 = SOM 51943 + base board 51961. `IMX93-IBIS.zip` holds
IBIS models for the 9x9, 11x11 and 14x14 packages; `IMX93-BSDL.zip` the boundary-scan
files for the same three.

The SOM's fabrication notes (text in the `.brd`) ask for IPC-A-600 class 2, Tg >= 150 C,
ENIG on both sides, 4 mil track and 5 mil gap minimum, and filled and plated-over
via-in-pad. Its smallest via is 0.203 mm drill in a 0.406 mm pad. None of this constrains
the base board; it is here to show what class of board the SOM is.

## 2. The SOM

### 2.1 What is on it

| Block | Part | Notes |
|---|---|---|
| SoC | `U101`. The BOM line reads "socket, 306-ball, 0.5 mm, plus MIMX9352CVVxMAB", NXP part numbers 211-81728 and 330-77540. The schematic symbol is named MIMX9352DVNXLAA | i.MX 9352, two Cortex-A55 and one Cortex-M33, 306-ball 11x11 mm, 0.5 mm pitch. By the part-number key on sheet 13: C = industrial -40 to 105 C, VV = 11x11 alternate package, M = 1.7 GHz, B = silicon revision 2.0. The BOM in this package describes a socketed build; see section 9 |
| RAM | `U201` Micron MT53E1G16D1ZW-046 AAT:C | LPDDR4/LPDDR4X, 1G x 16 = 2 GB, 200-ball |
| eMMC | `U501` SanDisk SDINBDA6-16G-I | 16 GB, eMMC 5.1, on uSDHC1 (8 bit) |
| PMIC | `U701` NXP PCA9451AHNY | On LPI2C2, address 0x25. Six bucks, three LDOs, one load switch, an I2C level translator, a 32.768 kHz output |
| Crystals | `Y401` 24 MHz (Epson TSX-3225); `QZ401` 32.768 kHz on the SoC's RTC pins; `QZ701` 32.768 kHz on the PMIC | Both 32 kHz parts are Abracon ABS07 |
| Power measurement | Five PAC1934 monitors (`U902`, `U904`, `U907`, `U911`, `U912`), I/O expander `U909` ADP5585, temperature sensor `U913` PCT2075, EEPROM `U914` 93LC56B, load switches `U901` DML3006 and `U903`, `U906`, `U908`, `U910` TPS22990, LDO `U905` RT9193-33 | All on their own I2C bus that leaves through J901. Not optional: see 2.5 |
| LED | `D601` green, from `VDD_3V3` through 1 k | "3.3 V is up" |
| Mounting | Four plated holes `BH801` to `BH804`, grounded | Section 3.3 |

### 2.2 What is not on it and must be on the base board

- **Wi-Fi / Bluetooth.** None. NXP's base board carries an M.2 Key-E socket on uSDHC3
  (SDIO, 1.8 V), LPUART5 (on the JTAG pads) and SAI1 (through a 3.3 V to 1.8 V buffer).
  The car's link to the steering wheel is Wi-Fi, so the new base board needs a module.
- **Ethernet PHYs and magnetics.** Both ports leave the SOM as raw RGMII at 1.8 V.
- **USB connectors, VBUS switching and VBUS detection.** Only D+/D-, ID and a
  "VBUS present" input per port cross the connector.
- **microSD socket**, its ESD protection and the card-detect switch.
- **Boot-mode selection.** The SOM alone boots from its eMMC (2.6).
- **Debug.** No JTAG header and no UART bridge; JTAG and both console UARTs are connector
  pins. JTAG also has four test pads on the SOM's top side.
- **Power button, reset button**, and any **RTC backup**: the SoC's RTC supply is the
  PMIC's always-on LDO, which runs from the 5 V input. NXP's base board adds a separate
  RTC chip with its own backup cell for that reason.
- **CAN transceivers, audio codec or amplifier, display and camera connectors.**

### 2.3 Supply: what the base board provides

One rail.

| Item | Value | Source |
|---|---|---|
| Rail | `BB_VSYS_5V`, J801 pins 1 to 10 (ten pins) with ground on J801 pins 11 to 18 next to them | S-NET |
| Voltage | NXP's base board regulates it to about 5.2 V: feedback divider 43 k / 5.6 k on a 0.6 V reference, labelled "5.2 V / 8 A" for the whole board. The PMIC is a 2.7 to 5.5 V part by its BOM description | B-PDF sheet 5, B-BOM, S-BOM |
| Current | Not stated as a requirement. The SOM's power-tree sheet labels the PMIC input "5 V / 3 A". The PMIC's regulators are sized 4 A at 0.85 V, 2 A at 0.6 V, 3 A at 3.3 V, 2 A at 1.8 V, 1.5 A at 1.1 V | S-PDF sheets 3, 10 |
| Path on the SOM | J801 -> load switch `U901` in parallel with 0.4 ohm (`R901`) -> 0.02 ohm (`R904`) -> `VSYS_5V` = every PMIC input. A direct 0 ohm link (`R802`) is not fitted | S-NET, S-BOM |
| Enable | None needed. The PMIC starts when 5 V arrives: its always-on LDO1 powers the SoC's backup domain, the SoC raises `PMIC_ON_REQ`, the PMIC runs its sequence and releases `POR_B` | S-PDF sheets 7, 10 |
| Decoupling at the connector | NXP's base board: 2 x 10 uF at the 5 V pins. On the SOM: 2 x 10 uF | B-PDF sheet 4, S-PDF sheet 11 |

NXP's base board does not switch this rail: it is live whenever the input buck runs.

### 2.4 Supply: what the SOM gives back, and the control pins

| Rail | Pins | Made by | Limit stated | Use on NXP's base board |
|---|---|---|---|---|
| `VDD_3V3` | J803 91 to 100 | PMIC BUCK4, through a 0.02 ohm sense resistor | BUCK4: 3 A in total, shared with the SoC's 3.3 V I/O, the eMMC and the SD switch. The share left for the base board is not stated | **All** of the base board's 3.3 V logic, and the enable of its 5 V load switch |
| `VDD_1V8` | J801 19 to 26 | PMIC BUCK5, through 0.02 ohm | BUCK5: 2 A in total; the SOM's own 1.8 V load is listed as 1040 mA "peripherals included" | 1.8 V logic: PHY I/O pull-ups, level shifters, codec core, JTAG reference |
| `VSD2_3V3` | J803 77 to 80 | PMIC load switch, through 0.1 ohm | 400 mA | microSD card supply. Switched by the SoC pad `SD2_RESET_B` (as a GPIO, high = on), which is wired to the PMIC's switch enable and has a 4.7 k pull-up to `NVCC_SD2` |
| `NVCC_SD2` | J803 55 | PMIC LDO5, through 1 ohm | 150 mA, of which the SoC's SD2 pads are the load | Reference only: pull-up and buffer supply of the card-detect line. 1.8 V or 3.3 V, selected by the SoC pad `SD2_VSELECT` wired to the PMIC |
| `NVCC_AON`, `NVCC_GPIO` | J803 90, J803 89 | The SoC's two 3.3 V I/O supplies, fed on the SOM from `VDD_3V3` | Not a supply for the base board | Not connected (the two links to `VDD_3V3` on the base board are not fitted). Leave open or use as a sense point |
| `NVCC_BBSM_1V8` | J802 53 | PMIC LDO1, always on while 5 V is present | 10 mA; the SoC's backup domain needs 2 mA | Pull-up reference for the tamper header only |

Order: the base board's 3.3 V parts are powered by the SOM, so they come up after the SoC
core rails (BUCK4 is slot T7 of the PMIC's sequence T1 to T8, 2 ms a step by the sheet's
note) and before `POR_B` is released. NXP also gates its own 5 V peripheral rail with
`VDD_3V3`. So the base-board logic that touches SoC pads is never powered before the SOM;
the parts that are powered independently (the USB debug bridge, the USB-C controllers)
reach the SoC through buffers or open-drain lines.

Control pins:

| Pin | Net | Level | What it is | On the SOM | On NXP's base board |
|---|---|---|---|---|---|
| J802.75 | `ONOFF` | 1.8 V (backup domain) | SoC on/off button input | 100 k pull-up to `NVCC_BBSM_1V8` | Push button to ground, 100 pF |
| J802.77 | `SYS_NRST` | not stated | PMIC cold-reset input (`PMIC_RST_B`) through 0 ohm. The sheet's note calls it the cold reset | Pull-up position not fitted | Push button to ground, 100 pF. No pull-up there either |
| J802.57 | `POR_B` | 1.8 V | PMIC power-on-reset output, also the SoC's `POR_B` (0 ohm) | 100 k pull-up to `NVCC_BBSM_1V8`. Low also resets the SOM's I/O expander | Buffered by an open-drain gate with a 10 k pull-up to 3.3 V to reset the base board's I/O expanders; a debug probe can pull it low through a diode (warm reset of the SoC only) |
| J802.63 | `PMIC_ON_REQ` | 1.8 V | SoC output to the PMIC | 100 k pull-down | Monitoring only |
| J802.73 | `PMIC_STBY_REQ` | 1.8 V | SoC output to the PMIC | 100 k pull-down | Monitoring only |
| J803.17 | `WDOG_B` | 3.3 V | SoC watchdog output, wired to the PMIC's watchdog reset input | 100 k pull-up to `NVCC_AON` | Monitoring only |
| J801.32 | `PMIC_NINT` | open drain | PMIC interrupt | no pull-up | 10 k to 3.3 V, then to an I/O expander input. The Linux device tree takes the PMIC interrupt from that expander |
| J801.34 | `PMIC_32K_OUT` | 1.8 V | PMIC 32.768 kHz output | The link to the SoC's RTC input is not fitted (the SoC has its own crystal) | Offered to the M.2 socket as its slow clock, through a transistor stage |
| J801.27, 29 | `PMIC_SCLL`, `PMIC_SDAL` | 1.8 V | **I2C1 at 1.8 V**: the low side of the PMIC's built-in level translator, whose high side is I2C1 | 4.7 k pull-ups to `VDD_1V8` | I2C for the MIPI-DSI display connector and the M.2 socket |
| J801.31, 33 | `PMIC_SCLH`, `PMIC_SDAH` | 3.3 V | **The same node as `I2C1_SCL` / `I2C1_SDA`** (two 0 ohm links in series) | | Not connected |

There is no power-good output as such: `POR_B` going high is the "rails are up" signal,
and `VDD_3V3` present is what NXP uses to enable base-board rails.

### 2.5 The 12-pin connector J901 must be powered

`J901` carries the SOM's measurement bus: 3.3 V in (`VMEAS_3V3`, pins 1 and 11), ground
(2, 12), an I2C bus, an interrupt and a reset for the SOM's I/O expander, and three lines
of a small EEPROM. All of it belongs to NXP's remote power-measurement feature and is
driven by the FTDI chip on the base board.

It cannot simply be left off, because of how the SOM's five supply paths are built. Each
has a low-value sense resistor in series with a load switch, and a high-value sense
resistor across the switch:

| Path | Switch | Series resistance with the switch on (plus the switch itself) | With the switch off |
|---|---|---|---|
| 5 V input to the PMIC | `U901` | 0.02 ohm | 0.42 ohm |
| SoC core, 0.85 V | `U906` | 0.005 ohm | 1.005 ohm |
| DDR 1.1 V | `U908` | 0.05 ohm | 2.05 ohm |
| DDR 0.6 V | `U910` | 0.05 ohm | 2.05 ohm |
| Backup domain 1.8 V | `U903` | 10 ohm | 509 ohm |

The five enable lines have 4.7 k pull-ups, and those pull-ups go to `VMEAS_3V3`, which
exists only on J901. With `VMEAS_3V3` at 3.3 V and nobody driving the I/O expander, all
five switches are on: that is the default state NXP's notes describe. With J901 open the
enables have no source of a high level, so the paths stay on their large resistors. The
PMIC's remote-sense link for the core rail is not fitted, so nothing corrects the drop.

NXP's base board makes `VMEAS_3V3` from the SOM's own `VDD_3V3` through a Schottky diode
(NSR0320), OR-ed with a 3.3 V LDO on the debug USB port. The SOM therefore starts on the
large resistors, 3.3 V appears, and the switches close.

For a new base board: fit the mating 12-pin receptacle, tie pins 1 and 11 to `VDD_3V3`
(through a Schottky as NXP does, or directly), pins 2 and 12 to ground, and leave pins 3
to 10 open or on test pads. The current drawn by the measurement parts is not stated.

### 2.6 Boot mode

Four pads are sampled at reset as `BOOT_MODE[3:0]`:

| Bit | Pad | Connector pin | On the SOM |
|---|---|---|---|
| 0 | `UART1_TXD` | J803.1 | nothing fitted |
| 1 | `UART2_TXD` | J803.5 | **10 k pull-up to `NVCC_AON`** |
| 2 | `SAI1_TXFS` | J803.12 | nothing fitted |
| 3 | `SAI1_TXD0` | J803.16 | nothing fitted |

The SoC's own pull-downs on these pads are 27 to 38 k by the sheet's note. With nothing
on the base board the code is 0010: boot the Cortex-A55 from the eMMC on uSDHC1. The other
codes that matter: 0001 serial download over USB1 or USB2, 0011 microSD on uSDHC2, and
the same three with bit 3 set (1001, 1010, 1011) to boot the Cortex-M33 first; with bit 3
set the download port is USB1 only. 0000 and 1000 boot from fuses.

### 2.7 Loads the SOM already puts on connector signals

| Net | Load on the SOM |
|---|---|
| `I2C1_SCL`, `I2C1_SDA` | 4.7 k to `NVCC_AON` each; PMIC level-translator high side |
| `I2C2_SCL`, `I2C2_SDA` | 4.7 k to `NVCC_AON` each; the PMIC's control port (address 0x25) |
| `UART2_TXD` | 10 k to `NVCC_AON` (boot strap) |
| `WDOG_B` | 100 k to `NVCC_AON`; PMIC watchdog input |
| `ONOFF`, `POR_B` | 100 k to `NVCC_BBSM_1V8` each |
| `PMIC_ON_REQ`, `PMIC_STBY_REQ`, `CLKIN1`, `CLKIN2` | 100 k to ground each |
| `JTAG_TCK` | 10 k to ground (`R403`; fitted by the BOM, drawn as not fitted in the PDF) |
| `USB1_VBUS_3V3` | 52.3 k to ground |
| `PMIC_SCLL`, `PMIC_SDAL` | 4.7 k to `VDD_1V8` each |
| `SD2_CMD`, `SD2_DATA0` | pull-up positions to `NVCC_SD2`, not fitted |

Everything else reaches the connector with nothing on it but a test pad.

## 3. The board-to-board connectors

### 3.1 Parts

| SOM | Part on the SOM (S-BOM) | Mate on NXP's base board (B-BOM) | Pins |
|---|---|---|---|
| `J801` | Hirose **DF40C-80DP-0.4V(51)**, plug | `J101` Hirose **DF40C-80DS-0.4V(51)**, receptacle | 2 x 40 |
| `J802` | Hirose **DF40C-80DP-0.4V(51)**, plug | `J103` Hirose **DF40C-80DS-0.4V(51)**, receptacle | 2 x 40 |
| `J803` | Hirose **DF40C-100DP-0.4V(51)**, plug | `J102` Hirose **DF40C-100DS-0.4V(51)**, receptacle | 2 x 50 |
| `J901` | Hirose **DF40C-12DP-0.4V(51)**, plug | `J1404` Hirose **DF40B-12DS-0.4V(51)**, receptacle (the BOM says DF40B for this one) | 2 x 6 |

- Pitch 0.4 mm along the row (measured between pad centres in both `.brd` files).
- Pad rows: 2.736 mm apart on the SOM plugs, 3.080 mm apart on NXP's receptacle
  footprints. Signal pads 0.203 mm wide; 0.686 mm long on the SOM, 0.711 mm on the base
  board. The SOM plugs have four extra fitting pads each (0.356 x 0.686 mm, 0.475 mm
  beyond the end pins); NXP's 80- and 100-pin receptacle footprints have signal pads only.
- Stack height: NXP sets the board-to-board gap with four surface-mount M2 standoffs
  1.5 mm long (`BH201` to `BH204`, Sinhoo APD01-002, "M2 x 0.4, L 1.5 mm"). That is the
  evidence in the package for a 1.5 mm mated height; Hirose's datasheet is not in it.
- All four SOM connectors are on the SOM's **bottom** side; the mates are on the base
  board's **top** side.

### 3.2 The gap under the SOM

1.5 mm. The SOM's bottom side carries about a hundred small parts in it: 0201 and 0402
capacitors under the SoC and the RAM, and 0603 capacitors (10 uF, the PMIC's input
capacitors). NXP's base board keeps its top side under the SOM nearly empty: the four
receptacles, the four standoffs, eight 0402/0603 decoupling capacitors next to the
receptacles, about a dozen small resistors and test pads. The M.2 socket that lies in the
same area is on the bottom side.

### 3.3 Positions

SOM outline 73.74 x 61.11 mm. Origin = centre of `BH803`; top view; X to the right, Y up.

| Feature | X | Y | Notes |
|---|---|---|---|
| Board outline | -17.86 to +55.88 | -4.01 to +57.10 | The strip left of X = 0 carries the measurement circuit |
| `BH803` | 0.000 | 0.000 | Mounting holes: 2.69 mm finished (106 mil +/-3), plated, 4.40 mm pad, net GND |
| `BH804` | 53.340 | 0.000 | |
| `BH802` | 0.000 | 53.340 | |
| `BH801` | 53.340 | 53.340 | The four holes are a 53.34 mm (2.100 in) square |
| `J801` centre | 40.342 | 5.679 | Row along X. **Pin 1 at (48.142, 7.047)**, pin 2 at (48.142, 4.311), pin 79 at (32.542, 7.047), pin 80 at (32.542, 4.311) |
| `J802` centre | 33.423 | 53.268 | Row along X. **Pin 1 at (25.623, 51.901)**, pin 2 at (25.623, 54.636), pin 79 at (41.223, 51.901), pin 80 at (41.223, 54.636) |
| `J803` centre | 50.311 | 29.634 | Row along Y. **Pin 1 at (48.943, 39.435)**, pin 2 at (51.679, 39.435), pin 99 at (48.943, 19.834), pin 100 at (51.679, 19.834) |
| `J901` centre | 15.000 | 51.448 | Row along Y. **Pin 1 at (13.632, 52.448)**, pin 2 at (16.368, 52.448), pin 11 at (13.632, 50.448), pin 12 at (16.368, 50.448) |

Reading the table: on the three large connectors the odd pins are the row nearer the
middle of the SOM and the even pins the row nearer its edge. J801 counts from right to
left, J802 from left to right, J803 from top to bottom.

The same features on NXP's base board, measured from its hole `BH204` (which sits at
(79.117, 45.874) from that board's lower-left corner), are the receptacle pad pattern a
new base board needs:

| Receptacle | Centre | Pin 1 | Pin 2 | Last odd pin | Last even pin |
|---|---|---|---|---|---|
| `J101` (for J801) | (40.343, 5.682) | (48.143, 7.222) | (48.143, 4.142) | 79: (32.543, 7.222) | 80: (32.543, 4.142) |
| `J103` (for J802) | (33.423, 53.263) | (25.623, 51.723) | (25.623, 54.803) | 79: (41.223, 51.723) | 80: (41.223, 54.803) |
| `J102` (for J803) | (50.324, 29.634) | (48.784, 39.434) | (51.864, 39.434) | 99: (48.784, 19.834) | 100: (51.864, 19.834) |
| `J1404` (for J901) | (14.995, 51.451) | (13.455, 52.451) | (16.535, 52.451) | 11: (13.455, 50.451) | 12: (16.535, 50.451) |

Base-board holes for the standoffs: 3.12 mm drill, 5.13 mm pad, net GND, on the same
53.34 mm square. `J1404` has four fitting pads 0.711 x 0.356 mm at (13.455 and 16.535,
49.251 and 53.651).

The two frames agree to a few micrometres along the pin rows (0.004 mm or better over
all 272 pins); across the rows the receptacle pads sit 0.17 to 0.19 mm further out than
the plug pads, as the two footprints differ. These numbers are NXP's footprints, not
Hirose's recommended land pattern: check the new footprint against Hirose's drawing.

## 4. Pin tables

### 4.1 How the numbering was established

- **Pin numbers** are the pad numbers of the SOM's footprints: 1 to 80, 1 to 100, 1 to 12.
  The schematic PDF prints the same numbers at the connector symbols. The symbol behind
  J801, J802 and J901 also has pin *names* A1, B1, A2, B2, ... (A = odd numbers,
  B = even); they appear only in the netlist file and are not used here.
- **Schematic against layout, SOM:** for all 272 pins the net in `pstxnet.dat` equals the
  net on the pad of the same number in `LAY-51943_B3.brd`. No difference.
- **SOM against base board, by net:** for every pin number the net on the SOM plug was
  compared with the net on the pad of the same number of the receptacle in
  `LAY-51961_B6.brd`. 66 of 80 (J801/J101), 79 of 80 (J802/J103), 80 of 100 (J803/J102)
  and 9 of 12 (J901/J1404) carry the identical name; every remaining pin carries the same
  signal under the base board's own name (for example `BB_VSYS_5V` / `DCDC_5V_OUT`,
  `GPIO_IO05` / `EXP_GPIO_IO05`, `CLKO04` / `IMU_INT1`) or is unused on both sides.
- **SOM against base board, by position:** the SOM's pad centres were moved into the base
  board's frame with the offset between mounting holes `BH803` and `BH204`, with no
  rotation and no mirror. Every numbered pad then lies over the base-board pad with the
  same number: within 0.004 mm along the row, on the same side of the connector's centre
  line, for all 272 pins.

So **pin n of the plug mates with pin n of the receptacle** in NXP's numbering, and a
new base board that copies the receptacle positions of section 3.3 with the nets of the
tables below is wired like NXP's.

- **Cross-check against the schematic PDF:** sheet 11 of `SPF-51943_B4.pdf` was rendered at
  330 dpi and 30 pins were compared by eye with the netlist: J801 pins 27, 32, 38, 51, 54,
  69, 73, 80; J802 pins 3, 46, 50, 51, 53, 57, 63, 75, 77, 80; J803 pins 1, 6, 17, 36,
  38, 51, 54, 55, 73, 89, 90, 100. All 30 agree. Sheet 4 of the base-board PDF shows the
  same numbers on the receptacles.

### 4.2 Reading the tables

- "Reaches" names the SoC ball and its pad name as `imx93-pinfunc.h` spells it (use that
  name to look up the mux options), or the SOM part behind the pin.
- "Domain" is the supply of the pad's I/O cell. It comes from the IBIS file's pull-up
  reference for that ball, and the voltage of that supply on this SOM comes from the
  netlist: `NVCC_WAKEUP` = 1.8 V, `NVCC_GPIO` = `NVCC_AON` = 3.3 V, `NVCC_SD2` = 1.8 or
  3.3 V, `NVCC_BBSM` = 1.8 V. Eight pads have no entry in the IBIS mapping
  (`GPIO_IO00`, `06`, `12`, `18`, `19`, `24`, `25` and `WDOG_ANY`); they are marked [b]
  and take the domain of their bank, which agrees with the "3.3 V rail" bracket NXP drew
  around those pins on the connector sheet.
- "Net on NXP's base board" is the net on the pad of the same number of the mating
  receptacle; "same" means the identical name.
- Ground pins: J801 11-18, 28, 30, 35, 36, 45, 46, 52, 55, 62, 65, 71, 72 (20);
  J802 1, 2, 7, 8, 13, 14, 19, 20, 25, 26, 31, 32, 37, 38, 43, 44, 48, 49, 54, 55, 60,
  65, 66, 70, 71, 76, 79 (27); J803 9, 10, 19, 20, 29, 30, 39, 40, 49, 50, 57, 60, 67,
  68, 75, 76, 81-88 (24); J901 2, 12.

### 4.3 The tables

#### J801 (mates with J101 of NXP's base board)

| Pin | Net on the SOM | Reaches on the SOM | Domain | Net on NXP's base board |
|---|---|---|---|---|
| 1 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 2 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 3 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 4 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 5 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 6 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 7 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 8 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 9 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 10 | `BB_VSYS_5V` | 5 V input of the SOM: load switch U901 and sense resistors to VSYS_5V (PMIC inputs), LDO U905 | 5 V supply in | `DCDC_5V_OUT` |
| 11 | `GND` | ground | 0 V | same |
| 12 | `GND` | ground | 0 V | same |
| 13 | `GND` | ground | 0 V | same |
| 14 | `GND` | ground | 0 V | same |
| 15 | `GND` | ground | 0 V | same |
| 16 | `GND` | ground | 0 V | same |
| 17 | `GND` | ground | 0 V | same |
| 18 | `GND` | ground | 0 V | same |
| 19 | `VDD_1V8` | PMIC BUCK5 output through 0.02 ohm (R1041) | 1.8 V supply out | same |
| 20 | `VDD_1V8` | PMIC BUCK5 output through 0.02 ohm (R1041) | 1.8 V supply out | same |
| 21 | `VDD_1V8` | PMIC BUCK5 output through 0.02 ohm (R1041) | 1.8 V supply out | same |
| 22 | `VDD_1V8` | PMIC BUCK5 output through 0.02 ohm (R1041) | 1.8 V supply out | same |
| 23 | `VDD_1V8` | PMIC BUCK5 output through 0.02 ohm (R1041) | 1.8 V supply out | same |
| 24 | `VDD_1V8` | PMIC BUCK5 output through 0.02 ohm (R1041) | 1.8 V supply out | same |
| 25 | `VDD_1V8` | PMIC BUCK5 output through 0.02 ohm (R1041) | 1.8 V supply out | same |
| 26 | `VDD_1V8` | PMIC BUCK5 output through 0.02 ohm (R1041) | 1.8 V supply out | same |
| 27 | `PMIC_SCLL` | PMIC pin 27 SCLL (low side of the PMIC's I2C level translator), 4.7 k to VDD_1V8 | 1.8 V | same |
| 28 | `GND` | ground | 0 V | same |
| 29 | `PMIC_SDAL` | PMIC pin 26 SDAL (low side of the PMIC's I2C level translator), 4.7 k to VDD_1V8 | 1.8 V | same |
| 30 | `GND` | ground | 0 V | same |
| 31 | `PMIC_SCLH` | PMIC pin 25 SCLH through R724 0 ohm; the same node is I2C1_SCL through R717 0 ohm | 3.3 V (NVCC_AON) | same |
| 32 | `PMIC_NINT` | PMIC pin 13 IRQ_B (no pull-up on the SOM) | open drain | same |
| 33 | `PMIC_SDAH` | PMIC pin 24 SDAH through R725 0 ohm; the same node is I2C1_SDA through R719 0 ohm | 3.3 V (NVCC_AON) | same |
| 34 | `PMIC_32K_OUT` | PMIC pin 7 CLK_32K_OUT (link R411 to the SoC's RTC_XTALI not fitted) | 1.8 V | same |
| 35 | `GND` | ground | 0 V | same |
| 36 | `GND` | ground | 0 V | same |
| 37 | `ENET1_MDC` | SoC ball AA11 `ENET1_MDC` | 1.8 V (NVCC_WAKEUP) | same |
| 38 | `ENET1_TD3` | SoC ball V12 `ENET1_TD3` | 1.8 V (NVCC_WAKEUP) | same |
| 39 | `ENET1_MDIO` | SoC ball AA10 `ENET1_MDIO` | 1.8 V (NVCC_WAKEUP) | same |
| 40 | `ENET1_TD2` | SoC ball U12 `ENET1_TD2` | 1.8 V (NVCC_WAKEUP) | same |
| 41 | `ENET1_RD3` | SoC ball Y10 `ENET1_RD3` | 1.8 V (NVCC_WAKEUP) | same |
| 42 | `ENET1_TD1` | SoC ball T12 `ENET1_TD1` | 1.8 V (NVCC_WAKEUP) | same |
| 43 | `ENET1_RD2` | SoC ball AA9 `ENET1_RD2` | 1.8 V (NVCC_WAKEUP) | same |
| 44 | `ENET1_TD0` | SoC ball W11 `ENET1_TD0` | 1.8 V (NVCC_WAKEUP) | same |
| 45 | `GND` | ground | 0 V | same |
| 46 | `GND` | ground | 0 V | same |
| 47 | `ENET1_RD1` | SoC ball Y9 `ENET1_RD1` | 1.8 V (NVCC_WAKEUP) | same |
| 48 | `ENET1_TX_CTL` | SoC ball V10 `ENET1_TX_CTL` | 1.8 V (NVCC_WAKEUP) | same |
| 49 | `ENET1_RD0` | SoC ball AA8 `ENET1_RD0` | 1.8 V (NVCC_WAKEUP) | same |
| 50 | `ENET1_TXC` | SoC ball U10 `ENET1_TXC` | 1.8 V (NVCC_WAKEUP) | same |
| 51 | `ENET1_RX_CTL` | SoC ball Y8 `ENET1_RX_CTL` | 1.8 V (NVCC_WAKEUP) | same |
| 52 | `GND` | ground | 0 V | same |
| 53 | `ENET1_RXC` | SoC ball AA7 `ENET1_RXC` | 1.8 V (NVCC_WAKEUP) | same |
| 54 | `ENET2_MDC` | SoC ball Y7 `ENET2_MDC` | 1.8 V (NVCC_WAKEUP) | same |
| 55 | `GND` | ground | 0 V | same |
| 56 | `ENET2_MDIO` | SoC ball AA6 `ENET2_MDIO` | 1.8 V (NVCC_WAKEUP) | same |
| 57 | `ENET2_RD3` | SoC ball Y6 `ENET2_RD3` | 1.8 V (NVCC_WAKEUP) | same |
| 58 | `ENET2_TD3` | SoC ball T10 `ENET2_TD3` | 1.8 V (NVCC_WAKEUP) | same |
| 59 | `ENET2_RD2` | SoC ball AA5 `ENET2_RD2` | 1.8 V (NVCC_WAKEUP) | same |
| 60 | `ENET2_TD2` | SoC ball V8 `ENET2_TD2` | 1.8 V (NVCC_WAKEUP) | same |
| 61 | `ENET2_RD1` | SoC ball Y5 `ENET2_RD1` | 1.8 V (NVCC_WAKEUP) | same |
| 62 | `GND` | ground | 0 V | same |
| 63 | `ENET2_RD0` | SoC ball AA4 `ENET2_RD0` | 1.8 V (NVCC_WAKEUP) | same |
| 64 | `ENET2_TD1` | SoC ball U8 `ENET2_TD1` | 1.8 V (NVCC_WAKEUP) | same |
| 65 | `GND` | ground | 0 V | same |
| 66 | `ENET2_TD0` | SoC ball T8 `ENET2_TD0` | 1.8 V (NVCC_WAKEUP) | same |
| 67 | `ENET2_RX_CTL` | SoC ball Y4 `ENET2_RX_CTL` | 1.8 V (NVCC_WAKEUP) | same |
| 68 | `ENET2_TX_CTL` | SoC ball V6 `ENET2_TX_CTL` | 1.8 V (NVCC_WAKEUP) | same |
| 69 | `ENET2_RXC` | SoC ball AA3 `ENET2_RXC` | 1.8 V (NVCC_WAKEUP) | same |
| 70 | `ENET2_TXC` | SoC ball U6 `ENET2_TXC` | 1.8 V (NVCC_WAKEUP) | same |
| 71 | `GND` | ground | 0 V | same |
| 72 | `GND` | ground | 0 V | same |
| 73 | `CLKO04` | SoC ball V4 `CCM_CLKO4` | 1.8 V (NVCC_WAKEUP) | `IMU_INT1` |
| 74 | `JTAG_TDO` | SoC ball Y2 `DAP_TDO_TRACESWO` | 1.8 V (NVCC_WAKEUP) | same |
| 75 | `CLKO03` | SoC ball U4 `CCM_CLKO3` | 1.8 V (NVCC_WAKEUP) | `CSI_MCLK` |
| 76 | `JTAG_TCK` | SoC ball Y1 `DAP_TCLK_SWCLK` | 1.8 V (NVCC_WAKEUP) | same |
| 77 | `CLKO02` | SoC ball Y3 `CCM_CLKO2` | 1.8 V (NVCC_WAKEUP) | `EXP_NIRQ` |
| 78 | `JTAG_TMS` | SoC ball W2 `DAP_TMS_SWDIO` | 1.8 V (NVCC_WAKEUP) | same |
| 79 | `CLKO01` | SoC ball AA2 `CCM_CLKO1` | 1.8 V (NVCC_WAKEUP) | `SD3_NWAKE` |
| 80 | `JTAG_TDI` | SoC ball W1 `DAP_TDI` | 1.8 V (NVCC_WAKEUP) | same |

#### J802 (mates with J103 of NXP's base board)

| Pin | Net on the SOM | Reaches on the SOM | Domain | Net on NXP's base board |
|---|---|---|---|---|
| 1 | `GND` | ground | 0 V | same |
| 2 | `GND` | ground | 0 V | same |
| 3 | `DSI_CLK_N` | SoC ball D6 `MIPI_DSI1_CLK_N` | MIPI D-PHY | same |
| 4 | `LVDS_TX3_P` | SoC ball C1 `LVDS_D3_P` | LVDS | same |
| 5 | `DSI_CLK_P` | SoC ball E6 `MIPI_DSI1_CLK_P` | MIPI D-PHY | same |
| 6 | `LVDS_TX3_N` | SoC ball B1 `LVDS_D3_N` | LVDS | same |
| 7 | `GND` | ground | 0 V | same |
| 8 | `GND` | ground | 0 V | same |
| 9 | `DSI_D0_N` | SoC ball A6 `MIPI_DSI1_D0_N` | MIPI D-PHY | same |
| 10 | `LVDS_TX2_P` | SoC ball B2 `LVDS_D2_P` | LVDS | same |
| 11 | `DSI_D0_P` | SoC ball B6 `MIPI_DSI1_D0_P` | MIPI D-PHY | same |
| 12 | `LVDS_TX2_N` | SoC ball A2 `LVDS_D2_N` | LVDS | same |
| 13 | `GND` | ground | 0 V | same |
| 14 | `GND` | ground | 0 V | same |
| 15 | `DSI_D1_N` | SoC ball A7 `MIPI_DSI1_D1_N` | MIPI D-PHY | same |
| 16 | `LVDS_CLK_P` | SoC ball B3 `LVDS_CLK_P` | LVDS | same |
| 17 | `DSI_D1_P` | SoC ball B7 `MIPI_DSI1_D1_P` | MIPI D-PHY | same |
| 18 | `LVDS_CLK_N` | SoC ball A3 `LVDS_CLK_N` | LVDS | same |
| 19 | `GND` | ground | 0 V | same |
| 20 | `GND` | ground | 0 V | same |
| 21 | `DSI_D2_N` | SoC ball A8 `MIPI_DSI1_D2_N` | MIPI D-PHY | same |
| 22 | `LVDS_TX1_P` | SoC ball B4 `LVDS_D1_P` | LVDS | same |
| 23 | `DSI_D2_P` | SoC ball B8 `MIPI_DSI1_D2_P` | MIPI D-PHY | same |
| 24 | `LVDS_TX1_N` | SoC ball A4 `LVDS_D1_N` | LVDS | same |
| 25 | `GND` | ground | 0 V | same |
| 26 | `GND` | ground | 0 V | same |
| 27 | `DSI_D3_N` | SoC ball A9 `MIPI_DSI1_D3_N` | MIPI D-PHY | same |
| 28 | `LVDS_TX0_P` | SoC ball B5 `LVDS_D0_P` | LVDS | same |
| 29 | `DSI_D3_P` | SoC ball B9 `MIPI_DSI1_D3_P` | MIPI D-PHY | same |
| 30 | `LVDS_TX0_N` | SoC ball A5 `LVDS_D0_N` | LVDS | same |
| 31 | `GND` | ground | 0 V | same |
| 32 | `GND` | ground | 0 V | same |
| 33 | `CSI_D1_P` | SoC ball B10 `MIPI_CSI1_D1_P` | MIPI D-PHY | same |
| 34 | `USB1_RXN` | SoC ball A12, a no-connect ball | none | same |
| 35 | `CSI_D1_N` | SoC ball A10 `MIPI_CSI1_D1_N` | MIPI D-PHY | same |
| 36 | `USB1_RXP` | SoC ball B12, a no-connect ball | none | same |
| 37 | `GND` | ground | 0 V | same |
| 38 | `GND` | ground | 0 V | same |
| 39 | `CSI_D0_P` | SoC ball B11 `MIPI_CSI1_D0_P` | MIPI D-PHY | same |
| 40 | `USB1_TXN` | SoC ball A13, a no-connect ball | none | same |
| 41 | `CSI_D0_N` | SoC ball A11 `MIPI_CSI1_D0_N` | MIPI D-PHY | same |
| 42 | `USB1_TXP` | SoC ball B13, a no-connect ball | none | same |
| 43 | `GND` | ground | 0 V | same |
| 44 | `GND` | ground | 0 V | same |
| 45 | `CSI_CLK_P` | SoC ball E10 `MIPI_CSI1_CLK_P` | MIPI D-PHY | same |
| 46 | `USB1_VBUS_3V3` | SoC ball F12 USB1_VBUS through R301 0 ohm; R614 52.3 k to ground | 3.3 V max, see traps | same |
| 47 | `CSI_CLK_N` | SoC ball D10 `MIPI_CSI1_CLK_N` | MIPI D-PHY | same |
| 48 | `GND` | ground | 0 V | same |
| 49 | `GND` | ground | 0 V | same |
| 50 | `USB1_DN` | SoC ball A14 `USB1_D_N` | USB 2.0 PHY | same |
| 51 | (none) | test point TP805 only | none | `(not used)` |
| 52 | `USB1_DP` | SoC ball B14 `USB1_D_P` | USB 2.0 PHY | same |
| 53 | `NVCC_BBSM_1V8` | PMIC LDO1 output (always on) | 1.8 V reference out | same |
| 54 | `GND` | ground | 0 V | same |
| 55 | `GND` | ground | 0 V | same |
| 56 | `USB1_ID` | SoC ball C11 `USB1_ID` | USB PHY | same |
| 57 | `POR_B` | PMIC pin 9 POR_B; SoC ball A16 POR_B through R406 0 ohm, 100 k to NVCC_BBSM_1V8 | 1.8 V (NVCC_BBSM) | same |
| 58 | `USB2_VBUS_3V3` | SoC ball E14 USB2_VBUS through R304 0 ohm | 3.3 V max, see traps | same |
| 59 | `TAMPER1` | SoC ball F14 `TAMPER1` | 1.8 V (NVCC_BBSM) | same |
| 60 | `GND` | ground | 0 V | same |
| 61 | `TAMPER0` | SoC ball B16 `TAMPER0` | 1.8 V (NVCC_BBSM) | same |
| 62 | `USB2_DN` | SoC ball A15 `USB2_D_N` | USB 2.0 PHY | same |
| 63 | `PMIC_ON_REQ` | SoC ball A17 `PMIC_ON_REQ` | 1.8 V (NVCC_BBSM) | same |
| 64 | `USB2_DP` | SoC ball B15 `USB2_D_P` | USB 2.0 PHY | same |
| 65 | `GND` | ground | 0 V | same |
| 66 | `GND` | ground | 0 V | same |
| 67 | `CLKIN1` | SoC ball B17 `CLKIN1` | 1.8 V analogue | same |
| 68 | `USB2_ID` | SoC ball E12 `USB2_ID` | USB PHY | same |
| 69 | `CLKIN2` | SoC ball A18 `CLKIN2` | 1.8 V analogue | same |
| 70 | `GND` | ground | 0 V | same |
| 71 | `GND` | ground | 0 V | same |
| 72 | `ADC_IN0` | SoC ball B19 `ADC_IN0` | 1.8 V analogue | same |
| 73 | `PMIC_STBY_REQ` | SoC ball B18 `PMIC_STBY_REQ` | 1.8 V (NVCC_BBSM) | same |
| 74 | `ADC_IN1` | SoC ball A20 `ADC_IN1` | 1.8 V analogue | same |
| 75 | `ONOFF` | SoC ball A19 `ONOFF` | 1.8 V (NVCC_BBSM) | same |
| 76 | `GND` | ground | 0 V | same |
| 77 | `SYS_NRST` | PMIC pin 8 PMIC_RST_B through R706 0 ohm (pull-up R703 not fitted) | see section 2.4 | same |
| 78 | `ADC_IN2` | SoC ball B20 `ADC_IN2` | 1.8 V analogue | same |
| 79 | `GND` | ground | 0 V | same |
| 80 | `ADC_IN3` | SoC ball B21 `ADC_IN3` | 1.8 V analogue | same |

#### J803 (mates with J102 of NXP's base board)

| Pin | Net on the SOM | Reaches on the SOM | Domain | Net on NXP's base board |
|---|---|---|---|---|
| 1 | `UART1_TXD` | SoC ball E21 `UART1_TXD` | 3.3 V (NVCC_AON) | same |
| 2 | `I2C1_SDA` | SoC ball C21 `I2C1_SDA` | 3.3 V (NVCC_AON) | `MX_I2C1_SDA` |
| 3 | `UART1_RXD` | SoC ball E20 `UART1_RXD` | 3.3 V (NVCC_AON) | same |
| 4 | `I2C1_SCL` | SoC ball C20 `I2C1_SCL` | 3.3 V (NVCC_AON) | `MX_I2C1_SCL` |
| 5 | `UART2_TXD` | SoC ball F21 `UART2_TXD` | 3.3 V (NVCC_AON) | same |
| 6 | `I2C2_SDA` | SoC ball D21 `I2C2_SDA` | 3.3 V (NVCC_AON) | same |
| 7 | `UART2_RXD` | SoC ball F20 `UART2_RXD` | 3.3 V (NVCC_AON) | same |
| 8 | `I2C2_SCL` | SoC ball D20 `I2C2_SCL` | 3.3 V (NVCC_AON) | same |
| 9 | `GND` | ground | 0 V | same |
| 10 | `GND` | ground | 0 V | same |
| 11 | `PDM_CLK` | SoC ball G17 `PDM_CLK` | 3.3 V (NVCC_AON) | same |
| 12 | `SAI1_TXFS` | SoC ball G21 `SAI1_TXFS` | 3.3 V (NVCC_AON) | same |
| 13 | `PDM_DATA0` | SoC ball J17 `PDM_BIT_STREAM0` | 3.3 V (NVCC_AON) | same |
| 14 | `SAI1_TXC` | SoC ball G20 `SAI1_TXC` | 3.3 V (NVCC_AON) | same |
| 15 | `PDM_DATA1` | SoC ball G18 `PDM_BIT_STREAM1` | 3.3 V (NVCC_AON) | same |
| 16 | `SAI1_TXD0` | SoC ball H21 `SAI1_TXD0` | 3.3 V (NVCC_AON) | `SAI1_TXD` |
| 17 | `WDOG_B` | SoC ball J18 `WDOG_ANY` | 3.3 V (NVCC_AON) [b] | same |
| 18 | `SAI1_RXD0` | SoC ball H20 `SAI1_RXD0` | 3.3 V (NVCC_AON) | `SAI1_RXD` |
| 19 | `GND` | ground | 0 V | same |
| 20 | `GND` | ground | 0 V | same |
| 21 | `GPIO_IO05` | SoC ball L18 `GPIO_IO05` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO05` |
| 22 | `GPIO_IO00` | SoC ball J21 `GPIO_IO00` | 3.3 V (NVCC_GPIO) [b] | `EXP_GPIO_IO00` |
| 23 | `GPIO_IO04` | SoC ball L17 `GPIO_IO04` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO04` |
| 24 | `GPIO_IO01` | SoC ball J20 `GPIO_IO01` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO01` |
| 25 | `GPIO_IO07` | SoC ball L21 `GPIO_IO07` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO07` |
| 26 | `GPIO_IO03` | SoC ball K21 `GPIO_IO03` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO03` |
| 27 | `GPIO_IO06` | SoC ball L20 `GPIO_IO06` | 3.3 V (NVCC_GPIO) [b] | `EXP_GPIO_IO06` |
| 28 | `GPIO_IO02` | SoC ball K20 `GPIO_IO02` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO02` |
| 29 | `GND` | ground | 0 V | same |
| 30 | `GND` | ground | 0 V | same |
| 31 | `GPIO_IO09` | SoC ball M21 `GPIO_IO09` | 3.3 V (NVCC_GPIO) | same |
| 32 | `GPIO_IO11` | SoC ball N18 `GPIO_IO11` | 3.3 V (NVCC_GPIO) | same |
| 33 | `GPIO_IO08` | SoC ball M20 `GPIO_IO08` | 3.3 V (NVCC_GPIO) | same |
| 34 | `GPIO_IO10` | SoC ball N17 `GPIO_IO10` | 3.3 V (NVCC_GPIO) | same |
| 35 | `GPIO_IO13` | SoC ball N21 `GPIO_IO13` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO13` |
| 36 | `GPIO_IO18` | SoC ball R18 `GPIO_IO18` | 3.3 V (NVCC_GPIO) [b] | `EXP_GPIO_IO18` |
| 37 | `GPIO_IO12` | SoC ball N20 `GPIO_IO12` | 3.3 V (NVCC_GPIO) [b] | `EXP_GPIO_IO12` |
| 38 | `GPIO_IO19` | SoC ball R17 `GPIO_IO19` | 3.3 V (NVCC_GPIO) [b] | same |
| 39 | `GND` | ground | 0 V | same |
| 40 | `GND` | ground | 0 V | same |
| 41 | `GPIO_IO15` | SoC ball P21 `GPIO_IO15` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO15` |
| 42 | `GPIO_IO14` | SoC ball P20 `GPIO_IO14` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO14` |
| 43 | `GPIO_IO16` | SoC ball R21 `GPIO_IO16` | 3.3 V (NVCC_GPIO) | same |
| 44 | `GPIO_IO17` | SoC ball R20 `GPIO_IO17` | 3.3 V (NVCC_GPIO) | same |
| 45 | `GPIO_IO22` | SoC ball U18 `GPIO_IO22` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO22` |
| 46 | `GPIO_IO21` | SoC ball T21 `GPIO_IO21` | 3.3 V (NVCC_GPIO) | same |
| 47 | `GPIO_IO24` | SoC ball U21 `GPIO_IO24` | 3.3 V (NVCC_GPIO) [b] | `EXP_GPIO_IO24` |
| 48 | `GPIO_IO20` | SoC ball T20 `GPIO_IO20` | 3.3 V (NVCC_GPIO) | same |
| 49 | `GND` | ground | 0 V | same |
| 50 | `GND` | ground | 0 V | same |
| 51 | `GPIO_IO25` | SoC ball V21 `GPIO_IO25` | 3.3 V (NVCC_GPIO) [b] | same |
| 52 | `GPIO_IO23` | SoC ball U20 `GPIO_IO23` | 3.3 V (NVCC_GPIO) | `EXP_GPIO_IO23` |
| 53 | `GPIO_IO26` | SoC ball V20 `GPIO_IO26` | 3.3 V (NVCC_GPIO) | same |
| 54 | `GPIO_IO27` | SoC ball W21 `GPIO_IO27` | 3.3 V (NVCC_GPIO) | same |
| 55 | `NVCC_SD2` | PMIC LDO5 through 1 ohm (R998); SoC ball R16 NVCC_SD2 | 1.8/3.3 V supply out | same |
| 56 | `GPIO_IO28` | SoC ball W20 `GPIO_IO28` | 3.3 V (NVCC_GPIO) | same |
| 57 | `GND` | ground | 0 V | same |
| 58 | `GPIO_IO29` | SoC ball Y21 `GPIO_IO29` | 3.3 V (NVCC_GPIO) | same |
| 59 | `SD2_DATA2` | SoC ball Y20 `SD2_DATA2` | 1.8/3.3 V (NVCC_SD2) | same |
| 60 | `GND` | ground | 0 V | same |
| 61 | `SD2_DATA3` | SoC ball AA20 `SD2_DATA3` | 1.8/3.3 V (NVCC_SD2) | same |
| 62 | `SD3_CLK` | SoC ball V16 `SD3_CLK` | 1.8 V (NVCC_WAKEUP) | same |
| 63 | `SD2_CMD` | SoC ball Y19 `SD2_CMD` | 1.8/3.3 V (NVCC_SD2) | same |
| 64 | `SD3_CMD` | SoC ball U16 `SD3_CMD` | 1.8 V (NVCC_WAKEUP) | same |
| 65 | `SD2_CLK` | SoC ball AA19 `SD2_CLK` | 1.8/3.3 V (NVCC_SD2) | same |
| 66 | `SD3_DATA0` | SoC ball T16 `SD3_DATA0` | 1.8 V (NVCC_WAKEUP) | same |
| 67 | `GND` | ground | 0 V | same |
| 68 | `GND` | ground | 0 V | same |
| 69 | `SD2_DATA0` | SoC ball Y18 `SD2_DATA0` | 1.8/3.3 V (NVCC_SD2) | same |
| 70 | `SD3_DATA1` | SoC ball V14 `SD3_DATA1` | 1.8 V (NVCC_WAKEUP) | same |
| 71 | `SD2_DATA1` | SoC ball AA18 `SD2_DATA1` | 1.8/3.3 V (NVCC_SD2) | same |
| 72 | `SD3_DATA2` | SoC ball U14 `SD3_DATA2` | 1.8 V (NVCC_WAKEUP) | same |
| 73 | `SD2_NCD` | SoC ball Y17 `SD2_CD_B` | 1.8/3.3 V (NVCC_SD2) | same |
| 74 | `SD3_DATA3` | SoC ball T14 `SD3_DATA3` | 1.8 V (NVCC_WAKEUP) | same |
| 75 | `GND` | ground | 0 V | same |
| 76 | `GND` | ground | 0 V | same |
| 77 | `VSD2_3V3` | PMIC load switch output (SWOUT) through 0.1 ohm (R1031) | 3.3 V switched supply out | same |
| 78 | `VSD2_3V3` | PMIC load switch output (SWOUT) through 0.1 ohm (R1031) | 3.3 V switched supply out | same |
| 79 | `VSD2_3V3` | PMIC load switch output (SWOUT) through 0.1 ohm (R1031) | 3.3 V switched supply out | same |
| 80 | `VSD2_3V3` | PMIC load switch output (SWOUT) through 0.1 ohm (R1031) | 3.3 V switched supply out | same |
| 81 | `GND` | ground | 0 V | same |
| 82 | `GND` | ground | 0 V | same |
| 83 | `GND` | ground | 0 V | same |
| 84 | `GND` | ground | 0 V | same |
| 85 | `GND` | ground | 0 V | same |
| 86 | `GND` | ground | 0 V | same |
| 87 | `GND` | ground | 0 V | same |
| 88 | `GND` | ground | 0 V | same |
| 89 | `NVCC_GPIO` | SoC balls N15, N16 NVCC_GPIO, fed from VDD_3V3 through R1003 0.1 ohm and R113 0 ohm | 3.3 V reference out | same |
| 90 | `NVCC_AON` | SoC ball L16 NVCC_AON, fed from VDD_3V3 through R1003 0.1 ohm and R112 0 ohm | 3.3 V reference out | same |
| 91 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 92 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 93 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 94 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 95 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 96 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 97 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 98 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 99 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |
| 100 | `VDD_3V3` | PMIC BUCK4 output through 0.02 ohm (R1040) | 3.3 V supply out | same |

#### J901 (mates with J1404 of NXP's base board)

| Pin | Net on the SOM | Reaches on the SOM | Domain | Net on NXP's base board |
|---|---|---|---|---|
| 1 | `VMEAS_3V3` | supply of the SOM's power monitors, I/O expander U909, EEPROM and temperature sensor; pull-ups of the five load-switch enables | 3.3 V supply in | `VCC_FT_3V3` |
| 2 | `GND` | ground | 0 V | same |
| 3 | `FT_SCL` | I2C clock of the SOM's power monitors, U909 and U913 | 3.3 V (VMEAS_3V3) | same |
| 4 | `FT_IO_NINT` | interrupt of I/O expander U909 through R961 | 3.3 V (VMEAS_3V3) | same |
| 5 | `FT_SDA` | I2C data of the SOM's power monitors, U909 and U913 | 3.3 V (VMEAS_3V3) | same |
| 6 | `FT_IO_NRST` | reset of I/O expander U909 through diode D903 | 3.3 V (VMEAS_3V3) | same |
| 7 | `FT_EECLK` | EEPROM U914 clock through R1016 | 3.3 V (VMEAS_3V3) | same |
| 8 | (none) | not connected | none | `(not used)` |
| 9 | `FT_EEDATA` | EEPROM U914 data through R1015 | 3.3 V (VMEAS_3V3) | same |
| 10 | `FT_EECS` | EEPROM U914 chip select through R1018 | 3.3 V (VMEAS_3V3) | same |
| 11 | `VMEAS_3V3` | supply of the SOM's power monitors, I/O expander U909, EEPROM and temperature sensor; pull-ups of the five load-switch enables | 3.3 V supply in | `VCC_FT_3V3` |
| 12 | `GND` | ground | 0 V | same |

## 5. Function -> pads -> connector pins

Mux modes are from `imx93-pinfunc.h`; ball and connector pin from the SOM netlist; level
as in section 4.2. "ALT0" and so on is the mux mode number. Two naming traps in that
header: the pads called `ENET1_*` carry the function `ENET_QOS_*` (Linux `eqos`), and the
pads called `ENET2_*` carry the function `ENET1_*` (Linux `fec`).

### 5.1 Short answers

| Function | Reaches the connectors? | Where | Level | Remarks |
|---|---|---|---|---|
| FlexCAN1 | yes, two options | `PDM_CLK` (TX) + `PDM_BIT_STREAM0` (RX): J803.11, J803.13; or `SAI1_TXD0` (TX) + `SAI1_TXC` (RX): J803.16, J803.14 | 3.3 V | The second option puts CAN TX on boot strap 3 and takes two SAI1 pins. NXP's base board has (unfitted) links for the first option |
| FlexCAN2 | yes, four options | `GPIO_IO25` + `GPIO_IO27`: J803.51, J803.54 (3.3 V, what NXP uses); `DAP_TDI` + `DAP_TDO`: J801.80, J801.74 (1.8 V, JTAG pins); `ENET1_TD3` + `ENET1_TD2`: J801.38, J801.40 (1.8 V, costs ENET1); `SD2_DATA0` + `SD2_DATA1`: J803.69, J803.71 (costs the microSD) | | TX first, RX second in each pair |
| SAI1 (I2S) | yes | `SAI1_TXC` J803.14 (bit clock), `SAI1_TXFS` J803.12 (frame), `SAI1_TXD0` J803.16 (data out), `SAI1_RXD0` J803.18 (data in, or MCLK as ALT1); MCLK also on `UART2_RXD` J803.7 (ALT4); RX bit clock and frame only on the I2C2 pads | 3.3 V | `SAI1_TXFS` and `SAI1_TXD0` are boot straps 2 and 3 |
| SAI3 (I2S) | yes | `GPIO_IO16` (TX bit clock) J803.43, `GPIO_IO26` (TX frame, ALT7) J803.53, `GPIO_IO21` (TX data, ALT1) J803.46 or `GPIO_IO19` (TX data, ALT7) J803.38, `GPIO_IO20` (RX data) J803.48, `GPIO_IO17` (MCLK) J803.44 | 3.3 V | Both TX data options are LPSPI4 pins. NXP's codec uses IO16, IO26, IO19, IO20, IO17 |
| LPUART1 (Linux console) | yes | `UART1_TXD` J803.1, `UART1_RXD` J803.3 | 3.3 V | TX is boot strap 0 |
| LPUART2 (M33 console) | yes | `UART2_TXD` J803.5, `UART2_RXD` J803.7 | 3.3 V | TX is boot strap 1, with a 10 k pull-up on the SOM |
| LPUART3 | yes | `GPIO_IO14` TX J803.42, `GPIO_IO15` RX J803.41 (3.3 V); or `ENET1_TD0` / `ENET1_RD0` (1.8 V) | | |
| LPUART4 | yes | `GPIO_IO14` / `GPIO_IO15` as ALT6 (3.3 V); or `ENET2_TD0` J801.66 / `ENET2_RD0` J801.63 (1.8 V) | | Shares the 3.3 V pads with LPUART3 |
| LPUART5 | yes | `GPIO_IO00` TX J803.22, `GPIO_IO01` RX J803.24 (3.3 V); or the JTAG pads (1.8 V) | | NXP uses the JTAG pads for Bluetooth, behind a DIP switch |
| LPUART6 | yes | `GPIO_IO04` TX J803.23, `GPIO_IO05` RX J803.21 | 3.3 V | |
| LPUART7 | yes | `GPIO_IO08` TX J803.33, `GPIO_IO09` RX J803.31 | 3.3 V | Same pads as LPSPI3 |
| LPUART8 | yes | `GPIO_IO12` TX J803.37, `GPIO_IO13` RX J803.35 | 3.3 V | |
| LPSPI3 | yes | `GPIO_IO08` PCS0 J803.33, `GPIO_IO09` SIN J803.31, `GPIO_IO10` SOUT J803.34, `GPIO_IO11` SCK J803.32, `GPIO_IO07` PCS1 J803.25 | 3.3 V | |
| LPSPI4 | yes | `GPIO_IO18` PCS0 J803.36, `GPIO_IO19` SIN J803.38, `GPIO_IO20` SOUT J803.48, `GPIO_IO21` SCK J803.46, `GPIO_IO17` PCS1 J803.44, `GPIO_IO16` PCS2 J803.43 | 3.3 V | |
| LPI2C1 | yes | `I2C1_SCL` J803.4, `I2C1_SDA` J803.2; again on J801.31/33; at 1.8 V on J801.27/29 | 3.3 V | 4.7 k pull-ups on the SOM |
| LPI2C2 | yes | `I2C2_SCL` J803.8, `I2C2_SDA` J803.6 | 3.3 V | The PMIC's bus (0x25). 4.7 k pull-ups on the SOM |
| LPI2C3 | yes | `GPIO_IO01` SCL J803.24 + `GPIO_IO00` SDA J803.22; or `GPIO_IO29` SCL J803.58 + `GPIO_IO28` SDA J803.56 | 3.3 V | No pull-ups on the SOM |
| LPI2C4 | yes | `GPIO_IO03` SCL J803.26, `GPIO_IO02` SDA J803.28 | 3.3 V | No pull-ups on the SOM |
| GPIO_IO00 to IO29 | all 30 | J803, table at the end of 5.3 | 3.3 V | |
| ENET1 (eqos), ENET2 (fec) | yes, as **RGMII** | J801.37 to 53 and J801.54 to 70 | 1.8 V | No PHY on the SOM |
| USB1, USB2 | yes, USB 2.0 only | D+/D-, ID and a VBUS-present input each, on J802 | | 5.2 |
| uSDHC2 (microSD) | yes | Clock, command, four data lines, card detect on J803; card supply and I/O supply come with them | 1.8/3.3 V | The reset and voltage-select pads stay on the SOM |
| uSDHC3 (Wi-Fi on NXP's board) | yes | J803.62 to 74 | 1.8 V | Also on `GPIO_IO22` to `IO27` at 3.3 V |
| LVDS | yes | Four data pairs and clock, J802 even pins 4 to 30 | | 5.2 |
| MIPI DSI, MIPI CSI | yes | DSI four lanes + clock, J802 odd pins 3 to 29; CSI two lanes + clock, J802 odd pins 33 to 47 | | 5.2 |
| JTAG / SWD | yes | J801.74, 76, 78, 80 | 1.8 V | Second position on `GPIO_IO24` to `IO27` at 3.3 V |
| Boot mode | yes | J803.1, 5, 12, 16 | 3.3 V | Section 2.6 |
| ONOFF, POR, PMIC control | yes | J802.75, 57, 77, 63, 73; J801.27 to 34; J803.17 | | Section 2.4 |
| ADC | yes, 4 inputs | J802.72, 74, 78, 80 | 1.8 V analogue | |
| RTC / tamper | tamper yes, RTC crystal no | `TAMPER0` J802.61, `TAMPER1` J802.59 | 1.8 V | The RTC crystal and its supply stay on the SOM; no backup input |

SoC pins that do **not** reach a connector: the eleven uSDHC1 pads (eMMC), `SD2_RESET_B`
(PMIC switch enable), `SD2_VSELECT` (PMIC LDO5 voltage select), both crystals' pins,
the SoC's own `POR_B` ball (reaches J802.57 through a 0 ohm link) and `USB1_VBUS` /
`USB2_VBUS` (reach J802.46 / J802.58 through 0 ohm links), the DDR pads, and three
bias-resistor pins. Every other signal ball is on a connector.

### 5.2 Functions without a mux

| Function | Signals and pins | Notes |
|---|---|---|
| USB1 | `USB1_DN` J802.50, `USB1_DP` J802.52, `USB1_ID` J802.56, `USB1_VBUS_3V3` J802.46 | Download port in both serial-download modes. J802.34, 36, 40, 42 are named `USB1_RXN/RXP/TXN/TXP` but end on four no-connect balls: this SoC has no USB 3 |
| USB2 | `USB2_DN` J802.62, `USB2_DP` J802.64, `USB2_ID` J802.68, `USB2_VBUS_3V3` J802.58 | |
| LVDS | `LVDS_TX0_P/N` J802.28/30, `LVDS_TX1_P/N` J802.22/24, `LVDS_TX2_P/N` J802.10/12, `LVDS_TX3_P/N` J802.4/6, `LVDS_CLK_P/N` J802.16/18 | Each pair has a ground pin pair before and after it |
| MIPI DSI | `DSI_CLK_N/P` J802.3/5, `DSI_D0_N/P` J802.9/11, `DSI_D1_N/P` J802.15/17, `DSI_D2_N/P` J802.21/23, `DSI_D3_N/P` J802.27/29 | |
| MIPI CSI | `CSI_D1_P/N` J802.33/35, `CSI_D0_P/N` J802.39/41, `CSI_CLK_P/N` J802.45/47 | Two lanes |
| ADC | `ADC_IN0` J802.72, `ADC_IN1` J802.74, `ADC_IN2` J802.78, `ADC_IN3` J802.80 | Inputs of the 1.8 V analogue supply |
| Clock inputs | `CLKIN1` J802.67, `CLKIN2` J802.69 | 100 k to ground on the SOM; test pads on NXP's base board |
| Tamper | `TAMPER1` J802.59, `TAMPER0` J802.61 | 100 k pull-downs on NXP's base board |
| PDM microphones | `PDM_CLK` J803.11, `PDM_BIT_STREAM0` J803.13, `PDM_BIT_STREAM1` J803.15 | The first two are also MQS1 left/right (ALT1) and FlexCAN1 (ALT6); the third is also the NMI input (ALT1) |
| Clock outputs | `CCM_CLKO1` J801.79, `CCM_CLKO2` J801.77, `CCM_CLKO3` J801.75, `CCM_CLKO4` J801.73 | 1.8 V. NXP uses them as GPIO: Wi-Fi wake, I/O-expander interrupt, camera clock, IMU interrupt |

### 5.3 Full tables

**FlexCAN1**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `CAN1_RX` | `PDM_BIT_STREAM0` (ALT6) | J17 | J803.13 | 3.3 V |
| `CAN1_RX` | `SAI1_TXC` (ALT4) | G20 | J803.14 | 3.3 V |
| `CAN1_TX` | `PDM_CLK` (ALT6) | G17 | J803.11 | 3.3 V |
| `CAN1_TX` | `SAI1_TXD0` (ALT4) | H21 | J803.16 | 3.3 V |

**FlexCAN2**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `CAN2_RX` | `DAP_TDO_TRACESWO` (ALT3) | Y2 | J801.74 | 1.8 V |
| `CAN2_RX` | `ENET1_TD2` (ALT2) | U12 | J801.40 | 1.8 V |
| `CAN2_RX` | `GPIO_IO27` (ALT2) | W21 | J803.54 | 3.3 V |
| `CAN2_RX` | `SD2_DATA1` (ALT2) | AA18 | J803.71 | 1.8/3.3 V |
| `CAN2_TX` | `DAP_TDI` (ALT3) | W1 | J801.80 | 1.8 V |
| `CAN2_TX` | `ENET1_TD3` (ALT2) | V12 | J801.38 | 1.8 V |
| `CAN2_TX` | `GPIO_IO25` (ALT2) | V21 | J803.51 | 3.3 V |
| `CAN2_TX` | `SD2_DATA0` (ALT2) | Y18 | J803.69 | 1.8/3.3 V |

**SAI1**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `SAI1_MCLK` | `SAI1_RXD0` (ALT1) | H20 | J803.18 | 3.3 V |
| `SAI1_MCLK` | `UART2_RXD` (ALT4) | F20 | J803.7 | 3.3 V |
| `SAI1_RX_BCLK` | `I2C2_SDA` (ALT4) | D21 | J803.6 | 3.3 V |
| `SAI1_RX_DATA00` | `SAI1_RXD0` (ALT0) | H20 | J803.18 | 3.3 V |
| `SAI1_RX_SYNC` | `I2C2_SCL` (ALT4) | D20 | J803.8 | 3.3 V |
| `SAI1_TX_BCLK` | `SAI1_TXC` (ALT0) | G20 | J803.14 | 3.3 V |
| `SAI1_TX_DATA00` | `SAI1_TXD0` (ALT0) | H21 | J803.16 | 3.3 V |
| `SAI1_TX_DATA01` | `SAI1_TXFS` (ALT1) | G21 | J803.12 | 3.3 V |
| `SAI1_TX_SYNC` | `SAI1_TXFS` (ALT0) | G21 | J803.12 | 3.3 V |

**SAI3**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `SAI3_MCLK` | `GPIO_IO17` (ALT1) | R20 | J803.44 | 3.3 V |
| `SAI3_RX_BCLK` | `GPIO_IO18` (ALT1) | R18 | J803.36 | 3.3 V |
| `SAI3_RX_BCLK` | `GPIO_IO21` (ALT7) | T21 | J803.46 | 3.3 V |
| `SAI3_RX_DATA00` | `GPIO_IO20` (ALT1) | T20 | J803.48 | 3.3 V |
| `SAI3_RX_SYNC` | `GPIO_IO12` (ALT7) | N20 | J803.37 | 3.3 V |
| `SAI3_RX_SYNC` | `GPIO_IO19` (ALT1) | R17 | J803.38 | 3.3 V |
| `SAI3_TX_BCLK` | `GPIO_IO16` (ALT1) | R21 | J803.43 | 3.3 V |
| `SAI3_TX_DATA00` | `GPIO_IO19` (ALT7) | R17 | J803.38 | 3.3 V |
| `SAI3_TX_DATA00` | `GPIO_IO21` (ALT1) | T21 | J803.46 | 3.3 V |
| `SAI3_TX_SYNC` | `GPIO_IO26` (ALT7) | V20 | J803.53 | 3.3 V |

**SAI2 (on the ENET2 pads)**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `SAI2_MCLK` | `ENET2_RD2` (ALT2) | AA5 | J801.59 | 1.8 V |
| `SAI2_RX_BCLK` | `ENET2_MDIO` (ALT2) | AA6 | J801.56 | 1.8 V |
| `SAI2_RX_DATA00` | `ENET2_TD3` (ALT2) | T10 | J801.58 | 1.8 V |
| `SAI2_RX_SYNC` | `ENET2_MDC` (ALT2) | Y7 | J801.54 | 1.8 V |
| `SAI2_TX_BCLK` | `ENET2_TXC` (ALT2) | U6 | J801.70 | 1.8 V |
| `SAI2_TX_DATA00` | `ENET2_RX_CTL` (ALT2) | Y4 | J801.67 | 1.8 V |
| `SAI2_TX_SYNC` | `ENET2_TX_CTL` (ALT2) | V6 | J801.68 | 1.8 V |

**MQS1 / MQS2 (pulse-density audio outputs)**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `MQS1_LEFT` | `PDM_CLK` (ALT1) | G17 | J803.11 | 3.3 V |
| `MQS1_LEFT` | `SAI1_TXFS` (ALT4) | G21 | J803.12 | 3.3 V |
| `MQS1_RIGHT` | `PDM_BIT_STREAM0` (ALT1) | J17 | J803.13 | 3.3 V |
| `MQS1_RIGHT` | `SAI1_RXD0` (ALT4) | H20 | J803.18 | 3.3 V |
| `MQS2_LEFT` | `DAP_TDI` (ALT1) | W1 | J801.80 | 1.8 V |
| `MQS2_LEFT` | `ENET2_RD3` (ALT3) | Y6 | J801.57 | 1.8 V |
| `MQS2_LEFT` | `SD2_DATA3` (ALT2) | AA20 | J803.61 | 1.8/3.3 V |
| `MQS2_RIGHT` | `DAP_TDO_TRACESWO` (ALT1) | Y2 | J801.74 | 1.8 V |
| `MQS2_RIGHT` | `ENET2_RD2` (ALT3) | AA5 | J801.59 | 1.8 V |
| `MQS2_RIGHT` | `SD2_DATA2` (ALT2) | Y20 | J803.59 | 1.8/3.3 V |

**LPUART1 (Linux console on the EVK)**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPUART1_CTS_B` | `UART2_RXD` (ALT1) | F20 | J803.7 | 3.3 V |
| `LPUART1_RTS_B` | `UART2_TXD` (ALT1) | F21 | J803.5 | 3.3 V |
| `LPUART1_RX` | `UART1_RXD` (ALT0) | E20 | J803.3 | 3.3 V |
| `LPUART1_TX` | `UART1_TXD` (ALT0) | E21 | J803.1 | 3.3 V |

**LPUART2 (Cortex-M33 console on the EVK)**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPUART2_CTS_B` | `SAI1_TXC` (ALT1) | G20 | J803.14 | 3.3 V |
| `LPUART2_RTS_B` | `SAI1_TXD0` (ALT1) | H21 | J803.16 | 3.3 V |
| `LPUART2_RX` | `UART2_RXD` (ALT0) | F20 | J803.7 | 3.3 V |
| `LPUART2_TX` | `UART2_TXD` (ALT0) | F21 | J803.5 | 3.3 V |

**LPUART3**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPUART3_CTS_B` | `ENET1_RD1` (ALT1) | Y9 | J801.47 | 1.8 V |
| `LPUART3_CTS_B` | `GPIO_IO16` (ALT4) | R21 | J803.43 | 3.3 V |
| `LPUART3_RTS_B` | `ENET1_TD1` (ALT1) | T12 | J801.42 | 1.8 V |
| `LPUART3_RTS_B` | `GPIO_IO17` (ALT4) | R20 | J803.44 | 3.3 V |
| `LPUART3_RX` | `ENET1_RD0` (ALT1) | AA8 | J801.49 | 1.8 V |
| `LPUART3_RX` | `GPIO_IO15` (ALT1) | P21 | J803.41 | 3.3 V |
| `LPUART3_TX` | `ENET1_TD0` (ALT1) | W11 | J801.44 | 1.8 V |
| `LPUART3_TX` | `GPIO_IO14` (ALT1) | P20 | J803.42 | 3.3 V |

**LPUART4**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPUART4_CTS_B` | `ENET2_RD2` (ALT1) | AA5 | J801.59 | 1.8 V |
| `LPUART4_CTS_B` | `GPIO_IO16` (ALT6) | R21 | J803.43 | 3.3 V |
| `LPUART4_RTS_B` | `ENET2_TD1` (ALT1) | U8 | J801.64 | 1.8 V |
| `LPUART4_RTS_B` | `GPIO_IO17` (ALT6) | R20 | J803.44 | 3.3 V |
| `LPUART4_RX` | `ENET2_RD0` (ALT1) | AA4 | J801.63 | 1.8 V |
| `LPUART4_RX` | `GPIO_IO15` (ALT6) | P21 | J803.41 | 3.3 V |
| `LPUART4_TX` | `ENET2_TD0` (ALT1) | T8 | J801.66 | 1.8 V |
| `LPUART4_TX` | `GPIO_IO14` (ALT6) | P20 | J803.42 | 3.3 V |

**LPUART5**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPUART5_CTS_B` | `DAP_TCLK_SWCLK` (ALT6) | Y1 | J801.76 | 1.8 V |
| `LPUART5_CTS_B` | `GPIO_IO02` (ALT5) | K20 | J803.28 | 3.3 V |
| `LPUART5_RTS_B` | `DAP_TMS_SWDIO` (ALT6) | W2 | J801.78 | 1.8 V |
| `LPUART5_RTS_B` | `GPIO_IO03` (ALT5) | K21 | J803.26 | 3.3 V |
| `LPUART5_RX` | `DAP_TDI` (ALT6) | W1 | J801.80 | 1.8 V |
| `LPUART5_RX` | `GPIO_IO01` (ALT5) | J20 | J803.24 | 3.3 V |
| `LPUART5_TX` | `DAP_TDO_TRACESWO` (ALT6) | Y2 | J801.74 | 1.8 V |
| `LPUART5_TX` | `GPIO_IO00` (ALT5) | J21 | J803.22 | 3.3 V |

**LPUART6**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPUART6_CTS_B` | `GPIO_IO06` (ALT5) | L20 | J803.27 | 3.3 V |
| `LPUART6_RTS_B` | `GPIO_IO07` (ALT5) | L21 | J803.25 | 3.3 V |
| `LPUART6_RX` | `GPIO_IO05` (ALT5) | L18 | J803.21 | 3.3 V |
| `LPUART6_TX` | `GPIO_IO04` (ALT5) | L17 | J803.23 | 3.3 V |

**LPUART7**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPUART7_CTS_B` | `GPIO_IO10` (ALT5) | N17 | J803.34 | 3.3 V |
| `LPUART7_RTS_B` | `GPIO_IO11` (ALT5) | N18 | J803.32 | 3.3 V |
| `LPUART7_RX` | `GPIO_IO09` (ALT5) | M21 | J803.31 | 3.3 V |
| `LPUART7_TX` | `GPIO_IO08` (ALT5) | M20 | J803.33 | 3.3 V |

**LPUART8**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPUART8_CTS_B` | `GPIO_IO14` (ALT5) | P20 | J803.42 | 3.3 V |
| `LPUART8_RTS_B` | `GPIO_IO15` (ALT5) | P21 | J803.41 | 3.3 V |
| `LPUART8_RX` | `GPIO_IO13` (ALT5) | N21 | J803.35 | 3.3 V |
| `LPUART8_TX` | `GPIO_IO12` (ALT5) | N20 | J803.37 | 3.3 V |

**LPSPI1**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPSPI1_PCS0` | `SAI1_TXFS` (ALT2) | G21 | J803.12 | 3.3 V |
| `LPSPI1_PCS1` | `PDM_BIT_STREAM0` (ALT2) | J17 | J803.13 | 3.3 V |
| `LPSPI1_SCK` | `SAI1_TXD0` (ALT2) | H21 | J803.16 | 3.3 V |
| `LPSPI1_SIN` | `SAI1_TXC` (ALT2) | G20 | J803.14 | 3.3 V |
| `LPSPI1_SOUT` | `SAI1_RXD0` (ALT2) | H20 | J803.18 | 3.3 V |

**LPSPI2**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPSPI2_PCS0` | `UART1_TXD` (ALT2) | E21 | J803.1 | 3.3 V |
| `LPSPI2_PCS1` | `PDM_BIT_STREAM1` (ALT2) | G18 | J803.15 | 3.3 V |
| `LPSPI2_SCK` | `UART2_TXD` (ALT2) | F21 | J803.5 | 3.3 V |
| `LPSPI2_SIN` | `UART1_RXD` (ALT2) | E20 | J803.3 | 3.3 V |
| `LPSPI2_SOUT` | `UART2_RXD` (ALT2) | F20 | J803.7 | 3.3 V |

**LPSPI3**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPSPI3_PCS0` | `GPIO_IO08` (ALT1) | M20 | J803.33 | 3.3 V |
| `LPSPI3_PCS1` | `GPIO_IO07` (ALT1) | L21 | J803.25 | 3.3 V |
| `LPSPI3_SCK` | `GPIO_IO11` (ALT1) | N18 | J803.32 | 3.3 V |
| `LPSPI3_SIN` | `GPIO_IO09` (ALT1) | M21 | J803.31 | 3.3 V |
| `LPSPI3_SOUT` | `GPIO_IO10` (ALT1) | N17 | J803.34 | 3.3 V |

**LPSPI4**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPSPI4_PCS0` | `GPIO_IO18` (ALT5) | R18 | J803.36 | 3.3 V |
| `LPSPI4_PCS1` | `GPIO_IO17` (ALT5) | R20 | J803.44 | 3.3 V |
| `LPSPI4_PCS2` | `GPIO_IO16` (ALT5) | R21 | J803.43 | 3.3 V |
| `LPSPI4_SCK` | `GPIO_IO21` (ALT5) | T21 | J803.46 | 3.3 V |
| `LPSPI4_SIN` | `GPIO_IO19` (ALT5) | R17 | J803.38 | 3.3 V |
| `LPSPI4_SOUT` | `GPIO_IO20` (ALT5) | T20 | J803.48 | 3.3 V |

**LPSPI5 to LPSPI8**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPSPI5_PCS0` | `GPIO_IO18` (ALT4) | R18 | J803.36 | 3.3 V |
| `LPSPI5_PCS1` | `GPIO_IO27` (ALT6) | W21 | J803.54 | 3.3 V |
| `LPSPI5_SCK` | `GPIO_IO21` (ALT4) | T21 | J803.46 | 3.3 V |
| `LPSPI5_SIN` | `GPIO_IO19` (ALT4) | R17 | J803.38 | 3.3 V |
| `LPSPI5_SOUT` | `GPIO_IO20` (ALT4) | T20 | J803.48 | 3.3 V |
| `LPSPI6_PCS0` | `GPIO_IO00` (ALT4) | J21 | J803.22 | 3.3 V |
| `LPSPI6_PCS1` | `GPIO_IO24` (ALT6) | U21 | J803.47 | 3.3 V |
| `LPSPI6_SCK` | `GPIO_IO03` (ALT4) | K21 | J803.26 | 3.3 V |
| `LPSPI6_SIN` | `GPIO_IO01` (ALT4) | J20 | J803.24 | 3.3 V |
| `LPSPI6_SOUT` | `GPIO_IO02` (ALT4) | K20 | J803.28 | 3.3 V |
| `LPSPI7_PCS0` | `GPIO_IO04` (ALT4) | L17 | J803.23 | 3.3 V |
| `LPSPI7_PCS1` | `GPIO_IO25` (ALT6) | V21 | J803.51 | 3.3 V |
| `LPSPI7_SCK` | `GPIO_IO07` (ALT4) | L21 | J803.25 | 3.3 V |
| `LPSPI7_SIN` | `GPIO_IO05` (ALT4) | L18 | J803.21 | 3.3 V |
| `LPSPI7_SOUT` | `GPIO_IO06` (ALT4) | L20 | J803.27 | 3.3 V |
| `LPSPI8_PCS0` | `GPIO_IO12` (ALT4) | N20 | J803.37 | 3.3 V |
| `LPSPI8_PCS1` | `GPIO_IO26` (ALT6) | V20 | J803.53 | 3.3 V |
| `LPSPI8_SCK` | `GPIO_IO15` (ALT4) | P21 | J803.41 | 3.3 V |
| `LPSPI8_SIN` | `GPIO_IO13` (ALT4) | N21 | J803.35 | 3.3 V |
| `LPSPI8_SOUT` | `GPIO_IO14` (ALT4) | P20 | J803.42 | 3.3 V |

**LPI2C1**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPI2C1_SCL` | `I2C1_SCL` (ALT0) | C20 | J803.4 | 3.3 V |
| `LPI2C1_SDA` | `I2C1_SDA` (ALT0) | C21 | J803.2 | 3.3 V |

**LPI2C2**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPI2C2_SCL` | `I2C2_SCL` (ALT0) | D20 | J803.8 | 3.3 V |
| `LPI2C2_SDA` | `I2C2_SDA` (ALT0) | D21 | J803.6 | 3.3 V |

**LPI2C3**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPI2C3_SCL` | `GPIO_IO01` (ALT1) | J20 | J803.24 | 3.3 V |
| `LPI2C3_SCL` | `GPIO_IO29` (ALT1) | Y21 | J803.58 | 3.3 V |
| `LPI2C3_SDA` | `GPIO_IO00` (ALT1) | J21 | J803.22 | 3.3 V |
| `LPI2C3_SDA` | `GPIO_IO28` (ALT1) | W20 | J803.56 | 3.3 V |

**LPI2C4**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPI2C4_SCL` | `GPIO_IO03` (ALT1) | K21 | J803.26 | 3.3 V |
| `LPI2C4_SDA` | `GPIO_IO02` (ALT1) | K20 | J803.28 | 3.3 V |

**LPI2C5 to LPI2C8**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `LPI2C5_SCL` | `GPIO_IO01` (ALT6) | J20 | J803.24 | 3.3 V |
| `LPI2C5_SCL` | `GPIO_IO23` (ALT6) | U20 | J803.52 | 3.3 V |
| `LPI2C5_SDA` | `GPIO_IO00` (ALT6) | J21 | J803.22 | 3.3 V |
| `LPI2C5_SDA` | `GPIO_IO22` (ALT6) | U18 | J803.45 | 3.3 V |
| `LPI2C6_SCL` | `GPIO_IO03` (ALT6) | K21 | J803.26 | 3.3 V |
| `LPI2C6_SCL` | `GPIO_IO05` (ALT6) | L18 | J803.21 | 3.3 V |
| `LPI2C6_SDA` | `GPIO_IO02` (ALT6) | K20 | J803.28 | 3.3 V |
| `LPI2C6_SDA` | `GPIO_IO04` (ALT6) | L17 | J803.23 | 3.3 V |
| `LPI2C7_SCL` | `GPIO_IO07` (ALT6) | L21 | J803.25 | 3.3 V |
| `LPI2C7_SCL` | `GPIO_IO09` (ALT6) | M21 | J803.31 | 3.3 V |
| `LPI2C7_SDA` | `GPIO_IO06` (ALT6) | L20 | J803.27 | 3.3 V |
| `LPI2C7_SDA` | `GPIO_IO08` (ALT6) | M20 | J803.33 | 3.3 V |
| `LPI2C8_SCL` | `GPIO_IO11` (ALT6) | N18 | J803.32 | 3.3 V |
| `LPI2C8_SCL` | `GPIO_IO13` (ALT6) | N21 | J803.35 | 3.3 V |
| `LPI2C8_SDA` | `GPIO_IO10` (ALT6) | N17 | J803.34 | 3.3 V |
| `LPI2C8_SDA` | `GPIO_IO12` (ALT6) | N20 | J803.37 | 3.3 V |

**uSDHC2 (microSD)**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `USDHC2_CD_B` | `SD2_CD_B` (ALT0) | Y17 | J803.73 | 1.8/3.3 V |
| `USDHC2_CLK` | `SD2_CLK` (ALT0) | AA19 | J803.65 | 1.8/3.3 V |
| `USDHC2_CMD` | `SD2_CMD` (ALT0) | Y19 | J803.63 | 1.8/3.3 V |
| `USDHC2_DATA0` | `SD2_DATA0` (ALT0) | Y18 | J803.69 | 1.8/3.3 V |
| `USDHC2_DATA1` | `SD2_DATA1` (ALT0) | AA18 | J803.71 | 1.8/3.3 V |
| `USDHC2_DATA2` | `SD2_DATA2` (ALT0) | Y20 | J803.59 | 1.8/3.3 V |
| `USDHC2_DATA3` | `SD2_DATA3` (ALT0) | AA20 | J803.61 | 1.8/3.3 V |
| `USDHC2_RESET_B` | `SD2_RESET_B` (ALT0) | AA17 | not on a connector | 1.8/3.3 V |
| `USDHC2_VSELECT` | `SD2_VSELECT` (ALT0) | V18 | not on a connector | 1.8 V |
| `USDHC2_WP` | `SD2_VSELECT` (ALT1) | V18 | not on a connector | 1.8 V |

**uSDHC3**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `USDHC3_CLK` | `GPIO_IO22` (ALT1) | U18 | J803.45 | 3.3 V |
| `USDHC3_CLK` | `SD3_CLK` (ALT0) | V16 | J803.62 | 1.8 V |
| `USDHC3_CMD` | `GPIO_IO23` (ALT1) | U20 | J803.52 | 3.3 V |
| `USDHC3_CMD` | `SD3_CMD` (ALT0) | U16 | J803.64 | 1.8 V |
| `USDHC3_DATA0` | `GPIO_IO24` (ALT1) | U21 | J803.47 | 3.3 V |
| `USDHC3_DATA0` | `SD3_DATA0` (ALT0) | T16 | J803.66 | 1.8 V |
| `USDHC3_DATA1` | `GPIO_IO25` (ALT1) | V21 | J803.51 | 3.3 V |
| `USDHC3_DATA1` | `SD3_DATA1` (ALT0) | V14 | J803.70 | 1.8 V |
| `USDHC3_DATA2` | `GPIO_IO26` (ALT1) | V20 | J803.53 | 3.3 V |
| `USDHC3_DATA2` | `SD3_DATA2` (ALT0) | U14 | J803.72 | 1.8 V |
| `USDHC3_DATA3` | `GPIO_IO27` (ALT1) | W21 | J803.54 | 3.3 V |
| `USDHC3_DATA3` | `SD3_DATA3` (ALT0) | T14 | J803.74 | 1.8 V |

**JTAG / SWD**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `JTAG_MUX_TCK` | `DAP_TCLK_SWCLK` (ALT0) | Y1 | J801.76 | 1.8 V |
| `JTAG_MUX_TCK` | `GPIO_IO25` (ALT5) | V21 | J803.51 | 3.3 V |
| `JTAG_MUX_TDI` | `DAP_TDI` (ALT0) | W1 | J801.80 | 1.8 V |
| `JTAG_MUX_TDI` | `GPIO_IO26` (ALT5) | V20 | J803.53 | 3.3 V |
| `JTAG_MUX_TDO` | `DAP_TDO_TRACESWO` (ALT0) | Y2 | J801.74 | 1.8 V |
| `JTAG_MUX_TDO` | `GPIO_IO24` (ALT5) | U21 | J803.47 | 3.3 V |
| `JTAG_MUX_TMS` | `DAP_TMS_SWDIO` (ALT0) | W2 | J801.78 | 1.8 V |
| `JTAG_MUX_TMS` | `GPIO_IO27` (ALT5) | W21 | J803.54 | 3.3 V |

**Clock outputs**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `CCMSRCGPCMIX_CLKO1` | `CCM_CLKO1` (ALT0) | AA2 | J801.79 | 1.8 V |
| `CCMSRCGPCMIX_CLKO2` | `CCM_CLKO2` (ALT0) | Y3 | J801.77 | 1.8 V |
| `CCMSRCGPCMIX_CLKO3` | `CCM_CLKO3` (ALT0) | U4 | J801.75 | 1.8 V |
| `CCMSRCGPCMIX_CLKO4` | `CCM_CLKO4` (ALT0) | V4 | J801.73 | 1.8 V |

**Watchdog output**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `WDOG1_WDOG_ANY` | `WDOG_ANY` (ALT0) | J18 | J803.17 | 3.3 V |

**ENET1 = ENET_QOS (RGMII, raw MAC signals)**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `CCM_ENET_QOS_CLOCK_GENERATE_REF_CLK` | `ENET1_TD2` (ALT1) | U12 | J801.40 | 1.8 V |
| `CCM_ENET_QOS_CLOCK_GENERATE_RX_CLK` | `ENET1_RXC` (ALT0) | AA7 | J801.53 | 1.8 V |
| `CCM_ENET_QOS_CLOCK_GENERATE_TX_CLK` | `ENET1_TXC` (ALT0) | U10 | J801.50 | 1.8 V |
| `ENET_QOS_MDC` | `ENET1_MDC` (ALT0) | AA11 | J801.37 | 1.8 V |
| `ENET_QOS_MDIO` | `ENET1_MDIO` (ALT0) | AA10 | J801.39 | 1.8 V |
| `ENET_QOS_RGMII_RD0` | `ENET1_RD0` (ALT0) | AA8 | J801.49 | 1.8 V |
| `ENET_QOS_RGMII_RD1` | `ENET1_RD1` (ALT0) | Y9 | J801.47 | 1.8 V |
| `ENET_QOS_RGMII_RD2` | `ENET1_RD2` (ALT0) | AA9 | J801.43 | 1.8 V |
| `ENET_QOS_RGMII_RD3` | `ENET1_RD3` (ALT0) | Y10 | J801.41 | 1.8 V |
| `ENET_QOS_RGMII_RX_CTL` | `ENET1_RX_CTL` (ALT0) | Y8 | J801.51 | 1.8 V |
| `ENET_QOS_RGMII_TD0` | `ENET1_TD0` (ALT0) | W11 | J801.44 | 1.8 V |
| `ENET_QOS_RGMII_TD1` | `ENET1_TD1` (ALT0) | T12 | J801.42 | 1.8 V |
| `ENET_QOS_RGMII_TD2` | `ENET1_TD2` (ALT0) | U12 | J801.40 | 1.8 V |
| `ENET_QOS_RGMII_TD3` | `ENET1_TD3` (ALT0) | V12 | J801.38 | 1.8 V |
| `ENET_QOS_RGMII_TX_CTL` | `ENET1_TX_CTL` (ALT0) | V10 | J801.48 | 1.8 V |

**ENET2 = FEC, called ENET1 in the pin header (RGMII, raw MAC signals)**

| Signal | Pad (mux mode) | Ball | Connector pin | Level |
|---|---|---|---|---|
| `ENET1_MDC` | `ENET2_MDC` (ALT0) | Y7 | J801.54 | 1.8 V |
| `ENET1_MDIO` | `ENET2_MDIO` (ALT0) | AA6 | J801.56 | 1.8 V |
| `ENET1_RGMII_RD0` | `ENET2_RD0` (ALT0) | AA4 | J801.63 | 1.8 V |
| `ENET1_RGMII_RD1` | `ENET2_RD1` (ALT0) | Y5 | J801.61 | 1.8 V |
| `ENET1_RGMII_RD2` | `ENET2_RD2` (ALT0) | AA5 | J801.59 | 1.8 V |
| `ENET1_RGMII_RD3` | `ENET2_RD3` (ALT0) | Y6 | J801.57 | 1.8 V |
| `ENET1_RGMII_RXC` | `ENET2_RXC` (ALT0) | AA3 | J801.69 | 1.8 V |
| `ENET1_RGMII_RX_CTL` | `ENET2_RX_CTL` (ALT0) | Y4 | J801.67 | 1.8 V |
| `ENET1_RGMII_TD0` | `ENET2_TD0` (ALT0) | T8 | J801.66 | 1.8 V |
| `ENET1_RGMII_TD1` | `ENET2_TD1` (ALT0) | U8 | J801.64 | 1.8 V |
| `ENET1_RGMII_TD2` | `ENET2_TD2` (ALT0) | V8 | J801.60 | 1.8 V |
| `ENET1_RGMII_TD3` | `ENET2_TD3` (ALT0) | T10 | J801.58 | 1.8 V |
| `ENET1_RGMII_TXC` | `ENET2_TXC` (ALT0) | U6 | J801.70 | 1.8 V |
| `ENET1_RGMII_TX_CTL` | `ENET2_TX_CTL` (ALT0) | V6 | J801.68 | 1.8 V |

**GPIO_IO00 to GPIO_IO29 (GPIO2 port, all 3.3 V, all on J803)**

| Pad | Ball | J803 pin | Alternate functions in `imx93-pinfunc.h` (ALT number) |
|---|---|---|---|
| `GPIO_IO00` | J21 | 22 | LPI2C3_SDA (1), CAM_CLK (2), DISP_CLK (3), LPSPI6_PCS0 (4), LPUART5_TX (5), LPI2C5_SDA (6) |
| `GPIO_IO01` | J20 | 24 | LPI2C3_SCL (1), CAM_DATA00 (2), DISP_DE (3), LPSPI6_SIN (4), LPUART5_RX (5), LPI2C5_SCL (6) |
| `GPIO_IO02` | K20 | 28 | LPI2C4_SDA (1), CAM_VSYNC (2), DISP_VSYNC (3), LPSPI6_SOUT (4), LPUART5_CTS_B (5), LPI2C6_SDA (6) |
| `GPIO_IO03` | K21 | 26 | LPI2C4_SCL (1), CAM_HSYNC (2), DISP_HSYNC (3), LPSPI6_SCK (4), LPUART5_RTS_B (5), LPI2C6_SCL (6) |
| `GPIO_IO04` | L17 | 23 | TPM3_CH0 (1), PDM_CLK (2), DISP_DATA00 (3), LPSPI7_PCS0 (4), LPUART6_TX (5), LPI2C6_SDA (6) |
| `GPIO_IO05` | L18 | 21 | TPM4_CH0 (1), PDM_BIT_STREAM00 (2), DISP_DATA01 (3), LPSPI7_SIN (4), LPUART6_RX (5), LPI2C6_SCL (6) |
| `GPIO_IO06` | L20 | 27 | TPM5_CH0 (1), PDM_BIT_STREAM01 (2), DISP_DATA02 (3), LPSPI7_SOUT (4), LPUART6_CTS_B (5), LPI2C7_SDA (6) |
| `GPIO_IO07` | L21 | 25 | LPSPI3_PCS1 (1), CAM_DATA01 (2), DISP_DATA03 (3), LPSPI7_SCK (4), LPUART6_RTS_B (5), LPI2C7_SCL (6) |
| `GPIO_IO08` | M20 | 33 | LPSPI3_PCS0 (1), CAM_DATA02 (2), DISP_DATA04 (3), TPM6_CH0 (4), LPUART7_TX (5), LPI2C7_SDA (6) |
| `GPIO_IO09` | M21 | 31 | LPSPI3_SIN (1), CAM_DATA03 (2), DISP_DATA05 (3), TPM3_EXTCLK (4), LPUART7_RX (5), LPI2C7_SCL (6) |
| `GPIO_IO10` | N17 | 34 | LPSPI3_SOUT (1), CAM_DATA04 (2), DISP_DATA06 (3), TPM4_EXTCLK (4), LPUART7_CTS_B (5), LPI2C8_SDA (6) |
| `GPIO_IO11` | N18 | 32 | LPSPI3_SCK (1), CAM_DATA05 (2), DISP_DATA07 (3), TPM5_EXTCLK (4), LPUART7_RTS_B (5), LPI2C8_SCL (6) |
| `GPIO_IO12` | N20 | 37 | TPM3_CH2 (1), PDM_BIT_STREAM02 (2), DISP_DATA08 (3), LPSPI8_PCS0 (4), LPUART8_TX (5), LPI2C8_SDA (6), SAI3_RX_SYNC (7) |
| `GPIO_IO13` | N21 | 35 | TPM4_CH2 (1), PDM_BIT_STREAM03 (2), DISP_DATA09 (3), LPSPI8_SIN (4), LPUART8_RX (5), LPI2C8_SCL (6) |
| `GPIO_IO14` | P20 | 42 | LPUART3_TX (1), CAM_DATA06 (2), DISP_DATA10 (3), LPSPI8_SOUT (4), LPUART8_CTS_B (5), LPUART4_TX (6) |
| `GPIO_IO15` | P21 | 41 | LPUART3_RX (1), CAM_DATA07 (2), DISP_DATA11 (3), LPSPI8_SCK (4), LPUART8_RTS_B (5), LPUART4_RX (6) |
| `GPIO_IO16` | R21 | 43 | SAI3_TX_BCLK (1), PDM_BIT_STREAM02 (2), DISP_DATA12 (3), LPUART3_CTS_B (4), LPSPI4_PCS2 (5), LPUART4_CTS_B (6) |
| `GPIO_IO17` | R20 | 44 | SAI3_MCLK (1), CAM_DATA08 (2), DISP_DATA13 (3), LPUART3_RTS_B (4), LPSPI4_PCS1 (5), LPUART4_RTS_B (6) |
| `GPIO_IO18` | R18 | 36 | SAI3_RX_BCLK (1), CAM_DATA09 (2), DISP_DATA14 (3), LPSPI5_PCS0 (4), LPSPI4_PCS0 (5), TPM5_CH2 (6) |
| `GPIO_IO19` | R17 | 38 | SAI3_RX_SYNC (1), PDM_BIT_STREAM03 (2), DISP_DATA15 (3), LPSPI5_SIN (4), LPSPI4_SIN (5), TPM6_CH2 (6), SAI3_TX_DATA00 (7) |
| `GPIO_IO20` | T20 | 48 | SAI3_RX_DATA00 (1), PDM_BIT_STREAM00 (2), DISP_DATA16 (3), LPSPI5_SOUT (4), LPSPI4_SOUT (5), TPM3_CH1 (6) |
| `GPIO_IO21` | T21 | 46 | SAI3_TX_DATA00 (1), PDM_CLK (2), DISP_DATA17 (3), LPSPI5_SCK (4), LPSPI4_SCK (5), TPM4_CH1 (6), SAI3_RX_BCLK (7) |
| `GPIO_IO22` | U18 | 45 | USDHC3_CLK (1), SPDIF_IN (2), DISP_DATA18 (3), TPM5_CH1 (4), TPM6_EXTCLK (5), LPI2C5_SDA (6) |
| `GPIO_IO23` | U20 | 52 | USDHC3_CMD (1), SPDIF_OUT (2), DISP_DATA19 (3), TPM6_CH1 (4), LPI2C5_SCL (6) |
| `GPIO_IO24` | U21 | 47 | USDHC3_DATA0 (1), DISP_DATA20 (3), TPM3_CH3 (4), JTAG_MUX_TDO (5), LPSPI6_PCS1 (6) |
| `GPIO_IO25` | V21 | 51 | USDHC3_DATA1 (1), CAN2_TX (2), DISP_DATA21 (3), TPM4_CH3 (4), JTAG_MUX_TCK (5), LPSPI7_PCS1 (6) |
| `GPIO_IO26` | V20 | 53 | USDHC3_DATA2 (1), PDM_BIT_STREAM01 (2), DISP_DATA22 (3), TPM5_CH3 (4), JTAG_MUX_TDI (5), LPSPI8_PCS1 (6), SAI3_TX_SYNC (7) |
| `GPIO_IO27` | W21 | 54 | USDHC3_DATA3 (1), CAN2_RX (2), DISP_DATA23 (3), TPM6_CH3 (4), JTAG_MUX_TMS (5), LPSPI5_PCS1 (6) |
| `GPIO_IO28` | W20 | 56 | LPI2C3_SDA (1) |
| `GPIO_IO29` | Y21 | 58 | LPI2C3_SCL (1) |

### 5.4 The rev A carrier's allocation, checked against this SOM

`../rev_a/docs/carrier_spec.md` section 2 uses pads `GPIO_IO00` to `IO27`. All of them are
on J803 at 3.3 V (table above), with the same mux options, so the allocation carries over
pin for pin. What changes with this SOM:

- FlexCAN1 is reachable on `PDM_CLK` / `PDM_BIT_STREAM0` (J803.11 / J803.13), so the
  second bus does not need an SPI CAN controller. Those two pads are also the MQS1 audio
  output, so MQS and FlexCAN1 exclude each other there (MQS1 has a second position on
  `SAI1_TXFS` / `SAI1_RXD0`).
- SAI1 is free for an I2S amplifier: `SAI1_TXC`, `SAI1_TXFS`, `SAI1_TXD0` on J803.14, 12,
  16. Two of the three are boot straps (section 8).
- SAI3's transmit data is only available on `GPIO_IO21` or `GPIO_IO19`, which rev A gives
  to the IMU's LPSPI4. SAI3 and LPSPI4 on those pads exclude each other.
- The FRDM's 40-pin header is gone, and so are the parts the FRDM contributed: Ethernet
  PHY and jack, USB-C, microSD, the debug UART bridge, the audio jack, Wi-Fi. Section 6
  lists how NXP's base board builds each.

## 6. How NXP's base board builds the blocks

Sheet numbers are those of `SPF-51961_B6.pdf`. Part numbers are from the BOM.

### 6.1 Supply tree and sequencing (sheets 3, 5, 6, 7, 12)

| Rail | Made by | From | Notes |
|---|---|---|---|
| `VBUS_IN` | Any of three USB-C ports: a power-only PD sink port (PTN5110 controller, NX20P5090 switch, 7 A fuse) and the two data ports (PTN5110 + NX20P3483 each) | 5 to 20 V | Sheets 6, 7. A two-pin header gives a second way in (link not fitted) |
| `DCDC_5V_OUT` = the SOM's 5 V | `U201` MPS **MP8759GD** buck, 1.5 uH (Vishay IHLP2525CZ), 2 x 100 uF ceramic out, 100 uF electrolytic in | `VBUS_IN` | Set to 5.2 V. Enabled from its own input. Sheet 5 |
| `DCDC_5V` | Same rail behind a 0.01 ohm sense resistor | | Feeds USB VBUS out and the 3.3 V buck |
| `VDD_5V` (peripherals) | `U203` Diodes **DML3006LFDS** load switch | `DCDC_5V_OUT` | **Enable = the SOM's `VDD_3V3` through 10 k.** 100 ohm bleeder on the output. This is the sequencing toward the SOM: peripherals get 5 V only once the SOM is up |
| `VEXT_3V3` | `U901` MPS **MP2147GD** buck, 0.47 uH, 3.3 V / 4 A | `DCDC_5V` | Only the M.2 socket; enabled by an I/O-expander output. Sheet 12 |
| `VDD_12V` | `U202` MPS **MP2263GD** buck, 10 uH | `VBUS_IN` (needs 12 V or more in) | Off by default, enabled by an I/O-expander output; for displays |
| `VDD_3V3`, `VDD_1V8` | The SOM | | All other logic on the base board |
| `VLDO_3V3` | `U405` TI TLV76033 | diode-OR of the three USB-C VBUS lines | Keeps the USB-C controllers alive without the main rails |
| `VCC_FT_3V3` | diode-OR of `VDD_3V3` and a Richtek RT9193-33 on the debug port's VBUS | | The debug bridge and the SOM's `VMEAS_3V3` (section 2.5). Sheet 17 |

There is no supervisor and no sequencer on the base board. On/off of the whole board is
a slide switch in the CC lines of the PD power port (sheet 6).

### 6.2 USB-C and download mode (sheets 6, 7)

- **USB1** (`J401`): USB 2.0 data pair straight from J802.50/52 through a Nexperia
  PCMF1USB3S common-mode filter with ESD protection to a 24-pin USB-C socket. CC and
  power role: NXP PTN5110 (I2C address 0x50) with an NX20P3483 source/sink switch and an
  NX20P0407 CC protector. The super-speed pairs go to a CBTL02043A multiplexer that the
  sheet itself marks as reserved, since the SoC has no USB 3.
- **USB2** (`J302`): the same, with a TI TMUX1574 that sends the data pair either to the
  socket or to the M.2 socket, selected by an I/O-expander output.
- **VBUS detection:** each port's VBUS goes through 4.7 k, clamped by a 3.3 V zener, to
  a comparator (SG Micro SGM8709, supplied from `VDD_5V`) that compares it with about
  0.9 V made from `VDD_5V` by 1.2 M / 249 k. The comparator output, pulled up to
  `VDD_3V3` with 1 k, is the `USBx_VBUS_3V3` pin of the SOM. The SoC never sees 5 V.
- **ID:** `USB1_ID` and `USB2_ID` go to test pads; the pull-ups to 1.8 V are not fitted.
  The revision note says the ID pin is a 1.8 V input.
- **Download mode:** boot code 0001 (or 1001); the ROM then enumerates on USB1 or USB2
  (USB1 only for 1001). Nothing else is needed on the port.
- Routing note on the sheets: 90 ohm differential for USB 2.0.

### 6.3 Debug UART bridge and remote control (sheet 17)

- `U1401` FTDI **FT4232HL**, 12 MHz crystal, 93LC56B EEPROM, own USB-C socket with 5.1 k
  on both CC lines and a PCMF1USB3S filter.
- Channel A: JTAG. Channel B: I2C (power monitors, I/O expanders) plus reset and
  interrupt lines. **Channel C: UART1 (Cortex-A console). Channel D: UART2 (Cortex-M33
  console).**
- The four UART lines pass through a TI **SN74AXC8T245** between the bridge's 3.3 V and
  the SOM's `VDD_3V3`, then 0 ohm links. The buffer keeps the bridge from back-feeding the
  SoC and from disturbing the two boot straps on the TX lines.
- JTAG from the bridge passes a Nexperia 74AVC4T3144 whose SoC side is supplied from
  **`VDD_1V8`**. A 10-pin 1.27 mm Cortex debug header (Samtec FTSH-105-01-L-DV-K) is in
  parallel, with its reference pin on 1.8 V through a Schottky and 10 k pull-ups to 1.8 V
  on TMS and TDI.
- A PCA9655 I/O expander on the bridge's I2C can press ONOFF, reset and POR through an
  open-drain inverter (74HC3G06) and can override the boot mode through a 74AVC4T245.

### 6.4 microSD (sheet 13)

- Push-push socket (Atom MR01A-01202). Clock, command and data from J803 through 0 ohm
  links, one Nexperia PESD5V0R1BSF per line.
- Card supply: `VSD2_3V3` from the SOM through an FPF1504 load switch that exists only so
  that the remote-control circuit can simulate pulling the card (a 0 ohm bypass is drawn
  but not fitted). 22 uF before, 47 uF + 0.1 uF after.
- Card detect: socket switch with 10 k to `VDD_3V3`, then a 74LV1T126 buffer supplied
  from `NVCC_SD2` with 10 k to `NVCC_SD2`, to J803.73. The buffer too belongs to the
  remote-control feature (a direct link is drawn, not fitted), but it shows the point:
  `SD2_CD_B` is an `NVCC_SD2` pad and drops to 1.8 V with the card's signalling.
- Linux uses `SD2_CD_B` as a GPIO and switches the card supply with `SD2_RESET_B` as a
  GPIO; the 1.8/3.3 V selection is automatic through `SD2_VSELECT` and the PMIC.

### 6.5 Ethernet (sheets 8, 9)

- Two identical ports. PHY: Realtek **RTL8211FDI-VD-CG**, RGMII, 25 MHz crystal (TXC 8Z,
  16 pF load capacitors), 2.49 k on RSET, 3.3 V supply through 120 ohm beads.
- RGMII level: the PHY is strapped to make its own 1.8 V I/O supply; the strap table on
  the sheet marks "internal 1.8 V" as the default, with a link to `VDD_1V8` not fitted.
- PHY address 1 for ENET1, 2 for ENET2, by straps. Straps are 4.7 k.
- MDIO has 1.5 k to `VDD_1V8`; MDC and MDIO pass 0 ohm links. No series resistors in the
  RGMII lines.
- Reset from an I/O-expander output with 10 k to 3.3 V; interrupt to a DIP switch that
  routes it to an I/O-expander input or to `GPIO_IO28` (ENET1) / `GPIO_IO29` (ENET2).
- Jack: Würth **7499111446**, RJ45 with integrated magnetics and two LEDs; centre taps
  joined to a 0.22 uF capacitor to ground. ESD: two Nexperia PUSB3FR4 arrays per port
  between PHY and jack. Shield to ground through 1 M parallel 1000 pF / 2 kV.
- Linux: `phy-mode = "rgmii-id"`, the PHY makes both clock delays, so the board has no
  delay traces.
- Lengths are not stated in the documents. Measured in the `.brd` files: on the base
  board ENET1 22.9 to 25.8 mm per signal, ENET2 37.2 to 44.8 mm (its six TX signals within
  0.2 mm of each other, its six RX signals within 2.2 mm); on the SOM, ball to connector,
  24.7 to 34.1 mm. Routing note on the sheet: 100 ohm differential on the cable side.

### 6.6 CAN (sheet 14)

- Transceiver NXP **TJA1057GT/3**: 5 V supply from `VDD_5V`, logic supply pin on
  `VDD_3V3`. TXD and RXD from FlexCAN2 (`GPIO_IO25`, `GPIO_IO27`) through 0 ohm links and
  one of the base board's analogue multiplexers; a second pair of links, not fitted,
  would connect FlexCAN1 on `PDM_CLK` / `PDM_BIT_STREAM0` instead.
- Standby pin driven by an I/O-expander output, with 10 k to 3.3 V: the transceiver is
  in standby until software enables it.
- Bus side: Murata DLW43SH510XK2 common-mode choke (bypass links not fitted), split
  termination 2 x 62 ohm with 56 pF at the midpoint, switched in by a one-pole DIP switch,
  56 pF from each line to ground, Nexperia PESD2CANFD24V-T, 4-pin 2 mm header with 5 V.
- LEDs on TXD and RXD to 3.3 V.

### 6.7 Audio (sheets 15, 16)

- Codec Wolfson/Cirrus **WM8962B** on SAI3 (51 ohm in series with bit clock, frame and
  both data lines; master clock from `GPIO_IO17`), control on I2C1 at address 0x1A.
  1.8 V and 3.3 V from the SOM; the speaker supply is `VDD_5V` behind an AP22818 switch
  enabled by an I/O-expander output. Headphone jack with 20 ohm + 0.1 uF damping networks
  and beads; speaker outputs (the codec's own class-D stage) on a 4-pin header.
- MQS: `PDM_CLK` / `PDM_BIT_STREAM0` as MQS1 pass a multiplexer, then per channel 270 ohm
  with 0.033 uF to ground, 100 uF in series and 150 ohm to ground, to a 3.5 mm jack with
  clamp diodes to 3.3 V and ground.
- Four PDM microphones on the same three PDM pads through the same multiplexer.
- No power amplifier for loudspeakers of the size the car needs.

### 6.8 LVDS and MIPI (sheet 10); there is no HDMI

- LVDS: the five pairs go through Nexperia PCMF3USB3S and PCMF2USB3S common-mode filters
  with ESD protection to a 2 x 20, 2 mm header, with backlight supply (5 or 12 V by
  jumper), enable and PWM. The connector sheet notes VESA and JEIDA data formats.
- MIPI DSI: through Nexperia PESD3USB3S / PESD2USB3S ESD arrays to a 36-pin mini-SAS
  socket (Molex 75783-0132), with touch and enable lines level-shifted to 1.8 V by an
  NTS0104, and I2C1 at 1.8 V from the PMIC's translator.
- MIPI CSI: 22-pin 0.5 mm FPC socket (Omron XF2M-2215-1A), sheet 11.
- **HDMI is not on the base board.** The I2C table on the note sheet lists an ADV7535
  DSI-to-HDMI bridge at address 0x3D, and the device tree has a node for it: it is on an
  adapter that plugs into the DSI socket. A base board that wants HDMI needs its own
  bridge from DSI or from LVDS.
- Routing notes on the sheets: 100 ohm differential for LVDS, DSI and CSI.

### 6.9 Boot-mode switch (sheet 16)

Four-pole DIP switch `SW1301` (Nidec CHS-04TA). Every strap reaches its SoC pad through
1 k. Bits 0, 2 and 3: 100 k to ground, and the switch adds 4.7 k to `VDD_3V3`. Bit 1,
which the SOM already pulls up with 10 k: the switch adds 1 k to ground. The remote
control can drive the same four nodes through a buffer. The switch legend is therefore
inverted on bit 1 only: all poles off means 0010, eMMC.

### 6.10 Power button and reset (sheets 13, 17)

Four tactile switches (E-Switch TL6330AF200Q): ONOFF and reset each short their line to
ground through 0 ohm, with 100 pF across; the other two are user buttons with 4.7 k
pull-ups. The reset button is on `SYS_NRST`, the PMIC's cold reset. `POR_B` is reachable
only from the debug header and the remote control.

### 6.11 Signals NXP's software reaches only through I2C I/O expanders

Two expanders sit on LPI2C2: a PCAL6524 (0x22, interrupt on `CCM_CLKO2`) and an ADP5585
(0x34). Behind them: both PHY resets, the 12 V and M.2 supply enables, the 5 V and 3.3 V
enables of the expansion header, CAN standby, audio power, the select lines of the three
pin multiplexers (`GPIO_IO08`-`11`, `IO16`/`19`/`20`/`26`, `IO17`/`21`/`25`/`27`), the
PDM/MQS select, the USB2 select, display resets and enables, the Wi-Fi resets, and as
inputs the PMIC, RTC, USB-C, codec and touch interrupts. NXP's device tree does not work
on a base board without them; ours needs its own.

## 7. Layout facts of NXP's base board

| Item | Value | Source |
|---|---|---|
| Layers | 8: signal on TOP, L3, L6, BOTTOM; ground on L2 and L7; power on L4 and L5 | B-BRD |
| Thickness | 2.0 mm finished (+/-0.2) | stack-up sheet |
| Material | Shengyi S1000-2M core, S1000-2MB prepreg | stack-up sheet |
| Build, top to bottom | 0.5 oz + plating / 2.24 mil prepreg (106) / 1 oz / 5.12 mil core / 1 oz / 9.72 mil prepreg / 1 oz / 31.5 mil core / 1 oz / 9.72 mil prepreg / 1 oz / 5.12 mil core / 1 oz / 2.24 mil prepreg / 0.5 oz + plating | stack-up sheet |
| Outer layers (reference 2.24 mil away) | 50 ohm single: 3.9 mil. 90 ohm pair: 3.8 / 4.7 mil. 100 ohm pair: 3.5 / 7 mil. 85 ohm pair (bottom only): 4.4 / 4.5 mil | stack-up sheet (width / gap as built) |
| Inner signal layers L3, L6 | 50 ohm single: 5 mil. 90 ohm pair: 4 / 4.5 mil. 100 ohm pair: 3.8 / 6.7 mil | stack-up sheet |
| Vias | Through only, 0.203 mm drill in 0.457 mm pad (2416 of them). A via-fill artwork exists for vias in pads | B-BRD, drill table |
| Track widths used | 0.122 mm (inner, single-ended), 0.102 mm (outer, single-ended), 0.089 mm (100 ohm pairs), 0.091 mm (USB pairs); narrowest 0.076 mm | B-BRD |

Fastest interfaces through the connectors, with the routing found in the two `.brd`
files (length per signal, base board / SOM):

| Interface | Speed class | Base board | SOM | Notes on the sheets |
|---|---|---|---|---|
| MIPI DSI, 4 lanes | up to 1.5 Gbit/s per lane by the IBIS model name | 84 to 89 mm, top layer, no vias, pairs matched within 0.2 mm | 16 to 18 mm | 100 ohm |
| MIPI CSI, 2 lanes | same | 57 to 65 mm, top layer | 15 to 16 mm | 100 ohm |
| LVDS, 4 pairs + clock | | 45 to 48 mm to the filters, top and L3 | 28 mm, matched within 0.4 mm | 100 ohm |
| USB 2.0, two ports | 480 Mbit/s | 128 mm and 143 mm, on L6 | 19 mm | 90 ohm |
| RGMII, two ports | 125 MHz clock, 1.8 V | 23 to 45 mm, top and L6 | 25 to 34 mm | none; no length rule written anywhere |
| uSDHC2 (microSD) | the device tree has a 200 MHz pin state | 58 to 61 mm, L3 | 14 to 15 mm, matched within 0.8 mm | none |
| uSDHC3 (SDIO) | same | 79 to 80 mm, top and bottom | 23.6 mm, matched within 0.2 mm | none |

What this means for a 4- or 6-layer JLCPCB board (inference, not from the documents):

- NXP's outer dielectric is 0.057 mm; a JLCPCB stack-up will be thicker, so the widths
  above cannot be copied. Recalculate 90 and 100 ohm pairs and 50 ohm singles for the
  chosen stack-up.
- NXP routes everything fast on a layer next to an unbroken ground plane and does not
  change the reference between connector and part. USB 2.0 runs 14 cm on an inner layer
  on their board, so nothing here is short-reach critical; continuity of the reference
  plane and pair impedance are what matter.
- RGMII, SD and the DF40 escape need tracks between 0.4 mm pitch pads: pads are 0.203 mm
  wide, leaving 0.197 mm between them, so nothing passes between pads; signals leave
  outward from the outer row and inward from the inner row, as on NXP's board.
- If Ethernet, LVDS and USB are all used, a 6-layer board gives two signal layers each
  with their own ground plane; on 4 layers every fast signal has to stay on the outer
  layer that faces the ground plane.

## 8. Traps

1. **J901 unpowered = supply switches open.** Section 2.5. The SoC core would run
   through 1 ohm. Fit the 12-pin receptacle and feed `VMEAS_3V3`.
2. **Boot straps on four working signals.** `UART1_TXD` (bit 0), `UART2_TXD` (bit 1,
   10 k up on the SOM), `SAI1_TXFS` (bit 2), `SAI1_TXD0` (bit 3). The sheet gives the SoC's
   own pull on them as 27 to 38 k. Anything on the base board that pulls one of them up at
   reset changes the boot mode: a USB-UART chip's RX input with a pull-up on `UART1_TXD`
   selects serial download; an I2S or CAN part that pulls `SAI1_TXD0` up boots the
   Cortex-M33 first. And anything that pulls `UART2_TXD` low (an unpowered bridge chip's
   input clamp) removes the eMMC default. NXP isolates the UARTs with a buffer and
   reaches every strap through 1 k.
3. **FlexCAN1 on `SAI1_TXD0`** is the case above: CAN transceivers usually pull their TXD
   input up internally (check the chosen part). Use `PDM_CLK` / `PDM_BIT_STREAM0` for
   FlexCAN1.
4. **1.8 V pads.** ENET1, ENET2, uSDHC3, `CCM_CLKO1` to `4` and the JTAG pads are on
   `NVCC_WAKEUP` = 1.8 V. That includes their alternate functions: FlexCAN2 on the JTAG or
   ENET1 pads, LPUART3/4 on the ENET pads, LPUART5 on the JTAG pads, SAI2 and MQS2 on the
   ENET2 pads are all 1.8 V signals. A 3.3 V transceiver or a 3.3 V debug probe there
   needs a level shifter. `ONOFF`, `POR_B`, `PMIC_ON_REQ`, `PMIC_STBY_REQ`, the tamper
   pins and the ADC inputs are 1.8 V as well.
5. **JTAG is 1.8 V.** The probe's reference pin must be `VDD_1V8`.
6. **`USBx_VBUS_3V3` is a logic input**, not VBUS. NXP feeds it from a comparator at
   3.3 V. Do not connect 5 V.
7. **J802 pins 34, 36, 40, 42** are labelled as USB1 super-speed pairs and end on
   no-connect balls. Unusable.
8. **I2C1 appears three times**: J803.2/4, J801.31/33 (same node), and J801.27/29 at
   1.8 V through the PMIC's level translator. Treat J801.27 to 33 as I2C1, not as spare
   pins, and remember the 4.7 k pull-ups already on the SOM (to 3.3 V and to 1.8 V).
9. **I2C2 is the PMIC's bus.** Address 0x25 is taken; a device that hangs the bus stops
   Linux from controlling the supplies. NXP still puts its two I/O expanders there.
10. **`NVCC_AON`, `NVCC_GPIO`, `NVCC_SD2`, `NVCC_BBSM_1V8` are outputs of the SOM**, taps
    of the SoC's I/O supplies behind sense resistors. Do not drive them and do not load
    them beyond a pull-up.
11. **The microSD supply is switched on the SOM** by a SoC pad that never leaves it
    (`SD2_RESET_B`, as GPIO3_IO07, high = on), and the card's I/O voltage by another
    (`SD2_VSELECT`). The base board only receives `VSD2_3V3` and `NVCC_SD2`. Card detect
    is on the switched-voltage supply.
12. **`PMIC_NINT` has no pull-up on the SOM** and is open drain: add one, and give it a
    GPIO, because NXP's device tree expects it on an I/O expander.
13. **`SYS_NRST` has no pull-up on either NXP board.** Whether the PMIC pulls it up
    itself is not in the package (section 9).
14. **Half of NXP's base board hides behind I2C I/O expanders and three analogue
    multiplexers** (6.11). On NXP's board `GPIO_IO08`-`11`, `IO16`-`17`, `IO19`-`21` and
    `IO25`-`27` reach the expansion header or the on-board function depending on one
    expander bit, and JTAG shares its pads with the Bluetooth UART through a DIP switch.
    None of that exists on the SOM: on a new base board the pads are simply the pads.
15. **Pad names against function names**: pads `ENET2_*` are function `ENET1_*` (fec) in
    `imx93-pinfunc.h`, pads `ENET1_*` are `ENET_QOS_*`.
16. **No RTC backup.** The SoC's RTC domain is powered from the PMIC's LDO1, which needs
    the 5 V input. For time across power cycles add an RTC chip, as NXP did (PCF2131 on
    LPI2C3).
17. **No Wi-Fi.** The steering wheel link needs a module on the base board: uSDHC3 at
    1.8 V on J803.62 to 74 is where NXP puts it, with a 3.3 V supply of its own (their
    M.2 socket is budgeted 2.5 A peak on the sheet).
18. **`J901` pin 8** is unconnected on the SOM, and `J802` pin 51 goes to a test pad
    only.
19. **The CLKO pads carry interrupts on NXP's board** (one through a diode). They are
    ordinary 1.8 V GPIO-capable pads; nothing on the SOM depends on them.
20. **Receptacle family.** The BOM names the 12-pin mate DF40**B**-12DS-0.4V(51) while
    the other three are DF40**C**. Order what the BOM says or check Hirose's drawing
    before substituting.

## 9. Could not verify

- **Whether the SoC is soldered or socketed on the board in hand.** The BOM line and the
  symbol of `U101` in this package describe a 306-ball elastomer socket plus a
  MIMX9352CVVxMAB. Retail EVKs may differ; read the marking on the board.
- **The SoC's exact orderable part number** (the symbol says MIMX9352DVNXLAA, the BOM
  MIMX9352CVVxMAB with a lower-case placeholder).
- **Hirose's figures**: mated height, current per contact, recommended land pattern. The
  package has no connector datasheet. The 1.5 mm height is inferred from NXP's standoffs;
  the pad geometry given is NXP's footprint.
- **Current the SOM draws at 5 V**, and **how much of `VDD_3V3` (3 A regulator) and
  `VDD_1V8` (2 A regulator) a base board may take.** Only the regulator limits and some
  SoC figures are on the sheets.
- **Current drawn on `VMEAS_3V3`**, and that the SOM runs correctly with `VMEAS_3V3` tied
  straight to `VDD_3V3` without NXP's diode. The need for `VMEAS_3V3` follows from the
  netlist and BOM (pull-ups fitted, to that rail only); it was not tried on hardware.
- **The enable thresholds and internal pulls of the TPS22990 and DML3006 switches.** The
  base-board sheet notes an internal pull-down on the DML3006 enable; nothing is written
  for the TPS22990.
- **`SYS_NRST` / `PMIC_RST_B`**: its logic level and whether the PMIC has an internal
  pull-up. Not in the package; it is in the PCA9451A datasheet.
- **Electrical type of `POR_B`** (push-pull or open drain). The sheet annotates it "OD";
  NXP's base board wires a second driver to it through a diode, which only works with an
  open-drain output.
- **`R403`** (10 k from `JTAG_TCK` to ground on the SOM): fitted according to both BOM
  files, drawn in the not-fitted style in the PDF.
- **Supply domain of eight pads** (`GPIO_IO00`, `06`, `12`, `18`, `19`, `24`, `25`,
  `WDOG_ANY`): missing from the IBIS pin mapping. Taken from the bank and from NXP's
  bracket on the connector sheet; the i.MX 93 datasheet would settle it.
- **Maximum voltage on `USBx_VBUS`, `USBx_ID` and the ADC inputs**: not in the package.
  The table gives what NXP applies (3.3 V logic, 1.8 V pull-up option, 1.8 V analogue).
- **RGMII, SD and USB length or skew limits.** No number is written in either package;
  section 7 gives what NXP routed, not a rule. NXP's hardware developer's guide for the
  i.MX 93 is the source.
- **SOM board thickness and the height of the tallest part on its bottom side.** Not
  among the text recovered from the `.brd`; the Gerber fabrication drawing was not
  rendered.
- **Base-board netlist against its schematic.** The base-board package has no netlist
  export, so base-board nets come from the layout only. Part values come from the BOM;
  what is connected to what was read from the layout nets and the PDF.
- **The other documents of the EVK** (user guide, hardware developer's guide, PMIC and
  SoC datasheets) were not among the downloads and the network was not used.

## 10. Reproducing this note

The scratch scripts are not kept in the project. To redo the tables: export the SOM
netlist archive, read `pstxnet.dat` as net -> (reference, pin number), import the two
`.brd` files with `kicad-cli pcb import`, read pad number, position and net of `J801`,
`J802`, `J803`, `J901` (SOM) and `J101`, `J103`, `J102`, `J1404` (base board) with
`pcbnew`, and join with `imx93-pinfunc.h` on the pad name and with the IBIS
`[Pin Mapping]` on the ball.
