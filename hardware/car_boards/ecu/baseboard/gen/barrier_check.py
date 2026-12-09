"""Check the isolation barrier in the circuit data and list the nets of each pack-side domain.

The pack side has three domains with separate grounds (decision of 2026-12-09): the traction CAN (GND_ISO, supplied
by the DC-DC module), the VE.Direct port (VED_GND, supplied by the port) and the BMS inputs (BMS_COM, supplied by
the BMS's outputs). They sit on the two sides of the battery's shunt, so the board must join neither them to the
chassis nor them to each other.

Two nets are in the same domain when a fitted part connects them, except the parts that are meant to bridge
(BRIDGES: the isolated CAN transceiver, the digital isolator, the DC-DC module and the optocouplers). Parts that are
not fitted, and solder links that are open as made, do not connect. The check fails when a domain reaches GND or a net of the SOM's connectors, or reaches
another domain.

    /usr/bin/python3 gen/barrier_check.py          # prints the domains; exit status 1 on a bridge
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design  # noqa: E402

BRIDGES = {"U401", "U601", "U701"} | {p.ref for p in design.PARTS if "TLP293" in p.value or "TLP293" in p.mpn}
DOMAINS = {"PackCAN": "GND_ISO", "PackVED": "VED_GND", "PackBMS": "BMS_COM"}


def is_open_link(p):
    """A solder link that is open as made connects nothing until someone closes it."""
    return p.lib.startswith("Jumper:") and "Open" in p.lib


def reach(root, fitted_only=True):
    by_net = design.nets()
    parts = {p.ref: p for p in design.PARTS}
    seen, todo = {root}, [root]
    while todo:
        for ref, _ in by_net.get(todo.pop(), []):
            if ref in BRIDGES or (fitted_only and (parts[ref].dnp or is_open_link(parts[ref]))):
                continue
            for n in parts[ref].pins.values():
                if n and n not in seen:
                    seen.add(n)
                    todo.append(n)
    return seen


def domains():
    """{class name: sorted nets}. Nets that only unfitted parts reach (a fallback, a transmit path) still need the
    clearance of a domain: each goes to the domain it reaches in the fewest steps through any part but a bridge."""
    out = {name: reach(root) for name, root in DOMAINS.items()}
    owner = {n: name for name, nets in out.items() for n in nets}
    by_net = design.nets()
    parts = {p.ref: p for p in design.PARTS}
    loose = set()
    for root in DOMAINS.values():
        loose |= reach(root, fitted_only=False)
    for n in sorted(loose - set(owner) - {"GND"}):
        seen, frontier = {n}, [n]
        while frontier and n not in owner:
            nxt = []
            for m in frontier:
                for ref, _ in by_net.get(m, []):
                    if ref in BRIDGES:
                        continue
                    for k in parts[ref].pins.values():
                        if k and k not in seen:
                            if k in owner and k in set().union(*out.values()):
                                owner[n] = owner[k]
                                break
                            seen.add(k)
                            nxt.append(k)
                    if n in owner:
                        break
                if n in owner:
                    break
            frontier = nxt
        if n in owner:
            out[owner[n]].add(n)
    return {k: sorted(v) for k, v in out.items()}


def main():
    dom = domains()
    som = {n for p in design.PARTS if p.ref in ("J301", "J302", "J303", "J304") for n in p.pins.values() if n}
    bad = 0
    for name, nets in dom.items():
        print(f"{name}: {len(nets)} nets: {' '.join(nets)}")
        hit = [n for n in nets if n == "GND" or n in som]
        for n in hit:
            bad += 1
            print(f"BRIDGE: {name} reaches the chassis-side net {n}")
        for other, onets in dom.items():
            if other < name and set(nets) & set(onets):
                bad += 1
                print(f"BRIDGE: {name} and {other} share {sorted(set(nets) & set(onets))}")
    print("bridging parts:", " ".join(sorted(BRIDGES)))
    if bad:
        return 1
    print("barrier: three pack-side domains, joined to nothing but through the bridging parts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
