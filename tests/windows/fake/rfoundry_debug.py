#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""TEST SHIM, never on a lab PC: stands in for upstream's tools/rfoundry_debug.py in the Windows CI's synthetic
C:\\dm32 tree (tests/windows/Invoke-SysmgrUpdateTests.ps1), so the kit's LIVE run-time check (-Port) runs end to end.
It answers each read-only command (version, diag, view --section ..., crash) with the matching block of a
Test-Dm32CodecRuntime.ps1 capture named by DM32_FAKE_CAPTURE (the repository's reconstructed fixtures, with the
firmware git the test sets). Any command the capture does not hold fails. No serial port is opened."""
import os
import sys


def blocks(path):
    """{command: [lines]} from a capture: '> py ...rfoundry_debug.py --port COMx CMD' then indented answer lines.
    A command seen twice keeps its first answer."""
    out, cmd = {}, None
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\r\n")
            if line.startswith("> "):
                words = line[2:].split()
                cmd = None
                if "--port" in words:
                    i = words.index("--port")
                    cmd = " ".join(words[i + 2:])
                    if cmd in out:
                        cmd = None
                    else:
                        out[cmd] = []
            elif cmd is not None and line.startswith("  "):
                out[cmd].append(line[2:])
    return out


def main(argv):
    if len(argv) < 3 or argv[0] != "--port":
        print("rfoundry_debug (test shim): usage --port COMx COMMAND", file=sys.stderr)
        return 2
    cmd = " ".join(argv[2:])
    answers = blocks(os.environ["DM32_FAKE_CAPTURE"])
    if cmd not in answers:
        print("rfoundry_debug (test shim): no answer for %r in the capture" % cmd, file=sys.stderr)
        return 2
    for line in answers[cmd]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
