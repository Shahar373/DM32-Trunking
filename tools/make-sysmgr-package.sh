#!/bin/sh
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Packs the System Manager application image for the Windows upgrade kit (hardware/sysmgr-kit): the raw image, its
# manifest, the layout check against the installed lab image, the no-RF check, the stack check and SHA256SUMS, as
# build/install-package/dm32-rx-only-sysmgr-<sha8>.zip. No codec, no stock bytes: the owner merges the codec on their
# own PC (New-Dm32SysmgrCodecImage.ps1). Nothing here talks to a radio.
#   tools/make-sysmgr-package.sh [--update|--p103] [--check]
# Needs build/fw-variants/rx-only-lab and rx-only-sysmgr from `make fw-variants-repro`, and csky-elf-nm on PATH for the
# layout check. The image's SHA-256 must equal hardware/sysmgr-kit/SYSMGR_MANIFEST.txt; --check only checks.
# --update: the Phase 10 update image instead (SYSMGR_UPDATE_MANIFEST.txt, research/29), packed as
# dm32-rx-only-sysmgr-p10-<sha8>.zip with tools/dm32-sysmgr-update-prep.py's inputs named in the manifest.
# --p103: the Phase 10.3 update image (hardware/sysmgr-p103-kit/SYSMGR_P103_MANIFEST.txt, research/29c), packed as
# dm32-rx-only-sysmgr-p103-<sha8>.zip with the Phase 10 -> 10.3 kit.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
V=$ROOT/build/fw-variants
B=$V/rx-only-sysmgr
L=$V/rx-only-lab
MAN=$ROOT/hardware/sysmgr-kit/SYSMGR_MANIFEST.txt
LABKEY=baseline-app-sha256
PFX=dm32-rx-only-sysmgr
OUTIMG=rfoundry_dm32_rx-only-sysmgr.bin
if [ "${1:-}" = --update ]; then
	shift
	MAN=$ROOT/hardware/sysmgr-kit/SYSMGR_UPDATE_MANIFEST.txt
	LABKEY=lab-app-sha256
	PFX=dm32-rx-only-sysmgr-p10
	OUTIMG=rfoundry_dm32_rx-only-sysmgr-p10.bin
elif [ "${1:-}" = --p103 ]; then
	shift
	MAN=$ROOT/hardware/sysmgr-p103-kit/SYSMGR_P103_MANIFEST.txt
	LABKEY=lab-app-sha256
	PFX=dm32-rx-only-sysmgr-p103
	OUTIMG=rfoundry_dm32_rx-only-sysmgr-p103.bin
