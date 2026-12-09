"""Sheet 8: five isolated inputs for signals of the traction pack (0 to 70 V against battery minus).

Inputs 1 to 3 are the three outputs of the battery management system (Victron VE.Bus BMS NG): Load disconnect,
Charge disconnect, Pre-alarm. Each is either open or about 1 V under the pack voltage. Input 4 is the motor
controller's key line, input 5 a spare. Every input is powered by its own signal and needs no supply on the pack
side: two series resistors at the connector, a 20 V zener diode as threshold, the LED of an optocoupler.

The inputs invert. Voltage on the input lights the LED and the transistor pulls the SOM pad low; an open input, a
broken wire, a dead BMS or a missing BMS_COM wire all read high. Hence the _N in the net names: low = voltage
present. Linux must leave the five pads without pull-up and pull-down (see the note of group 8.1).

The five channels are identical and generated in a loop. The values are calculated in calc/b08_isolated_inputs.py.

The return of the five inputs is BMS_COM (J_BMS pin 6), the BMS's own minus. It is joined to no other ground on this
board: the optocouplers need no supply on this side, and keeping the return apart means the board cannot carry
battery current between the BMS's minus and the other pack-side references (decision of 2026-12-09).
"""
from kit import C, R, TPT, add, block, group, R1206

B = block(8, "Isolated inputs: five optocoupler inputs for the BMS outputs and the key line, inverting, J_BMS")

# J_BMS pin, net at the connector, net at the SOM, what the input is, what a low on the SOM pad means
CHANNELS = [
    (1, "J_BMS_LOAD", "BMS_LOAD_OK_N", "BMS Load disconnect", "low = discharge allowed"),
    (2, "J_BMS_CHG", "BMS_CHG_OK_N", "BMS Charge disconnect", "low = charge allowed"),
    (3, "J_BMS_PREALARM", "BMS_PREALARM_N", "BMS Pre-alarm", "low = pre-alarm"),
    (4, "J_BMS_IN4", "ISO_IN4_N", "input 4, controller key line", "low = voltage present"),
    (5, "J_BMS_IN5", "ISO_IN5_N", "input 5, spare", "low = voltage present"),
]

add("J801", "Connector_Generic:Conn_02x03_Top_Bottom", "J_BMS", "Connector_Molex:Molex_Micro-Fit_3.0_43045-0612_2x03_P3.00mm_Vertical",
    {**{pin: jnet for pin, jnet, _, _, _ in CHANNELS}, 6: "BMS_COM"}, B, mpn="43045-0612", mfr="Molex", lcsc="C234188",
    spec="Micro-Fit 3.0 header, 2 x 3, vertical. 1 Load disconnect, 2 Charge disconnect, 3 Pre-alarm, 4 input 4, "
         "5 input 5, 6 BMS_COM = battery minus (the return of all five inputs: without it nothing reads). The only "
         "2 x 3 on the board. Plug 43025-0600 (C293525). Pack-side connector")
group(B, "8.1  J_BMS (pack side)", ["J801"],
      note=["1 Load disconnect, 2 Charge disconnect, 3 Pre-alarm, 4 input 4, 5 input 5, 6 BMS_COM (battery minus).",
            "Each input: off below 15 V, on from 39 V, 70 V continuous, -70 V survived, 0.98 mA at 57 V at most.",
            "SOM pads without pull-up and pull-down: a pad pull would work against the 47 k pull-up."])

for k, jnet, som, what, low in CHANNELS:
    n = f"ISOIN{k}"
    R(f"R8{k}1", "20k", jnet, f"{n}_M", B, fp=R1206,
      spec="1%, 1206, 0.25 W, 200 V. First of two series resistors, directly at the connector pin: a fault on the board "
           "behind it cannot load the BMS output, which has no short-circuit protection. 34 mW at 70 V")
    R(f"R8{k}2", "20k", f"{n}_M", f"{n}_Z", B, fp=R1206,
      spec="1%, 1206, 0.25 W, 200 V. Second series resistor: 40 k in all, 0.98 mA at most at 57 V")
    add(f"D8{k}1", "Device:D_Zener", "20V", "Diode_SMD:D_SOD-123", {1: f"{n}_Z", 2: f"{n}_A"}, B, mpn="MMSZ5250BT1G",
        mfr="onsemi", lcsc="C94386",
        spec="Zener diode 20 V (19.0 to 21.0 V at 6.2 mA), 500 mW: the threshold. Leakage 0.1 uA at 15 V, so the input "
             "is off below 15 V. Cathode towards the connector")
    R(f"R8{k}3", "15k", f"{n}_A", "BMS_COM", B,
      spec="1%, 0402. Across the LED: takes the first 46 uA, so the leakage of an open BMS output does not light the "
           "LED; discharges the filter capacitor")
    C(f"C8{k}1", "100n", f"{n}_A", "BMS_COM", B, spec="across the LED: input filter, 1.1 ms with the resistors")
    add(f"D8{k}2", "Device:D", "1N4148W", "Diode_SMD:D_SOD-123", {1: f"{n}_A", 2: "BMS_COM"}, B, mpn="1N4148W",
        mfr="ST (Semtech)", lcsc="C81598",
        spec="Across the LED, reversed: a negative input sees this diode and the zener forwards, and the LED's reverse "
             "voltage stays at 0.7 V (limit 5 V)")
    add(f"U8{k}1", "Isolator:TLP293", "TLP293", "Package_SO:SOIC-4_4.55x2.6mm_P1.27mm",
        {1: f"{n}_A", 2: "BMS_COM", 3: "GND", 4: f"{n}_C"}, B, mpn="TLP293(GB-TPL,E", mfr="Toshiba", lcsc="C77656",
        spec="Optocoupler for low input current, rank GB: transfer ratio 100 % minimum at 0.5 mA, 30 % minimum saturated "
             "at 1 mA. Order the GB rank; a part without rank is only guaranteed half. 3750 V rms, 5 mm creepage. Pins "
             "1 and 2 pack side, 3 and 4 chassis side; no copper under the body")
    R(f"R8{k}4", "47k", f"{n}_C", "+3V3", B,
      spec="1%, 0402. Pull-up: the transistor has to sink 66 uA for a low. Not lower: the margin at 39 V is 11 %")
    C(f"C8{k}2", "22n", f"{n}_C", "GND", B, spec="with the pull-up: 1.0 ms rise when the input goes away")
    TPT(f"TP8{k}1", f"{n}_C", B)
    R(f"R8{k}5", "33", f"{n}_C", som, B, spec="1%, 0402 (series resistor, placed at the SOM connector)")
    group(B, f"8.{k + 1}  Input {k}: {what} (J_BMS pin {k}) to {som}, {low}",
          [f"U8{k}1", f"D8{k}2", f"C8{k}1", f"R8{k}3", f"D8{k}1", f"R8{k}2", f"R8{k}1",
           f"R8{k}4", f"C8{k}2", f"TP8{k}1", f"R8{k}5"],
          note=["LED current 0.32 mA or more from 39 V; 1.3 mA at 70 V. The transistor then sinks 73 uA or more; 66 uA pull the pad under 0.4 V.",
                f"U8{k}1 bridges the barrier: everything left of it is pack side. Pack-side and chassis-side copper stay 4 mm apart."]
          if k == 1 else [f"As input 1. U8{k}1 bridges the barrier: everything left of it is pack side, 4 mm from chassis-side copper."])
