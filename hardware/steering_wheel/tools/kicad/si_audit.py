"""Signal-integrity / organisation audit of a routed board (KiCad's own Python).

    /usr/bin/python3 tools/kicad/si_audit.py steering_wheel.kicad_pcb

Checks and prints:
  1. copper on the plane layers (In1 / In2): must be none, apart from the USB pair on In2
  2. the RF nets: layers used, total length, via count (must be F.Cu only, no vias)
  3. PWR_SW_G (the 100 k gate node): layers, length, and the closest approach of its copper
     to the switching nets BST_SW / BB_L1 / BB_L2 and to NEOPIXEL_DATA / NEO_DOUT / NEO_DIN
  4. USB pair: layers, lengths of D+ and D-, their difference
  5. I2C pairs and LCD SCK/MOSI: layers used
  6. decoupling: for every RW612 decap, distance from its +rail pad to the nearest U201 ball
     of the same net, and whether the cap's GND pad has a via within 1.5 mm
  7. via count by size, track count by layer
"""
import math
import sys
from collections import Counter, defaultdict

import pcbnew

# allowed on In2: the FRDM's USB pair (approved), and one VCORE bridge inside the VCORE island
PLANE_SIGNALS = {"USB_D_P", "USB_D_N", "VCORE"}
PLANES = {"In1.Cu", "In2.Cu"}      # 4-layer board: GND plane and +3V3 plane (with the +1V8 / VCORE islands)
SWITCH_NETS = ["/power/BST_SW", "/power/BB_L1", "/power/BB_L2"]
GATE_NET = "PWR_SW_G"
NEO_NETS = ["NEOPIXEL_DATA", "/hmi/NEO_DOUT", "/hmi/NEO_DIN"]


def mm(v):
    return v / 1e6


def seg_dist(ax, ay, bx, by, cx, cy, dx, dy):
    """distance between segments ab and cd (mm)"""
    def pt_seg(px, py, x1, y1, x2, y2):
        vx, vy = x2 - x1, y2 - y1
        L = vx * vx + vy * vy
        t = 0 if L == 0 else max(0, min(1, ((px - x1) * vx + (py - y1) * vy) / L))
        return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))
    return min(pt_seg(ax, ay, cx, cy, dx, dy), pt_seg(bx, by, cx, cy, dx, dy),
               pt_seg(cx, cy, ax, ay, bx, by), pt_seg(dx, dy, ax, ay, bx, by))


