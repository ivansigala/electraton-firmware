"""usb_fix: route USB_D_P / USB_D_N as a coupled pair on In5 (stripline between the In4 and
In6 ground planes, 0.15 mm lines, 0.15 mm gap, ~89 ohm differential) from the BGA fan-out
vias to the ESD diode U101, and move the three slow nets that blocked the corridor:
  USB_VBUS_SNS  In2 wall  -> B.Cu beside the BGA, then In2 east of the pair
  EXP_GPIO21    In5 hop   -> In2 (two vias dropped)
  +1V8 link     In5       -> In2, same path
Everything else is untouched. KiCad's own Python:
    /usr/bin/python3 tools/kicad/route_usb_pair.py steering_wheel.kicad_pcb
"""
import sys
import pcbnew

MM = 1e6
F, B, IN2, IN5 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu, pcbnew.In5_Cu


def P(x, y):
    return pcbnew.VECTOR2I(int(round(x * MM)), int(round(y * MM)))


def near(a, x, y, tol=0.02):
    return abs(a.x / MM - x) < tol and abs(a.y / MM - y) < tol


def main(path):
    b = pcbnew.LoadBoard(path)
    nets = {n: b.GetNetcodeFromNetname(n) for n in ("USB_D_P", "USB_D_N", "USB_VBUS_SNS", "EXP_GPIO21", "+1V8")}
    removed = []

    def remove_if(pred):
        for t in list(b.GetTracks()):
            if t.IsLocked():
                continue
            if pred(t):
                b.Remove(t); t.thisown = 0; removed.append(t)

    def is_via(t):
        return t.Type() == pcbnew.PCB_VIA_T

    def seg_ys(t):
        return min(t.GetStart().y, t.GetEnd().y) / MM, max(t.GetStart().y, t.GetEnd().y) / MM

    # ---- USB_D_P: drop the B.Cu escape, the F.Cu via and the long F.Cu run (keep the BGA
    #      dogbone stubs and the tail from (108.175,87.216) into U101 pad 6)
    n = nets["USB_D_P"]
    remove_if(lambda t: t.GetNetCode() == n and not is_via(t) and t.GetLayer() == B)
    remove_if(lambda t: t.GetNetCode() == n and is_via(t) and near(t.GetPosition(), 110.246, 60.993))
    remove_if(lambda t: t.GetNetCode() == n and not is_via(t) and t.GetLayer() == F and seg_ys(t)[0] > 60.5 and seg_ys(t)[0] < 86.0)
    # ---- USB_D_N: drop the whole In2 run
    n = nets["USB_D_N"]
    remove_if(lambda t: t.GetNetCode() == n and not is_via(t) and t.GetLayer() == IN2)
    # ---- USB_VBUS_SNS: drop In2 run, the via at (108.46,85.6) and the F.Cu pieces above y 87.3
    n = nets["USB_VBUS_SNS"]
    remove_if(lambda t: t.GetNetCode() == n and not is_via(t) and t.GetLayer() == IN2)
    remove_if(lambda t: t.GetNetCode() == n and is_via(t) and near(t.GetPosition(), 108.46, 85.60))
    remove_if(lambda t: t.GetNetCode() == n and not is_via(t) and t.GetLayer() == F and seg_ys(t)[1] < 89.0 and seg_ys(t)[0] > 80.0)
    # ---- EXP_GPIO21: drop the In5 hop, its two vias and the In2 stub to the west via
    n = nets["EXP_GPIO21"]
    remove_if(lambda t: t.GetNetCode() == n and not is_via(t) and t.GetLayer() == IN5)
    remove_if(lambda t: t.GetNetCode() == n and is_via(t) and (near(t.GetPosition(), 110.65, 58.25) or near(t.GetPosition(), 105.55, 59.65)))
    remove_if(lambda t: t.GetNetCode() == n and not is_via(t) and t.GetLayer() == IN2 and (near(t.GetStart(), 105.55, 59.65) or near(t.GetEnd(), 105.55, 59.65)))
    # ---- +1V8: drop the In5 link between the vias (106.5,60.67) and (112.25,60.73)
    n = nets["+1V8"]
    remove_if(lambda t: t.GetNetCode() == n and not is_via(t) and t.GetLayer() == IN5 and seg_ys(t)[0] > 60.0 and seg_ys(t)[1] < 61.0)
    print("removed", len(removed), "items")

    def track(net, layer, w, pts):
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b); t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetWidth(int(w * MM))
            t.SetLayer(layer); t.SetNetCode(nets[net]); b.Add(t)

    def via(net, x, y, d=0.4, drill=0.2):
        v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetWidth(int(d * MM)); v.SetDrill(int(drill * MM)); v.SetLayerPair(F, B); v.SetNetCode(nets[net]); b.Add(v)

    W, S = 0.15, 0.15                       # pair line width and gap on In5
    DN_BUMP = 1.2                           # extra length bump on the D- drop (mm of sideways excursion), tuned for match
    XP, XN = 108.35 - (W + S) / 2, 108.35 + (W + S) / 2   # D+ left line, D- right line
    # ---- USB_D_P on In5: fan-out via (109.254,55.8) -> west side of the via field -> pair
    VP, VN = (109.0, 85.3), (110.9, 85.8)     # ESD-end vias: clear of MCU_CHG_STAT_N / PWR_SW_G / VCC_BTN on B.Cu
    track("USB_D_P", IN5, W, [(109.2545, 55.8), (109.2545, 56.3), (108.9, 56.654), (108.75, 56.8),
                              (108.75, 61.3), (XP, 61.3 + (108.75 - XP)), (XP, 83.9), VP])
    via("USB_D_P", *VP)
    track("USB_D_P", F, 0.2, [VP, (108.175, 87.216)])      # joins the kept tail into U101 pad 6
    # ---- USB_D_N on In5: fan-out via (109.254,56.8) -> east side -> pair -> via -> U101 pad 4
    track("USB_D_N", IN5, W, [(109.2545, 56.8), (109.2545, 57.05), (109.75, 57.05), (109.75, 61.3),
                              (XN, 61.3 + (109.75 - XN)), (XN, 83.4), VN])
    via("USB_D_N", *VN)
    track("USB_D_N", F, 0.2, [VN, (110.404, 90.362)] if not DN_BUMP else
          [VN, (110.9, 86.3), (110.9 + DN_BUMP, 86.3 + DN_BUMP), (110.9 + DN_BUMP, 88.3), (110.404, 88.3 + DN_BUMP + 0.5), (110.404, 90.362)])
    # ---- USB_VBUS_SNS: via (109.75,56.3) -> B.Cu south -> via -> In2 east of the pair -> via -> R103.2
    track("USB_VBUS_SNS", B, 0.127, [(109.7545, 56.3), (109.7545, 62.555)])
    via("USB_VBUS_SNS", 109.7545, 62.555)
    track("USB_VBUS_SNS", IN2, 0.127, [(109.7545, 62.555), (110.3, 63.105), (110.3, 78.5), (111.6, 80.5),
                                       (111.6, 87.3), (107.69, 87.3)])
    via("USB_VBUS_SNS", 107.69, 87.3)
    track("USB_VBUS_SNS", F, 0.127, [(107.69, 87.3), (107.69, 88.8)])
    # ---- EXP_GPIO21 hop on In2 (its In2 snake ends at (110.65,56.67); its west In2 run starts at (106.59,58.61))
    track("EXP_GPIO21", IN2, 0.127, [(110.65, 56.67), (110.65, 58.25), (106.95, 58.25), (106.59, 58.61)])
    # ---- +1V8 link on In2
    track("+1V8", IN2, 0.15, [(112.2452, 60.7337), (112.02, 60.51), (106.66, 60.51), (106.5015, 60.6749)])

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    print("unconnected:", b.GetConnectivity().GetUnconnectedCount(False))
    b.Save(path)
    # report pair lengths (In5 part + the single-ended tails) for matching
    for net in ("USB_D_P", "USB_D_N"):
        L = sum(t.GetLength() for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetNetCode() == nets[net]) / MM
        V = sum(1 for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == nets[net])
        print(f"{net}: total copper length {L:.2f} mm, {V} vias")
    print("saved", path)


if __name__ == "__main__":
    main(sys.argv[1])
