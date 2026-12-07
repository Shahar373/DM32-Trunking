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
	-e "'--(write|erase|flash|boot|rfoundry-enter|attach|yes)" -e "'(claim|clear|detour|setup|ptt|reboot|key|wake)'" \
	-e "serial_loader[^#]*--stock'[^#]*$" \
	| grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#' || true)
[ -z "$bad" ] || { echo "a lab-kit script names a write (the kit must only read):" >&2; echo "$bad" >&2; fail=1; }
# The install kit writes, but only through its guard: outside Dm32Install.ps1 no script line that is not a comment may
# name a write tool flag, and the refused flags appear nowhere but in the guard's refusal list
bad=$(git ls-files 'hardware/install-kit/*.ps1' | grep -v 'Dm32Install\.ps1$' | xargs -r grep -n -E -i \
	-e "'--(write|erase|flash|boot|rfoundry-enter|attach|yes|force|replace-stage|stub|load-base|legacy-stub)" \
	-e "'(claim|clear|detour)'" -e "(Loader|serial_loader)[^#]*'--stock'" \
	| grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#' || true)
[ -z "$bad" ] || { echo "an install-kit script names a write outside Dm32Install.ps1:" >&2; echo "$bad" >&2; fail=1; }
# The System Manager upgrade kit (research/28) the same: writes only through its guard Dm32Sysmgr.ps1 (which builds them
# on the install kit's guard)
bad=$(git ls-files 'hardware/sysmgr-kit/*.ps1' | grep -v 'Dm32Sysmgr\.ps1$' | xargs -r grep -n -E -i \
	-e "'--(write|erase|flash|boot|rfoundry-enter|attach|yes|force|replace-stage|stub|load-base|legacy-stub|keep-)" \
	-e "'(claim|clear|detour)'" -e "(Loader|serial_loader)[^#]*'--stock'" \
	| grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#' || true)
[ -z "$bad" ] || { echo "a sysmgr-kit script names a write outside Dm32Sysmgr.ps1:" >&2; echo "$bad" >&2; fail=1; }
# The Phase 10 update kit (research/29a) the same: writes only through its guard Dm32SysmgrUpdate.ps1 (built on the
# Phase 9 kit's guard); its other scripts may not name a write flag, a keep- option or a debug-link set or remove
bad=$(git ls-files 'hardware/sysmgr-update-kit/*.ps1' | grep -v 'Dm32SysmgrUpdate\.ps1$' | xargs -r grep -n -E -i \
	-e "'--(write|erase|flash|boot|rfoundry-enter|attach|yes|force|replace-stage|stub|load-base|legacy-stub|keep-)" \
	-e "'(claim|clear|detour|set|remove)'" -e "cpkv_(set|remove)" -e "(Loader|serial_loader)[^#]*'--stock'" \
	| grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#' || true)
[ -z "$bad" ] || { echo "a sysmgr-update-kit script names a write outside Dm32SysmgrUpdate.ps1:" >&2; echo "$bad" >&2; fail=1; }
# The Phase 10.3 update kit (research/29c) the same: writes only through its guard Dm32SysmgrP103.ps1 (built on the
# Phase 10.1 kit's guard); its other scripts may not name a write flag, a keep- option or a debug-link set or remove
bad=$(git ls-files 'hardware/sysmgr-p103-kit/*.ps1' | grep -v 'Dm32SysmgrP103\.ps1$' | xargs -r grep -n -E -i \
	-e "'--(write|erase|flash|boot|rfoundry-enter|attach|yes|force|replace-stage|stub|load-base|legacy-stub|keep-)" \
	-e "'(claim|clear|detour|set|remove)'" -e "cpkv_(set|remove)" -e "(Loader|serial_loader)[^#]*'--stock'" \
	| grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#' || true)
[ -z "$bad" ] || { echo "a sysmgr-p103-kit script names a write outside Dm32SysmgrP103.ps1:" >&2; echo "$bad" >&2; fail=1; }
# The PROPOSED Phase 10.9 update kit (research/29i) the same: writes only through its guard Dm32SysmgrP109.ps1, whose
# write builder refuses while SYSMGR_P109_MANIFEST.txt says PROPOSED; the manifest in Git must say PROPOSED here
bad=$(git ls-files 'hardware/sysmgr-p109-kit/*.ps1' | grep -v 'Dm32SysmgrP109\.ps1$' | xargs -r grep -n -E -i \
	-e "'--(write|erase|flash|boot|rfoundry-enter|attach|yes|force|replace-stage|stub|load-base|legacy-stub|keep-)" \
	-e "'(claim|clear|detour|set|remove)'" -e "cpkv_(set|remove)" -e "(Loader|serial_loader)[^#]*'--stock'" \
	| grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#' || true)
[ -z "$bad" ] || { echo "a sysmgr-p109-kit script names a write outside Dm32SysmgrP109.ps1:" >&2; echo "$bad" >&2; fail=1; }
if [ -f hardware/sysmgr-p109-kit/SYSMGR_P109_MANIFEST.txt ] \
	&& ! grep -q '^approval-status: PROPOSED' hardware/sysmgr-p109-kit/SYSMGR_P109_MANIFEST.txt; then
	echo "SYSMGR_P109_MANIFEST.txt no longer says approval-status: PROPOSED (approval needs a separate review)" >&2; fail=1
fi
# The Capacity Plus pilot's install (research/30): offline preparation only. No script that could write a radio, and
# the manifest stays PROPOSED and PENDING until the base and the rollback are verified on the owner's files and the
# install is reviewed and approved in writing
bad=$(git ls-files 'hardware/capplus-kit/*' | grep -v -E '/(CAPPLUS_MANIFEST\.txt|README\.md)$' || true)
[ -z "$bad" ] || { echo "hardware/capplus-kit holds more than its manifest and README (no write script yet):" >&2; echo "$bad" >&2; fail=1; }
if [ -f hardware/capplus-kit/CAPPLUS_MANIFEST.txt ] && { ! grep -q '^approval-status: PROPOSED' hardware/capplus-kit/CAPPLUS_MANIFEST.txt \
	|| ! grep -q '^verification-status: PENDING' hardware/capplus-kit/CAPPLUS_MANIFEST.txt; }; then
	echo "CAPPLUS_MANIFEST.txt no longer says approval-status: PROPOSED and verification-status: PENDING" >&2; fail=1
fi
# The Tier III lab kit (research/29g) only reads, like the Windows lab kit: no write flag, no debug-link command but a
# read; its Python runs the debug tool in one place (view_command, asserted to be "view")
bad=$(git ls-files 'hardware/lab-kit/*.ps1' | xargs -r grep -n -E -i \
	-e "'--(write|erase|flash|boot|rfoundry-enter|attach|yes)" -e "'(claim|clear|detour|setup|ptt|reboot|key|wake|air|chip|set|tx)'" \
	-e "serial_loader|stubtool" \
	| grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#' || true)
[ -z "$bad" ] || { echo "a lab-kit script names a write or a radio command (the kit must only read):" >&2; echo "$bad" >&2; fail=1; }
if [ "$(grep -c -E 'subprocess\.(run|Popen|call|check_)|os\.(system|exec|popen|spawn)' tools/dm32-lab.py)" != 1 ] || ! grep -q 'assert cmd\[4\] == "view"' tools/dm32-lab.py; then
	echo "tools/dm32-lab.py may run the debug tool only through view_command (view)" >&2; fail=1
fi
# The profile export reads only: CPKV GET, never a set or a remove
grep -n -E "cpkv_(set|remove)|CPKV_(SET|REMOVE)|\.request\(" tools/dm32-t3-export.py >&2 && { echo "dm32-t3-export.py may only use cpkv_get" >&2; fail=1; }
# PowerShell 5.1 reads a file without a BOM as ANSI: every kit script stays ASCII
bad=$(git ls-files 'hardware/*/*.ps1' | xargs -r grep -l -P '[^\x00-\x7F]' || true)
[ -z "$bad" ] || { echo "non-ASCII PowerShell script (5.1 misreads it):" >&2; echo "$bad" >&2; fail=1; }
[ $fail -eq 0 ] && echo "repo: ok"
exit $fail
