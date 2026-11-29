#!/usr/bin/python3
"""Pre-manufacturing check of a KiCad board in one command (KiCad's own python3).

    /usr/bin/python3 tools/prefab_check.py BOARD.kicad_pcb [options]

Options
  --sch FILE        root schematic (default: BOARD with .kicad_sch; needed for ERC and netlist parity)
  --ref FILE        an earlier verified board: report every footprint/track/via/zone difference
  --bom FILE        bom csv with a "LCSC" column (as written by tools/bom.py): live JLC stock per line
  --stl DIR         assembly STL directory for tools/mech_check.py (if the project has it)
  --hmap FILE       height map .npy for tools/kicad/hmap_check.py (if the project has it)
  --limits FILE     json overriding the fab limits below
  --out DIR         report/exports directory (default: build/prefab)
  --skip a,b        skip steps by name (drc erc conn parity fab paste gerbers si mech hmap diff stock)

Steps, each PASS / WARN / FAIL (exit status 1 when any step FAILs):
  drc      kicad-cli DRC, zones refilled, every severity, with schematic parity (needs the
           .kicad_pro and the sheets beside the board; run from a project copy, not a bare .kicad_pcb)
  erc      kicad-cli ERC, every severity
  conn     KiCad connectivity after a zone fill: open connections and GetUnconnectedCount
  parity   board pad nets vs the schematic netlist (kicad-cli sch export netlist), pad by pad
  fab      fab limits not covered by DRC rules: min track, min drill, annular ring, aspect ratio,
           hole wall to foreign copper; copper to board edge via the project's DRC rule
  paste    every SMD pad has a mask opening and paste (own paste layer or a paste-only pad on it);
           pads of refs in NO_PASTE_PREFIXES are exempt
  gerbers  export Gerbers + Excellon to OUT/gerbers, count draws per copper layer, list drills
  si       project hook tools/kicad/si_audit.py (tracks on plane layers must be 0)
  mech     project hook tools/mech_check.py --stl DIR
  hmap     project hook tools/kicad/hmap_check.py HMAP
  diff     footprints moved/changed and copper added/removed vs --ref
  stock    JLC assembly stock/price per BOM line (network)

The limits default to JLCPCB multilayer (6-8 layer) capability. Override with --limits:
  {"min_track": 0.09, "min_drill": 0.15, "min_ring": 0.05, "max_aspect": 8.0,
   "via_hole_to_copper": 0.2, "pth_hole_to_copper": 0.28, "copper_to_edge": 0.2, "thickness": 1.6}
"""
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import pcbnew

# JLCPCB multilayer capability page (2026): track/space 0.09, via hole 0.15 (0.2 at 8:1 on 1.6 mm),
# via ring 0.05 (0.075 preferred), via hole to track 0.2, PTH hole to track 0.28, copper to edge 0.2
LIMITS = {"min_track": 0.09, "min_drill": 0.15, "min_ring": 0.05, "max_aspect": 8.0,
          "via_hole_to_copper": 0.20, "pth_hole_to_copper": 0.28, "copper_to_edge": 0.20, "thickness": None}
NO_PASTE_PREFIXES = ("TP", "H", "FID")
GERBER_LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
MM = 1e6

results = []


def width(t):
    """Track/via width; KiCad 10 vias want a layer (padstack per layer)."""
    if t.GetClass() == "PCB_VIA":
        try:
            return t.GetWidth(pcbnew.F_Cu)
        except TypeError:
            return t.GetWidth()
    return t.GetWidth()


def report(step, status, detail):
    results.append((step, status, detail))
    print(f"[{status:4}] {step:8} {detail}")


def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


