#!/bin/sh
# Reports which tools this machine (WSL2, a container or CI) has. Exit 1 only if a tool the host tests need is missing.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
miss=0
need() {
	if command -v "$1" > /dev/null 2>&1; then printf '  ok       %-22s %s\n' "$1" "$($1 --version 2>&1 | head -1)"
	else printf '  MISSING  %-22s %s\n' "$1" "$2"; miss=1; fi
}
opt() {
	if command -v "$1" > /dev/null 2>&1; then printf '  ok       %-22s %s\n' "$1" "$($1 --version 2>&1 | head -1)"
	else printf '  absent   %-22s %s\n' "$1" "$2"; fi
}
echo "Needed for the host tests and simulation:"
need git "" ; need make "" ; need cc "a host C compiler (gcc or clang)" ; need python3 "3.11 or later"
if printf '#include <zlib.h>\nint main(void){return 0;}\n' | cc -x c - -lz -o /dev/null 2> /dev/null; then
	echo "  ok       zlib headers"
else echo "  MISSING  zlib headers           zlib1g-dev"; miss=1; fi
echo "Optional:"
opt csky-elf-gcc "DM-32UV firmware compiler; use the upstream Docker image instead (docs/DEV-ENVIRONMENT.md)"
opt docker "runs the pinned toolchain images"
opt reuse "license lint (pip install reuse)"
case "$(uname -r)" in *icrosoft*) echo "Running under WSL." ;; esac
case "$ROOT" in /mnt/[a-z]/*) echo "WARNING: this checkout is on a Windows drive ($ROOT). Builds are slow and file modes break there; clone inside the WSL filesystem (~/src)." ;; esac
exit $miss
