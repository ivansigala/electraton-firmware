# VCU base board: constraints for the board layout

Written 2026-12-09 for the placement and routing of the first board. The schematic
(`gen/`, 19 sheets) is the netlist; `docs/baseboard_spec.md` says what the board does.
This file fixes what the layout must respect and leaves the rest to the placement study.
Coordinates: board frame, origin at the board's lower-left corner seen from the top, X
to the right, Y up, in mm (KiCad's Y axis points down: convert once, in one place).

## 1. Outline, layers, fabrication

| Item | Value | Why |
|---|---|---|
| Outline | rectangle, **150 x 110 mm** as the starting point; smaller if the placement allows, never by squeezing the rules below | the parts' courtyards add up to about 8000 mm2, the SOM covers 4500 mm2 of the top side where only low parts may sit, the radio card another 660 mm2 |
| Corners | radius 3 mm | |
| Mounting holes | four M3 (`H1701` to `H1704`), 4 mm from the edges at the corners, pads on `GND` (chassis) except where a corner lies on the pack side: there the hole is moved out of the pack-side area or is left unplated with no copper within 4 mm | the mounting screws are chassis |
| Layers | **6**, 1.6 mm, JLCPCB's standard stack-up for controlled impedance: L1 signal and parts, L2 ground, L3 signal, L4 supply and signal, L5 ground, L6 signal and parts | two RGMII ports, LVDS, USB, SDIO and no time for a second board |
| Copper | 1 oz outer, 0.5 oz inner | |
| Parts | on both sides. Top: everything tall, every connector, the SOM and the radio card. Bottom: passives and small ICs, and the decoupling under the SOM's receptacles | |
| Limits | track and gap 0.127 mm minimum (0.15 mm wherever there is room); via 0.3 mm hole in a 0.6 mm pad, 0.2 / 0.45 mm only where a 0.4 mm pitch part needs it; no via in a pad; hole to hole 0.5 mm; copper to edge 0.3 mm | JLCPCB's standard multilayer process; the order must not need a special option |
| Fiducials | three on each side that carries parts (`Fiducial:Fiducial_1mm_Mask2mm`), as board-only footprints: they are not in the schematic | |

## 2. The SOM

The SOM sits on the top side on four receptacles and four standoffs. Their positions
relative to each other are exact and come from NXP's layout. In the SOM frame (origin =
centre of the standoff under SOM hole `BH803`, X right, Y up, top view):

| Ref | Part | Centre | Rotation | Check after placing |
|---|---|---|---|---|
| `H301` to `H304` | standoffs | (0, 0), (53.340, 0), (0, 53.340), (53.340, 53.340) | | |
| `J301` | DF40C-80DS, mates J801 | (40.343, 5.682) | 180° | pad 1 at (48.143, 7.222), pad 2 at (48.143, 4.142), pad 79 at (32.543, 7.222), pad 80 at (32.543, 4.142) |
| `J302` | DF40C-80DS, mates J802 | (33.423, 53.263) | 0° | pad 1 (25.623, 51.723), pad 2 (25.623, 54.803), pad 79 (41.223, 51.723), pad 80 (41.223, 54.803) |
| `J303` | DF40C-100DS, mates J803 | (50.324, 29.634) | 90° clockwise | pad 1 (48.784, 39.434), pad 2 (51.864, 39.434), pad 99 (48.784, 19.834), pad 100 (51.864, 19.834) |
| `J304` | DF40B-12DS, mates J901 | (14.995, 51.451) | 90° clockwise | pad 1 (13.455, 52.451), pad 2 (16.535, 52.451), pad 11 (13.455, 50.451), pad 12 (16.535, 50.451) |

- **Place these eight parts by script from the table, lock them, and compare the pad
  coordinates in the last column after placing.** The rotations are derived; the pad
  coordinates are the truth. The four connectors mate only if their relative positions
  are right to well inside 0.33 mm. None is mirrored; all are on the top side.
- The SOM's outline in the same frame: X from -17.86 to +55.88, Y from -4.01 to +57.10
  (73.74 x 61.11 mm). Its underside is 1.5 mm above this board and carries parts. Inside
  that rectangle the top side takes only the receptacles, the standoffs and 0402 parts;
  draw it on a user layer and enforce it as a height rule.
- No via in the receptacle pads, no silkscreen under them, no heavy through-hole part
  within 10 mm of a receptacle (board flatness: 0.02 mm over the connector length).
- What each connector carries, which decides what goes on which side of the SOM:
  `J301` (lower edge of the SOM): the supply into the SOM, both Ethernet ports, JTAG,
  the clock-output pads, I2C at 1.8 V. `J302` (upper edge): LVDS, USB, buttons. `J303`
  (right, vertical): all GPIO pads, the consoles, traction CAN, I2S, both SD buses, ADC,
  3.3 V out. `J304` (upper left): the measurement supply.
