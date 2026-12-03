#!/bin/sh
# Fetches the pinned RadioFoundry submodule. Run once after cloning.
#   tools/bootstrap.sh            RadioFoundry only (enough for docs and host tests)
#   tools/bootstrap.sh --firmware also every nested submodule (FreeRTOS, ST HAL, CMSIS, TinyUSB): upstream's Makefile
#                                 refuses any firmware build, the DM-32UV's included, until all of them are checked out
#   tools/bootstrap.sh --all      the same as --firmware
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
SUB=upstream/RadioFoundry
# Upstream has no .gitattributes: with Git for Windows' default core.autocrlf=true its scripts would be checked out
# with CRLF, show as modified and fail in WSL or a container. Check it out with LF, whatever the global setting.
git -c core.autocrlf=false -c core.eol=lf submodule update --init "$SUB"
git -C "$SUB" config core.autocrlf false
git -C "$SUB" config core.eol lf
# A checkout made earlier with CRLF (git status may even call it clean): rewrite those files from the pinned commit
crlf=$(git -C "$SUB" ls-files --eol | awk '$1 == "i/lf" && $2 == "w/crlf" { print $NF }')
if [ -n "$crlf" ]; then
	echo "bootstrap: $SUB has $(echo "$crlf" | wc -l) files checked out with CRLF; restoring the pinned LF files"
	(cd "$SUB" && echo "$crlf" | while IFS= read -r f; do rm -f -- "$f"; done && git checkout -- .)
fi
case "${1:-}" in
"") ;;
--firmware|--all) git -c core.autocrlf=false -C "$SUB" submodule update --init ;;
*) echo "usage: $0 [--firmware|--all]" >&2; exit 2 ;;
esac
exec "$ROOT/tools/check-upstream-pin.sh"
