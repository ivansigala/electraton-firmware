#!/usr/bin/env bash
# Rebuild the VCU base board's schematic from the generators and check it.
#
#   gen/build.sh                                  # library, schematic, netlist comparison, ERC, overlap check, PDF
#   VCU_BLOCKS=3,12 gen/build.sh                  # only these sheets, while a block is being written (no PDF)
#   VCU_BLOCKS=4 VCU_OUT=/some/folder gen/build.sh   # the same into another folder, leaving the project untouched
#
# KiCad 10's /usr/bin/python3 runs every step. The .kicad_sch files and lib/ are outputs: edit gen/, not them.
set -euo pipefail
GEN="$(cd "$(dirname "$0")" && pwd)"
OUT="${VCU_OUT:-$GEN/..}"
mkdir -p "$OUT" && cd "$OUT"
export VCU_OUT="$PWD"
KPY=/usr/bin/python3
P=vcu_baseboard
mkdir -p build docs lib
[ -f sym-lib-table ] || cp "$GEN/../sym-lib-table" "$GEN/../fp-lib-table" .

echo "== library, design data, schematic"
$KPY "$GEN/libgen.py"
$KPY "$GEN/design.py" | grep -v 'SINGLE-NODE' || true
$KPY "$GEN/project.py"
rm -f ${P}_[0-9][0-9]_*.kicad_sch
$KPY "$GEN/sch.py"

echo "== netlist comparison with design.py"
$KPY "$GEN/verify_sch.py"

echo "== isolation barrier in the circuit data"
$KPY "$GEN/barrier_check.py" | tail -1

echo "== ERC"
kicad-cli sch erc --severity-all --format json -o build/erc.json $P.kicad_sch >/dev/null
$KPY "$GEN/erc_brief.py" build/erc.json

echo "== overlapping texts and wires"
$KPY "$GEN/sch_overlap.py"

if [ -z "${VCU_BLOCKS:-}" ]; then
    echo "== schematic PDF"
    kicad-cli sch export pdf -o docs/${P}_schematic.pdf $P.kicad_sch >/dev/null
    echo "wrote docs/${P}_schematic.pdf"
fi
