"""Prepare the transplanted board for the link routing (KiCad's Python).

    /usr/bin/python3 tools/kicad/prep_links.py IN.kicad_pcb build/frdm_plan.json FULL.kicad_pcb DSN.kicad_pcb

FULL  the board to import the session into: IN minus the old copper that no longer leads
      anywhere (islands of a signal net that contain no pad and lie outside the box: the far
      halves of tracks cut by the rip).
DSN   FULL for the Specctra export, without the F.Cu / B.Cu zones (Freerouting takes a pour
      outline for solid copper). Freerouting also believes any via inside a plane outline is
      connected; where an island's fill is cut off (the VCORE patch at ball D4) the board must
      already be joined by other means (tools/frdm_plan.py: a bridge on In2).
Existing tracks and vias are locked in the DSN copy (KiCad exports locked copper as
"(type fix)"), except the FRDM's B.Cu signal tracks inside the box (listed in DSN_rippable.json). tools/kicad/add_ses.py then adds the session's new
wires to FULL (KiCad's own session import would delete and re-create every track).
"""
import json
import sys

import pcbnew

MM = 1e6
PLANE_NETS = ("GND", "+3V3")
SUPPLY = ("GND", "+3V3", "+1V8", "VCORE", "/mcu_core/AVDD18_J15")
ZONE_NETS = {"GND": False, "+3V3": False, "+1V8": True, "VCORE": True}     # True: an island, not a full plane


def seg_key(t):
    a = (round(t.GetStart().x, -3), round(t.GetStart().y, -3))
    e = (round(t.GetEnd().x, -3), round(t.GetEnd().y, -3))
    return [t.GetLayer()] + list(min(a, e)) + list(max(a, e))


