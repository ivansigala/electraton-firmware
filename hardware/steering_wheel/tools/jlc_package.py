"""Build the JLCPCB assembly files from bom.csv and a KiCad front-side position file:
    python tools/jlc_package.py bom.csv build/jlc/pos_front.csv build/jlc [--omit U201,...]
--omit leaves the listed references out of both files (parts you place yourself after
assembly, e.g. the RW612 that JLC does not stock).
Writes BOM_JLC.csv (Comment, Designator, Footprint, LCSC Part #, + MPN/Manufacturer/Note)
and CPL_JLC.csv (Designator, Mid X, Mid Y, Layer, Rotation). Test points, mounting holes
and DNP parts are left out; parts without an LCSC code stay in the BOM with an empty code
so JLC flags them (consign / global sourcing)."""
import csv
import os
import sys

NO_PART = ("TP", "H")          # bare pads and mounting holes: nothing to place


def _natkey(ref):
    import re
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def main(bom, pos, out, omit=()):
    os.makedirs(out, exist_ok=True)
    rows = [r for r in csv.DictReader(open(bom)) if not r["DNP"].strip()
            and not r["References"].split()[0].startswith(NO_PART)]
    if omit:
        for r in rows:
            r["References"] = " ".join(x for x in r["References"].split() if x not in omit)
        rows = [r for r in rows if r["References"].strip()]
        print("omitted (hand-placed after assembly):", ", ".join(omit))
    # one BOM line per JLC part number: JLC's BOM tool flags "multiple lines matched to the
    # same part" and leaves those lines unconfirmed (qty 0) otherwise. Lines without a code
    # (consigned parts) stay separate.
    merged, order = {}, []
    for r in rows:
        key = r["LCSC"].strip() or ("nocode", r["References"])
        if key not in merged:
            merged[key] = {"Value": r["Value"], "refs": [], "Footprint": r["Footprint"], "LCSC": r["LCSC"],
                           "MPN": r["MPN"], "Manufacturer": r["Manufacturer"], "Note": r["Note"], "values": []}
            order.append(key)
        m = merged[key]
        m["refs"] += r["References"].split()
        if r["Value"] not in m["values"]:
            m["values"].append(r["Value"])
    with open(os.path.join(out, "BOM_JLC.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "MPN", "Manufacturer", "Qty", "Note"])
        for key in order:
            m = merged[key]
            comment = m["MPN"] if len(m["values"]) > 1 and m["MPN"] else m["Value"]
            w.writerow([comment, ",".join(sorted(m["refs"], key=_natkey)), m["Footprint"], m["LCSC"],
                        m["MPN"], m["Manufacturer"], len(m["refs"]), m["Note"]])
    rows = [{"References": " ".join(m["refs"]), "LCSC": m["LCSC"]} for m in merged.values()]
    fitted = {ref for r in rows for ref in r["References"].split()}
    n = 0
    with open(os.path.join(out, "CPL_JLC.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"])
        for p in csv.DictReader(open(pos)):
            if p["Ref"] not in fitted:
                continue
            w.writerow([p["Ref"], p["Val"], p["Package"], f'{float(p["PosX"]):.4f}mm', f'{float(p["PosY"]):.4f}mm',
                        f'{float(p["Rot"]):.1f}', "Top" if p["Side"] == "top" else "Bottom"])
            n += 1
    missing = [r["References"] for r in rows if not r["LCSC"].strip()]
    print(f"BOM_JLC.csv: {len(rows)} lines, {len(fitted)} parts; CPL_JLC.csv: {n} placements; lines without LCSC code: {missing}")


if __name__ == "__main__":
    args = sys.argv[1:]
    omit = ()
    if "--omit" in args:
        i = args.index("--omit")
        omit = tuple(args[i + 1].split(","))
        del args[i:i + 2]
    main(*args[:3], omit=omit)
