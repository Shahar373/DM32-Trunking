#!/bin/sh
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# Packs the lab RX-only image for the Windows install kit (hardware/install-kit): the raw image, its manifest, the
# no-RF check and SHA256SUMS, as build/install-package/dm32-rx-only-lab-<sha8>.zip. Nothing here talks to a radio.
#   tools/make-install-package.sh [--check]
# Needs build/fw-variants/rx-only-lab from `make fw-variants-repro` (both builds of the image identical). The image's
# SHA-256 must equal hardware/install-kit/MANIFEST.txt, the copy the install script trusts; --check only compares.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
V=$ROOT/build/fw-variants
B=$V/rx-only-lab
MAN=$ROOT/hardware/install-kit/MANIFEST.txt
IMG=$B/rfoundry_dm32.bin
[ -f "$IMG" ] || { echo "make-install-package: no $IMG (make fw-variants-repro)" >&2; exit 3; }
grep -q '^rx-only-lab rfoundry_dm32.bin: identical ' "$V/repro.txt" \
	|| { echo "make-install-package: the lab image is not shown reproducible in $V/repro.txt" >&2; exit 1; }
grep -q '^check-no-rf: PASS' "$B/no-rf-check.txt" || { echo "make-install-package: no-RF check did not pass" >&2; exit 1; }
sha=$(sha256sum "$IMG" | cut -d' ' -f1)
want=$(sed -n 's/^image-sha256: *//p' "$MAN")
[ "$sha" = "$want" ] || { echo "make-install-package: image $sha differs from MANIFEST.txt $want" >&2; exit 1; }
echo "image $sha matches hardware/install-kit/MANIFEST.txt"
[ "${1:-}" = --check ] && exit 0

name=dm32-rx-only-lab-$(echo "$sha" | cut -c1-8)
out=$ROOT/build/install-package/$name
rm -rf "$out" "$out.zip"
mkdir -p "$out"
cp "$IMG" "$out/rfoundry_dm32_rx-only-lab.bin"
cp "$MAN" "$out/MANIFEST.txt"
cp "$B/no-rf-check.txt" "$B/switches.txt" "$B/version" "$B/memory.txt" "$out/"
cp "$V/toolchain.txt" "$out/toolchain.txt"
(cd "$out" && sha256sum rfoundry_dm32_rx-only-lab.bin MANIFEST.txt no-rf-check.txt switches.txt version memory.txt \
	toolchain.txt > SHA256SUMS.txt)
(cd "$out/.." && rm -f "$name.zip" && python3 -c "
import sys, zipfile, os
d = sys.argv[1]
with zipfile.ZipFile(d + '.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir(d)):
        i = zipfile.ZipInfo(d + '/' + f, date_time=(2026, 1, 1, 0, 0, 0))   # fixed time: the zip is reproducible too
        i.compress_type = zipfile.ZIP_DEFLATED
        i.external_attr = 0o644 << 16
        z.writestr(i, open(os.path.join(d, f), 'rb').read())
" "$name")
echo "package: $out.zip"
sha256sum "$out.zip"