def main(src, plan_json, full, dsn):
    plan = json.load(open(plan_json))
    box = plan["box"]
    b = pcbnew.LoadBoard(src)
    c = b.FindFootprintByReference("U201").GetPosition()
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    conn = b.GetConnectivity()

    def inbox(p):
        x, y = (p.x - c.x) / MM, (p.y - c.y) / MM
        return box[0] - 0.01 <= x <= box[2] + 0.01 and box[1] - 0.01 <= y <= box[3] + 0.01

    key = lambda it: it.m_Uuid.AsString()      # noqa: E731
    seen, doomed = set(), []
    for t in list(b.GetTracks()):
        if key(t) in seen or t.GetNetname() in PLANE_NETS:
            continue
        cl, todo = [], [t]
        seen.add(key(t))
        while todo:
            x = todo.pop()
            cl.append(x)
            for y in conn.GetConnectedItems(x, 0):
                if y.Type() != pcbnew.PCB_ZONE_T and key(y) not in seen:
                    seen.add(key(y))
                    todo.append(y)
        if any(i.Type() == pcbnew.PCB_PAD_T for i in cl):
            continue
        if any(inbox(i.GetPosition()) or (i.Type() == pcbnew.PCB_TRACE_T and (inbox(i.GetStart()) or inbox(i.GetEnd()))) for i in cl):
            continue
        doomed.append(cl)
    n = 0
    for cl in doomed:
        print("   removed: %-28s %d items without a pad" % (cl[0].GetNetname(), len(cl)))
        for i in cl:
            b.Remove(i); i.thisown = 0
            n += 1
    keep = [i for cl in doomed for i in cl]
    # ---- what Freerouting gets to see of each net (tools/dsn_obstacles.py --scope): the copper and
    # pads inside the box and its moat, and of every island outside only the one track that ends
    # nearest the moat (the stub the link has to reach). The rest of the net, tees and all, becomes
    # obstacles, so the router's list of open connections is KiCad's.
    moat = json.load(open(src.replace(".kicad_pcb", "_ends.json")))["moat"]
    b.BuildConnectivity()
    conn = b.GetConnectivity()

    def inside(p, m=0.05):
        x, y = (p.x - c.x) / MM, (p.y - c.y) / MM
        return moat[0] + m < x < moat[2] - m and moat[1] + m < y < moat[3] - m

    def dist_to_moat(p):
        x, y = (p.x - c.x) / MM, (p.y - c.y) / MM
        dx = max(moat[0] - x, 0, x - moat[2]); dy = max(moat[1] - y, 0, y - moat[3])
        return (dx * dx + dy * dy) ** 0.5

    def wkey(t):
        a = (round(t.GetStart().x / 1000), round(-t.GetStart().y / 1000))
        e = (round(t.GetEnd().x / 1000), round(-t.GetEnd().y / 1000))
        return [b.GetLayerName(t.GetLayer())] + list(min(a, e)) + list(max(a, e))

    scope = {}
    seen = set()
    items = list(b.GetTracks()) + [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetCode() > 0]
    for it in items:
        if key(it) in seen:
            continue
        cl, todo = [], [it]
        seen.add(key(it))
        while todo:
            x = todo.pop()
            cl.append(x)
            for y in conn.GetConnectedItems(x, 0):
                if y.Type() != pcbnew.PCB_ZONE_T and key(y) not in seen:
                    seen.add(key(y))
                    todo.append(y)
        sc = scope.setdefault(it.GetNetname(), dict(pins=[], wires=[], vias=[], islands=0))
        sc["islands"] += 1
        tracks = [t for t in cl if t.Type() == pcbnew.PCB_TRACE_T]
        if it.GetNetname() in ZONE_NETS:
            # a net held together by a plane or an island: its main island (most pads) is complete by
            # KiCad's count, pours included, which the router cannot see. It keeps only the vias of
            # an island net (places a link may end on); cut-off groups are treated like any island.
            npads = sum(1 for i in cl if i.Type() == pcbnew.PCB_PAD_T)
            sc.setdefault("groups", []).append((npads, cl))
            continue
        local = any(inside(i.GetPosition()) for i in cl if i.Type() != pcbnew.PCB_TRACE_T) or \
            any(inside(t.GetStart()) or inside(t.GetEnd()) for t in tracks)
        if local:
            for i in cl:
                if i.Type() == pcbnew.PCB_PAD_T:
                    if inside(i.GetPosition(), -0.01):
                        sc["pins"].append("%s-%s" % (i.GetParentFootprint().GetReference(), i.GetNumber()))
                elif i.Type() == pcbnew.PCB_VIA_T:
                    if inside(i.GetPosition(), -0.01):
                        sc["vias"].append([round(i.GetPosition().x / 1000), round(-i.GetPosition().y / 1000)])
                elif inside(i.GetStart(), -0.01) and inside(i.GetEnd(), -0.01):
                    sc["wires"].append(wkey(i))
        elif tracks:
            t = min(tracks, key=lambda t: min(dist_to_moat(t.GetStart()), dist_to_moat(t.GetEnd())))
            sc["wires"].append(wkey(t))
    for name, sc in scope.items():
        groups = sorted(sc.pop("groups", []), key=lambda g: -g[0])
        for k, (npads, cl) in enumerate(groups):
            tracks = [t for t in cl if t.Type() == pcbnew.PCB_TRACE_T]
            if k == 0:
                if ZONE_NETS[name]:
                    sc["vias"] += [[round(i.GetPosition().x / 1000), round(-i.GetPosition().y / 1000)]
                                   for i in cl if i.Type() == pcbnew.PCB_VIA_T and inside(i.GetPosition(), -0.01)]
                continue
            local = any(inside(i.GetPosition()) for i in cl if i.Type() != pcbnew.PCB_TRACE_T)
            if local:
                for i in cl:
                    if i.Type() == pcbnew.PCB_PAD_T:
                        sc["pins"].append("%s-%s" % (i.GetParentFootprint().GetReference(), i.GetNumber()))
                    elif i.Type() == pcbnew.PCB_VIA_T:
                        sc["vias"].append([round(i.GetPosition().x / 1000), round(-i.GetPosition().y / 1000)])
                    else:
                        sc["wires"].append(wkey(i))
            elif tracks:
                t = min(tracks, key=lambda t: min(dist_to_moat(t.GetStart()), dist_to_moat(t.GetEnd())))
                sc["wires"].append(wkey(t))
    scope = {n: v for n, v in scope.items() if v["islands"] > 1}
    json.dump(scope, open(dsn.replace(".kicad_pcb", "_scope.json"), "w"))
    print(f"   scope for the router: {len(scope)} nets with more than one island, {sum(v['islands'] - 1 for v in scope.values())} links")
    for z in b.Zones():
        z.UnFill()
    b.Save(full)
    # KiCad exports locked copper as (type fix), the rest as (type route). Everything is fixed except
    # the FRDM's B.Cu signal tracks inside the box: its via sites and F.Cu fan-out are what makes the
    # BGA escape fit on two layers, but its bottom-layer tracks lead to where the FRDM's parts are,
    # and Freerouting may re-draw them from the vias towards ours.
    rippable = []
    rip_nets = set()
    for t in b.GetTracks():
        free = (t.Type() == pcbnew.PCB_TRACE_T and t.GetLayer() == pcbnew.B_Cu and t.GetNetname() not in SUPPLY
                and inbox(t.GetStart()) and inbox(t.GetEnd()))
        t.SetLocked(not free)
        if free:
            rippable.append(seg_key(t))
            rip_nets.add(t.GetNetname())
    json.dump(dict(keys=rippable, nets=sorted(rip_nets)), open(dsn.replace(".kicad_pcb", "_rippable.json"), "w"))
    print(f"   {len(rippable)} FRDM B.Cu signal segments left movable for the router")
    print(f"{full}: {n} leftover items removed")
    # ---- the DSN copy
    for z in list(b.Zones()):
        if z.GetIsRuleArea():
            continue
        if z.GetFirstLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
            b.Remove(z); z.thisown = 0; keep.append(z)
    b.Save(dsn)
    print(f"{dsn}: outer-layer zones removed")
    return keep


if __name__ == "__main__":
    import os
    main(*sys.argv[1:5])
    sys.stdout.flush()
    os._exit(0)
