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

State: the schematic is complete as a first version, 19 sheets, 670 parts with the test
pads (473 fitted parts of 114 kinds). It passes the netlist comparison, ERC and the overlap check;
it has not been reviewed yet and the board is not laid out. `docs/vcu_baseboard_schematic.pdf` is
the plot. Six project footprints are still to be drawn.
`../docs/evk_som_reference.md` is the reference note on the SOM: what it carries, the
supply it needs and the pin tables of its connectors. The part research the specification
refers to (`docs/parts.md` and the earlier carrier's) is not in the repository yet.
The KiCad files are generated: change `gen/`, never the `.kicad_sch` files.

The SOM's connectors are rated for 30 mating cycles. Software is developed with the SOM
on NXP's own base board; it moves to this board once.
