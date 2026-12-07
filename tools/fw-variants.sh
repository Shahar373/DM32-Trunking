#!/bin/sh
# Builds this project's DM-32UV firmware variants side by side, with the same report for each. Build check only:
# nothing here talks to a radio, and no image is ever flashed.
#   tools/fw-variants.sh [--out DIR] [--repro] [VARIANT...]      default: full minimal rx-only-lab rx-only-sysmgr rx-only-diag rx-only-freqdiag
#     full          upstream's default dm32 image, unmodified tree
#     minimal       unmodified tree, firmware/configs/dmr-minimal.cfg on the make command line
#     rx-only-lab   firmware/patches/rx-only applied to a copy of the tree (tools/overlay.sh), rx-only-lab.cfg
#     rx-only-sysmgr  firmware/patches/rx-only-sysmgr (the same no-RF patch, then the System Manager), rx-only-sysmgr.cfg
#     rx-only-diag  the same tree, rx-only-diag.cfg: profile B, the modem's receive counters (research/29i)
#     rx-only-freqdiag  the same tree, rx-only-freqdiag.cfg: profile C, B + the read-only frequency diagnostics (research/29j)
#     rx-only-capplus  firmware/patches/rx-only-capplus (rx-only-sysmgr, then the Capacity Plus pilot), rx-only-capplus.cfg:
#                   profile B + the pilot (research/30)
#     rx-only-capplus-off  the same tree, rx-only-diag.cfg: profile B, the pilot's switch off
#   --repro         build every variant a second time from a fresh copy at another path and compare SHA-256
# Per variant in DIR/<variant>/: config, build log, warnings, memory regions, sections, largest symbols, stack check,
# SHA-256, and for rx-only-lab the no-RF checks on the linked image (tools/check-no-rf.sh).
# Needs csky-elf-gcc on PATH (tools/fetch-csky-toolchain.sh) and every nested submodule (tools/bootstrap.sh --firmware).
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
UP=$ROOT/upstream/RadioFoundry
OUT=$ROOT/build/fw-variants
REPRO=0
VARIANTS=
while [ $# -gt 0 ]; do
	case $1 in
	--out) OUT=$2; shift 2 ;;
	--repro) REPRO=1; shift ;;
	full|minimal|rx-only-lab|rx-only-sysmgr|rx-only-diag|rx-only-freqdiag|rx-only-capplus|rx-only-capplus-off) VARIANTS="$VARIANTS $1"; shift ;;
	*) echo "usage: $0 [--out DIR] [--repro] [full|minimal|rx-only-lab|rx-only-sysmgr|rx-only-diag|rx-only-freqdiag|rx-only-capplus|rx-only-capplus-off ...]" >&2; exit 2 ;;
	esac
done
VARIANTS=${VARIANTS:-full minimal rx-only-lab rx-only-sysmgr rx-only-diag rx-only-freqdiag}
SRC="BUILD_SOURCE=fork BUILD_SOURCE_REPO=Shahar373/DM32-Trunking"
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
command -v csky-elf-gcc > /dev/null || { echo "fw-variants: csky-elf-gcc not on PATH (tools/fetch-csky-toolchain.sh)" >&2; exit 3; }
"$ROOT/tools/check-upstream-pin.sh"
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)

cfg_args() {	# cfg_args FILE: the CONFIG_ switches of a config file, @include followed
	d=$(dirname "$1")
	while IFS= read -r l || [ -n "$l" ]; do
		l=${l%%#*}
		case $l in
		@include*) cfg_args "$d/$(echo "${l#@include}" | tr -d ' \t')" ;;
		*CONFIG_*) echo "$l" | tr -d ' \t' ;;
		esac
	done < "$1"
}

