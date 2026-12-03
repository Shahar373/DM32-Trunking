#!/bin/sh
# Fetches upstream's pinned csky-elf GCC 14.2.0 without Docker: the toolchain layer of
# ghcr.io/radiofoundry/rfoundry-csky-gcc14:20261011b (upstream platform/hrc7000/platform.toml), checked by its
# SHA-256 digest, unpacked into DEST. The binaries are linked for Ubuntu 24.04 / glibc 2.39 and need
# libgmp10 libmpfr6 libmpc3 libisl23 libzstd1 (present wherever a host gcc is installed).
#   tools/fetch-csky-toolchain.sh [DEST]      default ~/.cache/dm32-trunking/csky-elf-14.2.0
# Prints the bin directory to put on PATH (or pass as CSKY_GCC_DIR=<dir>/).
set -eu
DEST=${1:-$HOME/.cache/dm32-trunking/csky-elf-14.2.0}
REPO=radiofoundry/rfoundry-csky-gcc14
TAG=20261011b
# The image's third layer: COPY of /opt/csky-elf (checked 2026-12-03)
LAYER=1375ddea5d102e07053d7b1989e717e1ad5a6c8889742e5be470f82db4f2c6b0
if [ -x "$DEST/opt/csky-elf/bin/csky-elf-gcc" ]; then echo "$DEST/opt/csky-elf/bin"; exit 0; fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
token=$(curl -fsS "https://ghcr.io/token?scope=repository:$REPO:pull" | python3 -c 'import sys, json; print(json.load(sys.stdin)["token"])')
# The tag must still list the pinned layer: a moved tag fails here rather than silently changing the compiler
curl -fsS -H "Authorization: Bearer $token" \
	-H 'Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json' \
	"https://ghcr.io/v2/$REPO/manifests/$TAG" > "$tmp/manifest.json"
grep -q "sha256:$LAYER" "$tmp/manifest.json" || { echo "fetch-csky: $REPO:$TAG no longer holds layer $LAYER" >&2; exit 1; }
echo "fetch-csky: downloading $REPO:$TAG toolchain layer (about 67 MB)" >&2
curl -fsSL -H "Authorization: Bearer $token" "https://ghcr.io/v2/$REPO/blobs/sha256:$LAYER" -o "$tmp/layer.tgz"
echo "$LAYER  $tmp/layer.tgz" | sha256sum -c --quiet - || { echo "fetch-csky: digest mismatch" >&2; exit 1; }
mkdir -p "$DEST"
tar -xzf "$tmp/layer.tgz" -C "$DEST" opt/csky-elf
"$DEST/opt/csky-elf/bin/csky-elf-gcc" --version | head -1 >&2
echo "$DEST/opt/csky-elf/bin"
