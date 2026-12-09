"""Shared helpers of the VCU base board generators.

Everything under the project root except gen/ and docs/ is a build output: edit the
generators and re-run gen/build.sh rather than touching .kicad_sch / .kicad_pcb by hand.
The generator comes from the designer's rover bridge project (revision 9) and is adapted to this board.
"""
import os
import re
import uuid

GEN = os.path.dirname(os.path.abspath(__file__))
# VCU_OUT: write every output into another folder (a trial build of some sheets beside the project)
ROOT = os.path.abspath(os.environ.get("VCU_OUT") or os.path.dirname(GEN))
LIB = os.path.join(ROOT, "lib")
BUILD = os.path.join(ROOT, "build")
LIBNAME = "vcu"                              # nickname of the project-local symbol/footprint library
PROJECT = "vcu_baseboard"
SCH = os.path.join(ROOT, PROJECT + ".kicad_sch")
PCB = os.path.join(ROOT, PROJECT + ".kicad_pcb")
PRO = os.path.join(ROOT, PROJECT + ".kicad_pro")
DRU = os.path.join(ROOT, PROJECT + ".kicad_dru")        # custom DRC rules (project.py)
KICAD_SYM = "/usr/share/kicad/symbols"
KICAD_FP = "/usr/share/kicad/footprints"

_NS = uuid.UUID("6a1f0c3e-52b7-5d0a-9c41-3b7e2f6d8a15")


def uid(*parts):
    """Deterministic UUID so regenerating does not churn every object."""
    return str(uuid.uuid5(_NS, "/".join(str(p) for p in parts)))


def q(s):
    """Quote a string for an s-expression."""
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def fmt(v):
    """Format a number compactly (KiCad accepts plain decimals)."""
    if isinstance(v, int):
        return str(v)
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def parse_sexp(text):
    tok = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    st = [[]]
    for t in tok:
        if t == "(":
            st.append([])
        elif t == ")":
            x = st.pop()
            st[-1].append(x)
        else:
            st[-1].append(Str(t[1:-1].replace('\\"', '"').replace("\\\\", "\\")) if t.startswith('"') else t)
    return st[0][0]


class Str(str):
    """A string that was quoted in the source, so it is re-emitted quoted."""


def dump_sexp(node, indent=0):
    """Serialise a parsed s-expression back to KiCad-style text."""
    pad = "\t" * indent
    if not isinstance(node, list):
        return q(node) if isinstance(node, Str) else str(node)
    if all(not isinstance(x, list) for x in node):
        return pad + "(" + " ".join(dump_sexp(x) for x in node) + ")"
    head = [x for x in node if not isinstance(x, list)]
    out = pad + "(" + " ".join(dump_sexp(x) for x in head)
    for x in node:
        if isinstance(x, list):
            out += "\n" + dump_sexp(x, indent + 1)
    return out + "\n" + pad + ")"


def with_rules(board_path):
    """Put the project's rules (.kicad_pro) beside a staged board before pcbnew loads it.
    Without this pcbnew silently uses KiCad's default net class (0.25 mm / 0.2 mm), which is
    what the DSN export then hands the router."""
    import shutil
    base = os.path.splitext(os.path.abspath(board_path))[0]
    if base + ".kicad_pro" != os.path.abspath(PRO):          # the project board itself already has them
        shutil.copy(PRO, base + ".kicad_pro")
        if os.path.exists(DRU):
            shutil.copy(DRU, base + ".kicad_dru")
    return board_path


# Advance width of each character of KiCad's schematic stroke font, in units of the text size. Fitted on 2026-11-21
# to the 919 texts of KiCad 10.0.7's own SVG plot of this schematic (rms error 0.06 of the size).
CHAR_W = {
    " ": 0.791, "'": 0.581, "(": 0.541, ")": 0.838, "+": 1.123, ",": 0.529, "-": 1.209, ".": 0.427, "/": 1.051,
    "0": 0.927, "1": 0.919, "2": 0.93, "3": 0.929, "4": 0.943, "5": 0.932, "6": 0.934, "7": 0.952, "8": 0.936,
    "9": 0.962, ":": 0.654, ";": 0.571, "=": 1.284, ">": 1.193, "A": 0.903, "B": 0.983, "C": 0.991, "D": 0.97,
    "E": 0.909, "F": 0.841, "G": 0.999, "H": 0.991, "I": 0.469, "J": 0.798, "K": 0.996, "L": 0.806, "M": 1.118,
    "N": 0.99, "O": 1.03, "P": 0.983, "Q": 1.095, "R": 0.953, "S": 0.949, "T": 0.781, "U": 1.017, "V": 0.906,
    "W": 1.13, "X": 1.007, "Y": 0.905, "_": 0.744, "a": 0.906, "b": 0.909, "c": 0.86, "d": 0.853, "e": 0.858,
    "f": 0.567, "g": 0.945, "h": 0.877, "i": 0.501, "j": 1.104, "k": 0.764, "l": 0.494, "m": 1.297, "n": 0.879,
    "o": 0.914, "p": 0.884, "r": 0.621, "s": 0.806, "t": 0.552, "u": 0.872, "v": 0.77, "w": 1.007, "x": 0.836,
    "y": 0.756, "z": 1.071, "|": 0.894,
}


def textw(text, size=1.27):
    """Width in mm of a schematic text as KiCad draws it (overbar markup ~{...} does not take space)."""
    plain = re.sub(r"[~_^]\{([^}]*)\}", r"\1", str(text))
    return size * sum(CHAR_W.get(c, 1.0) for c in plain)