tree_for() {	# tree_for VARIANT COPY: the source tree to build in; COPY=1 makes a fresh one at another path
	case $1 in
	rx-only-lab)
		if [ "$2" = 1 ]; then "$ROOT/tools/overlay.sh" rx-only "$TMP/rx-only"
		else "$ROOT/tools/overlay.sh" rx-only; fi ;;
	rx-only-sysmgr|rx-only-diag|rx-only-freqdiag)
		if [ "$2" = 1 ]; then "$ROOT/tools/overlay.sh" rx-only-sysmgr "$TMP/rx-only-sysmgr"
		else "$ROOT/tools/overlay.sh" rx-only-sysmgr; fi ;;
	rx-only-capplus|rx-only-capplus-off)
		if [ "$2" = 1 ]; then "$ROOT/tools/overlay.sh" rx-only-capplus "$TMP/rx-only-capplus"
		else "$ROOT/tools/overlay.sh" rx-only-capplus; fi ;;
	*)
		if [ "$2" = 1 ]; then
			pin=$(tr -d ' \r\n' < "$ROOT/upstream/RadioFoundry.pin")
			[ -d "$TMP/rf" ] || {
				git clone -q --no-checkout https://github.com/RadioFoundry/RadioFoundry.git "$TMP/rf"
				git -C "$TMP/rf" -c core.autocrlf=false checkout -q "$pin"
				git -C "$TMP/rf" -c core.autocrlf=false submodule update -q --init --depth 1 2> /dev/null \
					|| git -C "$TMP/rf" -c core.autocrlf=false submodule update -q --init
			}
			echo "$TMP/rf"
		else echo "$UP"; fi ;;
	esac
}

args_for() {
	case $1 in
	full) ;;
	minimal) cfg_args "$ROOT/firmware/configs/dmr-minimal.cfg" ;;
	rx-only-lab) cfg_args "$ROOT/firmware/configs/rx-only-lab.cfg" ;;
	rx-only-sysmgr) cfg_args "$ROOT/firmware/configs/rx-only-sysmgr.cfg" ;;
	rx-only-diag) cfg_args "$ROOT/firmware/configs/rx-only-diag.cfg" ;;
	rx-only-freqdiag) cfg_args "$ROOT/firmware/configs/rx-only-freqdiag.cfg" ;;
	rx-only-capplus) cfg_args "$ROOT/firmware/configs/rx-only-capplus.cfg" ;;
	rx-only-capplus-off) cfg_args "$ROOT/firmware/configs/rx-only-diag.cfg" ;;
	esac
}

