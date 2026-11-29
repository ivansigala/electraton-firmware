# Fabrication files: IRT steering wheel, 4-layer r6 board (updated 2026-11-25)

Made from `../steering_wheel.kicad_pcb`: DRC with schematic parity 0 errors / 0 warnings / 0 unconnected,
ERC 0, pre-fab check clean. Live JLC stock check of the BOM on 2026-11-25: 87 coded lines, 0 short.

## JLCPCB order: JLC places everything except the RW612 (upload these three)

| File | Upload as |
|---|---|
| `steering_wheel_4layer_r6_gerbers.zip` | PCB Gerber file: 4 copper layers, top and bottom paste, F/B silk, F/B mask, outline, drills |
| `BOM_JLC.csv` | Assembly BOM: 72 lines, 221 parts, every line with an LCSC code |
| `CPL_JLC.csv` | Assembly CPL: 221 placements, 216 Top + 5 Bottom |

- **Assembly: Standard PCBA, both sides** (the five 0201s under the RW612 are on the bottom: C238, C239,
  C242, C243, R202). Economic cannot do 0201 or two sides.
- **U201 (RW612) is not in the BOM/CPL**: you place it afterwards (Mouser RW612ET/A2IY). Its 145 pads are
  left out of the paste layer, so they come back flat and clean: place the BGA with flux only, bottom
  preheat + hot air, aligned to the silk outline and pin-1 mark. The five bottom 0201s sit right under it:
  keep the board level and do not disturb the underside while it is hot.
- PCB options: 4 layers, 1.6 mm, stackup JLC04161H-7628, impedance control yes (50 ohm on L1 over L2),
  ENIG, 1 oz outer / 0.5 oz inner, the via option that allows a 0.2 mm hole, tented vias.
- Check in JLC's placement preview: pin 1 of U101, U102, U103, U104, U105, U106, U301, U302, U401, U501,
  U502, Q101-Q104, FL401; the USB-C J101; Y201 / Y202; LED cathodes D101, D102, D301; C504 (+); the GH and
  pin-header connectors; and **SW201 / SW202**: the two pads on the same row are the same terminal, so a
  switch turned 90 degrees in the preview would short RESET / ISP to GND.

### Parts changed for JLC stock (2026-11-25), same footprints, no copper change

| Refs | was (out of stock) | now |
|---|---|---|
| J503, J504, J507-J514 | JST BM04B-GHS-TBT(LF)(SN), C161692 (0 in stock) | **XUNPU WAFER-GH1.25-4PLB, C3029370**: GH-compatible, same land pattern as JST (checked on the XUNPU drawing), mates with JST GHR-04V-S housings |
| SW201, SW202 | E-Switch TL3342F160QG, C2886898 (1 in stock) | **ALPS SKQGABE010, C115351**: 5.2 x 5.2 mm, 1.6 N, pads within 0.05 mm of the TL3342 pattern |

## All parts (every fitted part, both sides, incl. U201)

`BOM_all_parts.csv` (73 lines, 222 parts; U201 has no LCSC code) and `CPL_all_parts.csv` (222 placements).
Reference only; for JLC use the three files above.

## Low-cost alternative: `economic_alternative/`

Economic PCBA, top side only: JLC places 125 parts (`BOM_JLC.csv`, `CPL_JLC.csv`), you hand-place the 97 in
`handplace_parts.csv`. Upload with `steering_wheel_4layer_r6_gerbers_top_paste_only.zip` (no bottom paste,
U201 pads also unpasted).

DNP (no part, pads left empty): C244, C245, C403, C405, C413, C415, J102, L403, R502.
