#!/bin/sh
# Runs every scenario of simulation/scenarios.txt: t3gen writes the site, t3sim runs the engine on it with a trace and
# checks it against the ground truth. Exit 1 if any scenario fails. research/11_SIMULATION_ARCHITECTURE.md.
#   simulation/suite.sh BINDIR OUTDIR [SCENARIOS]
set -eu
BIN=${1:?bindir}; OUT=${2:?outdir}; LIST=${3:-$(dirname "$0")/scenarios.txt}
mkdir -p "$OUT"
printf 'scenario\tresult\tsummary\n' > "$OUT/suite.tsv"
fail=0
grep -v '^#' "$LIST" | grep -v '^[[:space:]]*$' | while IFS='|' read -r name gen sim; do
	name=$(echo "$name" | tr -d ' ')
	d=$OUT/$name
	rm -rf "$d"; mkdir -p "$d"
	# shellcheck disable=SC2086 # options are separate words
	"$BIN/t3gen" "$d" $gen > "$d/gen.log"
	# shellcheck disable=SC2086
	if "$BIN/t3sim" "$d/manifest.txt" --trace "$d/trace.jsonl" $sim > "$d/sim.log" 2>&1; then r=PASS; else r=FAIL; fi
	s=$(grep '^t3sim: truth:' "$d/sim.log" | sed 's/^t3sim: truth: //' || true)
	printf '%s\t%s\t%s\n' "$name" "$r" "${s:-$(tail -1 "$d/sim.log")}" >> "$OUT/suite.tsv"
	printf '%-14s %s  %s\n' "$name" "$r" "$s"
	[ $r = PASS ] || { cat "$d/sim.log"; echo FAIL > "$OUT/failed"; }
done
[ ! -e "$OUT/failed" ] || { rm -f "$OUT/failed"; echo "suite: FAILED"; exit 1; }
echo "suite: all scenarios passed ($OUT/suite.tsv)"
