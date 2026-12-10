"""The data model and the helpers every block file uses.

A block file (gen/blocks/bNN_name.py) describes one schematic sheet: its parts with the net on every pin, the
functional groups the sheet is drawn in, and the symbols of the parts KiCad's libraries do not have. design.py loads
the block files in sheet order; nothing else holds circuit data.

Reference designators are numbered by sheet: sheet 4 has R401, U401, ...; sheet 12 has R1201, U1201, ...
"""
from dataclasses import dataclass

NC = None  # explicit no-connect


@dataclass
class Part:
    ref: str
    lib: str
    value: str
    fp: str
    pins: dict
    block: str
    mpn: str = ""
    mfr: str = ""
    spec: str = ""
    dnp: bool = False
    side: str = "F"
    in_bom: bool = True        # False: copper-only features (test pads, solder links) that are not purchased parts
    lcsc: str = ""             # JLCPCB / LCSC part code
    hand: bool = False         # True: soldered by hand, not in the assembly files


PARTS = []
GROUPS = {}                    # sheet number -> list of groups, in reading order
SYMBOLS = []                   # arguments of libgen.box_symbol for every project symbol
BLOCKS = {}                    # sheet number -> block title, as used in Part.block
LIBNAME = "vcu"                # nickname of the project library (same as common.LIBNAME)
EXTRA_FLAGS = []               # rails a block declares with flag(): fed through a passive part or a connector

R0402, R0603, R0805, R1206, R2512 = ("Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_0603_1608Metric",
                                     "Resistor_SMD:R_0805_2012Metric", "Resistor_SMD:R_1206_3216Metric",
                                     "Resistor_SMD:R_2512_6332Metric")
C0402, C0603, C0805, C1206, C1210 = ("Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0603_1608Metric",
                                     "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_1206_3216Metric",
                                     "Capacitor_SMD:C_1210_3225Metric")
TP = "TestPoint:TestPoint_Pad_D1.0mm"

