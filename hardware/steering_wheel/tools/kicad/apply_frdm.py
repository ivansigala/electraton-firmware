"""Apply the FRDM-RW612 transplant planned by tools/frdm_plan.py (KiCad's Python).

    /usr/bin/python3 tools/kicad/apply_frdm.py IN.kicad_pcb build/frdm_plan.json OUT.kicad_pcb

Inside the plan's box (mm from U201):
  1. the existing copper is removed, and in a moat (MOAT mm) around the box the signal and power
     copper too (tracks are cut at the edge); ground vias and the RF chain outside the box stay;
  2. the decoupling parts get the FRDM 0201 land pattern (lib/steering_wheel.pretty) and every
     paired part moves to its FRDM position, side and rotation (rotation = the one of four
     that puts each pad on the FRDM pad of the same net);
  3. FRDM vias come in as 0.4 / 0.2 mm (FRDM: 0.406 / 0.254; the smaller drill keeps JLC's
     0.2 mm hole-to-track), FRDM tracks at their own width, pours as zones;
  4. ground vias of the old layout that sit within 0.25 mm of imported copper are removed.
Vias and F.Cu tracks are locked (they are the proven fan-out); B.Cu tracks are not.
"""
import collections
import json
import sys

import pcbnew

MM = 1e6
LAYER = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu, "In2.Cu": pcbnew.In2_Cu}
VIA = (0.4, 0.2)
MOAT = 6.0              # mm around the box cleared of signal / power copper for the link routing. 2 mm was
                        # (and 4.5 mm left ten nets without a way round) not enough: a third of the nets leave the FRDM block on another side than the
                        # one our floorplan needs, and the links have to cross each other there


def keep_rf(net):
    return net.startswith("/rf/") and "RF_CTL" not in net


def I(v):
    return int(round(v * MM))


