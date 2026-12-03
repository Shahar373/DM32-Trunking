#!/bin/sh
# Fails unless upstream/RadioFoundry is exactly the commit this repository documents, with no local changes.
# Three things must agree: upstream/RadioFoundry.pin, the gitlink in HEAD's tree, and the submodule's checkout.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
SUB=upstream/RadioFoundry
want=$(tr -d ' \r\n' < "$SUB.pin")
fail=0

link=$(git ls-files -s -- "$SUB" | awk '{print $2}')
[ "$link" = "$want" ] || { echo "pin: git records $SUB at ${link:-nothing}, $SUB.pin says $want" >&2; fail=1; }

if [ ! -e "$SUB/.git" ]; then
	echo "pin: $SUB is not checked out (run tools/bootstrap.sh)" >&2
	exit 1
fi
have=$(git -C "$SUB" rev-parse HEAD)
[ "$have" = "$want" ] || { echo "pin: $SUB is checked out at $have, expected $want" >&2; fail=1; }

dirty=$(git -C "$SUB" status --porcelain --untracked-files=no --ignore-submodules=all)
if [ -n "$dirty" ]; then
	echo "pin: $SUB has local changes; the upstream tree must stay untouched in this phase:" >&2
	echo "$dirty" >&2
	fail=1
fi
crlf=$(git -C "$SUB" ls-files --eol | awk '$1 == "i/lf" && $2 == "w/crlf"' | wc -l)
if [ "$crlf" -gt 0 ]; then
	echo "pin: $crlf files in $SUB are checked out with CRLF (core.autocrlf=true); run tools/bootstrap.sh to fix" >&2
	fail=1
fi
[ $fail -eq 0 ] && echo "pin: $SUB at $want, clean"
exit $fail
