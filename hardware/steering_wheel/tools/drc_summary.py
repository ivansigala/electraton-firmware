"""Summary of a kicad-cli DRC json:  python tools/drc_summary.py DRC.json [--list [type,...]]
Positions are printed in mm from U201 (the frame of tools/frdm_plan.py)."""
import collections
import json
import sys

ORIGIN = (109.2545, 54.3)       # U201 on this board


def main(path, lst=None):
    d = json.load(open(path))
    c = collections.Counter((v["severity"], v["type"]) for v in d["violations"])
    print("violations %d (errors %d), unconnected %d, parity %d" % (
        len(d["violations"]), sum(n for (s, _), n in c.items() if s == "error"), len(d["unconnected_items"]),
        len(d.get("schematic_parity", []))))
    for (s, t), n in sorted(c.items(), key=lambda kv: (kv[0][0], -kv[1])):
        print("  %4d %-8s %s" % (n, s, t))
    if lst is not None:
        for v in d["violations"]:
            if lst and v["type"] not in lst:
                continue
            p = v["items"][0]["pos"]
            print("  %-20s (%6.2f,%6.2f) %s | %s" % (v["type"], p["x"] - ORIGIN[0], p["y"] - ORIGIN[1], v["description"][:58],
                                                    " / ".join(i["description"][:46] for i in v["items"])))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[2].split(",") if len(a) > 2 else ([] if "--list" in a else None))
