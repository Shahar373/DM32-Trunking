#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline check of a DM-32UV backup: never opens a serial port, never writes anything but the files you ask for
(the calibration extract and the SHA-256 list), and refuses to write either inside a Git working tree.

  tools/verify-dm32-backup.py --progmem progmem.bin --q128 q128.bin [--stock DM32_NRF_049_20251017.bin]
                              [--second-progmem p2.bin --second-q128 q2.bin] [--cal-out cal_page.bin]
                              [--sums SHA256SUMS.txt] [--expect-build nrf049|any]

Checks (facts from upstream docs/spec/hardware-dm32.md 10-13 and docs/spec/codec-dm32.md at the pinned commit):
  - sizes: program flash 1 MB, data flash 16 MB; neither all 0xFF nor all 0x00
  - SHA-256 of each file, and equality with a second, independent read (the first differing offset if not)
  - the stock build, by the SHA-256 of its codec code window. With --expect-build nrf049 (the default) the window must
    be the DM32.NRF.01.049 one (the codec map dm32-nrf-049, which also covers the byte-identical "fanti" 049 build);
    any other build, or none, FAILS. No codec bytes are printed or stored
  - factory calibration: EXACTLY ONE 4 KB page in 0x1000..0xC8FFF whose last byte is 2, with the header
    00 40 00 47 FF FF FF FF. None, or more than one, FAILS (every candidate is listed)
  - with --stock: the file's SHA-256 is the DM32_NRF_049_20251017.bin one, its header is BFUV32-V2, and the
    application area (0x0300C000 on) equals the file minus its 256-byte header
  - with --cal-out: the page is written there; if the file is already there it must be byte-identical (never
    overwritten with something else)
  - with --sums: writes sha256sum-style lines for every input file and the calibration extract, after the extraction,
    paths relative to the list's folder
