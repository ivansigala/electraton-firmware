"""Compare KiCad's own netlist export of the schematic with design.py, node for node."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BUILD, PROJECT, SCH, parse_sexp  # noqa: E402
import design  # noqa: E402


def kicad_netlist():
    out = os.path.join(BUILD, PROJECT + ".net")
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, SCH],
                   check=True, capture_output=True)
    tree = parse_sexp(open(out).read())
    nets = next(x for x in tree if isinstance(x, list) and x[0] == "nets")
    result = {}
    for n in nets[1:]:
        name = next(x for x in n if isinstance(x, list) and x[0] == "name")[1]
        nodes = frozenset((next(y for y in x if y[0] == "ref")[1], next(y for y in x if y[0] == "pin")[1])
                          for x in n if isinstance(x, list) and x[0] == "node")
        result[str(name)] = nodes
    return result


def main():
    got = kicad_netlist()
    want = {k: frozenset(v) for k, v in design.nets().items()}
    got_by_nodes = {nodes: name for name, nodes in got.items()}
    bad = 0
    for name, nodes in want.items():
        kn = got.get(name) or got.get("/" + name)
        if kn != nodes:
            bad += 1
            print(f"MISMATCH {name}: design {sorted(nodes)}\n           kicad  {sorted(kn) if kn else None}")
    # every connected design pin must appear in exactly one KiCad net with the same partners
    extra = [n for n, nodes in got.items() if n.lstrip("/") not in want and not n.startswith("unconnected-")]
    for n in extra:
        bad += 1
        print("EXTRA KiCad net:", n, sorted(got[n]))
    nc_pins = {(p.ref, pin) for p in design.PARTS for pin, n in p.pins.items() if n is None}
    stray = [(n, sorted(v)) for n, v in got.items() if n.startswith("unconnected-") and not v <= nc_pins]
    for s in stray:
        bad += 1
        print("UNEXPECTED unconnected:", s)
    print(f"{len(want)} design nets, {len(got)} KiCad nets, {bad} problems")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
