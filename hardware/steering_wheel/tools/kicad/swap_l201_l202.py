"""usb_fix: put the Sunlord WPN252012 footprint on L201/L202 in place (position, rotation and
pad nets kept) and move the USB_VBUS_SNS layer-change via that the longer pad of L202 would
touch. KiCad's own Python:  /usr/bin/python3 tools/kicad/swap_l201_l202.py steering_wheel.kicad_pcb"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fix_warnings import update_from_lib  # noqa: E402

MM = 1e6
F, B, IN2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu


def P(x, y):
    return pcbnew.VECTOR2I(int(round(x * MM)), int(round(y * MM)))


def near(a, x, y, tol=0.02):
    return abs(a.x / MM - x) < tol and abs(a.y / MM - y) < tol


def main(path):
    b = pcbnew.LoadBoard(path)
    new = {ref: pcbnew.FootprintLoad("lib/steering_wheel.pretty", "L_Sunlord_WPN252012") for ref in ("L201", "L202")}
    for ref, fp in new.items():
        update_from_lib(b, ref, fp, "steering_wheel")
    n = b.GetNetcodeFromNetname("USB_VBUS_SNS")
    keep = []
    for t in list(b.GetTracks()):
        if t.GetNetCode() != n or t.IsLocked():
            continue
        v = t.Type() == pcbnew.PCB_VIA_T
        if (v and near(t.GetPosition(), 109.7545, 62.555)) or (not v and t.GetLayer() == B) or \
           (not v and t.GetLayer() == IN2 and (near(t.GetStart(), 109.7545, 62.555) or near(t.GetEnd(), 109.7545, 62.555))):
            b.Remove(t); t.thisown = 0; keep.append(t)
    print("removed", len(keep), "USB_VBUS_SNS items")

    def track(layer, w, pts):
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b); t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetWidth(int(w * MM)); t.SetLayer(layer); t.SetNetCode(n); b.Add(t)
    track(B, 0.127, [(109.7545, 56.3), (109.7545, 61.2), (110.25, 61.7), (110.45, 61.7)])
    v = pcbnew.PCB_VIA(b); v.SetPosition(P(110.45, 61.7)); v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetWidth(int(0.4 * MM)); v.SetDrill(int(0.2 * MM)); v.SetLayerPair(F, B); v.SetNetCode(n); b.Add(v)
    track(IN2, 0.127, [(110.45, 61.7), (110.3, 61.85), (110.3, 63.105)])
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity(); print("unconnected:", b.GetConnectivity().GetUnconnectedCount(False))
    b.Save(path); print("saved", path)


if __name__ == "__main__":
    main(sys.argv[1])
