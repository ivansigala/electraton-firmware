"""Clear the cosmetic DRC warnings of a finished board IN PLACE, without touching the routing.
KiCad's own Python:

    /usr/bin/python3 tools/kicad/fix_warnings.py steering_wheel.kicad_pcb [--center-vias]

1. J101 (USB-C) is replaced by the project-library copy lib/steering_wheel.pretty, whose
   three housing-outline silk lines no longer cross the bottom board edge (the schematic
   assigns the same project footprint, so parity holds and the library copy matches).
2. J401 and U102 are replaced by the installed KiCad library footprints (what "Update
   Footprint from Library" does). All three keep position, rotation, reference, value, every
   extra field, lock state and every pad's net -- the pad geometry is identical, no copper moves.
3. --center-vias: a track end that lies on a via but not at its centre is moved to the centre
   (the "track endpoint not centered on via" check), only where the move keeps clearance.
Then run tools/kicad/sync_fields.py for the symbol fields and kicad-cli DRC.
"""
import sys

import pcbnew

LIBDIR = "/usr/share/kicad/footprints"
PROJLIB = "lib"      # project footprint libraries: <PROJLIB>/<nickname>.pretty
# ref: (nickname, footprint name).  "steering_wheel" is the project library (fp-lib-table).
UPDATE = {"J401": ("Connector_Coaxial", "U.FL_Hirose_U.FL-R-SMT-1_Vertical"),
          "U102": ("Package_DFN_QFN", "VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm"),
          "J101": ("steering_wheel", "USB_C_Receptacle_HRO_TYPE-C-31-M-12")}
CLEARANCE = 0.10     # mm, floor; the real check uses each item's own (net-class) clearance via GetOwnClearance


def libpath(nick):
    return f"{PROJLIB}/{nick}.pretty" if nick == "steering_wheel" else f"{LIBDIR}/{nick}.pretty"
SILK_INSET = 0.4   # mm inside the board edge
KEEP = []          # removed items kept alive (SWIG ownership, see prune_dangling.py)


def edge_y_at(b, x):
    """lowest board-edge y under x (mm): the bottom bump arc or lines"""
    best = None
    for d in b.GetDrawings():
        if d.GetLayerName() != "Edge.Cuts":
            continue
        bb = d.GetBoundingBox()
        if bb.GetLeft() / 1e6 <= x <= bb.GetRight() / 1e6 and bb.GetBottom() / 1e6 > 100:
            if d.ShowShape() == "Arc":
                c = d.GetCenter(); r = d.GetRadius() / 1e6
                dx = x - c.x / 1e6
                y = c.y / 1e6 + (r * r - dx * dx) ** 0.5
            else:
                y = bb.GetBottom() / 1e6
            best = y if best is None else max(best, y)
    return best


def trim_usb_silk(b):
    fp = b.FindFootprintByReference("J101")
    n = 0
    for g in list(fp.GraphicalItems()):
        if g.GetLayer() != pcbnew.F_SilkS or not hasattr(g, "GetStart"):
            continue
        s, e = g.GetStart(), g.GetEnd()
        ys, ye = s.y / 1e6, e.y / 1e6
        if abs(ys - ye) < 0.01 and ys > 104.5:          # back line beyond the edge
            fp.Remove(g); g.thisown = 0; KEEP.append(g); n += 1
        elif abs(s.x - e.x) < 1000 and max(ys, ye) > 104.5:   # side line crossing the edge
            lim = edge_y_at(b, s.x / 1e6) - SILK_INSET
            if ys > ye:
                g.SetStart(pcbnew.VECTOR2I(s.x, int(lim * 1e6)))
            else:
                g.SetEnd(pcbnew.VECTOR2I(e.x, int(lim * 1e6)))
            n += 1
    print(f"J101 silk: {n} lines trimmed/removed")


def update_from_lib(b, ref, new, nick):
    old = b.FindFootprintByReference(ref)
    new.SetParent(b); new.SetFPID(pcbnew.LIB_ID(nick, str(old.GetFPID().GetLibItemName())))
    new.SetPosition(old.GetPosition()); new.SetOrientation(old.GetOrientation())
    if old.IsFlipped():
        new.Flip(old.GetPosition(), False)
    new.SetReference(old.GetReference()); new.SetValue(old.GetValue())
    for f in old.GetFields():
        nm = f.GetName()
        if nm not in ("Reference", "Value"):
            new.SetField(nm, f.GetText())
        nf = new.GetField(nm)
        nf.SetPosition(f.GetPosition()); nf.SetTextAngle(f.GetTextAngle()); nf.SetLayer(f.GetLayer())
        nf.SetVisible(f.IsVisible()); nf.SetAttributes(f.GetAttributes())
    new.SetLocked(old.IsLocked()); new.SetPath(old.GetPath())
    oldpads = {}
    for p in old.Pads():
        oldpads.setdefault(str(p.GetNumber()), []).append(p)
    moved = 0
    for p in new.Pads():
        cand = oldpads.get(str(p.GetNumber()), [])
        if cand:
            src = min(cand, key=lambda q: (q.GetPosition() - p.GetPosition()).EuclideanNorm())
            p.SetNet(src.GetNet())
            moved += (src.GetPosition() - p.GetPosition()).EuclideanNorm() > 1000
    b.Remove(old); b.Add(new)
    print(f"{ref}: replaced by library copy, {len(list(new.Pads()))} pads, nets kept, pads moved > 1 um: {moved}")


