#!/bin/sh
# The Tier III receive path through upstream's radio core and simulated modem, on synthetic sites from
# simulation/t3gen, in the lab RX-only build and the default build (tests/simcore/simCoreTest.c), end to end: camp on
# the TSCC, retune for each grant, voice frames to the vocoder on the recorded payload channel, return to the TSCC.
#   tests/simcore/run.sh            the scenarios in tests/simcore/scenarios.txt
#   tests/simcore/run.sh MANIFEST   one site or authorised recording
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OV=$("$ROOT/tools/overlay.sh" rx-only)
T=$OV/tests/host
OUT=$ROOT/build/simcore
mkdir -p "$OUT"
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
make -C "$ROOT/simulation" --no-print-directory -s OUT="$ROOT/build/sim" "$ROOT/build/sim/t3gen"
make -C "$T" --no-print-directory -s -j"$JOBS" -f Makefile -f "$ROOT/tests/simcore/simcore.mk" \
	SCDIR="$ROOT/tests/simcore" SIMDIR="$ROOT/simulation" simcore-all
rc=0
run_site() {	# name manifest [args]
	name=$1; man=$2; shift 2
	for b in simCoreLab simCoreDefault; do
		if (cd "$T" && "./$b" "$man" "$@") > "$OUT/$name.$b.log" 2>&1; then r=PASS; else r=FAIL; rc=1; fi
		printf '%-14s %-15s %s  %s\n' "$name" "$b" "$r" "$(grep -m1 'truth:' "$OUT/$name.$b.log" | sed 's/^simcore: truth: //')"
	done
}
if [ $# -ge 1 ]; then
	run_site site "$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
	cat "$OUT/site.simCoreLab.log" "$OUT/site.simCoreDefault.log"
	exit $rc
fi
grep -v '^#' "$ROOT/tests/simcore/scenarios.txt" | while IFS='|' read -r name gen sim; do
	name=$(echo $name)
	[ -n "$name" ] || continue
	mkdir -p "$OUT/$name"
	# shellcheck disable=SC2086
	"$ROOT/build/sim/t3gen" "$OUT/$name" $gen > /dev/null
	# shellcheck disable=SC2086
	run_site "$name" "$OUT/$name/manifest.txt" $sim
done
