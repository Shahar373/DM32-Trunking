#!/bin/sh
# Builds the UNMODIFIED upstream DM-32UV image in two configurations and writes a baseline report. Build check only:
# nothing here talks to a radio, and the images are never flashed.
#   tools/fw-baseline.sh [--out DIR] [--repro]
#     default  make BOARD=dm32                         (upstream's defaults: Tier III access on)
#     rxonly   make BOARD=dm32 CONFIG_DMR_TRUNK_TX=n   (a listen-only trunking receiver)
#   --repro    also rebuild "default" from a fresh clone at another path and compare the SHA-256 sums
# Needs csky-elf-gcc on PATH (tools/fetch-csky-toolchain.sh) and every nested submodule (tools/bootstrap.sh --firmware).
# BUILD_SOURCE is fixed so that the image does not depend on where it is built (upstream tools/build_source.py would
# otherwise stamp "local", "fork" or "unknown" from the environment).
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
UP=$ROOT/upstream/RadioFoundry
OUT=$ROOT/build/fw-baseline
REPRO=0
while [ $# -gt 0 ]; do
	case $1 in
	--out) OUT=$2; shift 2 ;;
	--repro) REPRO=1; shift ;;
	*) echo "usage: $0 [--out DIR] [--repro]" >&2; exit 2 ;;
	esac
done
SRC="BUILD_SOURCE=fork BUILD_SOURCE_REPO=Shahar373/DM32-Trunking"
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
command -v csky-elf-gcc > /dev/null || { echo "fw-baseline: csky-elf-gcc not on PATH (tools/fetch-csky-toolchain.sh)" >&2; exit 3; }
"$ROOT/tools/check-upstream-pin.sh"
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)

{
	echo "csky-elf-gcc: $(command -v csky-elf-gcc)"
	csky-elf-gcc --version | head -1
	csky-elf-ld --version | head -1
	echo "gcc sha256: $(sha256sum "$(command -v csky-elf-gcc)" | cut -d' ' -f1)"
	echo "pinned by upstream: $("$UP/tools/platform_toolchain.sh" hrc7000 version 2>/dev/null || echo ?)"
	echo "upstream commit: $(git -C "$UP" rev-parse HEAD)"
	git -C "$UP" submodule status
	echo "host: $(uname -srm)"
} > "$OUT/toolchain.txt" 2>&1

build() {	# build NAME CONFIG TREE [make args...]: CONFIG names the build directory, so a rebuild of one
	name=$1; cfg=$2; tree=$3; shift 3	# configuration elsewhere uses the same relative paths
	d=$OUT/$name; mkdir -p "$d"
	bdir=build/dm32-baseline-$cfg
	rm -rf "$tree/$bdir"
	make -C "$tree" --no-print-directory BOARD=dm32 BUILD=$bdir $SRC "$@" print-config > "$d/config.txt"
	make -C "$tree" --no-print-directory -j"$JOBS" BOARD=dm32 BUILD=$bdir $SRC "$@" > "$d/build.log" 2>&1 \
		|| { tail -30 "$d/build.log" >&2; return 1; }
	grep -c 'warning:' "$d/build.log" > "$d/warnings.txt" || true
	sed -n '/^Memory region/,/^[^ ]/p' "$d/build.log" | grep -E 'Memory region|:' | grep -v csky > "$d/memory.txt"
	img=$tree/$bdir/rfoundry_dm32
	cp "$img.bin" "$img.elf" "$img.map" "$tree/$bdir/flags" "$tree/$bdir/version" "$d/"
	csky-elf-size -A "$img.elf" > "$d/sections.txt"
	csky-elf-readelf -S -W "$img.elf" > "$d/readelf-sections.txt"
	csky-elf-nm --size-sort -S -r -C "$img.elf" | head -60 > "$d/largest-symbols.txt"
	make -C "$tree" --no-print-directory BOARD=dm32 BUILD=$bdir $SRC "$@" stack-check > "$d/stack-check.txt" 2>&1 \
		|| echo "stack-check exit $?" >> "$d/stack-check.txt"
	(cd "$d" && sha256sum rfoundry_dm32.bin rfoundry_dm32.elf rfoundry_dm32.map > sha256.txt)
	rm -rf "$tree/$bdir"
	echo "fw-baseline: $name: $(cut -c1-16 "$d/sha256.txt" | head -1)... $(wc -c < "$d/rfoundry_dm32.bin") bytes"
}

build default default "$UP"
build rxonly rxonly "$UP" CONFIG_DMR_TRUNK_TX=n

if [ $REPRO -eq 1 ]; then
	tmp=$(mktemp -d)
	trap 'rm -rf "$tmp"' EXIT
	pin=$(tr -d ' \r\n' < "$ROOT/upstream/RadioFoundry.pin")
	git clone -q --no-checkout https://github.com/RadioFoundry/RadioFoundry.git "$tmp/rf"
	git -C "$tmp/rf" -c core.autocrlf=false checkout -q "$pin"
	git -C "$tmp/rf" -c core.autocrlf=false submodule update -q --init --depth 1 2> /dev/null \
		|| git -C "$tmp/rf" -c core.autocrlf=false submodule update -q --init
	build repro-default default "$tmp/rf"
	{
		echo "fresh clone of https://github.com/RadioFoundry/RadioFoundry.git at $pin, built at $tmp/rf"
		for f in rfoundry_dm32.bin rfoundry_dm32.elf rfoundry_dm32.map; do
			a=$(grep " $f\$" "$OUT/default/sha256.txt" | cut -d' ' -f1)
			b=$(grep " $f\$" "$OUT/repro-default/sha256.txt" | cut -d' ' -f1)
			[ "$a" = "$b" ] && echo "$f: identical $a" || echo "$f: DIFFERENT $a vs $b"
		done
		# DWARF names the absolute build directory once (DW_AT_comp_dir), so a full ELF from another path differs:
		# compare it without debug info too
		csky-elf-strip -g -o "$tmp/a.elf" "$OUT/default/rfoundry_dm32.elf"
		csky-elf-strip -g -o "$tmp/b.elf" "$OUT/repro-default/rfoundry_dm32.elf"
		a=$(sha256sum < "$tmp/a.elf" | cut -d' ' -f1); b=$(sha256sum < "$tmp/b.elf" | cut -d' ' -f1)
		[ "$a" = "$b" ] && echo "elf without debug info: identical $a" || echo "elf without debug info: DIFFERENT $a vs $b"
	} > "$OUT/repro.txt"
	cat "$OUT/repro.txt"
fi
"$ROOT/tools/check-upstream-pin.sh"
echo "fw-baseline: report in $OUT"
