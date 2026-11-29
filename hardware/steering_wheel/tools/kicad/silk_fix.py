"""Hide the reference designators that a DRC run reports as silkscreen errors (KiCad's Python).

    /usr/bin/python3 tools/kicad/silk_fix.py BOARD DRC.json [--apply]

The parts copied from the FRDM-RW612 sit at that board's density (0201 on a 0.78 mm pitch), where
a 0.6 mm reference does not fit. For every silk_overlap / silk_over_copper violation that names a
"Reference field of X", X's reference is hidden; violations between a footprint's silk outline and
something else are only listed. The hidden references are written to build/hidden_refs.txt (the
assembly drawing has them on F.Fab).
"""
import json
import re
import sys

import pcbnew


def main(board, drc, apply):
    d = json.load(open(drc))
    refs, other = set(), []
    for v in d["violations"]:
        if v["type"] not in ("silk_overlap", "silk_over_copper", "silk_edge_clearance"):
            continue
        names = [re.match(r"Reference field of (\S+)", i["description"]) for i in v["items"]]
        names = [m.group(1) for m in names if m]
        if names:
            refs.add(names[0])
        else:
            other.append(" / ".join(i["description"] for i in v["items"]))
    print("references to hide:", " ".join(sorted(refs)) or "none")
    for o in sorted(set(other)):
        print("   not a reference:", o)
    if apply and refs:
        b = pcbnew.LoadBoard(board)
        for r in refs:
            b.FindFootprintByReference(r).Reference().SetVisible(False)
        for z in b.Zones():
            z.UnFill()
        b.Save(board)
        with open("build/hidden_refs.txt", "a") as f:
            f.write("\n".join(sorted(refs)) + "\n")
    return len(refs)


if __name__ == "__main__":
    import os
    main(sys.argv[1], sys.argv[2], "--apply" in sys.argv)
    sys.stdout.flush()
    os._exit(0)
