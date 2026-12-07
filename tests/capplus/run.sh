#!/bin/sh
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# The Capacity Plus rest channel pilot (research/30, overlay patch 0015, docs/spec/capplus-rest.md in the overlay): builds
# the rx-only-capplus overlay (rx-only-sysmgr + 0015) and runs, host only, nothing near a radio:
#   1. the research kit (tests/capplus/kit) against the pinned core and the overlay: 21 vectors, 256 octet-2 values,
#      under ASan/UBSan too; the overlay's decoder is the kit's plus a candidate test, checked as text
#   2. the kit's own mock-driver probe (verify_driver_path.py) on the overlay
#   3. the overlay's unit tests (capplusTest, plain and sanitized; capplusViewTest with the switch and without)
#   4. the pilot through the production path (capplusRxTest): dmr_burst_t and register boundaries, Tier III TX on and
#      off, one under ASan/UBSan, and the negative control (every burst dropped: must fail)
#   5. RX-only: rxOnlyLab with the pilot built in
#   6. with the switch off on the same tree: the receive corpus (tests/rxpath), the RX-only tests, the views
#   7. the pilot's sources compiled without Tier III (CONFIG_DMR_TRUNK=0)
#   8. unless --no-upstream: upstream's whole host suite on the tree (switch off)
#   tests/capplus/run.sh [--no-upstream]
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OV=$("$ROOT/tools/overlay.sh" rx-only-capplus)
T=$OV/tests/host
LOG=$ROOT/build/capplus
rm -rf "$LOG"
mkdir -p "$LOG"
KIT=$ROOT/tests/capplus/kit
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
MK="-f Makefile -f $ROOT/tests/rxpath/rxpath.mk -f $ROOT/tests/rxonly/rxonly.mk -f $ROOT/tests/capplus/capplus.mk \
RPDIR=$ROOT/tests/rxpath CPDIR=$ROOT/tests/capplus RXDIR=$ROOT/tests/rxonly"
rc=0
step() { echo "# $*"; }
run() {		# run NAME CMD...: the log in $LOG/NAME.log, its last line shown
	name=$1
	shift
	if "$@" > "$LOG/$name.log" 2>&1; then
		echo "PASS $name: $(tail -n 1 "$LOG/$name.log")"
	else
		echo "FAIL $name (see $LOG/$name.log): $(tail -n 1 "$LOG/$name.log")"
		grep '^FAIL' "$LOG/$name.log" | head -n 5 || true
		rc=1
	fi
}

step "overlay rx-only-capplus at $(git -C "$OV" rev-parse --short=8 HEAD) on pin $(cat "$ROOT/upstream/RadioFoundry.pin" | cut -c1-8)"
step "1. research kit"
run kit-pinned-core python3 -I "$KIT/test_capplus_rest.py" "$ROOT/upstream/RadioFoundry/core"
run kit-overlay-core python3 -I "$KIT/test_capplus_rest.py" "$OV/core"
run kit-overlay-core-san env ASAN_OPTIONS=detect_leaks=0 python3 -I "$KIT/test_capplus_rest.py" "$OV/core" --sanitize
run kit-decoder-text python3 -I - "$KIT/capplus_rest.c" "$OV/core/dmr/capplus/capplus_rest.c" <<'PY'
import re, sys
kit, ov = (open(p).read() for p in sys.argv[1:3])
fn = re.search(r"bool capplus_rest_candidate\(.*?\n}\n\n", ov, re.S)
assert fn, "no capplus_rest_candidate in the overlay"
assert ov.replace(fn.group(0), "") == kit, "the overlay's decoder differs from the kit's beyond the candidate test"
print("the overlay's capplus_rest.c is the kit's plus capplus_rest_candidate")
PY
step "2. the kit's mock-driver probe"
run kit-driver-path python3 -I "$KIT/verify_driver_path.py" "$ROOT" "$OV"