# Resistors and capacitors by value: (value, footprint) -> part. Values that are not listed here are accepted and
# carry no order code yet; gen/bom_check.py lists them, and the list is closed before the board is ordered.
R_LCSC = {  # (value, footprint) -> (code, MPN). UNI-ROYAL thick film, 1 %
    ("0", R0402): ("C17168", "0402WGF0000TCE"), ("10", R0402): ("C25077", "0402WGF100JTCE"),
    ("33", R0402): ("C25105", "0402WGF330JTCE"), ("47", R0402): ("C25118", "0402WGF470JTCE"),
    ("100", R0402): ("C25076", "0402WGF1000TCE"), ("220", R0402): ("C25091", "0402WGF2200TCE"),
    ("1k", R0402): ("C11702", "0402WGF1001TCE"), ("2k2", R0402): ("C25879", "0402WGF2201TCE"),
    ("4k7", R0402): ("C25900", "0402WGF4701TCE"), ("8k2", R0402): ("C25924", "0402WGF8201TCE"),
    ("10k", R0402): ("C25744", "0402WGF1002TCE"), ("15k", R0402): ("C25756", "0402WGF1502TCE"),
    ("20k", R0402): ("C25765", "0402WGF2002TCE"), ("27k", R0402): ("C25771", "0402WGF2702TCE"),
    ("33k", R0402): ("C25779", "0402WGF3302TCE"), ("47k", R0402): ("C25792", "0402WGF4702TCE"),
    ("49k9", R0402): ("C25897", "0402WGF4992TCE"), ("53k6", R0402): ("C53398", "0402WGF5362TCE"),
    ("68k", R0402): ("C36871", "0402WGF6802TCE"), ("100k", R0402): ("C25741", "0402WGF1003TCE"),
    ("120k", R0402): ("C25750", "0402WGF1203TCE"), ("150k", R0402): ("C25755", "0402WGF1503TCE"),
    ("220k", R0402): ("C25767", "0402WGF2203TCE"),
    ("12k", R0402): ("C25752", "0402WGF1202TCE"), ("24k3", R0402): ("C26969", "0402WGF2432TCE"),
    ("22", R0402): ("C25092", "0402WGF220JTCE"), ("510", R0402): ("C25123", "0402WGF5100TCE"),
    ("1k5", R0402): ("C25867", "0402WGF1501TCE"), ("2k49", R0402): ("C25884", "0402WGF2491TCE"),
    ("5k1", R0402): ("C25905", "0402WGF5101TCE"), ("31k6", R0402): ("C11463", "0402WGF3162TCE"),
    ("0", R0603): ("C21189", "0603WAF0000T5E"), ("10", R0603): ("C22859", "0603WAF100JT5E"),
    ("220", R0603): ("C22962", "0603WAF2200T5E"), ("10k", R0603): ("C25804", "0603WAF1002T5E"),
    ("60R4", R0805): ("C72998", "0805W8F604JT5E"), ("560", R0805): ("C28636", "0805W8F5600T5E"),
    ("0", R1206): ("C17888", "1206W4F0000T5E"), ("47", R1206): ("C17969", "1206W4F470JT5E"),
    ("20k", R1206): ("C18003", "1206W4F2002T5E"),
}
C_LCSC = {  # (value or part key, footprint) -> (code, MPN, rating)
    ("18p", C0402): ("C1549", "0402CG180J500NT", "50V C0G 0402"),
    ("22p", C0402): ("C1555", "0402CG220J500NT", "50V C0G 0402"),
    ("47p", C0402): ("C1567", "0402CG470J500NT", "50V C0G 0402"),
    ("100p", C0402): ("C1546", "0402CG101J500NT", "50V C0G 0402"),
    ("470p", C0402): ("C1537", "0402B471K500NT", "50V X7R 0402"),
    ("1n", C0402): ("C1523", "0402B102K500NT", "50V X7R 0402"),
    ("4n7", C0402): ("C1538", "0402B472K500NT", "50V X7R 0402"),
    ("10n", C0402): ("C15195", "CL05B103KB5NNNC", "50V X7R 0402"),
    ("22n", C0402): ("C1532", "0402B223K500NT", "50V X7R 0402"),
    ("100n", C0402): ("C307331", "CL05B104KB54PNC", "50V X7R 0402"),
    ("220n", C0402): ("C16772", "CL05B224KO5NNNC", "16V X7R 0402"),
    ("1u", C0402): ("C52923", "CL05A105KA5NQNC", "25V X5R 0402"),
    ("2u2", C0402): ("C12530", "CL05A225MQ5NSNC", "6.3V X5R 0402"),
    ("47n", C0603): ("C1622", "CL10B473KB8NNNC", "50V X7R 0603"),
    ("100n", C0603): ("C14663", "CC0603KRX7R9BB104", "50V X7R 0603"),
    ("220n", C0603): ("C21120", "CL10B224KA8NNNC", "25V X7R 0603"),
    ("1u", C0603): ("C15849", "CL10A105KB8NNNC", "50V X5R 0603"),
    ("2u2", C0603): ("C23630", "CL10A225KO8NNNC", "16V X5R 0603"),
    ("10u/25V", C0603): ("C96446", "CL10A106MA8NRNC", "25V X5R 0603"),
    ("680n", C0805): ("C107133", "CC0805KKX7R9BB684", "50V X7R 0805"),
    ("1u", C0805): ("C28323", "CL21B105KBFNNNE", "50V X7R 0805"),
    ("4u7", C0805): ("C1779", "CL21A475KAQNNNE", "25V X5R 0805"),
    ("10u", C0805): ("C15850", "CL21A106KAYNNNE", "25V X5R 0805"),
    ("10u/50V", C0805): ("C440198", "GRM21BR61H106KE43L", "50V X5R 0805"),
    ("10u", C1206): ("C13585", "CL31A106KBHNNNE", "50V X5R 1206"),
    ("22u", C1206): ("C12891", "CL31A226KAHNNNE", "25V X5R 1206"),
}


def block(num, title):
    """Start sheet `num`. Returns the block title that every part of the sheet carries."""
    assert num not in BLOCKS, num
    BLOCKS[num] = f"{num} {title}"
    GROUPS[num] = []
    return BLOCKS[num]


def add(ref, lib, value, fp, pins, block, **kw):
    p = Part(ref, lib, value, fp, {str(k): v for k, v in pins.items()}, block, **kw)
    assert all(x.ref != ref for x in PARTS), ref
    PARTS.append(p)
    return p


def R(ref, value, a, b, block, fp=R0402, spec="1%, 0402", **kw):
    if (value, fp) in R_LCSC and "lcsc" not in kw:
        kw["lcsc"], kw["mpn"] = R_LCSC[(value, fp)]
        kw.setdefault("mfr", "UNI-ROYAL")
    return add(ref, "Device:R", value, fp, {1: a, 2: b}, block, spec=spec, **kw)


