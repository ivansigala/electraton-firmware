"""Turn the 8-layer steering-wheel board into a 4-layer one (KiCad's Python).

    /usr/bin/python3 tools/kicad/to_4layer.py IN.kicad_pcb OUT.kicad_pcb

Stack after the conversion (JLCPCB JLC04161H-7628, 1.6 mm):
    F.Cu   signal + RF microstrip (0.2104 mm 7628 prepreg to In1, as on the 8-layer board)
    In1.Cu GND plane
    In2.Cu +3V3 plane (the 8-layer board had it on In3)
    B.Cu   signal
What happens to the copper:
  * tracks on In2.Cu / In5.Cu (the old inner signal layers) are removed and reported per net;
  * the +3V3 zone moves In3 -> In2, the GND zones on In4 / In6 are removed, In1 stays;
  * through vias and pads are untouched (they span whatever the stack is).
"""
import collections
import sys

import pcbnew

MM = 1e6


STACKUP = """(stackup
			(layer "F.SilkS" (type "Top Silk Screen"))
			(layer "F.Paste" (type "Top Solder Paste"))
			(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))
			(layer "F.Cu" (type "copper") (thickness 0.035))
			(layer "dielectric 1" (type "prepreg") (thickness 0.2104) (material "7628") (epsilon_r 4.4) (loss_tangent 0.02))
			(layer "In1.Cu" (type "copper") (thickness 0.0152))
			(layer "dielectric 2" (type "core") (thickness 1.065) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
			(layer "In2.Cu" (type "copper") (thickness 0.0152))
			(layer "dielectric 3" (type "prepreg") (thickness 0.2104) (material "7628") (epsilon_r 4.4) (loss_tangent 0.02))
			(layer "B.Cu" (type "copper") (thickness 0.035))
			(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))
			(layer "B.Paste" (type "Bottom Solder Paste"))
			(layer "B.SilkS" (type "Bottom Silk Screen"))
			(copper_finish "ENIG")
			(dielectric_constraints no)
		)"""


def write_stackup(path):
    """pcbnew's Python has no stackup API, so the (stackup ...) block is replaced in the file:
    JLC04161H-7628 = 0.035 Cu / 0.2104 prepreg 7628 er 4.4 / 0.0152 / 1.065 core er 4.6 /
    0.0152 / 0.2104 / 0.035, 1.56 mm + mask."""
    s = open(path).read()
    a = s.index("(stackup")
    depth, i = 0, a
    while True:
        depth += s[i] == "("
        depth -= s[i] == ")"
        i += 1
        if depth == 0:
            break
    open(path, "w").write(s[:a] + STACKUP + s[i:])


def main(src, dst):
    b = pcbnew.LoadBoard(src)
    In1, In2, In3, In4, In5, In6 = (pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu,
                                    pcbnew.In5_Cu, pcbnew.In6_Cu)
    gone = collections.defaultdict(float)
    for t in list(b.GetTracks()):
        if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() in (In2, In3, In4, In5, In6):
            gone[t.GetNetname()] += t.GetLength() / MM
            b.Remove(t)
            t.thisown = 0
    for z in list(b.Zones()):
        lay = z.GetFirstLayer()
        if lay in (In4, In6):
            b.Remove(z)
            z.thisown = 0
        elif lay == In3:
            z.SetLayer(In2)
            z.UnFill()
    b.SetCopperLayerCount(4)
    ls = b.GetEnabledLayers()
    for lay in (In3, In4, In5, In6):
        ls.RemoveLayer(lay)
    b.SetEnabledLayers(ls)
    b.SetLayerType(In1, pcbnew.LT_POWER)
    b.SetLayerType(In2, pcbnew.LT_POWER)
    b.GetDesignSettings().SetBoardThickness(int(1.6 * MM))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(dst)
    write_stackup(dst)
    print("inner-layer tracks removed: %d nets, %.1f mm" % (len(gone), sum(gone.values())))
    for n, v in sorted(gone.items(), key=lambda kv: -kv[1]):
        print("   %-34s %6.1f mm" % (n, v))


if __name__ == "__main__":
    try:
        main(sys.argv[1], sys.argv[2])
    finally:
        sys.stdout.flush()
