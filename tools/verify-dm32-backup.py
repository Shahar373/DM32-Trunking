#!/usr/bin/env python3
"""Offline check of a DM-32UV backup: never opens a serial port, never writes anything but the report and the
calibration extract you ask for.

  tools/verify-dm32-backup.py --progmem progmem.bin --q128 q128.bin [--stock DM32_NRF_049_20251017.bin]
                              [--second-progmem p2.bin --second-q128 q2.bin] [--cal-out cal_page.bin]

Checks (facts from upstream docs/spec/hardware-dm32.md 10-13 and docs/spec/codec-dm32.md at the pinned commit):
  - sizes: program flash 1 MB, data flash 16 MB; neither all 0xFF nor all 0x00
  - SHA-256 of each file, and equality with a second, independent read
  - factory calibration: the 4 KB page in 0x1000..0xC8FFF whose last byte is 2; its header 00 40 00 47 FF FF FF FF
  - which known stock build the program flash holds, by the SHA-256 of the codec code window (no codec bytes are
    printed or stored)
  - with --stock: the application area (0x0300C000 on) against the stock file's image (the file minus its 256-byte
    BFUV32-V2 header)
Exit status 0 when every check that ran passed.
"""
import argparse
import hashlib
import sys

MB = 1 << 20
PROGMEM_SIZE = 1 * MB
DATA_SIZE = 16 * MB
APP_OFFSET = 0xC000  # 0x0300C000 - 0x03000000
STOCK_HEADER = 0x100
CAL_FIRST, CAL_END, PAGE = 0x1000, 0xC9000, 0x1000
CAL_HEADER = bytes.fromhex("00400047FFFFFFFF")
# Code windows of known stock builds: (name, flash address, length, SHA-256) from upstream tools/hrc7000_codec.py
CODE_WINDOWS = [
    ("DM32.NRF.01.049 (also the fanti 049 build)", 0x030C7914, 0x14600,
     "cd0820a18df0b53bf011907a02d5b649bfbccf030c3d0432f4e363077d67a2c0"),
    ("DM32.NRF.01.049 fanti build", 0x030C7954, 0x14600,
     "cd0820a18df0b53bf011907a02d5b649bfbccf030c3d0432f4e363077d67a2c0"),
    ("DM32.NRFB.01.050", 0x030C72D8, 0x14600,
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


def blank(b):
    return b.count(0xFF) == len(b) or b.count(0) == len(b)


def check_progmem(p, stock):
    report(len(p) == PROGMEM_SIZE, f"program flash size {len(p)} bytes (expected {PROGMEM_SIZE})")
    report(not blank(p), "program flash is not blank")
    report(None, f"program flash SHA-256 {sha(p)}")
    found = None
    for name, addr, n, h in CODE_WINDOWS:
        off = addr - 0x03000000
        if off + n <= len(p) and sha(p[off:off + n]) == h:
            found = name
            break
    if found:
        report(None, f"stock build identified by its codec window: {found}")
    else:
        report(None, "stock build: no known NRF/NRFB code window matched (another build, or not stock firmware)")
    if stock is not None:
        report(sha(stock) == NRF049_STOCK_SHA256 or None,
               f"stock file SHA-256 {sha(stock)}" + ("" if sha(stock) == NRF049_STOCK_SHA256 else
                                                    " (not the DM32_NRF_049_20251017.bin this radio's profile names)"))
        img = stock[STOCK_HEADER:]
        report(stock[:9] == b"BFUV32-V2", "stock file header BFUV32-V2")
        same = p[APP_OFFSET:APP_OFFSET + len(img)] == img
        report(same, f"application area 0x{APP_OFFSET:X}..0x{APP_OFFSET + len(img):X} equals the stock image ({len(img)} bytes)")


def check_data(d, cal_out):
    report(len(d) == DATA_SIZE, f"data flash size {len(d)} bytes (expected {DATA_SIZE})")
    report(not blank(d), "data flash is not blank")
    report(None, f"data flash SHA-256 {sha(d)}")
    page = None
    for a in range(CAL_FIRST, min(CAL_END, len(d)), PAGE):
        if d[a + PAGE - 1] == 2:
            page = a
            break
    report(page is not None, "factory calibration page found" + (f" at 0x{page:06X}" if page is not None else ""))
    if page is None:
        return
    p = d[page:page + PAGE]
    report(p[:8] == CAL_HEADER, f"calibration header {p[:8].hex(' ')} (expected 00 40 00 47 ff ff ff ff)")
    report(None, f"calibration page SHA-256 {sha(p)}")
    if cal_out:
        with open(cal_out, "wb") as f:
            f.write(p)
        report(None, f"calibration page written to {cal_out} (personal data: keep it out of Git)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--progmem")
    ap.add_argument("--q128")
    ap.add_argument("--second-progmem")
    ap.add_argument("--second-q128")
    ap.add_argument("--stock")
    ap.add_argument("--cal-out")
    a = ap.parse_args()
    if not (a.progmem or a.q128):
        ap.error("give --progmem and/or --q128")
    rd = lambda path: open(path, "rb").read()
    stock = rd(a.stock) if a.stock else None
    if a.progmem:
        p = rd(a.progmem)
        check_progmem(p, stock)
        if a.second_progmem:
            report(sha(rd(a.second_progmem)) == sha(p), "second program flash read is identical")
    if a.q128:
        d = rd(a.q128)
        check_data(d, a.cal_out)
        if a.second_q128:
            report(sha(rd(a.second_q128)) == sha(d), "second data flash read is identical")
    print("RESULT:", "all checks passed" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
