#!/bin/sh
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Builds the System Manager overlay (tools/overlay.sh rx-only-sysmgr: the no-RF patch, then the manager) and runs, in
# it: the manager's screen and profile tests (tests/host/t3mgrTest, the patch's own), the records it encodes checked
# byte for byte against tools/dm32-t3-records.py, the RX-only transmit-attempt tests (the same no-RF patch must still
# hold), and upstream's UI flows (the Tools list and the text entry the manager reuses). Screens go to
# build/sysmgr/shots. Nothing here touches a radio.
#   tests/sysmgr/run.sh [--no-upstream]     --no-upstream: skip upstream's whole host suite on the tree
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OV=$("$ROOT/tools/overlay.sh" rx-only-sysmgr)
T=$OV/tests/host
LOG=$ROOT/build/sysmgr
rm -rf "$LOG"
mkdir -p "$LOG/shots"
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
rc=0
make -C "$T" --no-print-directory -s -j"$JOBS" t3mgrTest uiFlowTest
(cd "$T" && ./t3mgrTest --shots "$LOG/shots") > "$LOG/t3mgrTest.log" 2>&1 || rc=1
tail -1 "$LOG/t3mgrTest.log"
grep -E '^(FAIL|LAYOUT)' "$LOG/t3mgrTest.log" || true
(cd "$T" && ./t3mgrTest --records) > "$LOG/records.json"
python3 "$ROOT/tests/sysmgr/check_records.py" "$LOG/records.json" || rc=1
python3 "$ROOT/tests/sysmgr/check_records.py" --roundtrip "$T/t3mgrTest" "$ROOT/docs/sysmgr-profiles" > "$LOG/roundtrip.log" 2>&1 || rc=1
tail -1 "$LOG/roundtrip.log"
grep '^FAIL' "$LOG/roundtrip.log" || true
(cd "$T" && ./uiFlowTest) > "$LOG/uiFlowTest.log" 2>&1 && echo "# upstream uiFlowTest on the overlay: PASSED" \
	|| { echo "# upstream uiFlowTest on the overlay: FAILED (see $LOG/uiFlowTest.log)"; rc=1; }
make -C "$T" --no-print-directory -s -j"$JOBS" -f Makefile -f "$ROOT/tests/rxonly/rxonly.mk" RXDIR="$ROOT/tests/rxonly" rxonly-all
for t in rxOnlyLab rxOnlyControl rxOnlyLabT3Rx rxOnlyControlT3Rx; do
	(cd "$T" && "./$t") > "$LOG/$t.log" 2>&1 || rc=1
	echo "# $t: $(tail -1 "$LOG/$t.log")"
done
python3 "$OV/tools/i18n.py" --check --allow-pending > "$LOG/i18n.log" 2>&1 && echo "# i18n catalogs: in step (translations pending)" \
	|| { echo "# i18n: FAILED (see $LOG/i18n.log)"; rc=1; }
if [ "${1:-}" != --no-upstream ]; then
	make -C "$T" --no-print-directory -j"$JOBS" > "$LOG/upstream-suite.log" 2>&1 && echo "# upstream suite on the overlay: PASSED" \
		|| { echo "# upstream suite on the overlay: FAILED (see $LOG/upstream-suite.log)"; rc=1; }
fi
[ $rc -eq 0 ] && echo "# sysmgr: all passed" || echo "# sysmgr: FAILED"
exit $rc