Exit status 0 when every check that ran passed.
"""
import argparse
import hashlib
import os
import subprocess
import sys

MB = 1 << 20
PROGMEM_SIZE = 1 * MB
DATA_SIZE = 16 * MB
APP_OFFSET = 0xC000  # 0x0300C000 - 0x03000000
STOCK_HEADER = 0x100
CAL_FIRST, CAL_END, PAGE = 0x1000, 0xC9000, 0x1000
CAL_ID = 2
CAL_HEADER = bytes.fromhex("00400047FFFFFFFF")
DECODED_CAL = 0x710000  # a decoded copy an earlier firmware may have left (hardware-dm32.md 10.1)
# Code windows of known stock builds: (profile, name, flash address, length, SHA-256), from upstream
# tools/hrc7000_codec.py and tools/rfoundry/rfoundry/codec_maps/dm32/
CODE_WINDOWS = [
    ("nrf049", "DM32.NRF.01.049 (codec map dm32-nrf-049)", 0x030C7914, 0x14600,
     "cd0820a18df0b53bf011907a02d5b649bfbccf030c3d0432f4e363077d67a2c0"),
    ("nrf049", "DM32.NRF.01.049 fanti build (codec map dm32-nrf-049)", 0x030C7954, 0x14600,
     "cd0820a18df0b53bf011907a02d5b649bfbccf030c3d0432f4e363077d67a2c0"),
    ("nrfb050", "DM32.NRFB.01.050", 0x030C72D8, 0x14600,
     "8d7f57eb84147dc6fc85d7ca4dd80fe6f2256cfb2cfe5b822bae07088a642db7"),
]
NRF049_STOCK_SHA256 = "aff6b4dc09dcce45847173defba26e94157cc628af86826e21e5af227bdc52dd"

ok = True


def report(passed, what):
    global ok
    ok = ok and passed is not False
    tag = {True: "PASS", False: "FAIL", None: "INFO"}[passed]
    print(f"[{tag}] {what}")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def blank(b):
    return b.count(0xFF) == len(b) or b.count(0) == len(b)


def first_diff(a, b):
    n = min(len(a), len(b))
    for i in range(0, n, 4096):
        if a[i:i + 4096] != b[i:i + 4096]:
            for j in range(i, min(i + 4096, n)):
                if a[j] != b[j]:
                    return j
    return n if len(a) != len(b) else None


def identify_build(p):
    """The (profile, name) of the stock build whose codec window the program flash holds, or None."""
    for profile, name, addr, n, h in CODE_WINDOWS:
        off = addr - 0x03000000
        if off + n <= len(p) and sha(p[off:off + n]) == h:
            return profile, name
    return None


def check_progmem(p, stock, expect):
    report(len(p) == PROGMEM_SIZE, f"program flash size {len(p)} bytes (expected {PROGMEM_SIZE})")
    report(not blank(p), "program flash is not blank")
    report(None, f"program flash SHA-256 {sha(p)}")
    found = identify_build(p)
    if expect == "nrf049":
        report(found is not None and found[0] == "nrf049",
               "codec window identifies DM32.NRF.01.049 (codec map dm32-nrf-049): " +
               (found[1] if found else "no known build matched (another build, or not stock firmware)"))
    else:
        report(None, "stock build by its codec window: " + (found[1] if found else "no known build matched"))
    if stock is not None:
        h = sha(stock)
        report(h == NRF049_STOCK_SHA256,
               f"stock file SHA-256 {h}" + ("" if h == NRF049_STOCK_SHA256 else
                                            " (NOT the DM32_NRF_049_20251017.bin this radio needs)"))
        img = stock[STOCK_HEADER:]
        report(stock[:9] == b"BFUV32-V2", "stock file header BFUV32-V2")
        same = p[APP_OFFSET:APP_OFFSET + len(img)] == img
        report(same, f"application area 0x{APP_OFFSET:X}..0x{APP_OFFSET + len(img):X} equals the stock image ({len(img)} bytes)")


def cal_candidates(d):
    """Every 4 KB page in the stock codeplug area whose last byte is the calibration ID."""
    return [a for a in range(CAL_FIRST, min(CAL_END, len(d)), PAGE) if a + PAGE <= len(d) and d[a + PAGE - 1] == CAL_ID]


def check_data(d, cal_out):
    report(len(d) == DATA_SIZE, f"data flash size {len(d)} bytes (expected {DATA_SIZE})")
    report(not blank(d), "data flash is not blank")
    report(None, f"data flash SHA-256 {sha(d)}")
    pages = cal_candidates(d)
    for a in pages:
        p = d[a:a + PAGE]
        report(None, f"calibration candidate at 0x{a:06X}: header {p[:8].hex(' ')}, SHA-256 {sha(p)}")
    if len(pages) != 1:
        report(False, f"exactly one calibration page (ID {CAL_ID}) in 0x{CAL_FIRST:06X}..0x{CAL_END - 1:06X}: found "
               f"{len(pages)}" + ("" if not pages else "; do not pick one by hand: compare with a stock CPS read and "
                                  "ask before going on"))
        return None
    page = pages[0]
    p = d[page:page + PAGE]
    report(True, f"exactly one calibration page, at 0x{page:06X}")
    report(p[:8] == CAL_HEADER, f"calibration header {p[:8].hex(' ')} (expected 00 40 00 47 ff ff ff ff)")
    if len(d) >= DECODED_CAL + 8 and d[DECODED_CAL:DECODED_CAL + 8] == CAL_HEADER:
        report(None, f"a decoded calibration copy is also at 0x{DECODED_CAL:06X} (left by an earlier firmware)")
    if cal_out:
        if os.path.exists(cal_out):
            same = read(cal_out) == p
            report(same, f"{cal_out} already there and " + ("identical to the page" if same else
                                                              "DIFFERENT from the page: not overwritten"))
        else:
            with open(cal_out, "wb") as f:
                f.write(p)
            report(None, f"calibration page written to {cal_out} (personal data: keep it out of Git)")
    return p


def in_git_tree(path):
    d = os.path.dirname(os.path.abspath(path)) or "."
    while not os.path.isdir(d):
        d = os.path.dirname(d)
    try:
        r = subprocess.run(["git", "-C", d, "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
        return r.returncode == 0 and r.stdout.strip() == "true"
    except OSError:
        return False


def write_sums(path, files):
    base = os.path.dirname(os.path.abspath(path))
    lines = []
    for f in files:
        rel = os.path.relpath(os.path.abspath(f), base).replace(os.sep, "/")
        lines.append(f"{sha(read(f))}  {rel}")
    with open(path, "w", encoding="ascii", newline="\n") as out:
        out.write("\n".join(lines) + "\n")
    for line in lines:
        report(None, f"sum: {line}")
    report(None, f"SHA-256 list written to {path} ({len(lines)} files)")


def main(argv=None):
    global ok
    ok = True
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--progmem")
    ap.add_argument("--q128")
    ap.add_argument("--second-progmem")
    ap.add_argument("--second-q128")
    ap.add_argument("--stock")
    ap.add_argument("--cal-out")
    ap.add_argument("--sums")
    ap.add_argument("--expect-build", choices=["nrf049", "any"], default="nrf049")
    a = ap.parse_args(argv)
    if not (a.progmem or a.q128):
        ap.error("give --progmem and/or --q128")
    for out in (a.cal_out, a.sums):
        if out and in_git_tree(out):
            ap.error(f"{out} is inside a Git working tree: backups and calibration data stay out of every repository")
    rd = read
    stock = rd(a.stock) if a.stock else None
    if a.progmem:
        p = rd(a.progmem)
        check_progmem(p, stock, a.expect_build)
        if a.second_progmem:
            p2 = rd(a.second_progmem)
            off = first_diff(p, p2)
            report(off is None, "second program flash read is identical" if off is None else
                   f"second program flash read differs, first at offset 0x{off:06X}")
    if a.q128:
        d = rd(a.q128)
        check_data(d, a.cal_out)
        if a.second_q128:
            d2 = rd(a.second_q128)
            off = first_diff(d, d2)
            report(off is None, "second data flash read is identical" if off is None else
                   f"second data flash read differs, first at offset 0x{off:06X}")
    if a.sums:
        files = [f for f in (a.progmem, a.q128, a.second_progmem, a.second_q128, a.cal_out) if f and os.path.exists(f)]
        write_sums(a.sums, files)
    print("RESULT:", "all checks passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
