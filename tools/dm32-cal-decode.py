#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline decode of the DM-32UV factory calibration, as the RadioFoundry firmware would load and use it (no radio).

A line-by-line port of upstream's drivers/cal/baofeng/baofeng_cal.c at the pinned commit (bf_cal_load's page scan,
bf_cal_parse, decode, bf_cal_tx_center, bf_cal_modcal, bf_cal_power, bf_cal_power_level), with C's integer rules:
unsigned 32-bit wrap, division towards zero. tests/tools/test_cal_decode.py builds the upstream C file for the host and
checks that this port prints the same lines for the same input, on many synthetic pages.

What it is for: before any flash, it shows what the first boot's `diag` should say about the calibration (`cal
factory`, `txc` not 128) and the values the firmware would drive the PA and the modulation with, so a page that
decodes to nonsense is caught on the PC, not on the radio. The lab image cannot transmit; the PA values are shown
because they are what the calibration holds, not because they will be used.

    py tools\\dm32-cal-decode.py --page C:\\dm32\\backup\\cal_page.bin --addr 0xB3000
    py tools\\dm32-cal-decode.py --q128 C:\\dm32\\backup\\read1\\q128.bin        (the firmware's own scan)

The output is radio data: keep it with the private logs. Exit 1 when the page is missing or a sanity check fails.
"""
import argparse
import sys

M32 = 0xFFFFFFFF
CAL_FIRST, CAL_END, CAL_PAGE, CAL_ID = 0x1000, 0xC9000, 0x1000, 2
BF_CAL_LEN = 0x175
OFF_TX_CENTER, OFF_UHF_MOD, OFF_UHF_POWER, OFF_VHF_MOD, OFF_VHF_POWER = 0x016, 0x017, 0x040, 0x0A6, 0x0D0
OFF_FREQ_TABLES, OFF_K_VHF, OFF_K_UHF = 0x11D, 0x16D, 0x171
FALLBACK_DAC, MODCAL_NONE = 1408, 0x4D4D
FRAC = ((410, 760, 340, 600, 810), (420, 750, 310, 550, 780), (430, 740, 270, 510, 750))
# Frequencies the report shows (Hz): both band edges and the middle of each band the radio covers
FREQS = (136000000, 145500000, 155000000, 174000000, 220000000, 400000000, 435000000, 470000000, 480000000)


def tdiv(a, b):
    """C division of signed ints: towards zero."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def rd32(b, o):
    return b[o] | b[o + 1] << 8 | b[o + 2] << 16 | b[o + 3] << 24


def wr32(b, o, v):
    v &= M32
    b[o:o + 4] = bytes((v & 0xFF, v >> 8 & 0xFF, v >> 16 & 0xFF, v >> 24 & 0xFF))


def bcd8(v):
    r = 0
    for _ in range(8):
        r = (r * 10 + (v >> 28)) & M32
        v = (v << 4) & M32
    return r


def decode(img):
    for i in range(20):
        o = OFF_FREQ_TABLES + 4 * i
        wr32(img, o, bcd8(rd32(img, o)))
    kv = ku = 0
    for i in range(5):
        kv = (kv + (rd32(img, OFF_FREQ_TABLES + 2 * 20 + 4 * i) // 100000) * img[OFF_VHF_MOD + i]) & M32
        ku = (ku + (rd32(img, OFF_FREQ_TABLES + 0 * 20 + 4 * i) // 100000) * img[OFF_UHF_MOD + i]) & M32
    wr32(img, OFF_K_VHF, kv // 5)
    wr32(img, OFF_K_UHF, ku // 5)


def parse(page):
    """bf_cal_parse: the page's three pieces into the 0x175-byte working image, then decoded."""
    img = bytearray(BF_CAL_LEN)
    img[0x000:0x108] = page[0x000:0x108]
    img[0x108:0x11D] = page[0x200:0x215]
    img[0x11D:0x16D] = page[0x300:0x350]
    decode(img)
    return img


def scan(flash):
    """bf_cal_load's scan: the first page in 0x1000..0xC8FFF whose last byte is 2 (and, for the report, every such page)."""
    return [a for a in range(CAL_FIRST, CAL_END, CAL_PAGE) if flash[a + CAL_PAGE - 1] == CAL_ID]


def modcal(img, hz):
    f = hz // 1000000
    if f == 0:
        return MODCAL_NONE
    k = rd32(img, OFF_K_UHF if hz > 299999990 else OFF_K_VHF)
    if k == 0:
        return MODCAL_NONE
    b = ((2 * k + f) & M32) // (2 * f)
    b = min(b, 0xFF)
    return b << 8 | b


OVERFLOWS = set()      # (hz) where upstream's interp overflows int32: see i32()


def i32(v, hz=None):
    """C's int32_t product as the compiler emits it (two's complement wrap). In interp, `(hi - lo) * (int32_t)rem`
    overflows when two neighbouring PA points differ by more than 76 counts on UHF (step 1,750,000) or 141 on VHF
    (950,000): undefined behaviour in C, a wrapped and wrong drive value on the radio. Recorded for the report."""
    w = (v + 0x80000000) % 0x100000000 - 0x80000000
    if w != v and hz is not None:
        OVERFLOWS.add(hz)
    return w


def interp(t, o, idx, rem, step, hold, hz=None):
    lo = t[o + idx] << 4
    hi = (t[o + idx + 1] << 4) if idx < 4 else lo if hold else 2 * lo - (t[o + idx - 1] << 4)
    v = lo + tdiv(i32((hi - lo) * rem, hz), step)
    return 0 if v < 0 else 4096 if v > 4096 else v


def power(img, hz, hold=False):
    """bf_cal_power: (very_low, low, mid, high)."""
    f = hz // 10
    if f < 13600000:
        low, mid, high = img[OFF_VHF_POWER] << 4, img[OFF_VHF_POWER + 5] << 4, img[OFF_VHF_POWER + 10] << 4
    else:
        uhf = f > 28000000
        base, step = (40000000, 1750000) if uhf else (13600000, 950000)
        o = OFF_UHF_POWER if uhf else OFF_VHF_POWER
        d = f - base if f > base else 0
        idx, rem = d // step, d % step
        if idx > 4:
            idx = 4
            rem = min(d - 4 * step, step)
        low, mid, high = (interp(img, o, idx, rem, step, hold, hz), interp(img, o + 5, idx, rem, step, hold, hz),
                          interp(img, o + 10, idx, rem, step, hold, hz))
    return (low * 9 // 10) & 0xFFFF, low, mid, high


def power_level(img, hz, level):
    vl, l_, m, h = power(img, hz)
    fr = FRAC[0 if hz < 200000000 else 1 if hz < 300000000 else 2]
    v = {0: vl, 1: l_, 2: l_ + tdiv((m - l_) * fr[0], 1000), 3: l_ + tdiv((m - l_) * fr[1], 1000), 4: m,
         5: m + tdiv((h - m) * fr[2], 1000), 6: m + tdiv((h - m) * fr[3], 1000),
         7: m + tdiv((h - m) * fr[4], 1000)}.get(level, h)
    return 0 if v < 0 else 4095 if v > 4095 else v


def report_lines(img):
    """The same lines as tests/tools/cal_ref.c prints from the upstream C code."""
    out = ["txc 0x%02X" % img[OFF_TX_CENTER]]
    for t in range(4):
        out.append("table%d %s" % (t, " ".join("%u" % rd32(img, OFF_FREQ_TABLES + 20 * t + 4 * i) for i in range(5))))
    out.append("k_vhf %u k_uhf %u" % (rd32(img, OFF_K_VHF), rd32(img, OFF_K_UHF)))
    for hz in FREQS:
        vl, l_, m, h = power(img, hz)
        out.append("f %u modcal 0x%04X power %u %u %u %u levels %s" % (
            hz, modcal(img, hz), vl, l_, m, h, " ".join("%u" % power_level(img, hz, k) for k in range(9))))
    return out


def sanity(img):
    """Plausibility of the decoded values (not the firmware's rules: it takes any page with ID 2). Returns FAIL texts."""
    bad = []
    if img[OFF_TX_CENTER] in (0x00, 0x80, 0xFF):
        bad.append("txc 0x%02X: blank or the no-calibration default" % img[OFF_TX_CENTER])
    for t, (lo, hi) in enumerate(((400, 480), (400, 480), (136, 174), (136, 174))):
        mhz = [rd32(img, OFF_FREQ_TABLES + 20 * t + 4 * i) / 100000 for i in range(5)]
        if not all(lo - 1 <= x <= hi + 1 for x in mhz):
            bad.append("table%d frequencies %s MHz are not in %d-%d MHz" % (t, " ".join("%.3f" % x for x in mhz), lo, hi))
        elif mhz != sorted(mhz):
            bad.append("table%d frequencies are not in order" % t)
    for hz in (145500000, 435000000):
        if modcal(img, hz) == MODCAL_NONE:
            bad.append("no modulation calibration at %.1f MHz" % (hz / 1e6))
        vl, l_, m, h = power(img, hz)
        if not 0 < l_ <= m <= h <= 4096:
            bad.append("PA points at %.1f MHz are not 0 < low <= mid <= high (%u %u %u)" % (hz / 1e6, l_, m, h))
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--page", help="cal_page.bin (4096 bytes) extracted by verify-dm32-backup.py")
    g.add_argument("--q128", help="a full 16 MB data flash dump: the firmware's own page scan is run on it")
    ap.add_argument("--addr", type=lambda s: int(s, 0), help="with --page: the page's address, to show the scan's view")
    a = ap.parse_args(argv)
    OVERFLOWS.clear()
    if a.page:
        with open(a.page, "rb") as f:
            page = f.read()
        if len(page) != CAL_PAGE:
            ap.error("--page is %d bytes, not 4096" % len(page))
        if page[CAL_PAGE - 1] != CAL_ID:
            print("[FAIL] the page's last byte is %d, not 2: the firmware would not take it" % page[CAL_PAGE - 1])
            return 1
        where = "0x%06X" % a.addr if a.addr is not None else "the given page"
    else:
        with open(a.q128, "rb") as f:
            flash = f.read()
        if len(flash) != 0x1000000:
            ap.error("--q128 is %d bytes, not 16 MB" % len(flash))
        hits = scan(flash)
        print("calibration pages (last byte 2): %s" % (", ".join("0x%06X" % x for x in hits) or "none"))
        if not hits:
            print("[FAIL] no factory page: the firmware would report `cal none` (or `cal copy` from 0x710000)")
            return 1
        page = flash[hits[0]:hits[0] + CAL_PAGE]
        where = "0x%06X" % hits[0]
    img = parse(page)
    print("source factory (page at %s): `diag` should show `cal factory txc %d`" % (where, img[OFF_TX_CENTER]))
    for line in report_lines(img):
        print(line)
    bad = sanity(img)
    for b in bad:
        print("[FAIL] " + b)
    for hz in sorted(OVERFLOWS):
        print("[WARN] at %.1f MHz upstream's PA interpolation overflows int32 (neighbouring points too far apart): the "
              "firmware's drive value there is wrong. Transmit only; the lab image cannot transmit (research/14)" % (hz / 1e6))
    print("RESULT: %s" % ("the page decodes to plausible values" if not bad else "%d sanity check(s) FAILED" % len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
