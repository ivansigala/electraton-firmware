"""VCU base board for the i.MX 93 EVK system-on-module: the circuit, as data. This file is the source of truth.

The circuit is held in one file per schematic sheet, gen/blocks/bNN_name.py, loaded here in sheet order. Each block
file lists its parts with the net on every pin (kit.add, kit.R, kit.C, ...), the groups the sheet is drawn in
(kit.group) and the symbols KiCad's libraries lack (kit.symbol). A net is a name: two pins are connected when they
carry the same name, on any sheet. The names at the SOM's connectors are those of docs/baseboard_spec.md section 5,
which tools/pin_alloc.py generates.

    /usr/bin/python3 gen/design.py            # part and net counts, nets with a single pin
    VCU_BLOCKS=3,12 gen/build.sh              # build only these sheets (while a block is being written)
"""
import importlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402
from kit import NC, PARTS, Part  # noqa: E402,F401

SHEETS = ["b01_power_entry", "b02_som_supply", "b03_som_connectors", "b04_traction_can", "b05_chassis_can",
          "b06_pack_supply", "b07_vedirect", "b08_isolated_inputs", "b09_audio", "b10_sensors", "b11_vtx",
          "b12_ethernet_network", "b13_usb_device", "b14_debug", "b15_storage_clock", "b16_wifi", "b17_mechanical",
          "b18_display", "b19_ethernet_vtx", "b20_usb_host"]
ONLY = {int(n) for n in os.environ.get("VCU_BLOCKS", "").replace(",", " ").split()}
MISSING = []
for _name in SHEETS:
    _num = int(_name[1:3])
    if ONLY and _num not in ONLY:
        continue
    if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "blocks", _name + ".py")):
        MISSING.append(_name)
        continue
    importlib.import_module("blocks." + _name)

# Rails that are fed through a connector, a passive part or a module without a power-output pin: ERC needs a flag.
_FLAGS = ["GND", "GND_ISO", "VED_GND", "BMS_COM", "+12V_IN", "+12V_PROT", "+5V2_SOM", "+5V", "+3V3", "+1V8", "+3V3_M2", "+12V_VTX",
          "+3V3_SD", "VMEAS_3V3", "+5V_ISO", "VBUS_DBG"]


def nets():
    out = {}
    for p in PARTS:
        for pin, n in p.pins.items():
            if n is not None:
                out.setdefault(n, []).append((p.ref, pin))
    return out


POWER_FLAGS = [n for n in _FLAGS + getattr(kit, "EXTRA_FLAGS", []) if n in nets()]

if __name__ == "__main__":
    ns = nets()
    print(len(PARTS), "parts,", len(ns), "nets on", len(kit.BLOCKS), "sheets")
    if MISSING:
        print("sheets not written yet:", ", ".join(MISSING))
    single = [(n, nodes) for n, nodes in sorted(ns.items()) if len(nodes) < 2]
    for n, nodes in single:
        print("SINGLE-NODE NET:", n, nodes)
    if not ONLY and not MISSING:
        sys.exit(1 if single else 0)
