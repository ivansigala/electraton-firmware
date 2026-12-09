# Schematic generator of the VCU base board

The schematic is not drawn by hand. The circuit is data in `gen/blocks/`, one file per
sheet, and `gen/sch.py` draws it: one sheet per block, each functional group in a dashed
frame with its design values, wired circuits with the passives on the pin they belong
to. `gen/verify_sch.py` then compares KiCad's own netlist of the drawing with the data,
pin by pin. The `.kicad_sch` files, `lib/` and `docs/*.pdf` are outputs: never edit them.

The generator comes from the designer's rover bridge board (revision 9) and was adapted
to this project. Everything runs with KiCad 10's interpreter, `/usr/bin/python3`.

```bash
gen/build.sh                                   # all sheets: library, schematic, checks, PDF
VCU_BLOCKS=4 gen/build.sh                      # one sheet (or "4,6") while it is being written
VCU_BLOCKS=4 VCU_OUT=/some/folder gen/build.sh # the same into another folder
/usr/bin/python3 gen/design.py                 # part and net counts, nets with a single pin
```

A build passes when it prints `0 problems` (netlist comparison), `ERC violations: 0` and
`overlaps: 0`.

| File | Role |
|---|---|
| `kit.py` | the data model (`Part`) and the helpers the block files use; the tables of standard resistors and capacitors with their order codes |
| `blocks/bNN_name.py` | sheet NN: parts, groups, project symbols |
| `design.py` | loads the block files in sheet order; `PARTS`, `nets()`, the list of rails that need an ERC power flag |
| `data/som_pins.json` | every pin of the SOM's four connectors with the net on this board; written by `tools/pin_alloc.py`, read by sheet 3 |
| `libgen.py` | writes `lib/vcu.kicad_sym` from the symbols the block files declare, and the project footprints |
| `sch.py`, `sch_layout.py` | draw the sheets |
| `verify_sch.py`, `erc_brief.py`, `sch_overlap.py` | the three checks |
| `barrier_check.py` | derives the pack-side nets from the circuit data and fails if any part other than the isolators, the optocouplers and the DC-DC module joins the pack side and the chassis side |
| `project.py` | writes the project file (net classes, board rules) and the custom rules, among them the 4 mm barrier |
| `../calc/bNN_*.py` | the calculation behind the values of a sheet; prints them |

## Writing a block file

```python
from kit import NC, C, LED, R, TPT, add, block, flag, group, rng, symbol

B = block(5, "Chassis CAN: transceiver on FlexCAN2, termination, protection")

XCVR = symbol("TJA1051T_3", "U", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "", "CAN transceiver, 3.3 V I/O",
              left=[("1", "TXD", "input"), ("4", "RXD", "output"), ("8", "S", "input")],
              right=[("7", "CANH", "bidirectional"), ("6", "CANL", "bidirectional")],
              top=[("3", "VCC", "power_in"), ("5", "VIO", "power_in")], bottom=[("2", "GND", "power_in")])
add("U501", XCVR, "TJA1051T/3", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    {1: "CANB_TXD_R", 2: "GND", 3: "+5V", 4: "CANB_RXD", 5: "+3V3", 6: "CANB_L", 7: "CANB_H", 8: "GND"}, B,
    mpn="TJA1051T/3", mfr="NXP", lcsc="(order code)", spec="what the part is for and the limits that matter here")
R("R501", "33", "CANB_TXD", "CANB_TXD_R", B, spec="1%, 0402 (series resistor, placed at the SOM connector)")
C("C501", "100n", "+5V", "GND", B)
group(B, "5.1  CAN transceiver", ["U501", "R501", "C501"],
      note=["One or two lines with the design values and the formula behind them."])
```

- A **net is a name**. Two pins are connected when they carry the same name, on any
  sheet. `NC` marks a pin left open on purpose. Every pin of every part is listed.
- **References** are numbered by sheet: `R501`, `U501` on sheet 5; `R1201` on sheet 12.
- `add(ref, symbol, value, footprint, {pin: net}, B, mpn=, mfr=, lcsc=, spec=, dnp=, hand=, in_bom=)`.
  Use KiCad's own symbol and footprint where they exist (`Device:R`, `Device:D_Schottky`,
  `Package_SO:...`); declare a project symbol with `symbol()` otherwise, with the pin
  numbers of the datasheet. The pin numbers of the symbol and of `add()` must be the
  same set. `dnp=True` for a position that is not fitted, `hand=True` for a part the team
  solders, `in_bom=False` for copper-only features.
- `R(ref, value, a, b, B)` and `C(ref, value, a, b, B)` take their order code from the
  tables in `kit.py` (values written `4k7`, `60R4`, `100n`, `4u7`). `C(..., part="10u/50V")`
  picks a table entry by key; a capacitor on a 12 V rail needs a 50 V part. A value that
  is not in the tables is accepted with `spec=` / `rating=` and listed later as missing.
- `flag(net)` tells ERC that a rail made on the sheet is powered when no power-output
  pin drives it (it comes through a fuse, a diode, an inductor or a connector).
- `TPT(ref, net, B)` is a test pad, `LED(ref, "green", net, B, spec)` an LED to ground
  (its series resistor is a separate `R`).
- `spec` says why the part has this value: it ends up in the BOM and in the design guide.

## How a group is drawn

`group(B, "5.1  Title", [refs in drawing order], nodes=, flip=, note=)`. Every part of
the sheet is in exactly one group.

- Parts with three or more pins, and connectors (`J...`), are **anchors**: drawn as
  their symbol, in the listed order.
- A two-pin part on the net of an anchor pin is **wired to that pin**: a part to ground
  or to a rail hangs from the wire, a part between two signals sits in the wire. List
  such parts after their anchor.
- Two-pin parts that reach no anchor pin form their own chain, which starts at a label.
- Parts between two rails (decoupling) stand in a row beside the anchor they follow.
- A net that leaves the group ends in a global label with its name; ground and the main
  rails use power symbols (`PWR_SYM` in `sch.py`).
- `nodes={"NET"}` draws a rail as a wired node inside the group, which is how a power
  path reads from left to right (fuse, diode, switch in line). `flip={"J501"}` mirrors an
  anchor so that its pins face right. `note=[...]` prints lines under the title: put the
  design values there.
- Keep a group to one function and at most about fifteen parts. If the drawing gets
  tangled, split the group or change the order; do not work around it in `sch.py`.

Symbols with pins on the left and right draw best: inputs left, outputs right, supply
pins on top, ground at the bottom. A pin on the top or bottom gets a label or a power
symbol, not a wired chain.

## Net names

- At the SOM's connectors: the names in `data/som_pins.json` (the same table, for
  reading, is section 5 of `docs/baseboard_spec.md`). A series resistor at the SOM gives
  the far side a new name, by convention with the suffix `_R`.
- Rails: section 2 of the specification. Field connectors: section 6.
- Between sheets otherwise: section 10 of the specification.
- Active-low signals end in `_N`.

`design.py` lists every net with a single pin. In a complete design that list is empty:
a net with one pin is a typing error or a signal nobody uses.
