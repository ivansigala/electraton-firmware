"""Move track ends that lie inside a via pad but off its centre onto the centre (KiCad's Python):
    /usr/bin/python3 tools/kicad/center_vias.py IN.kicad_pcb OUT.kicad_pcb
The clearance-checked pass of fix_warnings.py on its own (no footprint replacement). Run
tools/kicad/straighten.py afterwards: a moved end leaves its last segment slightly off-angle."""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fix_warnings import center_on_vias  # noqa: E402

b = pcbnew.LoadBoard(sys.argv[1])
center_on_vias(b)
for z in b.Zones():
    z.UnFill()
b.Save(sys.argv[2])
sys.stdout.flush()
os._exit(0)
