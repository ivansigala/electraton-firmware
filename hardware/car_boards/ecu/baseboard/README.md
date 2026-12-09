# VCU base board for the i.MX 93 EVK system-on-module

The car's computer is the system-on-module (SOM) of NXP's i.MX 93 EVK: processor, memory,
eMMC and power management, built and tested by NXP. This board carries it on its four
board-to-board connectors and adds everything the car needs around it.

- `docs/baseboard_spec.md`: what the board does, its supply rails, the use of every one
  of the SOM's 272 connector pins, the field connectors and the open points.
- `gen/`: the schematic generator. The circuit is data, one Python file per sheet in
  `gen/blocks/`; `gen/README.md` explains how a sheet is written, drawn and checked.
- `tools/pin_alloc.py`: the allocation of the SOM's pins, from which both the
  specification's pin tables and the SOM connector sheet are generated.
- `calc/`: the calculation behind the values of each sheet.

```bash
gen/build.sh              # needs KiCad 10; writes the schematic, checks it, plots docs/vcu_baseboard_schematic.pdf
```

State: the specification is approved and the schematic is being written sheet by sheet.
The specification refers to notes that are not in the repository yet: the part research
(`docs/parts.md` and the earlier carrier's) and the reference note on the SOM.
The KiCad files are generated: change `gen/`, never the `.kicad_sch` files.

The SOM's connectors are rated for 30 mating cycles. Software is developed with the SOM
on NXP's own base board; it moves to this board once.
