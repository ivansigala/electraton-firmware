"""Copy the symbol fields (Note, Datasheet, Description, MPN, Manufacturer, LCSC) onto the board footprints so that
`kicad-cli pcb drc --schematic-parity` stops reporting footprint_symbol_field_mismatch.
KiCad's own Python:

    /usr/bin/python3 tools/kicad/sync_fields.py steering_wheel.kicad_pcb [sheet.kicad_sch ...]

Without sheet arguments every *.kicad_sch next to the board is read. The fields are added
hidden, on F.Fab, and existing values are overwritten with the schematic's.
"""
import glob
import os
import re
import sys

import pcbnew

FIELDS = ("Note", "Datasheet", "Description", "MPN", "Manufacturer", "LCSC")
PROP = re.compile(r'\(property\s+"((?:[^"\\]|\\.)*)"\s+"((?:[^"\\]|\\.)*)"')
REF = re.compile(r"^[A-Z]{1,4}[0-9]+$")


def read_sheets(paths):
    """{reference: {field: value}} from the symbol instances of the sheets"""
    out = {}
    for path in paths:
        cur = None
        for m in PROP.finditer(open(path, encoding="utf-8").read()):
            name, value = m.group(1), m.group(2).replace('\\"', '"')
            if name == "Reference":
                cur = value if REF.match(value) else None
            elif cur and name in FIELDS:
                out.setdefault(cur, {})[name] = value
    return out


def main(board_path, sheets):
    b = pcbnew.LoadBoard(board_path)
    want = read_sheets(sheets)
    n_set = n_fp = 0
    for fp in b.Footprints():
        ref = fp.GetReference()
        fields = want.get(ref, {})
        changed = False
        for name in FIELDS:
            if name not in fields:
                continue
            value = fields[name]
            if name == "Datasheet" and value == "~":
                value = ""          # KiCad reads "~" as empty in the schematic but literally on the board
            if fp.HasField(name) and fp.GetFieldText(name) == value:
                continue
            fp.SetField(name, value)
            f = fp.GetField(name)
            f.SetVisible(False)
            f.SetLayer(pcbnew.F_Fab)
            n_set += 1
            changed = True
        n_fp += changed
    b.Save(board_path)
    print(f"sync_fields: {n_set} fields set on {n_fp} footprints from {len(sheets)} sheets -> {board_path}")


if __name__ == "__main__":
    bp = sys.argv[1]
    sh = sys.argv[2:] or sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(bp)), "*.kicad_sch")))
    main(bp, sh)
