#!/bin/sh
# SPDX-License-Identifier: MIT
# Phase 10.12-10.13: builds the RX-only System Manager overlay, writes the receive corpus (tools/dmr-rx-corpus.py) and
# replays it into the radio core and Tier III engine on the host, with Tier III TX on (upstream default) and off.
#   tests/rxpath/run.sh
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OV=$("$ROOT/tools/overlay.sh" rx-only-sysmgr)
T=$OV/tests/host
LOG=$ROOT/build/rxpath
mkdir -p "$LOG"
python3 "$ROOT/tools/dmr-rx-corpus.py" build --out "$LOG/corpus" > "$LOG/corpus.log"
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
make -C "$T" --no-print-directory -s -j"$JOBS" -f Makefile -f "$ROOT/tests/rxpath/rxpath.mk" RPDIR="$ROOT/tests/rxpath" rxpath-all
rc=0
# Phase 10.13: the dmr_burst_t boundary with the exact clock (and the 10.12 clock, for comparison), then the register
# boundary through the production HR_C7000 driver; and its negative control, which must fail
for t in rxPathTest rxPathTestT3Rx rxPathTestInteg rxPathTestIntegT3Rx; do
	(cd "$T" && "./$t" "$LOG/corpus/corpus.txt") > "$LOG/$t.log" 2>&1 || rc=1
	tail -n 1 "$LOG/$t.log"
	grep '^FAIL' "$LOG/$t.log" || true
done
(cd "$T" && ./rxPathTest "$LOG/corpus/corpus.txt" --clock legacy) > "$LOG/rxPathTest-legacy.log" 2>&1 || rc=1
tail -n 1 "$LOG/rxPathTest-legacy.log"
if (cd "$T" && ./rxPathTestInteg "$LOG/corpus/corpus.txt" --drop-bursts) > "$LOG/rxPathTestInteg-drop.log" 2>&1; then
	echo "FAIL negative control: the scenarios passed with every driver burst dropped"
	rc=1
else
	echo "negative control: $(tail -n 1 "$LOG/rxPathTestInteg-drop.log")"
fi
exit $rc
