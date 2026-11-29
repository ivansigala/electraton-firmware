"""Report the open connections on a KiCad board, the way KiCad and the fab see them.

    /usr/bin/python3 open_connections.py board.kicad_pcb [--quiet]

Run this after every stage that touches copper. It fills the zones first, because every net
that reaches its destination through a pour reads as open on an unfilled board, and then
reports two independent numbers:

  * islands  -- per net, the number of separate copper groups its pads fall into; the sum of
                (islands - 1) is the number of connections still to make
  * GetUnconnectedCount -- KiCad's own pad-level count

They legitimately differ (one counts groups, the other pads), but a net that shows up in one
and not the other is worth looking at: the usual cause is copper that overlaps a pad's
bounding box without touching its actual polygon, which your geometric model will call
connected and KiCad will not.

Exit status is 0 when nothing is open, 1 otherwise, so it can gate a pipeline.

Needs KiCad's own Python (the one that can import pcbnew), not a virtualenv.
"""
import sys

import pcbnew


def main(path, quiet=False):
    board = pcbnew.LoadBoard(path)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.BuildConnectivity()
    conn = board.GetConnectivity()

    nets = {}
    for fp in board.Footprints():
        for pad in fp.Pads():
            if pad.GetNetCode():
                nets.setdefault(pad.GetNetname(), []).append(pad)

    open_count = 0
    for name, pads in sorted(nets.items()):
        if len(pads) < 2:
            continue
        seen, groups = set(), 0
        for pad in pads:
            pid = pad.m_Uuid.AsString()
            if pid in seen:
                continue
            groups += 1
            # GetConnectedItems takes one argument; the two-argument overload wants a
            # plain int and raises TypeError from Python.
            reach = {i.m_Uuid.AsString() for i in conn.GetConnectedItems(pad)} | {pid}
            seen |= {p.m_Uuid.AsString() for p in pads if p.m_Uuid.AsString() in reach}
            seen.add(pid)
        if groups > 1:
            open_count += groups - 1
            if not quiet:
                refs = [f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}"
                        for p in pads]
                more = "" if len(refs) <= 8 else f" (+{len(refs) - 8} more)"
                print(f"  {name}: {groups} islands  {refs[:8]}{more}")

    print(f"open connections: {open_count}")
    print(f"GetUnconnectedCount: {conn.GetUnconnectedCount(True)}")
    return 0 if open_count == 0 else 1


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    sys.exit(main(args[0], quiet="--quiet" in sys.argv))
