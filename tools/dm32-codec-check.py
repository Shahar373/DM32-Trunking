#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Check a codec-merged lab image before it is ever proposed for a flash (research/20). Offline: no radio.

The owner makes the merged image on their own PC from their stock file with upstream's tools/hrc7000_codec.py
(`--stock DM32_NRF_049_20251017.bin --board dm32 --image rx-only-lab.bin -o build/...`). Neither the stock file, the
codec nor the merged image is ever committed. This tool shows that the merge changed nothing but the codec slot:

  1. the application part is byte-identical to the lab RX-only image (and, with --manifest, that image's SHA-256 is
     the one in hardware/install-kit/MANIFEST.txt), so research/09's no-RF checks on its ELF still hold;
  2. 0xFF from the end of the application to the codec slot (0x030E8000);
  3. the slot: magic "DDRC", version 2, code at +128, code, tables and relocation list inside the slot, the table
     address inside the board's modem-SRAM window, the code no bigger than the run window, at most 64 relocations,
     CRC-32 of code, tables and relocations as in the header (upstream codec_slot.h / hrc7000_codec.slot_bytes),
     stock tag 49 (the NRF-049 build);
  4. nothing beyond the program flash (0x03100000).

It prints SHA-256 values and sizes only, never codec bytes.

  dm32-codec-check.py --merged build\\dm32\\rx-only-lab_codec.bin --lab rx-only-lab.bin [--manifest MANIFEST.txt]
                      [--upstream DIR]
Exit 0 PASS, 1 FAIL, 2 usage.
"""
import argparse
import hashlib
import os
import struct
import sys
import zlib

APP_BASE = 0x0300C000
SLOT_MAGIC = 0x43524444
SLOT_VERSION = 2
HEADER_LEN = 128
REL_MAX = 64
EXPECTED_TAG = 49


def board_layout(upstream):
    sys.path.insert(0, os.path.join(upstream, "tools"))
    import hrc7000_codec  # noqa: E402  (upstream, unmodified)
    lay = hrc7000_codec.BOARDS["dm32"]
    assert hrc7000_codec.SLOT_MAGIC == SLOT_MAGIC and hrc7000_codec.SLOT_VERSION == SLOT_VERSION
    assert hrc7000_codec.HEADER_LEN == HEADER_LEN
    return lay


def sha(b):
    return hashlib.sha256(b).hexdigest()


def manifest_sha(path):
    """The lab image's SHA-256 from MANIFEST.txt (its image-sha256: line)."""
    import re
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"image-sha256:\s*([0-9a-f]{64})\s*$", line)
            if m:
                return m.group(1)
    return None


def check(merged, lab, lay, lab_sha=None, out=print):
    fails = []

    def res(ok, text):
        out("[%s] %s" % ("PASS" if ok else "FAIL", text))
        if not ok:
            fails.append(text)
        return ok

    slot_lo, slot_hi = lay["slot"]
    slot_off = slot_lo - APP_BASE
    out("merged image: %d bytes, SHA-256 %s" % (len(merged), sha(merged)))
    out("lab image:    %d bytes, SHA-256 %s" % (len(lab), sha(lab)))
    if lab_sha is not None:
        res(sha(lab) == lab_sha, "the lab image is the one in MANIFEST.txt")
    res(len(lab) <= slot_off, "the lab image ends before the codec slot (+0x%X)" % slot_off)
    res(merged[:len(lab)] == lab, "application part identical to the lab RX-only image (%d bytes)" % len(lab))
    pad = merged[len(lab):slot_off]
    res(len(pad) == max(0, slot_off - len(lab)) and pad == b"\xff" * len(pad), "0xFF up to the codec slot")
    res(APP_BASE + len(merged) <= slot_hi, "nothing beyond 0x%08X" % slot_hi)
    slot = merged[slot_off:]
    if len(slot) < HEADER_LEN:
        res(False, "a codec slot header is present")
        return fails
    f = struct.unpack_from("<8I7I4I", slot, 0)
    magic, ver, code_off, code_len, code_ram, tab_off, tab_len, tab_ram = f[:8]
    tag, crc, rel_off, rel_count = f[15:19]
    res(magic == SLOT_MAGIC and ver == SLOT_VERSION, 'slot magic "DDRC", version 2')
    res(code_off == HEADER_LEN, "code right after the 128-byte header")
    res(code_off + code_len <= tab_off and tab_off % 4 == 0, "tables after the code, aligned")
    res(tab_off + tab_len <= rel_off and rel_count <= REL_MAX, "relocation list after the tables, %d entries" % rel_count)
    end = rel_off + 4 * rel_count
    res(end <= len(slot) <= slot_hi - slot_lo, "code, tables and relocations inside the slot (%d bytes)" % end)
    res(lay["tables"][0] <= tab_ram and tab_ram + tab_len <= lay["tables"][1],
        "table address 0x%08X inside the modem-SRAM window" % tab_ram)
    res(code_len <= lay["run"][1] - lay["run"][0], "code (%d bytes) fits the run window" % code_len)
    if end <= len(slot):
        c = zlib.crc32(slot[code_off:code_off + code_len])
        c = zlib.crc32(slot[tab_off:tab_off + tab_len], c)
        c = zlib.crc32(slot[rel_off:end], c)
        res(c & 0xFFFFFFFF == crc, "slot CRC-32")
        rels = struct.unpack_from("<%dI" % rel_count, slot, rel_off)
        res(all(r % 4 == 0 and r + 4 <= code_len for r in rels), "every relocation inside the code")
        out("codec code SHA-256 %s, tables SHA-256 %s (compare with codec_maps/dm32/dm32-nrf-049.json)"
            % (sha(slot[code_off:code_off + code_len]), sha(slot[tab_off:tab_off + tab_len])))
    res(tag == EXPECTED_TAG, "stock tag %d (NRF-049 build expected)" % tag)
    return fails


def main(argv=None, out=print):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--merged", required=True)
    ap.add_argument("--lab", required=True)
    ap.add_argument("--manifest")
    ap.add_argument("--upstream", default=os.path.join(root, "upstream", "RadioFoundry"))
    a = ap.parse_args(argv)
    try:
        with open(a.merged, "rb") as f:
            merged = f.read()
        with open(a.lab, "rb") as f:
            lab = f.read()
        lab_sha = manifest_sha(a.manifest) if a.manifest else None
        if a.manifest and lab_sha is None:
            out("dm32-codec-check: no lab image SHA-256 in %s" % a.manifest)
            return 2
        lay = board_layout(a.upstream)
    except OSError as e:
        out("dm32-codec-check: %s" % e)
        return 2
    fails = check(merged, lab, lay, lab_sha, out)
    out("RESULT: %s" % ("PASS: only the codec slot was added" if not fails else "FAIL (%d)" % len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
