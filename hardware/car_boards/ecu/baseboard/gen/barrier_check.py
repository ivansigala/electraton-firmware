"""Check the isolation barrier in the circuit data and list the pack-side nets.

Two nets are on the same side when a part connects them, except the parts that are meant to bridge the barrier
(BRIDGES: the isolated CAN transceiver, the digital isolator, the DC-DC module and the optocouplers). Starting from
GND_ISO this gives the pack side. The check fails when GND, or any net of the SOM's connectors, turns out to be on it.

    /usr/bin/python3 gen/barrier_check.py          # prints the pack-side nets; exit status 1 on a bridge
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design  # noqa: E402

BRIDGES = {"U401", "U601", "U701"} | {p.ref for p in design.PARTS if "TLP293" in p.value or "TLP293" in p.mpn}


def pack_side():
    by_net = design.nets()
    parts = {p.ref: p for p in design.PARTS}
    seen, todo = {"GND_ISO"}, ["GND_ISO"]
    while todo:
        for ref, _ in by_net[todo.pop()]:
            if ref in BRIDGES:
                continue
            for n in parts[ref].pins.values():
                if n and n not in seen:
                    seen.add(n)
                    todo.append(n)
    return sorted(seen)


def main():
    nets = pack_side()
    by_net = design.nets()
    som = {n for p in design.PARTS if p.ref in ("J301", "J302", "J303", "J304") for n in p.pins.values() if n}
    bad = [n for n in nets if n == "GND" or n in som]
    print(len(nets), "pack-side nets:", " ".join(nets))
    print("bridging parts:", " ".join(sorted(BRIDGES)))
    for ref in sorted(BRIDGES):                      # each bridge must really have pins on both sides
        sides = {("pack" if n in nets else "chassis") for n in next(p for p in design.PARTS if p.ref == ref).pins.values() if n}
        if sides != {"pack", "chassis"}:
            print(f"NOTE {ref}: all its pins are on the {sides.pop()} side")
    if bad:
        for n in bad:
            print("BRIDGE: chassis-side net reached from GND_ISO:", n, by_net[n][:6])
        return 1
    print("barrier: no part other than the bridging parts joins the two sides")
    return 0


if __name__ == "__main__":
    sys.exit(main())
