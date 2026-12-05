#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.15: synthetic receive scenarios for the per-burst diagnostic (research/29n). Standard ETSI primitives
from research/data/29m/p1014_synth.py; no network frames, no network values. The CRC conventions called
"non-standard" here are arbitrary constants chosen for the test (0x1234, 0x6E21), not taken from any system.

  p1015_gen.py SCENARIO|'{json spec}' [SEED [BURSTS]]  > records     (426-octet records for p1015_chip)

Scenarios
  etsi        standard CSBKs, standard masks, two FIDs alternating, light noise, the tap fresh (b18 set)
  crcmis      one FID, a non-standard CRC convention; FEC clean (sigma 8)
  crcmis12, crcmis14  the same at sigma 12, 14
  crcmis16    the same at sigma 16 (a noisy level: about 1 burst in 2 needs 9+ corrections)
  cwoff       standard CRC, and a constant valid BPTC codeword added (xor) to every burst on air: the chip decodes
              another valid codeword with no correction
  cwoffcrc    the same with a codeword whose payload is non-zero only in the CRC octets: a CRC convention, exactly
  fixnc       standard CRC, a constant weight-16 inversion that is not a codeword (miscorrected or a failed decode)
  stale       standard traffic at sigma 16; a share (40 %) of the bursts find the tap still holding the burst before,
              b18 clear; the chip's octets are the new burst's
  stale_nob18 the same without RX_TYPE_INFO (the caller cannot read b18)
  alt         two FIDs alternating burst by burst (ABAB), each with its own non-standard convention: the global
              res_same (the radio's) sees no repeat; the per-group one sees every repeat
  altkind     a CSBK and an MBC header alternating, one non-standard convention for both
  retune      crcmis on FID 0 at frequency index 0, then the same at index 1 (one signature on both)
"""
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "29m"))
import p1014_synth as synth  # noqa: E402

FIDS = (0x00, 0x7F)
NONSTD = {0x00: 0x1234, 0x7F: 0x6E21}
B18 = 1 << 18
KIND_DT = {0: 3, 1: 4, 2: 6}  # CSBK, MBC header, data header: slot-type data type


def body(rng, fid, opcode=25):
    b = bytearray(rng.integers(0, 256, 10, dtype=np.uint8).tobytes())
    b[0] = 0x80 | opcode
    b[1] = fid
    return b


def soft(bits, sigma, rng):
    v = (bits.astype(float) * 2 - 1) * 24.0 + sigma * rng.standard_normal(196)
    return np.clip(np.trunc(v), -32, 31).astype(np.int8)


def record(freq, slot, kind, rti, have_rti, fresh, sent, tap, rx):
    rti |= KIND_DT[kind] << 8 | (slot & 1) << 19 | 1 << 2 | 2
    head = struct.pack("<BBBBIBB", 1, freq, slot, kind, rti, 1 if have_rti else 0, 1 | (2 if fresh else 0))
    return head + bytes(12) + bytes(sent) + tap.tobytes() + rx.tobytes()


NAMED = {
    "etsi": {"fids": 2},
    "crcmis": {"conv": "nonstd"},
    "crcmis12": {"conv": "nonstd", "sigma": 12.0},
    "crcmis14": {"conv": "nonstd", "sigma": 14.0},
    "crcmis16": {"conv": "nonstd", "sigma": 16.0},
    "cwoff": {"offset": "codeword"},
    "cwoffcrc": {"offset": "crconly"},
    "fixnc": {"offset": "w16"},
    "stale": {"sigma": 16.0, "stale": 0.4},
    "stale_nob18": {"sigma": 16.0, "stale": 0.4, "nob18": True},
    "alt": {"conv": "nonstd", "fids": 2, "alt": True},
    "altkind": {"conv": "one", "kinds": 2},
    "retune": {"conv": "nonstd", "retune": True},
}


def scenario(name, seed=1, n=1200):
    return run(dict(NAMED[name]), seed, n)


def run(spec, seed=1, n=1200):
    """spec keys: conv std | nonstd (per FID) | one (0x1234 for every kind); sigma; fids 1|2; alt (FID per burst, not
    per slot pair); kinds 1|2 (CSBK, MBC header alternating); retune; offset codeword | crconly | w16; stale (share of
    bursts whose tap still holds the burst before, b18 clear); chain (a stale tap keeps the tap before instead: with
    stale 1 the tap never changes after the first burst, a frozen tap); nob18; rotation (messages per FID, default 4); oneoff
    (share sent once only)."""
    rng = np.random.default_rng(seed)
    out = bytearray()
    sigma = spec.get("sigma", 8.0)
    conv = spec.get("conv", "std")
    nfid = spec.get("fids", 1)
    rotation = spec.get("rotation", 4)
    rot = {f: [body(rng, f, 25 + k) for k in range(rotation)] for f in FIDS}
    e_bits = None
    off = spec.get("offset")
    if off == "codeword":
        pe = bytearray(rng.integers(0, 256, 12, dtype=np.uint8).tobytes())
        pe[0] = pe[1] = 0  # keep opcode and FID, so the burst stays in its group
        e_bits = synth.bptc_info_bits(bytes(pe))
    elif off == "crconly":
        pe = bytes(10) + bytes([0x12 ^ 0xA5, 0x34 ^ 0xA5])  # 0xA5A5 -> 0x1234: a mask change only
        e_bits = synth.bptc_info_bits(pe)
    elif off == "w16":
        e_bits = np.zeros(196, dtype=np.uint8)
        e_bits[np.sort(rng.choice(196, 16, replace=False))] = 1
    prev_rx = prev_tap = None
    for t in range(n):
        slot = t & 1
        kind = (t // 2) % 2 if spec.get("kinds", 1) == 2 else 0
        freq = (0 if t < n // 2 else 1) if spec.get("retune") else 0
        fid = 0x00
        if nfid == 2:
            fid = FIDS[t % 2] if spec.get("alt") else FIDS[(t // 2) % 2]
        b = rot[fid][(t // 2 // nfid) % rotation] if not spec.get("alt") else rot[fid][(t // 2) % rotation]
        if spec.get("oneoff", 0.0) > 0 and rng.random() < spec["oneoff"]:
            b = body(rng, fid, 25)
        if conv == "nonstd":
            mask = NONSTD[fid]
        elif conv == "one":
            mask = 0x1234
        else:
            mask = (synth.MASK_CSBK, synth.MASK_MBC_HDR)[kind]
        sent = synth.with_crc(bytes(b), mask)
        bits = synth.info_cached(sent).copy()
        if e_bits is not None:
            bits ^= e_bits
        rx = soft(bits, sigma, rng)
        tap, fresh, rti = rx, True, B18
        if spec.get("stale", 0.0) > 0 and prev_rx is not None and rng.random() < spec["stale"]:
            tap, fresh, rti = (prev_tap if spec.get("chain") else prev_rx), False, 0  # b18 clear
        out += record(freq, slot, kind, rti, not spec.get("nob18"), fresh, sent, tap, rx)
        prev_rx, prev_tap = rx, tap
    return bytes(out)


SCENARIOS = tuple(NAMED)

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or (a[0] not in SCENARIOS and not a[0].startswith("{")):
        sys.exit(__doc__)
    seed, n = int(a[1]) if len(a) > 1 else 1, int(a[2]) if len(a) > 2 else 1200
    spec = json.loads(a[0]) if a[0].startswith("{") else dict(NAMED[a[0]])
    sys.stdout.buffer.write(run(spec, seed, n))
