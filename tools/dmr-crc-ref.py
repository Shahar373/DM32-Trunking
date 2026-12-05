#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 DM32-Trunking contributors
"""Independent reference for the DMR CRC-CCITT of CSBK, MBC and data headers (ETSI TS 102 361-1 B.3.7, B.3.12).

Written from the standard's description only, by polynomial long division over a bit list: no table, no shift
register, nothing shared with the firmware's dmr_crc_ccitt(). Used to check the firmware and its vector files.

  G(x) = x^16 + x^12 + x^5 + 1; the 80 information bits, most significant bit of octet 0 first, times x^16, divided by
  G(x); the remainder inverted (ones' complement), then XORed with the data type's mask (CSBK 0xA5A5, MBC header
  0xAAAA, data header 0xCCCC, PI header 0x6969); sent most significant octet first in octets 10 and 11.

Run with no arguments: self-check against the published CRC-16/GSM check value, the vector files given, and print
synthetic vectors (valid and deliberately corrupted).
"""
import binascii
import json
import sys

POLY_BITS = [1] + [0] * 3 + [1] + [0] * 6 + [1] + [0] * 4 + [1]  # x^16 .. x^0: 1 0001 0000 0010 0001
MASKS = {"csbk": 0xA5A5, "mbc_hdr": 0xAAAA, "data_hdr": 0xCCCC, "pi": 0x6969, "mbc_cont": 0x0000}


def bits_of(data):
    return [(b >> (7 - i)) & 1 for b in data for i in range(8)]


def remainder(data):
    """The remainder of data(x) * x^16 / G(x), by long division."""
    work = bits_of(data) + [0] * 16
    for i in range(len(work) - 16):
        if work[i]:
            for j, p in enumerate(POLY_BITS):
                work[i + j] ^= p
    r = 0
    for b in work[-16:]:
        r = (r << 1) | b
    return r


def crc16(data, mask):
    return (remainder(data) ^ 0xFFFF) ^ mask


def crc_ok(pdu12, kind):
    return len(pdu12) == 12 and crc16(pdu12[:10], MASKS[kind]) == (pdu12[10] << 8 | pdu12[11])


def residual(pdu12, kind):
    """received CRC XOR expected: 0 when good; a constant over many PDUs points at a convention, not noise."""
    return (pdu12[10] << 8 | pdu12[11]) ^ crc16(pdu12[:10], MASKS[kind])


def self_check():
    fails = 0
    # Published catalogue check value of CRC-16/GSM (poly 0x1021, init 0, refin/refout false, xorout 0xFFFF): 0xCE3C.
    # That is exactly the unmasked DMR CRC-CCITT
    got = remainder(b"123456789") ^ 0xFFFF
    if got != 0xCE3C:
        print(f"FAIL CRC-16/GSM check: {got:04x} != ce3c")
        fails += 1
    # A second, different implementation in the Python library (CRC-CCITT XMODEM, init 0, not inverted)
    for n in range(0, 200, 7):
        d = bytes((i * 37 + n) & 0xFF for i in range(10))
        if remainder(d) != binascii.crc_hqx(d, 0):
            print(f"FAIL crc_hqx disagrees on {d.hex()}")
            fails += 1
    return fails


def check_vector_file(path):
    fails = n = 0
    with open(path) as f:
        for line in f:
            v = json.loads(line)
            if v.get("vec") != "csbk" or "hex" not in v or v.get("crc") not in MASKS:
                continue
            pdu = bytes.fromhex(v["hex"])
            if len(pdu) != 12:
                continue
            n += 1
            if crc_ok(pdu, v["crc"]) != v["crc_ok"]:
                print(f"FAIL {path}: {v.get('name')} {v['hex']} crc_ok {v['crc_ok']}")
                fails += 1
    return n, fails


def synthetic():
    """Synthetic CSBKs: fields from the standard's tables, values invented (no real system, no real IDs)."""
    out = []
    # C_ALOHA (opcode 25, LB 1, PF 0, FID 0) with an invented system code and MS address
    aloha = bytes([0x80 | 25, 0x00, 0x48, 0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE])
    # C_BCAST (opcode 40) invented parameters
    bcast = bytes([0x80 | 40, 0x00, 0x00, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77])
    # BS_Dwn_Act (opcode 0x38), source 1234567 (a lab ID)
    act = bytes([0xB8, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x12, 0xD6, 0x87])
    zeros = bytes(10)
    for name, body in (("C_ALOHA", aloha), ("C_BCAST", bcast), ("BS_Dwn_Act", act), ("zeros", zeros)):
        c = crc16(body, MASKS["csbk"])
        good = body + bytes([c >> 8, c & 0xFF])
        out.append({"name": name, "hex": good.hex(), "crc_ok": True, "residual": 0})
        variants = {
            "no_mask": body + bytes([(c ^ 0xA5A5) >> 8, (c ^ 0xA5A5) & 0xFF]),
            "not_inverted": body + bytes([(c ^ 0xFFFF) >> 8, (c ^ 0xFFFF) & 0xFF]),
            "swapped": body + bytes([c & 0xFF, c >> 8]),
            "mbc_mask": body + bytes([(c ^ 0xA5A5 ^ 0xAAAA) >> 8, (c ^ 0xA5A5 ^ 0xAAAA) & 0xFF]),
            "bit_flip": bytes([body[0] ^ 0x01]) + body[1:] + bytes([c >> 8, c & 0xFF]),
        }
        for k, v in variants.items():
            out.append({"name": f"{name}/{k}", "hex": v.hex(), "crc_ok": crc_ok(v, "csbk"),
                        "residual": residual(v, "csbk")})
    return out


def main(argv):
    fails = self_check()
    for path in argv:
        n, f = check_vector_file(path)
        print(f"# {path}: {n} CRC vectors, {f} disagree")
        fails += f
    for v in synthetic():
        print(json.dumps(v))
    print("# dmr-crc-ref: " + ("PASS" if fails == 0 else f"{fails} FAILED"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
