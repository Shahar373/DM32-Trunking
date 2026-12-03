#!/bin/sh
# Fetches the pinned RadioFoundry submodule. Run once after cloning.
#   tools/bootstrap.sh            RadioFoundry only (enough for docs and host tests)
#   tools/bootstrap.sh --firmware also FreeRTOS-Kernel, the one nested submodule a DM-32UV image needs
#   tools/bootstrap.sh --all      every nested submodule (ST HAL, CMSIS, TinyUSB; about 100 MB more)
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
git submodule update --init upstream/RadioFoundry
case "${1:-}" in
"") ;;
--firmware) git -C upstream/RadioFoundry submodule update --init --depth 1 third_party/FreeRTOS-Kernel ;;
--all) git -C upstream/RadioFoundry submodule update --init ;;
*) echo "usage: $0 [--firmware|--all]" >&2; exit 2 ;;
esac
exec "$ROOT/tools/check-upstream-pin.sh"