# ----------------------------------------------------------------------------- kicad-cli steps
def step_drc(board, out):
    js = os.path.join(out, "drc.json")
    run(["kicad-cli", "pcb", "drc", "--schematic-parity", "--severity-all", "--refill-zones",
         "--units", "mm", "--format", "json", "-o", js, board], cwd=os.path.dirname(board) or ".")
    if not os.path.exists(js):
        return report("drc", "FAIL", "kicad-cli produced no report")
    d = json.load(open(js))
    v = d["violations"]
    err = [x for x in v if x["severity"] == "error"]
    warn = [x for x in v if x["severity"] != "error"]
    unc = d["unconnected_items"]
    par = d.get("schematic_parity", [])
    for x in (err + unc + par + warn)[:25]:
        print(f"         {x['severity']:7} {x['type']:28} {x['description'][:100]}")
    status = "FAIL" if err or unc or par else ("WARN" if warn else "PASS")
    report("drc", status, f"{len(err)} errors, {len(warn)} warnings, {len(unc)} unconnected, {len(par)} parity")


def step_erc(sch, out):
    if not os.path.exists(sch):
        return report("erc", "WARN", f"no schematic at {sch}")
    js = os.path.join(out, "erc.json")
    run(["kicad-cli", "sch", "erc", "--severity-all", "--format", "json", "-o", js, sch])
    if not os.path.exists(js):
        return report("erc", "FAIL", "kicad-cli produced no report")
    d = json.load(open(js))
    v = [x for s in d.get("sheets", []) for x in s.get("violations", [])]
    err = [x for x in v if x["severity"] == "error"]
    for x in v[:15]:
        print(f"         {x['severity']:7} {x['type']:28} {x['description'][:100]}")
    report("erc", "FAIL" if err else ("WARN" if v else "PASS"), f"{len(err)} errors, {len(v) - len(err)} warnings")


# ----------------------------------------------------------------------------- pcbnew steps
def load(board):
    b = pcbnew.LoadBoard(board)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    return b


def step_conn(b):
    conn = b.GetConnectivity()
    nets = {}
    for fp in b.Footprints():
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
            # one-argument overload only: the two-argument form raises TypeError from Python
            reach = {i.m_Uuid.AsString() for i in conn.GetConnectedItems(pad)} | {pid}
            seen |= {p.m_Uuid.AsString() for p in pads if p.m_Uuid.AsString() in reach}
        if groups > 1:
            open_count += groups - 1
            print(f"         {name}: {groups} islands, pads {[p.GetParentFootprint().GetReference() + '.' + p.GetNumber() for p in pads][:8]}")
    unc = b.GetConnectivity().GetUnconnectedCount(True)
    report("conn", "FAIL" if open_count or unc else "PASS", f"{open_count} open connections, GetUnconnectedCount {unc}")


def step_parity(b, sch, out):
    if not os.path.exists(sch):
        return report("parity", "WARN", f"no schematic at {sch}")
    xml = os.path.join(out, "netlist.xml")
    run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", xml, sch])
    if not os.path.exists(xml):
        return report("parity", "FAIL", "netlist export failed")
    root = ET.parse(xml).getroot()
    sch_nets = {}
    for net in root.iter("net"):
        for node in net.findall("node"):
            sch_nets[(node.get("ref"), node.get("pin"))] = net.get("name")
    board_nets = {}
    for fp in b.Footprints():
        for pad in fp.Pads():
            if pad.GetNumber():
                board_nets[(fp.GetReference(), pad.GetNumber())] = pad.GetNetname()
    def norm(n):
        n = n.replace("{slash}", "/")
        return "unconnected" if n.startswith("unconnected-") else n
    bad = []
    for key, net in sch_nets.items():
        bn = board_nets.get(key)
        if bn is None:
            bad.append(f"{key} missing on board")
        elif norm(bn) != norm(net) and not (bn == "" and net.startswith("unconnected-")):
            bad.append(f"{key}: board {bn!r} vs schematic {net!r}")
    extra = [k for k, n in board_nets.items() if n and k not in sch_nets]
    for x in (bad + [f"{k} on board only (net {board_nets[k]})" for k in extra])[:15]:
        print(f"         {x}")
    report("parity", "FAIL" if bad or extra else "PASS",
           f"{len(set(sch_nets.values()))} schematic nets / {len(sch_nets)} pins checked, {len(bad)} mismatches, {len(extra)} board-only connected pads")


def _dist_pt_seg(p, a, bb):
    dx, dy = bb.x - a.x, bb.y - a.y
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0.0, min(1.0, ((p.x - a.x) * dx + (p.y - a.y) * dy) / L))
    return math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))


