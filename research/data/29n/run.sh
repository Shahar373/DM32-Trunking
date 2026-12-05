#!/bin/sh
# SPDX-License-Identifier: MIT
# Phase 10.15 (research/29n): builds the per-burst diagnostic, the model chip, the stale-tap combiner model and the
# driver characterization (against the overlay tree and against 31278dd3 exported from its history), and rewrites
# every table in this folder. Offline, synthetic data only. About a minute.
#   research/data/29n/run.sh [BUILDDIR]        default build/p1015/b
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
B=${1:-$ROOT/build/p1015/b}
OV=$ROOT/build/overlay/rx-only-sysmgr
[ -d "$OV/core" ] || OV=$("$ROOT/tools/overlay.sh" rx-only-sysmgr)
python3 "$ROOT/research/data/29n/p1015_run.py" "$OV" "$B" "$ROOT/research/data/29n"
cat "$ROOT/research/data/29n/driver.txt"
echo "tables in research/data/29n: scenarios.tsv medians.tsv threshold.tsv stalecomb.tsv driver.txt"