def C(ref, value, a, b, block, fp=None, spec="", part=None, rating="", **kw):
    """Capacitor. `part` picks a table entry other than the plain value (for example "10u/50V" on a 12 V rail);
    `rating` describes a part that is not in the table yet (voltage, dielectric, size)."""
    fp = fp or (C0805 if value == "10u" else C0402)
    key = (part or value, fp)
    if key in C_LCSC and "lcsc" not in kw:
        kw["lcsc"], kw["mpn"], rating = C_LCSC[key]
    return add(ref, "Device:C", value, fp, {1: a, 2: b}, block,
               spec=(rating + (" (" + spec + ")" if spec else "")).strip(), **kw)


def TPT(ref, net, block):
    """Test pad on a net: copper only."""
    return add(ref, "Connector:TestPoint", net, TP, {1: net}, block, in_bom=False)


def LED(ref, color, net, block, spec):
    """LED to GND: pad 1 = cathode. Red marks a fault, green a rail."""
    mpn, code = {"red": ("KT-0603R", "C2286"), "green": ("KT-0603G", "C12624")}[color]
    return add(ref, "Device:LED", color, "LED_SMD:LED_0603_1608Metric", {1: "GND", 2: net}, block, mpn=mpn, mfr="KENTO",
               lcsc=code, spec=spec)


ESD1_SPEC = ("One-line protection diode, 0.42 pF typical, working voltage 5.5 V, breakdown 6.5 V min, clamping 10 V at "
             "1 A, IEC 61000-4-2 12 kV contact (TI SLVSBO7O p. 6 to 7). Pad 1 on the line with no stub (the track runs "
             "over the pad), pad 2 to ground at the other end of the body, its via beside the pad. Second source "
             "TPD1E05U06QDPYRQ1 (C1974916), same footprint. ")


def ESD1(ref, net, block, where=""):
    """One-line ESD diode, TI TPD1E05U06DPYR (X1SON-2, 1.0 x 0.6 mm): pad 1 I/O, pad 2 GND (SLVSBO7O p. 3). Ground is
    at one end of the body, so its via needs no via-in-pad option at the fab. Drawn as KiCad's Zener symbol (pin 1
    cathode on the line, pin 2 anode to ground, the same numbers as the footprint's pads): KiCad's own TPD1E05U06DPY
    symbol has its ground pin at a right angle, which the drawing code does not place."""
    return add(ref, "Device:D_Zener", "TPD1E05U06", "Package_SON:Texas_DPY0002A_0.6x1mm_P0.65mm",
               {1: net, 2: "GND"}, block, mpn="TPD1E05U06DPYR", mfr="Texas Instruments", lcsc="C436349",
               spec=ESD1_SPEC + where)


def flag(net):
    """Tell ERC that this rail is powered although no power-output pin drives it (it comes through a connector, a
    fuse, a diode, an inductor or a module drawn with passive pins). The main rails are flagged in design.py."""
    if net not in EXTRA_FLAGS:
        EXTRA_FLAGS.append(net)


def rng(prefix, a, b):
    return [f"{prefix}{n}" for n in range(a, b + 1)]


def group(block, title, refs, nodes=(), flip=(), note=()):
    """One dashed frame of a sheet: the parts drawn together, in drawing order (see sch_layout.py for the rules).
    nodes = nets drawn as wired nodes inside the group (a power path), flip = anchors mirrored so that their pins
    face right, note = lines printed under the title (design values, formulas)."""
    num = int(block.split()[0])
    GROUPS[num].append(dict(title=title, refs=list(refs), nodes=set(nodes), flip=set(flip), note=list(note)))


def symbol(name, ref, footprint, datasheet, descr, left=(), right=(), top=(), bottom=(), width=None, pin_len=1):
    """Register a rectangular project symbol. Each side is a list of (number, name, electrical type); None = gap.
    Electrical types are KiCad's: input, output, bidirectional, tri_state, passive, power_in, power_out,
    open_collector, open_emitter, no_connect, unspecified. pin_len=2 gives room for three-digit pin numbers."""
    new = dict(name=name, ref=ref, footprint=footprint, datasheet=datasheet, descr=descr, left=list(left),
               right=list(right), top=list(top), bottom=list(bottom), width=width, pin_len=pin_len)
    same = [s for s in SYMBOLS if s["name"] == name]
    assert not same or same[0] == new, f"symbol {name} declared twice with different pins"
    if not same:
        SYMBOLS.append(new)
    return f"{LIBNAME}:{name}"