def _project_rules(b):
    """the board's design rules from <board>.kicad_pro (KiCad keeps them there, not in the board)"""
    pro = os.path.splitext(b.GetFileName())[0] + ".kicad_pro"
    try:
        with open(pro) as f:
            return json.load(f)["board"]["design_settings"]["rules"]
    except (OSError, KeyError, ValueError):
        return {}


def _pad_dist(pad, pos):
    """Distance from a point to the pad's copper outline (0 inside)."""
    layer = pcbnew.F_Cu if pad.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
    try:
        return pad.GetEffectiveShape(layer).GetClearance(pcbnew.SHAPE_CIRCLE(pos, 0))
    except Exception:
        bb = pad.GetBoundingBox()
        dx = max(bb.GetLeft() - pos.x, 0, pos.x - bb.GetRight())
        dy = max(bb.GetTop() - pos.y, 0, pos.y - bb.GetBottom())
        return math.hypot(dx, dy)


def step_fab(b, limits):
    L = dict(LIMITS, **limits)
    thick = L["thickness"] or b.GetDesignSettings().GetBoardThickness() / MM
    tracks = [t for t in b.GetTracks() if t.GetClass() in ("PCB_TRACK", "PCB_ARC") and t.GetLength() > 0]
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    pths = [p for fp in b.Footprints() for p in fp.Pads() if p.GetDrillSize().x > 0]
    issues = []
    min_track = min((t.GetWidth() for t in tracks), default=0) / MM
    if min_track < L["min_track"]:
        issues.append(f"min track {min_track:.3f} < {L['min_track']}")
    drills = [v.GetDrillValue() for v in vias] + [p.GetDrillSize().x for p in pths if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    min_drill = min(drills, default=0) / MM
    if min_drill and min_drill < L["min_drill"]:
        issues.append(f"min drill {min_drill:.3f} < {L['min_drill']}")
    rings = [(width(v) - v.GetDrillValue()) / 2 / MM for v in vias]
    rings += [(min(p.GetSize().x, p.GetSize().y) - p.GetDrillSize().x) / 2 / MM for p in pths if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    min_ring = min(rings, default=1)
    if min_ring < L["min_ring"]:
        issues.append(f"min annular ring {min_ring:.3f} < {L['min_ring']}")
    aspect = thick / min_drill if min_drill else 0
    if aspect > L["max_aspect"]:
        issues.append(f"aspect ratio {aspect:.1f}:1 > {L['max_aspect']}:1 (thickness {thick} mm, drill {min_drill})")
    # hole wall to foreign copper (tracks and pads of other nets, any layer), bounding-box prefiltered
    holes = [(v.GetPosition(), v.GetDrillValue() / 2, v.GetNetCode(), "via", L["via_hole_to_copper"]) for v in vias]
    holes += [(p.GetPosition(), p.GetDrillSize().x / 2, p.GetNetCode(), p.GetParentFootprint().GetReference() + "." + p.GetNumber(), L["pth_hole_to_copper"]) for p in pths]
    pads = [(p, p.GetBoundingBox()) for fp in b.Footprints() for p in fp.Pads()
            if p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu)]   # paste-only windows are not copper
    worst = (1e9, "")
    offenders = []
    R = int((max(L["via_hole_to_copper"], L["pth_hole_to_copper"]) + 0.5) * MM)
    for pos, r, net, name, lim in holes:
        box = pcbnew.BOX2I(pcbnew.VECTOR2I(pos.x - R, pos.y - R), pcbnew.VECTOR2I(2 * R, 2 * R))
        for t in tracks:
            if t.GetNetCode() == net or not box.Intersects(t.GetBoundingBox()):
                continue
            d = (_dist_pt_seg(pos, t.GetStart(), t.GetEnd()) - t.GetWidth() / 2) / MM - r / MM
            if d < lim - 1e-3:
                offenders.append((d, f"{name} hole at ({pos.x / MM:.3f},{pos.y / MM:.3f}) to track {t.GetNetname()} on {b.GetLayerName(t.GetLayer())}: {d:.3f} < {lim}"))
            if d < worst[0]:
                worst = (d, f"{name} hole to track {t.GetNetname()}")
        for p, bb in pads:
            if p.GetNetCode() == net or not box.Intersects(bb):
                continue
            d = _pad_dist(p, pos) / MM - r / MM
            if d < lim - 1e-3:
                offenders.append((d, f"{name} hole at ({pos.x / MM:.3f},{pos.y / MM:.3f}) to pad {p.GetParentFootprint().GetReference()}.{p.GetNumber()}: {d:.3f} < {lim}"))
            if d < worst[0]:
                worst = (d, f"{name} hole to pad {p.GetParentFootprint().GetReference()}.{p.GetNumber()}")
    if offenders:
        offenders.sort()
        issues.append(f"hole wall to foreign copper: {len(offenders)} below limit, worst {offenders[0][0]:.3f} ({offenders[0][1]})")
        for d, txt in offenders[:15]:
            print(f"         {txt}")
    # copper to edge: proven by DRC when the project's edge-clearance rule is at least the limit
    # (own outline geometry is unreliable: GetBoardPolygonOutlines can emit stray points on arcs)
    rules = _project_rules(b)
    edge_rule = rules.get("min_copper_edge_clearance")
    if edge_rule is None:
        issues.append("no min_copper_edge_clearance rule in the project file")
    elif edge_rule < L["copper_to_edge"]:
        issues.append(f"project edge clearance rule {edge_rule} < {L['copper_to_edge']}: DRC does not prove the edge gap")
    hole_rule = rules.get("min_hole_clearance")
    if hole_rule is not None and hole_rule < L["via_hole_to_copper"]:
        print(f"         note: project hole clearance rule {hole_rule} < {L['via_hole_to_copper']}, DRC alone would not catch the hole gaps above")
    emin = (edge_rule if edge_rule is not None else float("nan"), "DRC rule")
    for i in issues:
        print(f"         {i}")
    detail = (f"min track {min_track:.3f}, min drill {min_drill:.2f}, min ring {min_ring:.3f}, aspect {aspect:.1f}:1, "
              f"hole-to-copper {worst[0]:.3f} ({len(offenders)} below limit), edge rule {emin[0]}")
    report("fab", "FAIL" if issues else "PASS", detail)


def step_paste(b):
    front, back = (pcbnew.F_Cu, pcbnew.F_Mask, pcbnew.F_Paste), (pcbnew.B_Cu, pcbnew.B_Mask, pcbnew.B_Paste)
    paste_only = []   # pads with paste but no copper (0201 / exposed-pad windows)
    smd = []
    for fp in b.Footprints():
        for p in fp.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            for cu, mask, paste in (front, back):
                if p.IsOnLayer(cu):
                    smd.append((fp.GetReference(), p, mask, paste))
                elif p.IsOnLayer(paste) and not p.IsOnLayer(cu):
                    paste_only.append((paste, p.GetBoundingBox()))
    no_mask, no_paste = [], []
    for ref, p, mask, paste in smd:
        if not p.IsOnLayer(mask):
            no_mask.append(f"{ref}.{p.GetNumber()}")
        if not p.IsOnLayer(paste):
            if ref.startswith(NO_PASTE_PREFIXES):
                continue
            bb = p.GetBoundingBox()
            if not any(pl == paste and pb.Intersects(bb) for pl, pb in paste_only):
                no_paste.append(f"{ref}.{p.GetNumber()}")
    for x in no_mask[:10]:
        print(f"         no mask opening: {x}")
    for x in no_paste[:10]:
        print(f"         no paste: {x}")
    report("paste", "FAIL" if no_mask else ("WARN" if no_paste else "PASS"),
           f"{len(smd)} SMD pads, {len(no_mask)} without mask, {len(no_paste)} without paste (exempt prefixes {NO_PASTE_PREFIXES}), {len(paste_only)} paste-only pads")


def step_gerbers(board, out):
    gdir = os.path.join(out, "gerbers")
    os.makedirs(gdir, exist_ok=True)
    for f in os.listdir(gdir):
        os.remove(os.path.join(gdir, f))
    run(["kicad-cli", "pcb", "export", "gerbers", "-l", GERBER_LAYERS, "--no-x2", "--no-netlist",
         "--subtract-soldermask", "-o", gdir + "/", board])
    run(["kicad-cli", "pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
         "--excellon-zeros-format", "decimal", "--excellon-separate-th", "--drill-origin", "absolute",
         "--generate-map", "--map-format", "gerberx2", "-o", gdir + "/", board])
    files = sorted(os.listdir(gdir))
    copper = [f for f in files if f.endswith((".gtl", ".gbl")) or f[-3:-1] == ".g" and f[-1].isdigit()]
    empty = []
    counts = {}
    for f in copper:
        n = sum(1 for line in open(os.path.join(gdir, f), errors="ignore") if line.rstrip().endswith(("D01*", "D03*")))
        counts[f] = n
        if n == 0:
            empty.append(f)
    drills = {}
    for f in files:
        if f.endswith(".drl"):
            drills[f] = [line.strip()[1:] for line in open(os.path.join(gdir, f)) if line.startswith("T") and "C" in line and line[1].isdigit()]
    print("         " + ", ".join(f"{k}:{v}" for k, v in counts.items()))
    print("         drills " + "; ".join(f"{k}: {' '.join(v)}" for k, v in drills.items()))
    report("gerbers", "FAIL" if empty or not copper else "PASS", f"{len(files)} files in {gdir}, {len(copper)} copper layers, empty: {empty or 'none'}")


def step_diff(b, ref):
    if not os.path.exists(ref):
        return report("diff", "WARN", f"reference board {ref} not found")
    old = pcbnew.LoadBoard(ref)

    def fps(x):
        return {f.GetReference(): (f.GetFPIDAsString(), f.GetPosition().x, f.GetPosition().y, round(f.GetOrientationDegrees(), 2), f.GetLayerName(), f.GetValue()) for f in x.GetFootprints()}

    def copper(x):
        return {(t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, width(t), t.GetLayer(), t.GetNetname()) for t in x.GetTracks()}
    a, c = fps(old), fps(b)
    changed = [r for r in sorted(set(a) | set(c)) if a.get(r) != c.get(r)]
    for r in changed[:20]:
        o, n = a.get(r), c.get(r)
        what = "added" if o is None else "removed" if n is None else ("footprint " if o[0] != n[0] else "") + (f"moved ({o[1] / MM:.2f},{o[2] / MM:.2f}) rot {o[3]} -> ({n[1] / MM:.2f},{n[2] / MM:.2f}) rot {n[3]}" if o and n and o[1:5] != n[1:5] else "value/field change")
        print(f"         {r}: {what}")
    ta, tc = copper(old), copper(b)
    rem, add = ta - tc, tc - ta
    nets_touched = sorted({t[7] for t in rem | add})
    print(f"         copper removed {len(rem)}, added {len(add)}; nets touched: {nets_touched[:12]}")
    report("diff", "WARN" if changed or rem or add else "PASS",
           f"{len(changed)} footprints changed, {len(rem)} copper items removed, {len(add)} added, zones {len(old.Zones())} -> {len(b.Zones())}, nets {old.GetNetCount()} -> {b.GetNetCount()}")


def step_hook(name, cmd, pass_text=None, fail_text=None):
    if not os.path.exists(cmd[1]):
        return report(name, "WARN", f"hook {cmd[1]} not present")
    rc, out, err = run(cmd)
    tail = [line for line in out.strip().splitlines() if line.strip()][-6:]
    for line in tail:
        print(f"         {line[:110]}")
    ok = rc == 0 and (pass_text is None or pass_text in out) and not (fail_text and fail_text in out)
    report(name, "PASS" if ok else "FAIL", f"exit {rc}" + (f"; {err.strip().splitlines()[-1][:80]}" if rc and err.strip() else ""))


def step_stock(bom):
    import time
    import urllib.request
    if not os.path.exists(bom):
        return report("stock", "WARN", f"bom {bom} not found")
    url = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2"
    rows = [r for r in csv.DictReader(open(bom)) if r.get("LCSC", "").strip() and not r.get("DNP", "").strip()]
    short, missing = [], []
    for r in rows:
        code = r["LCSC"].strip()
        qty = len(r["References"].split())
        body = {"currentPage": 1, "pageSize": 10, "keyword": code, "firstSortName": "", "secondSortName": "",
                "searchSource": "search", "componentAttributes": [], "componentBrand": "", "componentLibraryType": "",
                "componentSpecification": "", "stockFlag": False, "stockSort": False, "preferredComponentFlag": False}
        req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        try:
            d = json.load(urllib.request.urlopen(req, timeout=30))
            hit = next((i for i in d["data"]["componentPageInfo"]["list"] if i["componentCode"] == code), None)
        except Exception:
            hit = None
        if hit is None:
            missing.append(code)
        elif hit["stockCount"] < 5 * qty:
            short.append(f"{code} {r['References'][:20]} stock {hit['stockCount']} (need {qty}/board)")
        time.sleep(0.3)
    for x in (short + [f"{c} not found" for c in missing])[:15]:
        print(f"         {x}")
    report("stock", "WARN" if short or missing else "PASS", f"{len(rows)} coded lines, {len(short)} low stock, {len(missing)} not found at JLC")


# ----------------------------------------------------------------------------- main
def main(argv):
    args = {"--sch": None, "--ref": None, "--bom": None, "--stl": None, "--hmap": None, "--limits": None, "--out": None, "--skip": ""}
    pos = []
    i = 0
    while i < len(argv):
        if argv[i] in args:
            args[argv[i]] = argv[i + 1]
            i += 2
        else:
            pos.append(argv[i])
            i += 1
    if not pos:
        sys.exit(__doc__)
    board = os.path.abspath(pos[0])
    proj = os.path.dirname(board)
    sch = args["--sch"] or board[:-len(".kicad_pcb")] + ".kicad_sch"
    out = args["--out"] or os.path.join(proj, "build", "prefab")
    os.makedirs(out, exist_ok=True)
    skip = set(args["--skip"].split(",")) if args["--skip"] else set()
    limits = json.load(open(args["--limits"])) if args["--limits"] else {}
    tools = os.path.join(proj, "tools")

    print(f"prefab_check: {board}")
    if "drc" not in skip:
        step_drc(board, out)
    if "erc" not in skip:
        step_erc(sch, out)
    b = load(board)
    if "conn" not in skip:
        step_conn(b)
    if "parity" not in skip:
        step_parity(b, sch, out)
    if "fab" not in skip:
        step_fab(b, limits)
    if "paste" not in skip:
        step_paste(b)
    if "gerbers" not in skip:
        step_gerbers(board, out)
    if "si" not in skip:
        step_hook("si", [sys.executable, os.path.join(tools, "kicad", "si_audit.py"), board], pass_text="tracks on plane layers: 0")
    if "mech" not in skip and args["--stl"]:
        step_hook("mech", [sys.executable, os.path.join(tools, "mech_check.py"), board, "--stl", args["--stl"]], pass_text="no height interference")
    if "hmap" not in skip and args["--hmap"]:
        step_hook("hmap", [sys.executable, os.path.join(tools, "kicad", "hmap_check.py"), board, args["--hmap"]], pass_text="OK:")
    if "diff" not in skip and args["--ref"]:
        step_diff(b, args["--ref"])
    if "stock" not in skip and args["--bom"]:
        step_stock(args["--bom"])

    fails = [r for r in results if r[1] == "FAIL"]
    warns = [r for r in results if r[1] == "WARN"]
    with open(os.path.join(out, "prefab_report.md"), "w") as fh:
        fh.write(f"# Pre-fab check: {os.path.basename(board)}\n\n| step | status | detail |\n|---|---|---|\n")
        for s, st, d in results:
            fh.write(f"| {s} | {st} | {d} |\n")
    print(f"\n{'FAIL' if fails else 'OK'}: {len(results)} steps, {len(fails)} failed, {len(warns)} warnings; report {out}/prefab_report.md")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
