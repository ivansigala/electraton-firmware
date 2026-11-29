"""Write a grouped BOM (CSV) from the SKiDL circuit."""
import csv
import os
import re


def _natkey(ref):
    m = re.match(r"([A-Za-z#]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def _defaults():
    """(value, footprint name) -> dict for generic parts without an explicit LCSC code
    (tools/lcsc_defaults.csv, chosen from JLCPCB's Basic/Preferred library)"""
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lcsc_defaults.csv")
    out = {}
    if os.path.exists(path):
        for r in csv.DictReader(open(path)):
            out[(r["Value"], r["Footprint"])] = r
    return out


def write_bom(circuit, path):
    defaults = _defaults()
    groups = {}
    for p in circuit.parts:
        props = getattr(p, "sw_props", {}) or {}
        dnp = bool(getattr(p, "sw_dnp", False))
        key = (str(p.value), p.footprint or "", props.get("MPN", ""), dnp)
        g = groups.setdefault(key, {"refs": [], "props": props})
        g["refs"].append(p.ref)
    rows = []
    for (value, fp, mpn, dnp), g in groups.items():
        refs = sorted(g["refs"], key=_natkey)
        props = dict(g["props"])
        d = defaults.get((value, fp.split(":", 1)[-1]))
        if d and not props.get("LCSC"):
            props.setdefault("MPN", d["MPN"]); props.setdefault("Manufacturer", d["Manufacturer"])
            props["LCSC"] = d["LCSC"]
            mpn = mpn or d["MPN"]
        rows.append({"Qty": len(refs), "References": " ".join(refs), "Value": value,
                     "Footprint": fp.split(":", 1)[-1], "MPN": mpn,
                     "Manufacturer": props.get("Manufacturer", ""),
                     "LCSC": props.get("LCSC", ""), "DNP": "DNP" if dnp else "",
                     "Note": g["props"].get("Note", "") if len(refs) == 1 else ""})
    rows.sort(key=lambda r: (r["DNP"], _natkey(r["References"].split()[0])))
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows
