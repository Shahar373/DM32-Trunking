#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Check synthetic site-status vectors with the RadioFoundry CRC implementation."""
import argparse
from binascii import crc_hqx
from collections import Counter
import csv
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
HARNESS = r"""
#include <stdio.h>
#include "capplus_rest.h"

int main(void)
{
    unsigned length;
    uint8_t pdu[13];
    while (scanf("%u", &length) == 1) {
        if (length > sizeof pdu)
            return 2;
        for (size_t i = 0; i < sizeof pdu; i++) {
            unsigned byte;
            if (scanf("%2x", &byte) != 1)
                return 3;
            pdu[i] = (uint8_t)byte;
        }
        capplus_rest_t r = { .lsn = 255, .single_block = true };
        capplus_rest_result_t result = capplus_rest_decode(pdu, length, &r);
        if (capplus_rest_decode(NULL, 12, &r) != CAPPLUS_REST_NOT_TARGET ||
            capplus_rest_decode(pdu, length, NULL) != CAPPLUS_REST_NOT_TARGET)
            return 4;
        printf("%u %u %u\n", (unsigned)result, (unsigned)r.lsn, (unsigned)r.single_block);
    }
    return ferror(stdin) ? 1 : 0;
}
"""
RESULTS = {
    "not_target": 0, "bad_crc": 1, "continuation": 2, "unsupported_lsn": 3, "ok": 4,
}


def synthetic_csbk(byte2):
    body = bytes((0xBE, 0x10, byte2)) + bytes(7)
    crc = crc_hqx(body, 0) ^ 0xFFFF ^ 0xA5A5
    return body + crc.to_bytes(2, "big")


def compile_probe(core, directory, sanitize):
    harness = directory / "probe.c"
    executable = directory / "probe"
    harness.write_text(HARNESS)
    flags = ["-fsanitize=address,undefined", "-fno-pie", "-no-pie"] if sanitize else []
    subprocess.run(
        ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fstack-protector-strong", *flags,
         "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-I", str(core), "-I", str(HERE),
         str(harness), str(HERE / "capplus_rest.c"), str(core / "dmr" / "call" / "dmr_lc.c"),
         "-o", str(executable)],
        check=True,
    )
    return executable


def run_probe(executable, packets):
    lines = []
    for packet in packets:
        padded = packet.ljust(13, b"\x00")
        lines.append(f"{len(packet)} " + " ".join(f"{byte:02x}" for byte in padded))
    result = subprocess.run(
        [str(executable)], input="\n".join(lines) + "\n", text=True, capture_output=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr or f"probe exited {result.returncode}")
    return [tuple(map(int, line.split())) for line in result.stdout.splitlines()]


def expected_test(value):
    lsn = value & 31
    if value < 128:
        return RESULTS["continuation"], 255, 1
    if lsn not in (1, 2, 3, 4):
        return RESULTS["unsupported_lsn"], 255, 1
    return RESULTS["ok"], lsn, int(bool(value & 64))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", type=Path, help="path to RadioFoundry/core")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    with (HERE / "synthetic_vectors.tsv").open(newline="") as stream:
        vectors = list(csv.DictReader(stream, delimiter="\t"))
    packets = [bytes.fromhex(row["synthetic_pdu"]) for row in vectors]
    expected = [(RESULTS[row["result"]], int(row["lsn"]), int(row["single_block"])) for row in vectors]
    with TemporaryDirectory() as temp:
        probe = compile_probe(args.core.resolve(), Path(temp), args.sanitize)
        received = run_probe(probe, packets)
        assert received == expected, [(v["case"], a, b) for v, a, b in zip(vectors, expected, received) if a != b]
        exhaustive = run_probe(probe, [synthetic_csbk(value) for value in range(256)])
        assert exhaustive == [expected_test(value) for value in range(256)]
    print(f"{len(vectors)} named vectors and 256 byte-2 values passed")
    print("Exhaustive results:", dict(sorted(Counter(result[0] for result in exhaustive).items())))


if __name__ == "__main__":
    main()
