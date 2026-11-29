#!/bin/sh
# make_expected.sh - rebuild testdata/*.expected from the C decoder.
#
# Compiles crates/pmac/tests/reference/pmac_ref.c with the C decoder the car runs
# (speaker/pmac.c) and runs every log in testdata/ through it. The result is what
# `cargo test` compares the Rust crate against, so run this after changing a log,
# the C decoder or the telemetry message, and commit the new .expected files.
#
#   scripts/make_expected.sh
set -eu

rust=$(cd "$(dirname "$0")/.." && pwd)
ecu=$(cd "$rust/.." && pwd)
bin=$(mktemp)
trap 'rm -f "$bin"' EXIT

gcc -O2 -Wall -Wextra -I"$ecu/speaker" -I"$ecu/vtx/mavlink_vtx/comms" \
    -o "$bin" "$rust/crates/pmac/tests/reference/pmac_ref.c" "$ecu/speaker/pmac.c"

for log in "$rust"/testdata/*.log; do
    "$bin" "$log" > "${log%.log}.expected"
    echo "${log%.log}.expected: $(wc -l < "${log%.log}.expected") lines"
done
