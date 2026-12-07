#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Compile an observer against the project's existing mock-driver replay harness."""
import argparse
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="DM32-Trunking checkout")
    parser.add_argument("overlay", type=Path, help="built rx-only-sysmgr overlay")
    args = parser.parse_args()
    original = args.project.resolve() / "tests" / "rxpath" / "rxPathTest.c"
    test_host = args.overlay.resolve() / "tests" / "host"
    dry_run = subprocess.run(
        ["make", "-nB", "-f", "Makefile", "-f", str(original.with_name("rxpath.mk")),
         f"RPDIR={original.parent}", "rxPathTestIntegT3Rx"],
        cwd=test_host, check=True, text=True, capture_output=True,
    ).stdout
    flags = shlex.split(next(line for line in dry_run.splitlines() if " -o rxPathTestIntegT3Rx " in line))
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "capplus_driver.c"
        binary = Path(tmp) / "probe"
        base = original.read_text()
        original_main = "int main(int argc, char **argv)"
        if base.count(original_main) != 1:
            raise SystemExit("Unexpected rxPathTest.c entry point")
        source.write_text(base.replace(original_main, "int capplus_unused_replay_main(int argc, char **argv)") +
                          "\n" + (HERE / "driver_probe.inc").read_text())
        flags[flags.index("rxPathTestIntegT3Rx")] = str(binary)
        flags[flags.index(str(original))] = str(source)
        flags += ["-I" + str(HERE), "-DRFOUNDRY_LAB_NO_RF=1", str(HERE / "capplus_rest.c")]
        subprocess.run(flags, cwd=test_host, check=True)
        subprocess.run([str(binary)], cwd=test_host, check=True)


if __name__ == "__main__":
    main()
