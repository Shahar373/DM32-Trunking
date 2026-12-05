#!/bin/sh
# SPDX-License-Identifier: MIT
# Phase 10.14 (research/29m): rebuilds the harnesses against the Patch 0014 overlay tree and reruns every experiment.
# Offline, synthetic data only. About 45 minutes on four cores (the waveform sets dominate).
#   research/data/29m/run.sh [OUTDIR]        default build/p1014
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
D=$ROOT/research/data/29m
B=${1:-$ROOT/build/p1014}
OV=$ROOT/build/overlay/rx-only-sysmgr
[ -d "$OV/core" ] || OV=$("$ROOT/tools/overlay.sh" rx-only-sysmgr)
mkdir -p "$B"
FEC=$OV/core/dmr/fec
# Track A: the 10.13 model, unmodified, must give its committed table byte for byte
cc -O2 -I"$OV/core" -o "$B/fd" "$ROOT/research/data/29l/fieldDiscriminator.c" "$FEC/dmrSoftComb.c" "$FEC/dmrFec.c" -lm
"$B/fd" > "$B/fieldDiscriminator.tsv"
cmp "$B/fieldDiscriminator.tsv" "$ROOT/research/data/29l/fieldDiscriminator.tsv" && echo "29l table: identical"
cc -O2 -Wall -I"$OV/core" -o "$B/softRun" "$D/softRun.c" "$FEC/dmrSoftComb.c" "$FEC/dmrFec.c"
cc -O2 -Wall -I"$OV/core" -o "$B/bptcConfusion" "$D/bptcConfusion.c" "$FEC/dmrFec.c" "$OV/core/dmr/trunk/t3_pdu.c" \
	"$OV/core/dmr/call/dmr_lc.c"
python3 "$D/p1014_synth.py" vectors "$B/vectors.txt" 2000
"$B/bptcConfusion" "$B/vectors.txt" 20 > "$B/bptcConfusion.tsv"
cc -O2 -Wall -I"$OV/core" -o "$B/repeatWrong" "$D/repeatWrong.c" "$FEC/dmrSoftComb.c" "$FEC/dmrFec.c" -lm
"$B/repeatWrong" 200 > "$B/repeatWrong.tsv"
(cd "$D" && python3 p1014_run.py "$B/softRun" "$B/runs.tsv")
python3 "$D/p1014_stats.py" "$B/runs.tsv" --ref "$ROOT/research/data/29l/fieldDiscriminator.tsv" --out "$B/stats"
echo "results in $B: bptcConfusion.tsv, stats/summary.md, stats/ranking.tsv, stats/replication.tsv, stats/points.tsv"
