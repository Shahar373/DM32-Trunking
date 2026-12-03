#!/bin/sh
# Measures what each feature group costs on the unmodified upstream DM-32UV image: one build per line of a sweep file,
# each with that group switched off on the make command line (upstream's own CONFIG_ switches; nothing is edited).
# Build check only: nothing here talks to a radio, and no image is kept.
#   tools/fw-sweep.sh [SWEEP_FILE] [--out FILE]      default firmware/configs/feature-sweep.txt
# A sweep line is "name: CONFIG_A=n CONFIG_B=n ..."; "#" starts a comment. The line "baseline:" with no switches is the
# reference. Output: one tab-separated row per build: name, flash bytes, RAM bytes, .bss, .text, .rodata, switches.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
UP=$ROOT/upstream/RadioFoundry
SWEEP=$ROOT/firmware/configs/feature-sweep.txt
OUT=$ROOT/build/fw-sweep/sweep.tsv
while [ $# -gt 0 ]; do
	case $1 in
	--out) OUT=$2; shift 2 ;;
	-*) echo "usage: $0 [SWEEP_FILE] [--out FILE]" >&2; exit 2 ;;
	*) SWEEP=$1; shift ;;
	esac
done
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
command -v csky-elf-gcc > /dev/null || { echo "fw-sweep: csky-elf-gcc not on PATH (tools/fetch-csky-toolchain.sh)" >&2; exit 3; }
"$ROOT/tools/check-upstream-pin.sh"
mkdir -p "$(dirname "$OUT")"
printf 'name\tflash\tram\tbss\ttext\trodata\tswitches\n' > "$OUT"
bdir=build/dm32-sweep
grep -v '^[[:space:]]*#' "$SWEEP" | grep ':' | while IFS= read -r line; do
	name=${line%%:*}
	args=$(echo "${line#*:}" | sed 's/#.*//')
	rm -rf "${UP:?}/$bdir"
	# shellcheck disable=SC2086 # the switches are separate words
	if ! make -C "$UP" --no-print-directory -j"$JOBS" BOARD=dm32 BUILD=$bdir BUILD_SOURCE=fork \
		BUILD_SOURCE_REPO=Shahar373/DM32-Trunking $args > "$OUT.$name.log" 2>&1; then
		printf '%s\tFAILED\t\t\t\t\t%s\n' "$name" "$args" >> "$OUT"
		echo "fw-sweep: $name FAILED (see $OUT.$name.log)" >&2
		continue
	fi
	elf=$UP/$bdir/rfoundry_dm32.elf
	sz() { csky-elf-size -A "$elf" | awk -v s="$1" '$1 == s { print $2 }'; }
	flash=$(wc -c < "$UP/$bdir/rfoundry_dm32.bin")
	ram=$(sed -n 's/^ *RAM: *\([0-9]*\) B.*/\1/p' "$OUT.$name.log")
	printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$flash" "$ram" "$(sz .bss)" "$(sz .text)" "$(sz .rodata)" \
		"$(echo $args)" >> "$OUT"
	rm -f "$OUT.$name.log"
	echo "fw-sweep: $name flash $flash ram $ram"
done
rm -rf "${UP:?}/$bdir"
"$ROOT/tools/check-upstream-pin.sh"
echo "fw-sweep: $OUT"
