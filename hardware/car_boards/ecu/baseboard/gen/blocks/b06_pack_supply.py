"""Sheet 6: the supply of the pack side of the isolation barrier.

An isolated, regulated 5 V to 5 V module makes +5V_ISO / GND_ISO from the switched +5V rail. It feeds the bus side of
the traction CAN transceiver (sheet 4), and the pack side of the VE.Direct isolator (sheet 7) only in that sheet's
fallback. The VE.Direct port and the isolated inputs of sheet 8 have grounds of their own (VED_GND, BMS_COM).

The module bridges the barrier. Its input pins 1, 2 are chassis side, its output pins 4, 6 pack side; pins 2 and 4
are 5.08 mm apart, which leaves 3.6 mm between their pads (the one place under the 4 mm of the specification).
The values on this sheet are calculated in calc/b06_pack_supply.py.
"""
from kit import C, R, TPT, add, block, group, symbol, R0805, R1206, C0805

B = block(6, "Pack-side supply: isolated 5 V module from +5V to +5V_ISO, dummy load, LED, test pads")

# Pin numbers are the grid positions printed in both makers' sheets: 1, 2, 4, 6 (no pin at 3 and 5).
# Passive pins: the rails +5V_ISO and GND_ISO carry their ERC power flag in design.py.
MODULE = symbol("IF0505S_1WR3", "U", "Converter_DCDC:Converter_DCDC_TRACO_TMA-05xxS_12xxS_Single_THT", "",
                "Isolated DC-DC module 5 V to 5 V, regulated, 1 W, 3 kV, SIP with pins at positions 1, 2, 4, 6",
                left=[("1", "+Vin", "passive")], right=[("6", "+Vout", "passive")],
                bottom=[("2", "-Vin", "passive"), None, None, ("4", "-Vout", "passive")])

add("U601", MODULE, "IF0505S-1WR3", "Converter_DCDC:Converter_DCDC_TRACO_TMA-05xxS_12xxS_Single_THT",
    {1: "ISOPWR_VIN", 2: "GND", 4: "GND_ISO", 6: "+5V_ISO"}, B, mpn="IF0505S-1WR3", mfr="EVISUN", lcsc="C7465211",
    spec="Isolated, regulated 5 V to 5 V module: 200 mA maximum, 20 mA minimum load, +-3 %, 3000 V DC for one minute, "
         "20 pF across the barrier. Input 4.75 to 5.25 V. A regulated type because the unregulated ones give no "
         "voltage figure below 10 % load, and the transceiver's bus side allows 4.5 to 5.5 V only. This package and "
         "not the 4-pin one: its input and output pins are 5.08 mm apart. Second source YLPTEC IF0505S-1WR3 (C5369637), "
         "same pins. Through-hole part. Check the pin marking of the delivered parts before the first power-up: one "
         "figure of the maker's sheet swaps pins 1 and 2. Footprint: holes and pads as both makers' land pattern "
         "(1.0 mm holes at 0, 2.54, 7.62, 12.70 mm); the outline is 0.3 mm smaller than this module")

R("R601", "0", "+5V", "ISOPWR_VIN", B, fp=R1206,
  spec="0 ohm link, 1206, fitted. Remove it to keep the module off while its pin marking is checked. The position "
       "also takes a 4.7 to 6.8 uH inductor, the input filter of the makers' EMC circuit")
TPT("TP601", "+5V", B)
TPT("TP602", "ISOPWR_VIN", B)
C("C601", "4u7", "ISOPWR_VIN", "GND", B, fp=C0805, spec="input capacitor both makers ask for, at pins 1 and 2")

C("C602", "10u", "+5V_ISO", "GND_ISO", B, spec="output capacitor both makers ask for at 5 V out, at pins 6 and 4. "
  "The rail carries 16 uF in all; the module starts badly into a large capacitor")
for _ref in ("R602", "R603", "R604"):
    R(_ref, "560", "+5V_ISO", "GND_ISO", B, fp=R0805,
      spec="1%, 0805, 0.125 W. Dummy load, three in parallel = 187 ohm: 26 to 28 mA, above the module's 20 mA minimum "
           "whatever the other consumers draw. 49 mW each at most")
R("R605", "2k2", "+5V_ISO", "ISOPWR_LED", B, spec="1%, 0402 (LED current 0.7 to 1.5 mA: it counts in the pack-side budget)")
add("D601", "Device:LED", "green", "LED_SMD:LED_0603_1608Metric", {1: "GND_ISO", 2: "ISOPWR_LED"}, B, mpn="KT-0603G",
    mfr="KENTO", lcsc="C12624", spec="Isolated 5 V present. Pack-side part: placed inside the pack-side area")
TPT("TP603", "+5V_ISO", B)
TPT("TP604", "GND_ISO", B)

group(B, "6.1  Isolated 5 V module: +5V (chassis side) to +5V_ISO / GND_ISO (pack side)",
      ["U601", "C601", "TP602", "R601", "TP601", "C602", "TP603", "TP604"], nodes={"+5V", "+5V_ISO"},
      note=["Input: the module asks for 4.75 to 5.25 V; +5V is 4.93 to 5.29 V here, 0.04 V over at the buck's top tolerance (the output then stands 1.4 % higher).",
            "Output 4.83 to 5.22 V; the loads allow 4.5 to 5.5 V. U601 bridges the barrier: pack-side and chassis-side copper stay 4 mm apart on every layer;",
            "3.6 mm between the pads of pins 2 and 4, where the module sets the distance. No copper under the module there, no capacitor across the barrier."])
group(B, "6.2  Dummy load and LED on +5V_ISO (pack side)", ["R602", "R603", "R604", "R605", "D601"], nodes={"+5V_ISO"},
      note=["The module needs 20 mA or more. Dummy load 3 x 560 ohm = 187 ohm: 25.6 to 28.3 mA, 49 mW per resistor.",
            "All of +5V_ISO: 26 mA at least, 32 mA with the bus idle, 107 mA at most (transceiver driving the bus):",
            "0.56 W of the module's 1 W. Input current up to 0.17 A."])