def main(path):
    b = pcbnew.LoadBoard(path)
    tracks = [t for t in b.Tracks() if t.GetClass() == "PCB_TRACK"]
    vias = [t for t in b.Tracks() if t.GetClass() == "PCB_VIA"]
    print(f"board: {len(tracks)} tracks, {len(vias)} vias, {len(b.Footprints())} footprints")
    # 1
    bad = [t for t in tracks if t.GetLayerName() in PLANES and t.GetNetname() not in PLANE_SIGNALS]
    allowed = [t for t in tracks if t.GetLayerName() in PLANES and t.GetNetname() in PLANE_SIGNALS]
    print(f"1. tracks on plane layers: {len(bad)}" + ("  <-- MUST FIX" if bad else "  OK")
          + (f"  (+ {len(allowed)} allowed segments on In2: the USB pair as on the FRDM-RW612, one VCORE island bridge)" if allowed else ""))
    for t in bad[:10]:
        print(f"     {t.GetNetname()} on {t.GetLayerName()} at ({mm(t.GetStart().x):.1f},{mm(t.GetStart().y):.1f})")
    # per-net info
    by_net = defaultdict(list)
    for t in tracks:
        by_net[t.GetNetname()].append(t)
    vias_by_net = defaultdict(list)
    for v in vias:
        vias_by_net[v.GetNetname()].append(v)

    def info(net):
        ts = by_net.get(net, [])
        layers = Counter(t.GetLayerName() for t in ts)
        length = sum(mm(t.GetLength()) for t in ts)
        return layers, length, len(vias_by_net.get(net, []))
    # 2
    print("2. RF nets (want: F.Cu only, 0 vias):")
    ok = True
    for net in sorted(n for n in by_net if n.startswith("/rf/") and "CTL" not in n):
        layers, length, nv = info(net)
        flag = "" if set(layers) <= {"F.Cu"} and nv == 0 else "  <-- CHECK"
        ok &= not flag
        print(f"     {net:20s} {dict(layers)} {length:5.1f} mm, {nv} vias{flag}")
    # 3
    layers, length, nv = info(GATE_NET)
    print(f"3. PWR_SW_G: layers {dict(layers)}, {length:.1f} mm, {nv} vias")
    for other in SWITCH_NETS + NEO_NETS:
        best = (1e9, None)
        for t in by_net.get(GATE_NET, []):
            for u in by_net.get(other, []):
                if t.GetLayerName() != u.GetLayerName():
                    continue
                d = seg_dist(mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y),
                             mm(u.GetStart().x), mm(u.GetStart().y), mm(u.GetEnd().x), mm(u.GetEnd().y))
                if d < best[0]:
                    best = (d, t.GetLayerName())
        if best[1]:
            print(f"     closest same-layer approach to {other:22s}: {best[0]:5.2f} mm on {best[1]}"
                  + ("  <-- CHECK" if best[0] < 0.5 else ""))
        else:
            print(f"     no same-layer copper near {other}")
    # 4
    lp, lenp, nvp = info("USB_D_P")
    ln, lenn, nvn = info("USB_D_N")
    print(f"4. USB: D+ {dict(lp)} {lenp:.1f} mm {nvp} vias | D- {dict(ln)} {lenn:.1f} mm {nvn} vias | "
          f"mismatch {abs(lenp - lenn):.2f} mm")
    # 5
    print("5. I2C / LCD bus layers:")
    for net in ["PM_SDA", "PM_SCL", "CTP_SDA", "CTP_SCL", "LCD_SCK", "LCD_MOSI",
                "/hmi/LCD_SCK_R", "/hmi/LCD_MOSI_R"]:
        layers, length, nv = info(net)
        print(f"     {net:16s} {dict(layers)} {length:5.1f} mm, {nv} vias")
    # 6
    u = b.FindFootprintByReference("U201")
    balls = defaultdict(list)
    for p in u.Pads():
        balls[p.GetNetname()].append((mm(p.GetPosition().x), mm(p.GetPosition().y)))
    via_pts = [(mm(v.GetPosition().x), mm(v.GetPosition().y), v.GetNetname()) for v in vias]
    print("6. RW612 decoupling (cap, rail, distance rail-pad -> nearest same-net ball, GND via within 1.5 mm):")
    rows = []
    for fp in b.Footprints():
        ref = fp.GetReference()
        if not (ref.startswith("C2") and len(ref) == 4):
            continue
        rail = gnd = None
        for p in fp.Pads():
            n = p.GetNetname()
            if n == "GND":
                gnd = (mm(p.GetPosition().x), mm(p.GetPosition().y))
            elif n in balls:
                rail = (n, mm(p.GetPosition().x), mm(p.GetPosition().y))
        if not rail or not gnd:
            continue
        d = min(math.hypot(rail[1] - x, rail[2] - y) for x, y in balls[rail[0]])
        gv = min((math.hypot(gnd[0] - x, gnd[1] - y) for x, y, n in via_pts if n == "GND"), default=99)
        rows.append((rail[0], d, ref, gv))
    far = [r for r in rows if r[1] > 6.0]
    for rail in sorted(set(r[0] for r in rows)):
        rs = [r for r in rows if r[0] == rail]
        print(f"     {rail:24s} {len(rs):2d} caps, ball distance min {min(r[1] for r in rs):.2f} / "
              f"median {sorted(r[1] for r in rs)[len(rs)//2]:.2f} / max {max(r[1] for r in rs):.2f} mm, "
              f"GND via > 1.5 mm: {sum(1 for r in rs if r[3] > 1.5)}")
    if far:
        print("     caps more than 6 mm from their ball: " + ", ".join(f"{r[2]} ({r[1]:.1f})" for r in far))
    # 7
    print("7. vias by size:", dict(Counter(f"{mm(v.GetWidth(pcbnew.F_Cu)):.2f}/{mm(v.GetDrillValue()):.2f}" for v in vias)))
    print("   tracks by layer:", dict(Counter(t.GetLayerName() for t in tracks)))
    print("   total track length: %.0f mm" % sum(mm(t.GetLength()) for t in tracks))
    sys.stdout.flush()


if __name__ == "__main__":
    main(sys.argv[1])
