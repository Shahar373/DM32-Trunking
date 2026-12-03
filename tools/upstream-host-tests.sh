#!/bin/sh
# Runs RadioFoundry's own host tests from the pinned, unmodified submodule. Nothing here touches a radio.
#   tools/upstream-host-tests.sh t3     the DMR Tier III trunking tests (seconds)
#   tools/upstream-host-tests.sh all    upstream's whole host suite (minutes)
# The test binaries land in upstream/RadioFoundry/tests/host, which upstream's .gitignore covers.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
"$ROOT/tools/check-upstream-pin.sh"
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
T=$ROOT/upstream/RadioFoundry/tests/host
case "${1:-t3}" in
t3) make -C "$T" -j"$JOBS" run-t3pdu run-t3ms run-t3access run-t3site run-t3replay run-t3cp run-t3view ;;
all) make -C "$T" -j"$JOBS" ;;
*) echo "usage: $0 [t3|all]" >&2; exit 2 ;;
esac
"$ROOT/tools/check-upstream-pin.sh"