def clip_out(a, b, box):
    """parts of segment a-b OUTSIDE the axis-aligned box: list of (p, q) in mm"""
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]), (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return [(a, b)]
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
    if t0 >= t1:
        return [(a, b)]
    out = []
    P = lambda t: (a[0] + t * dx, a[1] + t * dy)        # noqa: E731
    if t0 > 1e-9:
        out.append((a, P(t0)))
    if t1 < 1 - 1e-9:
        out.append((P(t1), b))
    return out


def main(src, plan_json, dst):
    plan = json.load(open(plan_json))
    box = plan["box"]
    # library copies first (after board edits SWIG loses the FOOTPRINT type on FootprintLoad)
    b = pcbnew.LoadBoard(src)
    c = b.FindFootprintByReference("U201").GetPosition()
    cx, cy = c.x / MM, c.y / MM
    swaps = {}
    for ref in plan["place"]:
        fp = b.FindFootprintByReference(ref)
        name = str(fp.GetFPID().GetLibItemName())
        new = {"C_0201_0603Metric": "C_0201_FRDM", "L_0201_0603Metric": "L_0201_FRDM",
               "L_Sunlord_WPN252012": "L_Sunlord_WPN252012",       # refreshed: its courtyard changed
               "R_0402_1005Metric": "R_0201_FRDM" if ref == "R202" else None}.get(name)
        if new:
            swaps[ref] = (new, pcbnew.FootprintLoad("lib/steering_wheel.pretty", new))
    kept = []                                   # removed items kept alive (SWIG ownership)

    def rel(p):
        return ((p.x / MM) - cx, (p.y / MM) - cy)

    def inbox(p, m=0.0):
        return box[0] - m <= p[0] <= box[2] + m and box[1] - m <= p[1] <= box[3] + m

    # ---------------------------------------------------------------- 1. rip
    # inside the box everything goes. In the moat around it (MOAT mm) the signal and power copper
    # goes too, so that the links between the FRDM exits and the rest of the board have room;
    # the RF chain north of the box and ground vias stay (ground vias that end up too close to
    # imported copper are removed in step 4).
    moat = [box[0] - MOAT, box[1] - MOAT, box[2] + MOAT, box[3] + MOAT]

    def inmoat(p):
        return moat[0] <= p[0] <= moat[2] and moat[1] <= p[1] <= moat[3]

    n_rm = n_cut = 0
    cut_ends = []
    moat_gnd = []
    local = set(plan.get("local_nets", []))
    for t in list(b.GetTracks()):
        net = t.GetNetname()
        if net in local:                                    # lives in the block only: all of it goes
            b.Remove(t); t.thisown = 0; kept.append(t); n_rm += 1
            continue
        stay = keep_rf(net) or net == "GND"                 # in the moat only
        if t.Type() == pcbnew.PCB_VIA_T:
            p = rel(t.GetPosition())
            if inbox(p) or (inmoat(p) and not stay):
                b.Remove(t); t.thisown = 0; kept.append(t); n_rm += 1
            elif inmoat(p):
                moat_gnd.append(t)
            continue
        a, e = rel(t.GetStart()), rel(t.GetEnd())
        region = box if stay else moat
        parts = clip_out(a, e, region)
        if len(parts) == 1 and parts[0] == (a, e):
            if stay and (inmoat(a) or inmoat(e)):
                moat_gnd.append(t)
            continue                                        # entirely outside
        if not parts:
            b.Remove(t); t.thisown = 0; kept.append(t); n_rm += 1
            continue
        n_cut += 1
        first = True
        for p, q in parts:
            seg = t if first else t.Duplicate()
            seg.SetStart(pcbnew.VECTOR2I(I(p[0] + cx), I(p[1] + cy)))
            seg.SetEnd(pcbnew.VECTOR2I(I(q[0] + cx), I(q[1] + cy)))
            if not first:
                b.Add(seg)
            first = False
            end = q if (region[0] - 1e-6 <= q[0] <= region[2] + 1e-6 and region[1] - 1e-6 <= q[1] <= region[3] + 1e-6) else p
            cut_ends.append(dict(net=net, layer=b.GetLayerName(t.GetLayer()), x=round(end[0], 4), y=round(end[1], 4)))
            if stay:
                moat_gnd.append(seg)
    print(f"rip: {n_rm} tracks and vias removed (box + {MOAT} mm moat), {n_cut} tracks cut at the edge")

    # ---------------------------------------------------------------- 2. parts
    for ref, (name, new) in swaps.items():
        old = b.FindFootprintByReference(ref)
        new.SetParent(b)
        new.SetFPID(pcbnew.LIB_ID("steering_wheel", name))
        new.SetPosition(old.GetPosition()); new.SetOrientation(old.GetOrientation())
        new.SetReference(old.GetReference()); new.SetValue(old.GetValue())
        for f in old.GetFields():
            nm = f.GetName()
            if nm not in ("Reference", "Value"):
                new.SetField(nm, f.GetText())
                nf = new.GetField(nm)
                nf.SetVisible(False); nf.SetLayer(pcbnew.F_Fab)
        new.Reference().SetVisible(name.endswith("_FRDM") is False)   # 0201 at 0.78 mm pitch: no room for silk
        new.SetAttributes(old.GetAttributes())            # DNP, exclude from BOM / position files
        new.SetDNP(old.IsDNP())
        new.SetPath(old.GetPath())
        nets = {str(p.GetNumber()): p.GetNet() for p in old.Pads() if p.GetNumber()}
        for p in new.Pads():
            p.SetNet(nets[str(p.GetNumber())])
        b.Remove(old); old.thisown = 0; kept.append(old)
        b.Add(new)
    for ref, (x, y) in plan.get("moves", {}).items():
        b.FindFootprintByReference(ref).SetPosition(pcbnew.VECTOR2I(I(x + cx), I(y + cy)))
        print(f"   {ref} moved out of the box to ({x}, {y})")
    for ref, (x, y, rot, side) in plan.get("fixed", {}).items():
        fp = b.FindFootprintByReference(ref)
        fp.SetPosition(pcbnew.VECTOR2I(I(x + cx), I(y + cy))); fp.SetOrientationDegrees(rot); fp.SetLocked(True)
        print(f"   {ref} placed by hand at ({x}, {y}) rot {rot}")
    worst = 0.0
    for ref, pl in plan["place"].items():
        fp = b.FindFootprintByReference(ref)
        pos = pcbnew.VECTOR2I(I(pl["x"] + cx), I(pl["y"] + cy))
        fp.SetPosition(pos)
        if (pl["side"] == "B") != fp.IsFlipped():
            fp.Flip(pos, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        best = None
        for rot in (0, 90, 180, 270):
            fp.SetOrientationDegrees(rot)
            cost = dmax = 0.0
            for p in fp.Pads():
                if not p.GetNumber():
                    continue
                q = rel(p.GetPosition())
                tg = [t for t in pl["targets"] if t[0] == p.GetNetname()]
                if tg:
                    dd = min(((q[0] - t[1]) ** 2 + (q[1] - t[2]) ** 2) ** 0.5 for t in tg)
                    cost += dd; dmax = max(dmax, dd)
            if best is None or cost < best[0] - 1e-6:
                best = (cost, rot, dmax)
        fp.SetOrientationDegrees(best[1])
        fp.SetLocked(True)
        worst = max(worst, best[2])
        if best[2] > 0.12:
            print(f"   {ref} <- {pl['frdm']}: pads up to {best[2]:.2f} mm from the FRDM pad centres (different land pattern)")
    print(f"parts: {len(swaps)} footprints changed to the FRDM 0201 pattern, {len(plan['place'])} placed "
          f"({sum(1 for p in plan['place'].values() if p['side'] == 'B')} on the bottom)")

    # ---------------------------------------------------------------- 3. copper
    def net(name):
        n = b.FindNet(name)
        assert n is not None, name
        return n

    added = []
    for v in plan["vias"]:
        via = pcbnew.PCB_VIA(b)
        via.SetViaType(pcbnew.VIATYPE_THROUGH)
        via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        via.SetPosition(pcbnew.VECTOR2I(I(v["x"] + cx), I(v["y"] + cy)))
        via.SetWidth(pcbnew.F_Cu, I(VIA[0])); via.SetDrill(I(VIA[1]))
        via.SetNet(net(v["net"])); via.SetLocked(True)
        via.SetIsFree(True)       # keeps its net: pcbnew re-nets a via that touches no pad from the copper under it
        b.Add(via); added.append(via)
    for t in plan["tracks"]:
        for a, e in zip(t["pts"], t["pts"][1:]):
            if abs(a[0] - e[0]) < 1e-6 and abs(a[1] - e[1]) < 1e-6:
                continue
            tr = pcbnew.PCB_TRACK(b)
            tr.SetStart(pcbnew.VECTOR2I(I(a[0] + cx), I(a[1] + cy)))
            tr.SetEnd(pcbnew.VECTOR2I(I(e[0] + cx), I(e[1] + cy)))
            tr.SetWidth(I(t["w"])); tr.SetLayer(LAYER[t["layer"]]); tr.SetNet(net(t["net"]))
            tr.SetLocked(t["layer"] == "F.Cu")
            b.Add(tr); added.append(tr)
    ref_zone = next(z for z in b.Zones() if z.GetNetname() == "GND" and z.GetFirstLayer() == pcbnew.F_Cu)
    for z in plan["zones"]:
        zn = pcbnew.ZONE(b)
        zn.SetLayer(LAYER[z["layer"]]); zn.SetNet(net(z["net"]))
        ol = zn.Outline(); ol.NewOutline()
        for x, y in z["pts"]:
            ol.Append(I(x + cx), I(y + cy))
        zn.SetAssignedPriority(z["prio"])
        # outer-layer pours are the FRDM's small power fills between 0.1 mm-rule copper; the In2
        # islands only meet vias and the +3V3 plane
        zn.SetLocalClearance(I(0.1))      # with 0.15 the VCORE island breaks into pieces between the via antipads
        zn.SetMinThickness(I(0.1)); zn.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        zn.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        zn.SetZoneName("FRDM %s" % z["net"])
        b.Add(zn)
    print(f"copper: {len(plan['vias'])} vias, {sum(1 for a in added if a.Type() != pcbnew.PCB_VIA_T)} track segments, {len(plan['zones'])} zones")

    # ---------------------------------------------------------------- 4a. import vs pads of other nets
    # (the FRDM's ground stubs for a part of another size, e.g. its 1612 crystal)
    pads = [p for fp in b.GetFootprints() if inmoat(rel(fp.GetPosition())) for p in fp.Pads() if p.GetNumber()]
    dropped = collections.Counter()
    for it in list(added):
        via = it.Type() == pcbnew.PCB_VIA_T
        for p in pads:
            if p.GetNetCode() == it.GetNetCode():
                continue
            lays = [l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l) and (via or it.GetLayer() == l)]
            if any(it.GetEffectiveShape(l).Collide(p.GetEffectiveShape(l), I(0.1) - 1) for l in lays):
                dropped[(it.GetNetname(), "via" if via else b.GetLayerName(it.GetLayer()),
                         "%s pad %s [%s]" % (p.GetParentFootprint().GetReference(), p.GetNumber(), p.GetNetname()))] += 1
                added.remove(it); b.Remove(it); it.thisown = 0; kept.append(it)
                break
    for k, n in sorted(dropped.items()):
        print("   not imported (would touch a pad of another net): %s %s x%d at %s" % (k[0], k[1], n, k[2]))
    # ---------------------------------------------------------------- 4. moat ground vs the import
    n_g = 0
    for it in added:
        via = it.Type() == pcbnew.PCB_VIA_T
        if not inmoat(rel(it.GetPosition())) or inbox(rel(it.GetPosition()), -1.0):
            continue
        sh = it.GetEffectiveShape(pcbnew.F_Cu if via else it.GetLayer())
        for o in list(moat_gnd):
            if o.GetNetCode() == it.GetNetCode():
                continue
            ovia = o.Type() == pcbnew.PCB_VIA_T
            if not via and not ovia and o.GetLayer() != it.GetLayer():
                continue
            lay = it.GetLayer() if not via else (o.GetLayer() if not ovia else pcbnew.F_Cu)
            if sh.Collide(o.GetEffectiveShape(lay), I(0.25)):
                moat_gnd.remove(o)
                b.Remove(o); o.thisown = 0; kept.append(o); n_g += 1
    print(f"   {n_g} existing ground / RF items next to the box removed (within 0.25 mm of imported copper)")
    json.dump(dict(cut_ends=cut_ends, exits=plan["exits"], moat=moat), open(dst.replace(".kicad_pcb", "_ends.json"), "w"))
    for z in b.Zones():
        z.UnFill()                    # a stale fill under new copper would re-net unconnected vias on the next load
    b.Save(dst)                       # zones are filled by tools/kicad/fill_zones.py on a fresh load
    print("saved", dst, "; user-track cut ends:", len(cut_ends), " FRDM exits:", len(plan["exits"]))


if __name__ == "__main__":
    import os
    main(*sys.argv[1:4])
    sys.stdout.flush()
    os._exit(0)