build() {	# build VARIANT NAME TREE: the build directory is named after VARIANT, so a rebuild elsewhere matches
	v=$1; name=$2; tree=$3
	d=$OUT/$name; rm -rf "$d"; mkdir -p "$d"
	bdir=build/dm32-$v
	args=$(args_for "$v" | tr '\n' ' ')
	echo "$args" > "$d/switches.txt"
	rm -rf "${tree:?}/$bdir"
	# shellcheck disable=SC2086 # the switches are separate words
	make -C "$tree" --no-print-directory BOARD=dm32 BUILD=$bdir $SRC $args print-config > "$d/config.txt"
	# shellcheck disable=SC2086
	make -C "$tree" --no-print-directory -j"$JOBS" BOARD=dm32 BUILD=$bdir $SRC $args > "$d/build.log" 2>&1 \
		|| { tail -30 "$d/build.log" >&2; return 1; }
	grep -c 'warning:' "$d/build.log" > "$d/warnings.txt" || true
	sed -n '/^Memory region/,/^[^ ]/p' "$d/build.log" | grep -E 'Memory region|:' | grep -v csky > "$d/memory.txt"
	img=$tree/$bdir/rfoundry_dm32
	cp "$img.bin" "$img.elf" "$img.map" "$tree/$bdir/flags" "$tree/$bdir/version" "$d/"
	git -C "$tree" rev-parse HEAD > "$d/tree-commit.txt"
	csky-elf-size -A "$img.elf" > "$d/sections.txt"
	csky-elf-nm --size-sort -S -r -C "$img.elf" | head -60 > "$d/largest-symbols.txt"
	# shellcheck disable=SC2086
	make -C "$tree" --no-print-directory BOARD=dm32 BUILD=$bdir $SRC $args stack-check > "$d/stack-check.txt" 2>&1 \
		|| echo "stack-check exit $?" >> "$d/stack-check.txt"
	csky-elf-strip -g -o "$d/stripped.elf" "$img.elf"
	(cd "$d" && sha256sum rfoundry_dm32.bin rfoundry_dm32.elf rfoundry_dm32.map stripped.elf > sha256.txt)
	rm -f "$d/stripped.elf"
	if [ "$v" != full ] && [ "$v" != minimal ]; then
		"$ROOT/tools/check-no-rf.sh" "$img.elf" > "$d/no-rf-check.txt" 2>&1 || { cat "$d/no-rf-check.txt" >&2; return 1; }
	fi
	# The lab images go to the radio through the 111-sector update window (0xC000..0x7B000, research/29c)
	if [ "$v" != full ] && [ "$v" != minimal ]; then
		n=$(wc -c < "$d/rfoundry_dm32.bin")
		if [ "$n" -le 454656 ]; then echo "fits the 111-sector window: $n of 454656 B, $((454656 - n)) B left" > "$d/window.txt"
		else echo "fw-variants: $name: $n B, over the 111-sector window (454656 B)" >&2; return 1; fi
	fi
	rm -rf "${tree:?}/$bdir"
	echo "fw-variants: $name: $(head -1 "$d/sha256.txt" | cut -c1-16)... $(wc -c < "$d/rfoundry_dm32.bin") bytes"
}

# The System Manager's queue starts with the very same no-RF patch: a change to one and not the other is refused
cmp -s "$ROOT"/firmware/patches/rx-only/0001-*.patch "$ROOT"/firmware/patches/rx-only-sysmgr/0001-*.patch \
	|| { echo "fw-variants: firmware/patches/rx-only-sysmgr/0001 differs from rx-only's no-RF patch" >&2; exit 4; }
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
{
	echo "csky-elf-gcc: $(command -v csky-elf-gcc)"
	csky-elf-gcc --version | head -1
	echo "gcc sha256: $(sha256sum "$(command -v csky-elf-gcc)" | cut -d' ' -f1)"
	echo "upstream commit: $(git -C "$UP" rev-parse HEAD)"
	echo "rx-only patch queue: $(cat "$ROOT"/firmware/patches/rx-only/*.patch | sha256sum | cut -d' ' -f1)"
	echo "rx-only-sysmgr patch queue: $(cat "$ROOT"/firmware/patches/rx-only-sysmgr/*.patch | sha256sum | cut -d' ' -f1)"
	echo "rx-only-capplus patch queue (after its BASE): $(cat "$ROOT"/firmware/patches/rx-only-capplus/*.patch | sha256sum | cut -d' ' -f1)"
	echo "host: $(uname -srm)"
} > "$OUT/toolchain.txt"
for v in $VARIANTS; do
	build "$v" "$v" "$(tree_for "$v" 0)"
done
if [ $REPRO -eq 1 ]; then
	: > "$OUT/repro.txt"
	for v in $VARIANTS; do
		build "$v" "repro-$v" "$(tree_for "$v" 1)"
		for f in rfoundry_dm32.bin stripped.elf rfoundry_dm32.elf rfoundry_dm32.map; do
			a=$(grep " $f\$" "$OUT/$v/sha256.txt" | cut -d' ' -f1)
			b=$(grep " $f\$" "$OUT/repro-$v/sha256.txt" | cut -d' ' -f1)
			[ "$a" = "$b" ] && echo "$v $f: identical $a" || echo "$v $f: DIFFERENT $a vs $b"
		done >> "$OUT/repro.txt"
	done
	cat "$OUT/repro.txt"
fi
"$ROOT/tools/check-upstream-pin.sh"
echo "fw-variants: report in $OUT"