- The SOM may be turned by 90° steps as a whole if the floor plan is better for it; the
  table then turns with it.

## 3. The isolation barrier

- Pack-side nets (traction CAN bus side, VE.Direct port side, the BMS input side, the
  isolated supply's output; the full list is in the notes of sheets 4, 6, 7 and 8, and
  they are the nets of net class `PackSide` in `gen/project.py`) occupy one region at
  **one short edge**, with `J_CANA` (`J401`), `J_VED` (`J701`) and `J_BMS` (`J801`) on
  that edge.
- Between any pack-side copper and any other copper: **4 mm on every layer**, with no
  plane, track, via or silkscreen metal in the gap. The only parts across the gap are
  the isolated CAN transceiver `U401`, the digital isolator `U701`, the five
  optocouplers and the DC-DC module `U601`; under each of them the gap is kept on all
  layers. At the pads of `U601` the gap is what the part gives, about 3.6 mm.
- A custom rule in the `.kicad_dru` file checks it; a slot is not required.

## 4. Edges and neighbours

- **Edge with the two RJ45 jacks** (`NETWORK`, `VTX`), near `J301`: each PHY between its
  jack and the SOM, RGMII lines short and on one layer next to a ground plane.
- **Edge near `J302`**: the USB-C device socket, the LVDS header, the buttons and the
  boot switch (reachable with the SOM fitted).
- **The debug USB-C socket and the 10-pin debug header**: on an edge that stays
  reachable in the car, away from the pack side.
- **microSD socket**: at an edge, card inserted from outside the board.
- **`J_PDU` (`J101`), `J_VTX` (`J1101`) and the two speaker connectors**: together on the
  short edge opposite the pack side, with the input protection, the main buck and the
  amplifier behind them. The supply path from `J101` to the bucks is short and wide.
- **The radio card** (22 x 44 mm with its printed antenna, lying 2.4 mm above the board
  on its socket and standoff `H1601`): the last 14 mm of the card overhang a board
  edge. Within 5 mm of the antenna in every direction, and 7.5 mm above and below it, no
  metal: no connector, standoff, screw, cable or copper. Under the rest of the card
  only parts up to 0.9 mm high. The standoff is on the socket's centre line, 28.25 mm
  from the line through the socket's two locating holes.
- **GNSS** receiver with its antenna connector at an edge, far from the radio card's
  antenna, the bucks and the PHY crystals; the RF track short, 50 ohm, on the top layer
  over an unbroken ground plane.
- **Magnetometer**: at least 20 mm from the inductors, the speaker connectors, the RJ45
  magnetics and the supply path; no current-carrying plane cut under it. **IMU**: near
  the board's centre of the mounting holes, away from the amplifier and the connectors
  that get pulled.
- Test pads on the top side, reachable with the SOM fitted where they are needed for
  bring-up (rails, boot nodes, consoles).

## 5. Routing classes

| Class | Nets | Rule |
|---|---|---|
| Ethernet pairs | `ETH_MDI*`, `ETH2_MDI*` | 100 ohm differential, pairs matched inside 0.15 mm, short between PHY, protection and jack; no plane under the jack's magnetics side as the jack's sheet asks |
| RGMII | `ETH_T*`, `ETH_R*`, `ETH2_T*`, `ETH2_R*` | 50 ohm single-ended, one layer, within a group matched inside 2 mm (the PHY adds the clock delay), no stubs |
| USB | `USB1_DP/DN`, `DBG_USB_DP/DN` | 90 ohm differential |
| LVDS | `LVDS_*_P/N` | 100 ohm differential, pairs matched inside 0.15 mm, the five pairs inside 2 mm |
| SD and SDIO | `SD2_*`, `M2_SDIO_*` | 50 ohm, each bus inside 3 mm, clock away from the data lines' gaps |
| CAN | `CANA_*`, `CANB_*` | as pairs, 0.25 mm |
| Supply | `+12V_IN`, `+12V_PROT`, `+5V2_SOM`, the buck switch nodes, the speaker outputs | pours or tracks sized for the current with 10 °C rise: 8 A at the input, 5 A on `+5V2_SOM`, 3 A to the ten SOM pins shared equally; switch nodes small |
| Analogue | the ADC dividers, the crystal nets, the IMU and barometer supplies | short, away from the switch nodes |

Track geometries for the impedances come from the fabricator's impedance calculator for
the chosen stack-up; the values used are written into `gen/project.py` with the source.

## 6. Done means

- The eight SOM parts at the table's coordinates (checked by script).
- DRC with schematic parity: 0 errors, 0 unconnected, zones filled; the barrier rule and
  the under-SOM height rule among the checked rules.
- Every part's courtyard inside the outline, connectors at their edges, the radio
  card's keep-out respected.
- Previews: each layer, top and bottom pictures, a 3D view with the SOM's outline.
