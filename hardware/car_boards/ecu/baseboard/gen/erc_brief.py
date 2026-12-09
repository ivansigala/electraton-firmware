"""erc_brief.py ERC.json: count KiCad's ERC findings by type and print them. Exit status 1 when any is left.

While only some sheets are built (VCU_BLOCKS), a global label that has no partner yet and an input whose driver is
on another sheet are expected and not counted.
"""
import collections
import json
import os
import sys

partial = bool(os.environ.get("VCU_BLOCKS"))
skip = {"global_label_dangling", "isolated_pin_label", "pin_not_driven"} if partial else set()
found = collections.OrderedDict()
todo = set()                      # project footprints named in the schematic and not drawn yet (they come with the board)
for sheet in json.load(open(sys.argv[1])).get("sheets", []):
    for v in sheet.get("violations", []):
        if v["type"] in skip:
            continue
        items = "; ".join(i.get("description", "") for i in v.get("items", []))
        if v["type"] == "footprint_link_issues" and "not found in library 'vcu'" in v["description"]:
            todo.add(v["description"].split("'")[1])
            continue
        found.setdefault((v["severity"], v["type"]), []).append(f'{sheet.get("path", "")}: {v["description"]} [{items}]')
for (sev, typ), lst in found.items():
    print(f"{sev} {typ}: {len(lst)}")
    for line in lst[:8]:
        print("   ", line[:230])
total = sum(len(v) for v in found.values())
if todo:
    print("project footprints still to draw:", ", ".join(sorted(todo)))
print("ERC violations:", total, "(partial build: labels without a partner not counted)" if partial else "")
sys.exit(1 if total else 0)