step "3. overlay unit tests"
run overlay-unit make -C "$T" --no-print-directory -s run-capplus

step "4. the production path"
make -C "$T" --no-print-directory -s -j"$JOBS" $MK capplus-all > "$LOG/build.log" 2>&1 || { cat "$LOG/build.log"; exit 1; }
if grep -q 'warning:' "$LOG/build.log"; then
	echo "FAIL build warnings (see $LOG/build.log)"
	rc=1
fi
for t in capplusRxTest capplusRxTestT3Rx capplusRxTestInteg capplusRxTestIntegT3Rx; do
	run "$t" sh -c "cd '$T' && ./$t"
done
run capplusRxTestIntegSan sh -c "cd '$T' && ASAN_OPTIONS=detect_leaks=0 ./capplusRxTestIntegSan"
if (cd "$T" && ./capplusRxTestInteg --drop-bursts) > "$LOG/negative-control.log" 2>&1; then
	echo "FAIL negative control: the run passed with every driver burst dropped"
	rc=1
else
	echo "PASS negative control (every burst dropped, must fail): $(tail -n 1 "$LOG/negative-control.log")"
fi

step "5. RX-only with the pilot built in"
run rxOnlyLabCapplus sh -c "cd '$T' && ./rxOnlyLabCapplus"

step "6. switch off, same tree"
python3 "$ROOT/tools/dmr-rx-corpus.py" build --out "$LOG/corpus" > "$LOG/corpus.log"
make -C "$T" --no-print-directory -s -j"$JOBS" $MK rxpath-all rxonly-all t3ViewTest t3ViewTestMgr dmrRxViewTest \
	> "$LOG/build-off.log" 2>&1 || { cat "$LOG/build-off.log"; exit 1; }
for t in rxPathTest rxPathTestT3Rx rxPathTestInteg rxPathTestIntegT3Rx; do
	run "off-$t" sh -c "cd '$T' && ./$t '$LOG/corpus/corpus.txt'"
done
for t in rxOnlyLab rxOnlyControl rxOnlyLabT3Rx rxOnlyControlT3Rx t3ViewTest t3ViewTestMgr dmrRxViewTest; do
	run "off-$t" sh -c "cd '$T' && ./$t"
done

step "7. without Tier III (CONFIG_DMR_TRUNK=0): the pilot's host-compilable sources, no warning (radio_task.c needs FreeRTOS: the firmware build)"
C=$OV/core
for f in radio/radio_sm.c debuglink/debuglink_view.c dmr/call/dmr_call.c dmr/capplus/capplus_obs.c dmr/capplus/capplus_rest.c \
	debuglink/debuglink_view_capplus.c debuglink/debuglink_view_radio.c; do
	run "no-t3-$(basename "$f" .c)" sh -c "cd '$T' && cc -std=gnu99 -Wall -Wextra -Wno-unused-parameter -Werror -I'$C' \
		-I'$OV/drivers' -I'$OV/hal' -Iout/gen '-D__attribute__(x)=' -I. -DCONFIG_DMR_TRUNK=0 -DCONFIG_DMR_TRUNK_TX=0 \
		-DCONFIG_T3_MGR=0 -DCONFIG_CAPPLUS_REST=1 -DRFOUNDRY_LAB_NO_RF=1 -fsyntax-only '$C/$f' && echo compiled $f"
done

if [ "${1:-}" != --no-upstream ]; then
	step "8. upstream's host suite on the tree (switch off)"
	if make -C "$T" --no-print-directory -j"$JOBS" > "$LOG/upstream-suite.log" 2>&1; then
		echo "PASS upstream suite on the rx-only-capplus overlay"
	else
		echo "FAIL upstream suite on the rx-only-capplus overlay (see $LOG/upstream-suite.log)"
		rc=1
	fi
fi
[ $rc -eq 0 ] && echo "# capplus: all passed" || echo "# capplus: FAILED"
exit $rc