fi
MN=$(basename "$MAN")
IMG=$B/rfoundry_dm32.bin
die() { echo "make-sysmgr-package: $*" >&2; exit 1; }
[ -f "$IMG" ] || { echo "make-sysmgr-package: no $IMG (make fw-variants-repro)" >&2; exit 3; }
[ -f "$L/rfoundry_dm32.elf" ] || { echo "make-sysmgr-package: no $L (make fw-variants-repro)" >&2; exit 3; }
sha=$(sha256sum "$IMG" | cut -d' ' -f1)
grep -q "^rx-only-sysmgr rfoundry_dm32.bin: identical $sha\$" "$V/repro.txt" || die "this image is not shown reproducible in $V/repro.txt"
grep -q '^check-no-rf: PASS' "$B/no-rf-check.txt" || die "no-RF check did not pass"
[ "$(tr -d ' \n\r' < "$B/warnings.txt")" = 0 ] || die "the build has warnings ($B/warnings.txt)"
want=$(sed -n 's/^image-sha256: *//p' "$MAN")
[ "$sha" = "$want" ] || die "image $sha differs from $MN $want"
size=$(wc -c < "$IMG" | tr -d ' ')
[ "$size" = "$(sed -n 's/^image-size: *//p' "$MAN")" ] || die "image size $size differs from $MN"
lab=$(sha256sum "$L/rfoundry_dm32.bin" | cut -d' ' -f1)
[ "$lab" = "$(sed -n "s/^$LABKEY: *//p" "$MAN")" ] || die "the lab image built here is not the installed baseline"

# Layout: the application ends in a sector below the codec slot, and the codec windows the firmware links (slot, run
# window, table window, modem SRAM) are the same as in the installed lab image, so the owner's slot runs unchanged
NM=${NM:-csky-elf-nm}
command -v "$NM" >/dev/null || die "$NM not on PATH (tools/fetch-csky-toolchain.sh)"
syms() { "$NM" "$1" | awk '$3 ~ /^__(codec_(run_lo|run_hi|slot|slot_end|tab_lo|tab_hi)|modem_bss_(lo|hi)|modem_pcm_end)$/ {print $3, $1}' | sort; }
LAY=$B/layout.txt
{
	echo "# rx-only-sysmgr against the installed rx-only-lab image: the codec windows both link, and where the image ends"
	syms "$B/rfoundry_dm32.elf" | sed 's/^/sysmgr /'
	syms "$L/rfoundry_dm32.elf" | sed 's/^/lab    /'
} > "$LAY"
[ "$(syms "$B/rfoundry_dm32.elf")" = "$(syms "$L/rfoundry_dm32.elf")" ] || die "codec windows differ from the lab image's: $LAY"
[ "$(syms "$B/rfoundry_dm32.elf" | wc -l)" -eq 9 ] || die "codec window symbols missing: $LAY"
slot=$(syms "$B/rfoundry_dm32.elf" | awk '$1=="__codec_slot" {print $2}')
[ "$slot" = "030e8000" ] || die "codec slot at 0x$slot, not 0x030E8000"
end=$((0xC000 + size))
last=$(( (end + 4095) / 4096 * 4096 ))
[ $last -le $((0xE8000)) ] || die "the application (to 0x$(printf %X $end)) reaches the codec slot"
printf 'application 0x00C000..0x%06X, sectors to 0x%06X; codec slot 0x0E8000..0x100000; %d bytes, %d sectors between\n' \
	"$end" "$last" $((0xE8000 - end)) $(( (0xE8000 - last) / 4096 )) >> "$LAY"
echo "codec windows identical to the lab image; sectors end at 0x$(printf %X $last), slot at 0xE8000" >> "$LAY"
tail -2 "$LAY"
echo "image $sha matches ${MAN#$ROOT/}"
[ "${1:-}" = --check ] && exit 0

name=$PFX-$(echo "$sha" | cut -c1-8)
out=$ROOT/build/install-package/$name
rm -rf "$out" "$out.zip"
mkdir -p "$out"
cp "$IMG" "$out/$OUTIMG"
cp "$MAN" "$out/$MN"
cp "$B/no-rf-check.txt" "$B/switches.txt" "$B/version" "$B/memory.txt" "$B/stack-check.txt" "$LAY" "$out/"
cp "$V/toolchain.txt" "$out/toolchain.txt"
if [ "$PFX" = dm32-rx-only-sysmgr-p10 ]; then
	# The Windows kit and its documents, for the record: the owner runs the kit from the Git clone (INSTALL_GUIDE_HE.md),
	# which also holds ..\sysmgr-kit, ..\windows-kit and tools\. kit-commit.txt names the commit they come from.
	mkdir -p "$out/upgrade-kit" "$out/docs"
	cp "$ROOT"/hardware/sysmgr-update-kit/* "$out/upgrade-kit/"
	cp "$ROOT/docs/sysmgr-update-plan.md" "$ROOT/docs/sysmgr-profile-migration.md" "$ROOT/docs/hardware-acceptance-p10.md" "$out/docs/"
	{ git -C "$ROOT" rev-parse HEAD; git -C "$ROOT" status --porcelain -- hardware/sysmgr-update-kit docs tools | sed 's/^/uncommitted: /'; } > "$out/kit-commit.txt"
elif [ "$PFX" = dm32-rx-only-sysmgr-p103 ]; then
	# The Phase 10 -> 10.3 kit and its documents, for the record (the owner runs it from the Git clone, which also
	# holds ..\sysmgr-update-kit, ..\sysmgr-kit, ..\windows-kit and tools\); kit-commit.txt names the commit.
	mkdir -p "$out/upgrade-kit" "$out/docs"
	cp "$ROOT"/hardware/sysmgr-p103-kit/* "$out/upgrade-kit/"
	cp "$ROOT/docs/hardware-acceptance-p103.md" "$ROOT/docs/sysmgr-profile-migration.md" \
		"$ROOT/research/29b_PHASE10_2_PLAN_BUG.md" "$ROOT/research/29c_PHASE10_3_UPGRADE_KIT.md" "$out/docs/"
	{ git -C "$ROOT" rev-parse HEAD; git -C "$ROOT" status --porcelain -- hardware/sysmgr-p103-kit hardware/sysmgr-update-kit docs research tools | sed 's/^/uncommitted: /'; } > "$out/kit-commit.txt"
fi
(cd "$out" && find . -type f ! -name SHA256SUMS.txt | sed 's|^\./||' | LC_ALL=C sort | xargs sha256sum > SHA256SUMS.txt)
(cd "$out/.." && rm -f "$name.zip" && python3 -c "
import sys, zipfile, os
d = sys.argv[1]
with zipfile.ZipFile(d + '.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    files = sorted(os.path.relpath(os.path.join(r, f), d).replace(os.sep, '/') for r, _, fs in os.walk(d) for f in fs)
    for f in files:
        i = zipfile.ZipInfo(d + '/' + f, date_time=(2026, 1, 1, 0, 0, 0))   # fixed time: the zip is reproducible too
        i.compress_type = zipfile.ZIP_DEFLATED
        i.external_attr = 0o644 << 16
        z.writestr(i, open(os.path.join(d, f), 'rb').read())
" "$name")
echo "package: $out.zip"
sha256sum "$out.zip"