def seg_pt(ax, ay, bx, by, px, py):
    vx, vy = bx - ax, by - ay
    L = vx * vx + vy * vy
    u = 0 if L == 0 else max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / L))
    return ((px - ax - u * vx) ** 2 + (py - ay - u * vy) ** 2) ** 0.5


def seg_box(a, b, box, mm):
    """distance (mm) from segment ab to an axis-aligned bounding box (pad bbox: conservative)"""
    x0, y0 = box.GetLeft() * mm, box.GetTop() * mm
    x1, y1 = box.GetRight() * mm, box.GetBottom() * mm
    for px, py in (a, b):
        if x0 <= px <= x1 and y0 <= py <= y1:
            return 0.0
    edges = (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))
    return min(seg_seg(a, b, e0, e1) for e0, e1 in edges)


def seg_seg(a, b, c, d):
    return min(seg_pt(*a, *b, *c), seg_pt(*a, *b, *d), seg_pt(*c, *d, *a), seg_pt(*c, *d, *b))


def center_on_vias(b):
    """Move a track end that lies inside a same-net via's pad (but off centre) to the centre,
    only when the moved segment keeps CLEARANCE to every other-net track, via and pad on its
    layer, keeps its length > 0, and does not collapse onto another same-net track end."""
    tracks = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T]
    vias = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    pads = [p for fp in b.Footprints() for p in fp.Pads()]
    mm = 1e-6
    n = skipped = 0
    for t in tracks:
        for end in ("start", "end"):
            pt = t.GetStart() if end == "start" else t.GetEnd()
            other = t.GetEnd() if end == "start" else t.GetStart()
            for v in vias:
                if v.GetNetCode() != t.GetNetCode() or not v.IsOnLayer(t.GetLayer()):
                    continue
                d = (v.GetPosition() - pt).EuclideanNorm()
                if not (0 < d <= v.GetWidth(t.GetLayer()) / 2):
                    continue
                c = v.GetPosition()
                if (c - other).EuclideanNorm() < 1000:
                    skipped += 1
                    break                      # would become a zero-length track
                a = (c.x * mm, c.y * mm); bb = (other.x * mm, other.y * mm)
                hw = t.GetWidth() * mm / 2
                own = max(CLEARANCE, t.GetOwnClearance(t.GetLayer()) * mm)
                ok = True
                for u in tracks:
                    if u is t or u.GetNetCode() == t.GetNetCode() or u.GetLayer() != t.GetLayer():
                        continue
                    if abs(u.GetStart().x - c.x) > 3e6 and abs(u.GetEnd().x - c.x) > 3e6:
                        continue
                    if seg_seg(a, bb, (u.GetStart().x * mm, u.GetStart().y * mm), (u.GetEnd().x * mm, u.GetEnd().y * mm)) < hw + u.GetWidth() * mm / 2 + max(own, u.GetOwnClearance(u.GetLayer()) * mm):
                        ok = False; break
                if ok:
                    for w in vias:
                        if w.GetNetCode() == t.GetNetCode() or not w.IsOnLayer(t.GetLayer()) or abs(w.GetPosition().x - c.x) > 3e6:
                            continue
                        if seg_pt(*a, *bb, w.GetPosition().x * mm, w.GetPosition().y * mm) < hw + w.GetWidth(t.GetLayer()) * mm / 2 + max(own, w.GetOwnClearance(t.GetLayer()) * mm):
                            ok = False; break
                if ok:
                    for p in pads:
                        if p.GetNetCode() == t.GetNetCode() or not p.IsOnLayer(t.GetLayer()) or abs(p.GetPosition().x - c.x) > 3e6:
                            continue
                        if seg_box(a, bb, p.GetBoundingBox(), mm) < hw + max(own, p.GetOwnClearance(t.GetLayer()) * mm):
                            ok = False; break
                if ok:
                    if end == "start":
                        t.SetStart(c)
                    else:
                        t.SetEnd(c)
                    n += 1
                else:
                    skipped += 1
                break
    print(f"track ends centred on their via: {n} moved, {skipped} left alone (clearance or zero length)")


def main(path, center):
    b = pcbnew.LoadBoard(path)
    # load the library copies first: after board edits SWIG loses the FOOTPRINT type on FootprintLoad
    libfp = {ref: (pcbnew.FootprintLoad(libpath(nick), name), nick) for ref, (nick, name) in UPDATE.items()}
    for ref, (new, nick) in libfp.items():
        update_from_lib(b, ref, new, nick)
    if center:
        center_on_vias(b)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    print("unconnected after fixes:", b.GetConnectivity().GetUnconnectedCount(False))
    b.Save(path)
    print("saved", path)


if __name__ == "__main__":
    main(sys.argv[1], "--center-vias" in sys.argv)
