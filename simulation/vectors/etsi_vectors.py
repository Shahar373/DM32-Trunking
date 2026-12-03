#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Independent DMR Tier III test vectors, built from the ETSI text alone.

Every PDU here is assembled bit by bit from the field tables in ETSI_LAYOUTS.md (a clean-room extraction of
TS 102 361-4 V1.12.1 and TS 102 361-1), and its CRC is computed by plain polynomial division as TS 102 361-1 B.3.7 and
B.3.8 describe it. No code of RadioFoundry (or of any other DMR implementation) is used or imported, so these vectors
can find a fault that the engine's own encoder would share with its decoder.

Output: one vector per line, `<kind> <hex> key=value ...` (see the README next to this file). The output is
deterministic: the same script writes the same bytes, so a committed copy can be checked against a fresh one.

    python3 -I etsi_vectors.py > etsi_vectors.txt
"""
import binascii
import random
import sys

# --- CRC, TS 102 361-1 B.3.8 / B.3.12 / B.3.7 ------------------------------------------------------------------

def crc_ccitt(octets):
    """FH(x) = (x^16 M(x) mod GH(x)) + IH(x), GH = x^16+x^12+x^5+1, IH = all 16 ones, initial remainder 0.
    The MSB of octet 0 is the highest power of M(x). Done as long division, one message bit at a time."""
    bits = []
    for o in octets:
        bits += [(o >> (7 - i)) & 1 for i in range(8)]
    bits += [0] * 16                           # x^16 M(x)
    gen = [1] + [(0x1021 >> (15 - i)) & 1 for i in range(16)]   # 17 coefficients, x^16 first
    for i in range(len(bits) - 16):
        if bits[i]:
            for j in range(17):
                bits[i + j] ^= gen[j]
    rem = 0
    for b in bits[-16:]:
        rem = (rem << 1) | b
    return rem ^ 0xFFFF                        # + IH(x)


def crc8_slc(slc28):
    """B.3.7: G8(x) = x^8 + x^2 + x + 1 over the 28 short-LC bits, initial remainder 0, no inversion, no mask."""
    bits = [(slc28 >> (27 - i)) & 1 for i in range(28)] + [0] * 8
    gen = [1, 0, 0, 0, 0, 0, 1, 1, 1]
    for i in range(28):
        if bits[i]:
            for j in range(9):
                bits[i + j] ^= gen[j]
    r = 0
    for b in bits[-8:]:
        r = (r << 1) | b
    return r


MASK_CSBK = 0xA5A5      # B.3.12 Table B.21
MASK_MBC_HDR = 0xAAAA
MASK_NONE = 0x0000      # an MBC last block carries no mask

# --- a bit writer: offsets as in ETSI_LAYOUTS.md (bit 0 = MSB of octet 0) -------------------------------------

class Pdu:
    def __init__(self):
        self.bits = [0] * 80
        self.used = [False] * 80

    def put(self, offset, width, value):
        if value < 0 or value >= (1 << width):
            raise ValueError("value %d does not fit %d bits at %d" % (value, width, offset))
        for i in range(width):
            if self.used[offset + i]:
                raise ValueError("bit %d written twice" % (offset + i))
            self.used[offset + i] = True
            self.bits[offset + i] = (value >> (width - 1 - i)) & 1

    def octets(self, mask):
        if not all(self.used):
            raise ValueError("bits not written: %s" % [i for i, u in enumerate(self.used) if not u])
        out = bytearray(10)
        for i, b in enumerate(self.bits):
            out[i // 8] |= b << (7 - i % 8)
        crc = crc_ccitt(out) ^ mask
        return bytes(out) + bytes([crc >> 8, crc & 0xFF])


def header(p, lb, op, fid=0, pf=0):
    p.put(0, 1, lb)     # LB
    p.put(1, 1, pf)     # PF
    p.put(2, 6, op)     # CSBKO
    p.put(8, 8, fid)    # FID


# --- PDUs ---------------------------------------------------------------------------------------------------------

OP = dict(C_ALOHA=25, C_BCAST=40, P_CLEAR=46, PV_GRANT=48, TV_GRANT=49, BTV_GRANT=50, PD_GRANT=51, TD_GRANT=52,
          PV_GRANT_DX=53, PD_GRANT_DX=54, PD_GRANT_MI=55, TD_GRANT_MI=56, C_MOVE=57)
GRANTS = ["PV_GRANT", "TV_GRANT", "BTV_GRANT", "PD_GRANT", "TD_GRANT", "PV_GRANT_DX", "PD_GRANT_DX",
          "PD_GRANT_MI", "TD_GRANT_MI"]
# bit 29 is reserved for these (Table 7.9, 7.10); PD_GRANT_DX has HI_RATE fixed at 0 (Table 7.14)
BIT29_ZERO = {"PV_GRANT", "PV_GRANT_DX", "PD_GRANT_DX"}


def aloha(f):
    p = Pdu()
    header(p, 1, OP["C_ALOHA"])
    p.put(16, 1, 0)                     # reserved
    p.put(17, 1, f["tsccas"])
    p.put(18, 1, f["sitesync"])
    p.put(19, 3, f["version"])
    p.put(22, 1, f["offset"])
    p.put(23, 1, f["active"])
    p.put(24, 5, f["mask"])
    p.put(29, 2, f["svc"])
    p.put(31, 4, f["nrand"])
    p.put(35, 1, f["reg"])
    p.put(36, 4, f["backoff"])
    p.put(40, 16, f["syscode"])
    p.put(56, 24, f["ms"])
    return p.octets(MASK_CSBK)


def grant(f, lb=1):
    p = Pdu()
    header(p, lb, OP[f["pdu"]])
    p.put(16, 12, f["lpcn"])
    p.put(28, 1, f["slot"])             # 0 = TDMA channel 1
    p.put(29, 1, f["bit29"])
    p.put(30, 1, f["emerg"])
    p.put(31, 1, f["bit31"])
    p.put(32, 24, f["dst"])
    p.put(56, 24, f["src"])
    return p.octets(MASK_CSBK if lb else MASK_MBC_HDR)


def bcast(f):
    p = Pdu()
    header(p, 1, OP["C_BCAST"])
    p.put(16, 5, f["type"])
    p.put(21, 14, f["p1"])
    p.put(35, 1, f["reg"])
    p.put(36, 4, f["backoff"])
    p.put(40, 16, f["syscode"])
    p.put(56, 24, f["p2"])
    return p.octets(MASK_CSBK)


def clear(f):
    p = Pdu()
    header(p, 1, OP["P_CLEAR"])
    p.put(16, 12, f["lpcn"])
    p.put(28, 3, 0)                     # reserved
    p.put(31, 1, f["gi"])
    p.put(32, 24, f["dst"])
    p.put(56, 24, f["src"])
    return p.octets(MASK_CSBK)


def move(f):
    p = Pdu()
    header(p, 1, OP["C_MOVE"])
    p.put(16, 9, 0)
    p.put(25, 5, f["mask"])
    p.put(30, 5, 0)
    p.put(35, 1, f["reg"])
    p.put(36, 4, f["backoff"])
    p.put(40, 4, 0)
    p.put(44, 12, f["pcn"])
    p.put(56, 24, f["ms"])
    return p.octets(MASK_CSBK)


def cg_ap(f):
    """Table 7.16 with CdefParms type 0 (Table 7.103): the last block of an MBC, CRC without a mask."""
    p = Pdu()
    p.put(0, 1, 1)                      # LB
    p.put(1, 1, 0)                      # PF
    p.put(2, 6, OP[f["pdu"]])           # CSBKO of the header
    p.put(8, 4, 0)                      # reserved
    p.put(12, 4, f["cc"])
    p.put(16, 4, 0)                     # Cdeftype 0
    p.put(20, 2, 0)                     # reserved
    p.put(22, 12, f["chan"])
    p.put(34, 10, f["txmhz"])
    p.put(44, 13, f["txkhz"])
    p.put(57, 10, f["rxmhz"])
    p.put(67, 13, f["rxkhz"])
    return p.octets(MASK_NONE)


def slc_sys_parms(f):
    """Table 7.33 (C_SYS_Parms, SLCO 2) / 7.34 (P_SYS_Parms, SLCO 3): 28 bits, MSB first."""
    v = 0
    for width, val in ((4, f["slco"]), (2, f["model"]), (12, f["netsite"]), (1, f["reg"]), (9, f["csc"])):
        assert 0 <= val < (1 << width)
        v = (v << width) | val
    return v


# C_SYScode, Table 6.5 / Figure 6.15: MODEL 2 bits, then NET and SITE in the model's widths, then PAR 2 bits
NET_SITE = {0: (9, 3), 1: (7, 5), 2: (4, 8), 3: (2, 10)}


def syscode(model, net, site, par):
    nb, sb = NET_SITE[model]
    assert net < (1 << nb) and site < (1 << sb) and par < 4
    return (model << 14) | (net << (14 - nb)) | (site << 2) | par


# --- output ---------------------------------------------------------------------------------------------------

def line(kind, data, fields):
    h = data.hex() if isinstance(data, (bytes, bytearray)) else data
    return " ".join([kind, h] + ["%s=%s" % (k, v) for k, v in fields.items()])


def kv(f, keys):
    return {k: f[k] for k in keys}


def main():
    rnd = random.Random(361)            # fixed: the output must not change between runs
    out = ["# Independent DMR Tier III vectors from the ETSI text (simulation/vectors/etsi_vectors.py).",
           "# Generated; do not edit. kind hex key=value ..."]

    # CRC self-check against a value worked by hand from B.3.8, so the division above is anchored independently:
    # ten zero octets give remainder 0, so the CRC is IH(x) = 0xFFFF, and 0x5A5A once the CSBK mask is applied.
    assert crc_ccitt(bytes(10)) == 0xFFFF
    assert crc8_slc(0) == 0
    # and against Python's own CRC-CCITT (binascii.crc_hqx: poly 0x1021, MSB first, here with initial value 0),
    # which B.3.8 is before its inversion
    anchor = random.Random(0)
    for _ in range(200):
        m = bytes(anchor.randrange(256) for _ in range(10))
        assert crc_ccitt(m) == binascii.crc_hqx(m, 0) ^ 0xFFFF

    def syscodes():
        model = rnd.randrange(4)
        nb, sb = NET_SITE[model]
        return model, rnd.randrange(1 << nb), rnd.randrange(1 << sb), rnd.randrange(4)

    # C_ALOHA: boundaries, then random
    fixed = [dict(tsccas=0, sitesync=0, version=0, offset=0, active=0, mask=0, svc=0, nrand=0, reg=0, backoff=0,
                  syscode=0, ms=0),
             dict(tsccas=1, sitesync=1, version=7, offset=1, active=1, mask=31, svc=3, nrand=15, reg=1, backoff=15,
                  syscode=0xFFFF, ms=0xFFFFFF),
             dict(tsccas=0, sitesync=1, version=2, offset=0, active=1, mask=0, svc=0, nrand=6, reg=0, backoff=6,
                  syscode=syscode(1, 21, 3, 3), ms=0)]
    for _ in range(40):
        fixed.append(dict(tsccas=rnd.randrange(2), sitesync=rnd.randrange(2), version=rnd.randrange(8),
                          offset=rnd.randrange(2), active=rnd.randrange(2), mask=rnd.randrange(25),
                          svc=rnd.randrange(4), nrand=rnd.randrange(16), reg=rnd.randrange(2),
                          backoff=rnd.randrange(16), syscode=rnd.randrange(1 << 16), ms=rnd.randrange(1 << 24)))
    for f in fixed:
        out.append(line("csbk", aloha(f), dict(op=25, crcmask="a5a5", **f)))

    # grants, every opcode 48..56, CSBK and MBC-header forms
    for name in GRANTS:
        cases = [dict(lpcn=1, slot=0, bit29=0, emerg=0, bit31=0, dst=1, src=1),
                 dict(lpcn=4094, slot=1, bit29=0 if name in BIT29_ZERO else 1, emerg=1, bit31=1, dst=0xFFFCDF,
                      src=0xFFFFFF)]
        for _ in range(20):
            cases.append(dict(lpcn=rnd.randrange(1, 4095), slot=rnd.randrange(2),
                              bit29=0 if name in BIT29_ZERO else rnd.randrange(2), emerg=rnd.randrange(2),
                              bit31=rnd.randrange(2), dst=rnd.randrange(1 << 24), src=rnd.randrange(1 << 24)))
        for f in cases:
            f["pdu"] = name
            out.append(line("csbk", grant(f), dict(op=OP[name], crcmask="a5a5", **kv(f, ["lpcn", "slot", "bit29", "emerg",
                                                                                     "bit31", "dst", "src"]))))

    # absolute grants: an MBC header (LPCN 0xFFF, mask 0xAAAA) and its CG_AP last block (no mask)
    for name in GRANTS:
        for _ in range(4):
            g = dict(pdu=name, lpcn=0xFFF, slot=rnd.randrange(2), bit29=0 if name in BIT29_ZERO else rnd.randrange(2),
                     emerg=rnd.randrange(2), bit31=rnd.randrange(2), dst=rnd.randrange(1 << 24),
                     src=rnd.randrange(1 << 24))
            out.append(line("csbk", grant(g, lb=0), dict(op=OP[name], crcmask="aaaa", lb=0,
                                                       **kv(g, ["lpcn", "slot", "bit29", "emerg", "bit31", "dst",
                                                                "src"]))))
            c = dict(pdu=name, cc=rnd.randrange(16), chan=rnd.randrange(1, 4095), txmhz=rnd.randrange(30, 1000),
                     txkhz=rnd.randrange(8000), rxmhz=rnd.randrange(30, 1000), rxkhz=rnd.randrange(8000))
            out.append(line("cgap", cg_ap(c), dict(op=OP[name], **kv(c, ["cc", "chan", "txmhz", "txkhz", "rxmhz",
                                                                        "rxkhz"]))))
    # a worked one: 452.250 MHz receive, 5 MHz split, as the synthetic site's absolute grants use (Annex C.1.1.4)
    c = dict(pdu="TV_GRANT", cc=1, chan=0x7A1, txmhz=457, txkhz=2000, rxmhz=452, rxkhz=2000)
    out.append(line("cgap", cg_ap(c), dict(op=49, **kv(c, ["cc", "chan", "txmhz", "txkhz", "rxmhz", "rxkhz"]))))
    c = dict(pdu="TV_GRANT", cc=15, chan=4094, txmhz=999, txkhz=7999, rxmhz=999, rxkhz=7999)
    out.append(line("cgap", cg_ap(c), dict(op=49, **kv(c, ["cc", "chan", "txmhz", "txkhz", "rxmhz", "rxkhz"]))))

    # C_BCAST, every announcement type 0-7 plus random parameters
    for t in list(range(8)) + [rnd.randrange(32) for _ in range(12)]:
        f = dict(type=t, p1=rnd.randrange(1 << 14), reg=rnd.randrange(2), backoff=rnd.randrange(16),
                 syscode=rnd.randrange(1 << 16), p2=rnd.randrange(1 << 24))
        out.append(line("csbk", bcast(f), dict(op=40, crcmask="a5a5", **f)))

    # P_CLEAR
    for f in [dict(lpcn=0, gi=0, dst=0xFFFED4, src=0xFFFECA), dict(lpcn=4094, gi=1, dst=0xFFFFFF, src=0xFFFFFF)] + \
             [dict(lpcn=rnd.randrange(4095), gi=rnd.randrange(2), dst=rnd.randrange(1 << 24),
                   src=rnd.randrange(1 << 24)) for _ in range(20)]:
        out.append(line("csbk", clear(f), dict(op=46, crcmask="a5a5", **f)))

    # C_MOVE
    for f in [dict(mask=0, reg=0, backoff=0, pcn=1, ms=0), dict(mask=24, reg=1, backoff=15, pcn=4094, ms=0xFFFFFF)] + \
             [dict(mask=rnd.randrange(25), reg=rnd.randrange(2), backoff=rnd.randrange(16),
                   pcn=rnd.randrange(1, 4095), ms=rnd.randrange(1 << 24)) for _ in range(20)]:
        out.append(line("csbk", move(f), dict(op=57, crcmask="a5a5", **f)))

    # short LC C_SYS_Parms / P_SYS_Parms with their CRC-8
    for i in range(40):
        f = dict(slco=2 if i % 4 else 3, model=rnd.randrange(4), netsite=rnd.randrange(1 << 12),
                 reg=rnd.randrange(2), csc=rnd.randrange(512))
        if i == 0:
            f = dict(slco=2, model=0, netsite=0, reg=0, csc=0)
        if i == 1:
            f = dict(slco=2, model=3, netsite=0xFFF, reg=1, csc=511)
        v = slc_sys_parms(f)
        out.append(line("slc", "%07x" % v, dict(crc8="%02x" % crc8_slc(v), **f)))

    # C_SYScode partition
    for model in range(4):
        nb, sb = NET_SITE[model]
        for net, site, par in [(0, 0, 0), ((1 << nb) - 1, (1 << sb) - 1, 3)] + \
                              [(rnd.randrange(1 << nb), rnd.randrange(1 << sb), rnd.randrange(4)) for _ in range(8)]:
            out.append(line("syscode", "%04x" % syscode(model, net, site, par),
                            dict(model=model, net=net, site=site, par=par)))

    # negative vectors: a valid CSBK with one bit flipped anywhere in its 96 bits must fail the CRC check
    for _ in range(60):
        f = dict(pdu=rnd.choice(GRANTS), lpcn=rnd.randrange(1, 4095), slot=rnd.randrange(2), bit29=0,
                 emerg=rnd.randrange(2), bit31=rnd.randrange(2), dst=rnd.randrange(1 << 24),
                 src=rnd.randrange(1 << 24))
        d = bytearray(grant(f))
        bit = rnd.randrange(96)
        d[bit // 8] ^= 0x80 >> (bit % 8)
        out.append(line("bad", bytes(d), dict(crcmask="a5a5", flipped=bit)))
    # and a valid one checked with the wrong data-type mask
    for _ in range(10):
        f = dict(pdu="TV_GRANT", lpcn=rnd.randrange(1, 4095), slot=0, bit29=0, emerg=0, bit31=0,
                 dst=rnd.randrange(1 << 24), src=rnd.randrange(1 << 24))
        out.append(line("bad", grant(f), dict(crcmask="aaaa", flipped="mask")))
    # short LCs with a wrong CRC-8
    for _ in range(10):
        v = rnd.randrange(1 << 28)
        out.append(line("badslc", "%07x" % v, dict(crc8="%02x" % (crc8_slc(v) ^ (1 << rnd.randrange(8))))))

    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
