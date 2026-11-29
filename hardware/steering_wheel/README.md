# Steering Wheel Controller Board (RW612, 4 Layers)

The circuit board inside the steering wheel of the car: an NXP RW612 Wi-Fi/Bluetooth microcontroller that drives a 4" display, reads the driver's encoders and buttons, and runs from its own battery.

![Top side](docs/pcb_top.png)

![Bottom side](docs/pcb_bottom.png)

The schematic as a PDF is in [`docs/schematic.pdf`](docs/schematic.pdf).

## What Is on the Board

| Block | Parts |
|-------|-------|
| Microcontroller | NXP RW612 (TFBGA145) with 64 MB flash and 8 MB PSRAM on FlexSPI |
| Radio | 2.4 GHz / 5 GHz front end with switch and diplexer to one U.FL antenna connector, 50 ohm microstrip |
| Display | Connector for a 4.0" ST7796S LCD with FT6336U touch, connector for nine WS2812B LEDs |
| Controls | Two rotary encoders, two passive buttons and eight active buttons (through a TCA9555 I/O expander), all off-board on JST GH connectors |
| Power | USB-C, BQ24073 charger with power path, one-cell Li-ion with protection and a MAX17048 fuel gauge, 3.3 V buck-boost and 5 V boost, soft power latch |

`docs/design_notes.md` describes the circuit, the decisions behind it and the earlier revisions.

## Stackup

JLCPCB `JLC04161H-7628`, 1.6 mm, four copper layers:

| Layer | Use |
|-------|-----|
| F.Cu | Signals and RF |
| In1 | Ground plane |
| In2 | +3.3 V plane, with +1.8 V and core-voltage islands under the RW612 |
| B.Cu | Signals |

The area around the RW612 (decoupling, crystals, core supply, RF front end) follows the layout of NXP's FRDM-RW612 reference board, which is also a four-layer board.

## Design as Code

- **Schematic:** `steering_wheel.py` (SKiDL) is the source. The `.kicad_sch` sheets, the netlist and `bom.csv` are generated from it.
- **Libraries:** `tools/symgen.py` and `tools/fpgen.py` generate the project's own symbols and footprints. `lib/std/` and `lib/kicad10_fp/` are trimmed copies of KiCad's stock libraries, so the project opens without depending on the installed ones.
- **Layout:** `tools/` holds the scripts used along the way: placement on the mechanical outline, BGA fan-out and escape, a router that closes what the autorouter leaves open, the move from eight to four layers, and the checks listed below. The final routing mixes scripted and hand-routed copper, so the scripts document how the board was made; they do not rebuild it from scratch.

## Checks

Run on this board file with KiCad 10:

| Check | Result |
|-------|--------|
| Design rules with schematic parity (`kicad-cli pcb drc --schematic-parity --severity-all`) | 0 violations, 0 unconnected, 0 parity issues |
| Electrical rules (`kicad-cli sch erc --severity-all`) | 0 |

`tools/prefab_check.py` runs the whole set before an order: design rules, connectivity, fabrication limits, paste and mask, Gerber content and signal-integrity rules such as no tracks on the plane layers.

## Ordering

`fab/` holds the Gerbers and the assembly files (BOM and placement) for JLCPCB, with notes in `fab/README.md`. The assembly house places everything except the RW612, which is placed by hand; `fab/economic_alternative/` is a cheaper split with more hand-placed parts.

## Files

```
.
├── steering_wheel.kicad_pro, .kicad_pcb    # KiCad 10 project and board
├── steering_wheel.kicad_sch + 5 sheets     # power, mcu_core, mcu_io, rf, hmi (generated)
├── steering_wheel.py                       # Schematic source (SKiDL)
├── bom.csv, steering_wheel.net             # Generated bill of materials and netlist
├── lib/                                    # Symbols, footprints and 3D models
├── tools/                                  # Generation, routing and checking scripts
├── fab/                                    # Order files
└── docs/                                   # Design notes, renders, schematic PDF, mechanical outline
```
