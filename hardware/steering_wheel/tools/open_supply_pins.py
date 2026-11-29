"""--pins arguments for tools/dsn_obstacles.py: the GND and +3V3 pads that a kicad-cli DRC json lists as
unconnected (the router gives each a via into its plane; the nets' other pads are left out).
    python tools/open_supply_pins.py DRC.json"""
import json
import re
import sys

pins = {}
for u in json.load(open(sys.argv[1]))["unconnected_items"]:
    for it in u["items"]:
        m = re.match(r"Pad (\S+) \[(\+3V3|GND)\] of (\S+)", it["description"])
        if m:
            pins.setdefault(m.group(2), set()).add("%s-%s" % (m.group(3), m.group(1)))
print(" ".join("--pins %s=%s" % (n, ",".join(sorted(p))) for n, p in sorted(pins.items())))
