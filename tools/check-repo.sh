#!/bin/sh
# Repository hygiene, run by CI: no firmware images, codecs, captures or keys tracked, and Windows-safe file names.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
fail=0
bad=$(git ls-files | grep -E -i '\.(bin|hex|elf|dfu|uf2|rdt|cfile|iq|cf32|wav|pcap|pcapng|key|pem)$' || true)
[ -z "$bad" ] || { echo "tracked files that must not be in the repository:" >&2; echo "$bad" >&2; fail=1; }
bad=$(git ls-files | grep -E '[:*?"<>|\\]|[. ]$|(^|/)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.[^/]*)?$' || true)
[ -z "$bad" ] || { echo "file names Windows can't check out:" >&2; echo "$bad" >&2; fail=1; }
dup=$(git ls-files | tr 'A-Z' 'a-z' | sort | uniq -d)
[ -z "$dup" ] || { echo "names that differ only in case:" >&2; echo "$dup" >&2; fail=1; }
long=$(git ls-files | awk 'length > 180')
[ -z "$long" ] || { echo "paths over 180 characters:" >&2; echo "$long" >&2; fail=1; }
# Every relative link in our own Markdown must resolve
python3 - <<'PY' || fail=1
import os, re, subprocess, sys
bad = 0
for f in subprocess.check_output(["git", "ls-files", "*.md"], text=True).split():
    for m in re.finditer(r"\]\(([^)#\s]+)(#[^)]*)?\)", open(f, encoding="utf-8").read()):
        t = m.group(1)
        if re.match(r"[a-z]+:", t):
            continue
        if not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(f), t))):
            print(f"{f}: broken link {t}", file=sys.stderr); bad = 1
sys.exit(bad)
PY
# The Windows lab kit only reads: outside its guard (Dm32Kit.ps1) no script line that is not a comment may name a write,
# erase, firmware load or a debug-link command that changes the radio (hardware/windows-kit/README.md)
bad=$(git ls-files 'hardware/windows-kit/*.ps1' | grep -v 'Dm32Kit\.ps1$' | xargs -r grep -n -E -i \
	-e "'--(write|erase|flash|boot|rfoundry-enter|attach|yes)" -e "'(claim|clear|detour)'" -e "serial_loader[^#]*--stock'[^#]*$" \
	| grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#' || true)
[ -z "$bad" ] || { echo "a lab-kit script names a write (the kit must only read):" >&2; echo "$bad" >&2; fail=1; }
[ $fail -eq 0 ] && echo "repo: ok"
exit $fail
