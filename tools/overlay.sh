#!/bin/sh
# Makes a patched copy of the pinned RadioFoundry tree for a build that needs code changes (the lab RX-only image).
# The submodule itself is never touched: the copy is a local clone of it at the pin (objects shared, no network), with
# its nested submodules cloned from the local ones, and this project's patch queue applied as commits.
#   tools/overlay.sh NAME [DEST]      NAME: a folder of firmware/patches/ (rx-only); DEST default build/overlay/NAME
#                                     A folder with a file BASE gets the queue BASE names applied first
# Prints DEST. The commits use a fixed author, committer and date, so the same queue on the same pin always gives the
# same commit hash, and so the same build stamp (upstream stamps the commit and its time).
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
UP=$ROOT/upstream/RadioFoundry
NAME=${1:?usage: $0 NAME [DEST]}
DEST=${2:-$ROOT/build/overlay/$NAME}
QUEUE=$ROOT/firmware/patches/$NAME
[ -d "$QUEUE" ] || { echo "overlay: no patch queue $QUEUE" >&2; exit 2; }
"$ROOT/tools/check-upstream-pin.sh" >&2
pin=$(tr -d ' \r\n' < "$ROOT/upstream/RadioFoundry.pin")
rm -rf "$DEST"
mkdir -p "$(dirname "$DEST")"
git -c core.autocrlf=false clone -q --shared --no-checkout "$UP" "$DEST"
git -C "$DEST" -c core.autocrlf=false checkout -q "$pin"
git -C "$DEST" config core.autocrlf false
# Nested submodules from the local checkouts (bootstrap.sh --firmware fetched them)
for p in $(git -C "$DEST" config --file .gitmodules --get-regexp 'submodule\..*\.path' | cut -d' ' -f2); do
	[ -e "$UP/$p/.git" ] || { echo "overlay: $p not checked out in upstream (tools/bootstrap.sh --firmware)" >&2; exit 3; }
	git -C "$DEST" config "submodule.$p.url" "$UP/$p"
done
git -C "$DEST" -c protocol.file.allow=always -c core.autocrlf=false submodule update -q --init
export GIT_AUTHOR_NAME="DM32-Trunking overlay" GIT_AUTHOR_EMAIL="overlay@invalid" \
	GIT_COMMITTER_NAME="DM32-Trunking overlay" GIT_COMMITTER_EMAIL="overlay@invalid" \
	GIT_AUTHOR_DATE="2026-12-03T00:00:00Z" GIT_COMMITTER_DATE="2026-12-03T00:00:00Z"
# A queue may extend another: a file BASE in it names the queue applied first (rx-only-capplus on rx-only-sysmgr)
apply_queue() {
	if [ -f "$1/BASE" ]; then
		base=$ROOT/firmware/patches/$(tr -d ' \r\n' < "$1/BASE")
		[ -d "$base" ] && [ "$base" != "$1" ] || { echo "overlay: $1/BASE names no other queue" >&2; exit 2; }
		apply_queue "$base"
	fi
	for p in "$1"/*.patch; do
		git -C "$DEST" -c core.autocrlf=false am -q --keep-cr --committer-date-is-author-date "$p"
	done
}
apply_queue "$QUEUE"
echo "overlay: $NAME on $pin -> $(git -C "$DEST" rev-parse HEAD)" >&2
echo "$DEST"
