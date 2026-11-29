"""Take pins away from nets that Freerouting must leave alone.

    python tools/dsn_nets.py IN.dsn OUT.dsn [--empty NET,NET] [--pins NET=REF-PAD,REF-PAD ...]

Freerouting only knows the tracks, vias and plane outlines of the DSN. Pads that are joined by a
copper pour on an outer layer (not in the DSN: it would take a pour outline for solid copper)
look unconnected to it, and it gives each a via: 575 "unrouted" on this board, against 64 real
open connections in KiCad.
  --empty  the net keeps its copper (fixed) but loses its pin list, so nothing is routed for it.
           Only safe for a plane net whose tracks all end in vias (GND here): on any other net
           two tracks that meet on a pad would look like two islands.
  --pins   only these pins stay (a net held together by a plane island or by pours, where one
           group of pins is really cut off).
"""
import re
import sys


def main(src, dst, empty=(), pins=None):
    pins = pins or {}
    s = open(src).read()
    a = s.index("(network")
    head, net = s[:a], s[a:]
    done = []

    def fix(m):
        name = m.group(1).strip('"')
        if name in pins:
            done.append(name)
            return "(net %s\n      (pins %s)\n    )" % (m.group(1), " ".join(pins[name]))
        if name in empty:
            done.append(name)
            return "(net %s\n    )" % m.group(1)
        return m.group(0)

    net = re.sub(r'\(net\s+("[^"]+"|\S+)\s*\(pins[^)]*\)\s*\)', fix, net)
    missing = sorted((set(empty) | set(pins)) - set(done))
    if missing:
        raise SystemExit("dsn_nets: not found in the DSN: %s" % missing)
    open(dst, "w").write(head + net)
    print("dsn_nets: without pins %s; reduced %s" % (sorted(empty), {k: len(v) for k, v in pins.items()}))


if __name__ == "__main__":
    a = sys.argv[1:]
    empty, pins, pos = [], {}, []
    i = 0
    while i < len(a):
        if a[i] == "--empty":
            empty = a[i + 1].split(","); i += 2
        elif a[i] == "--pins":
            k, v = a[i + 1].split("="); pins[k] = v.split(","); i += 2
        else:
            pos.append(a[i]); i += 1
    main(pos[0], pos[1], empty, pins)
