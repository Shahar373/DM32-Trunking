#!/bin/sh
# Builds the RX-only overlay (tools/overlay.sh rx-only) and runs this project's RX-only host tests in it, then the
# upstream host suite on the patched tree, to show the patch changes nothing when the switch is off (its default).
#   tests/rxonly/run.sh [--no-upstream]
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OV=$("$ROOT/tools/overlay.sh" rx-only)
T=$OV/tests/host
LOG=$ROOT/build/rxonly	# outside the overlay, which the next overlay.sh run replaces
mkdir -p "$LOG"
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
make -C "$T" --no-print-directory -s -j"$JOBS" -f Makefile -f "$ROOT/tests/rxonly/rxonly.mk" RXDIR="$ROOT/tests/rxonly" rxonly-all
rc=0
for t in rxOnlyLab rxOnlyControl rxOnlyLabT3Rx rxOnlyControlT3Rx; do
	(cd "$T" && "./$t") > "$LOG/$t.log" 2>&1 || rc=1
	cat "$LOG/$t.log"
done
if [ "${1:-}" != --no-upstream ]; then
	echo "# upstream host suite on the patched tree (switch off)"
	make -C "$T" --no-print-directory -j"$JOBS" > "$LOG/upstream-suite.log" 2>&1 && echo "# upstream suite on the overlay: PASSED" \
		|| { echo "# upstream suite on the overlay: FAILED (see $LOG/upstream-suite.log)"; rc=1; }
fi
exit $rc
