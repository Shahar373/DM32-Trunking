#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.14: standard synthetic DMR vectors and an impaired-signal corpus (research/29m).

Written from ETSI TS 102 361-1 (BPTC(196,96) B.1/B.3, CRC-CCITT B.3.8 with the data type masks of B.3.12, Golay(20,8)
B.3.1, BS data sync 9.1.1, 4FSK 10.2) and independent of tools/dmr-tscc-synth.py, of the overlay's dmrFec and of
research/data/29l/fieldDiscriminator.c. tests/tools/test_p1014.py cross-checks the three encoders.

Everything is synthetic: invented payloads, no network frame, no identifier, no key. Nothing here decodes anything
but its own output.

  p1014_synth.py vectors OUT.txt [N]      labeled BPTC vectors with ground truth, for bptcConfusion.c
  p1014_synth.py corpus SPEC > records    one impaired run as binary records for softRun.c (see record())

A record is 210 octets: slot (0/1), deframed (0/1), the 12 octets sent, then 196 int8 soft values in burst order on
the HR_C7000 tap's scale as dmrSoftComb takes them (positive for a 1, a clean bit about 24, 6-bit range).
"""
import json
import sys

import numpy as np

MASK_CSBK = 0xA5A5
MASK_MBC_HDR = 0xAAAA
MASK_DATA_HDR = 0xCCCC
BS_DATA_SYNC = 0xDFF57D75DF5D
LEVEL_HZ = 648.0  # one level step; the symbols are +-1 and +-3 steps (TS 102 361-1 10.2.1)
SYM_RATE = 4800.0


# --- ETSI primitives -------------------------------------------------------------------------------------------

def crc_ccitt(octets, mask):
    """CRC-CCITT (x^16 + x^12 + x^5 + 1), initial 0, inverted, then the data type mask (B.3.8, B.3.12)."""
    crc = 0
    for o in octets:
        crc ^= o << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc ^ 0xFFFF ^ mask


def with_crc(body10, mask=MASK_CSBK):
    c = crc_ccitt(body10, mask)
    return bytes(body10) + bytes([c >> 8, c & 0xFF])


# Hamming parity equations (B.3.3 for (15,11,3), B.3.2 for (13,9,3)): the data bit indexes each parity bit sums
H15 = ((0, 1, 2, 3, 5, 7, 8), (1, 2, 3, 4, 6, 8, 9), (2, 3, 4, 5, 7, 9, 10), (0, 1, 2, 4, 6, 7, 10))
H13 = ((0, 1, 3, 5, 6), (0, 1, 2, 4, 6, 7), (0, 1, 2, 3, 5, 7, 8), (0, 2, 4, 5, 8))


def bptc_matrix(payload12, rbits=0):
    """The 13 x 15 matrix and R(3) for 12 payload octets."""
    info = [(payload12[i // 8] >> (7 - i % 8)) & 1 for i in range(96)]
    m = np.zeros((13, 15), dtype=np.uint8)
    row0 = [(rbits >> 2) & 1, (rbits >> 1) & 1, rbits & 1] + info[:8]
    rows = [row0] + [info[8 + 11 * r:19 + 11 * r] for r in range(8)]
    for r, d in enumerate(rows):
        m[r, :11] = d
        for k, eq in enumerate(H15):
            m[r, 11 + k] = sum(d[i] for i in eq) & 1
    for c in range(15):
        for k, eq in enumerate(H13):
            m[9 + k, c] = sum(int(m[i, c]) for i in eq) & 1
    return m, (rbits >> 3) & 1


def bptc_info_bits(payload12, rbits=0):
    """The 196 transmitted info bits in burst order (interleaved: bit i of the matrix order goes to 181 i mod 196)."""
    m, r3 = bptc_matrix(payload12, rbits)
    d = np.concatenate(([r3], m.reshape(-1)))
    tx = np.zeros(196, dtype=np.uint8)
    tx[(np.arange(196) * 181) % 196] = d
    return tx


def golay_20_8(data8):
    """Golay(20,8,7): the (23,12) cyclic code (generator 0xC75) shortened to 8 data bits, plus an even parity bit."""
    v = data8 << 11
    for i in range(7, -1, -1):
        if v & (1 << (i + 11)):
            v ^= 0xC75 << i
    cw = (data8 << 11) | (v & 0x7FF)
    return (cw << 1) | (bin(cw).count("1") & 1)


def burst_bits(payload12, cc=1, data_type=3, rbits=0):
    """The 264 bits of a data burst: info 98, slot type 10, sync 48, slot type 10, info 98."""
    info = bptc_info_bits(payload12, rbits)
    st = golay_20_8((cc << 4) | data_type)
    stb = np.array([(st >> (19 - i)) & 1 for i in range(20)], dtype=np.uint8)
    sync = np.array([(BS_DATA_SYNC >> (47 - i)) & 1 for i in range(48)], dtype=np.uint8)
    return np.concatenate((info[:98], stb[:10], sync, stb[10:], info[98:]))


def burst_octets(payload12, **kw):
    return np.packbits(burst_bits(payload12, **kw)).tobytes()


# --- vectors for the FEC confusion test ---------------------------------------------------------------------------

def vectors(n, seed=20261205):
    """Labeled (class, payload, burst) triples. Classes: std (a standard C_ALOHA-shaped CSBK, FID 0), altcrc (the
    same with a CRC that is not the CSBK convention), mbcmask (the MBC header mask), fidother (a valid CRC, a
    manufacturer FID), opunknown (a valid CRC, a reserved opcode)."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        body = bytearray(rng.integers(0, 256, 10, dtype=np.uint8).tobytes())
        cls = ("std", "altcrc", "mbcmask", "fidother", "opunknown")[i % 5]
        body[0] = 0x80 | 25  # LB 1, PF 0, CSBKO 25 (C_ALOHA)
        body[1] = 0x00
        mask = MASK_CSBK
        if cls == "altcrc":
            mask = 0x1234
        elif cls == "mbcmask":
            mask = MASK_MBC_HDR
        elif cls == "fidother":
            body[1] = 0x7F  # an unassigned manufacturer FID
        elif cls == "opunknown":
            body[0] = 0x80 | 0x3F  # a reserved CSBKO
        p = with_crc(body, mask)
        out.append((cls, p, burst_octets(p)))
    return out


# --- traffic ------------------------------------------------------------------------------------------------------

def make_messages(rng, rotation, content, mask):
    msgs = []
    for _ in range(rotation):
        if content == "sparse":  # mostly zero fields, as a quiet site's Alohas and broadcasts are
            body = bytearray(10)
            for k in rng.choice(np.arange(2, 10), 2, replace=False):
                body[k] = int(rng.integers(0, 256))
        else:
            body = bytearray(rng.integers(0, 256, 10, dtype=np.uint8).tobytes())
        body[0] = 0x80 | 25
        body[1] = 0
        msgs.append(with_crc(body, mask))
    return msgs


def traffic(rng, bursts, rotation=4, oneoff=0.0, content="random", mask=MASK_CSBK, dominant=0.0):
    """Per burst: slot and the 12 octets sent. Each slot repeats its own rotation; a fraction is sent once only.
    With dominant p the order is not cyclic: message 0 (an Aloha, say) with probability p, else one of the others."""
    per_slot = [make_messages(rng, rotation, content, mask) for _ in range(2)]
    slots, sent = [], []
    for t in range(bursts):
        s = t & 1
        p = per_slot[s][(t // 2) % rotation]
        if dominant > 0:
            p = per_slot[s][0] if rng.random() < dominant else per_slot[s][int(rng.integers(1, max(2, rotation)))]
        if oneoff > 0 and rng.random() < oneoff:
            p = make_messages(rng, 1, "random", mask)[0]
        slots.append(s)
        sent.append(p)
    return slots, sent


# --- signal -------------------------------------------------------------------------------------------------------

def rrc_taps(sps, span=8, beta=0.2):
    t = np.arange(-span * sps, span * sps + 1) / sps
    h = np.zeros_like(t)
    for i, x in enumerate(t):
        if abs(x) < 1e-9:
            h[i] = 1 + beta * (4 / np.pi - 1)
        elif abs(abs(x) - 1 / (4 * beta)) < 1e-9:
            h[i] = beta / np.sqrt(2) * ((1 + 2 / np.pi) * np.sin(np.pi / (4 * beta)) + (1 - 2 / np.pi) * np.cos(np.pi / (4 * beta)))
        else:
            h[i] = (np.sin(np.pi * x * (1 - beta)) + 4 * beta * x * np.cos(np.pi * x * (1 + beta))) / (np.pi * x * (1 - (4 * beta * x) ** 2))
    return h / np.sqrt(np.sum(h ** 2))


SYM_OF = {(0, 1): 3.0, (0, 0): 1.0, (1, 0): -1.0, (1, 1): -3.0}  # dibit -> level (TS 102 361-1 table 10.3)


def to_symbols(bits):
    b = bits.reshape(-1, 2)
    return np.where(b[:, 0] == 0, 1.0, -1.0) * np.where(b[:, 1] == 1, 3.0, 1.0)


def lfilter1(x, a):
    """y[n] = a y[n-1] + (1-a) x[n], without scipy."""
    try:
        from scipy.signal import lfilter  # noqa: PLC0415
        return lfilter([1 - a], [1, -a], x)
    except ImportError:
        y = np.empty_like(x)
        acc = x[0]
        for i, v in enumerate(x):
            acc = a * acc + (1 - a) * v
            y[i] = acc
        return y


def channel(sym, spec, rng, sps=10):
    """The symbol stream (levels) through the modeled chain; returns the receiver's symbol-spaced samples in levels.
    Every impairment is off unless spec names it."""
    fs = SYM_RATE * sps
    h = rrc_taps(sps)
    up = np.zeros(len(sym) * sps)
    up[::sps] = sym
    x = np.convolve(up, h, mode="same")  # transmit filter
    # RF domain: frequency -> phase -> complex envelope, a second ray, then an ideal discriminator
    if spec.get("ray_amp", 0) > 0 or spec.get("rf_cn_db") is not None:
        ph = 2 * np.pi * LEVEL_HZ * np.cumsum(x) / fs
        iq = np.exp(1j * ph)
        if spec.get("ray_amp", 0) > 0:
            d = spec.get("ray_delay", 0.5) * sps  # in symbols
            n = np.arange(len(ph))
            ph2 = np.interp(n - d, n, ph)
            iq = iq + spec["ray_amp"] * np.exp(1j * (ph2 + spec.get("ray_phase", 0.0)))
        if spec.get("rf_cn_db") is not None:
            # noise power in the 12.5 kHz channel relative to the carrier, spread over fs
            p = 10 ** (-spec["rf_cn_db"] / 10) * fs / 12500.0
            iq = iq + np.sqrt(p / 2) * (rng.standard_normal(len(iq)) + 1j * rng.standard_normal(len(iq)))
        dph = np.angle(iq[1:] * np.conj(iq[:-1]))
        x = np.concatenate(([dph[0]], dph)) * fs / (2 * np.pi * LEVEL_HZ)
    # AF domain, before the receive filter
    x = x * spec.get("dev", 1.0)
    g = spec.get("imbalance", 0.0)
    if g:
        x = np.where(x > 0, x * (1 + g), x * (1 - g))
    if spec.get("k2", 0):
        x = x + spec["k2"] * x * x / 3.0
    if spec.get("k3", 0):
        x = x + spec["k3"] * x ** 3 / 9.0
    x = x + spec.get("dc", 0.0)
    if spec.get("hpf_hz", 0):
        a = np.exp(-2 * np.pi * spec["hpf_hz"] / fs)
        x = x - lfilter1(x, a)
    if spec.get("lpf_hz", 0):
        a = np.exp(-2 * np.pi * spec["lpf_hz"] / fs)
        x = lfilter1(x, a)
    if spec.get("clip", 0):
        x = np.clip(x, -spec["clip"], spec["clip"])
    y = np.convolve(x, h, mode="same")  # receive filter: with the transmit filter a Nyquist pulse of peak 1
    # sampling instants
    k = np.arange(len(sym), dtype=float)
    t = k * sps + spec.get("t_ofs", 0.0) * sps
    if spec.get("t_jit", 0):
        t = t + spec["t_jit"] * sps * rng.standard_normal(len(sym))
    if spec.get("t_drift", 0):  # a slope from each burst's sync center, in symbols per symbol
        t = t + spec["t_drift"] * sps * (((k - 78) % 144 + 72) % 144 - 72)
    r = np.interp(t, np.arange(len(y)), y)
    # symbol domain
    if spec.get("isi_post", 0) or spec.get("isi_pre", 0):
        r = r + spec.get("isi_post", 0) * np.roll(r, 1) + spec.get("isi_pre", 0) * np.roll(r, -1)
    sig = spec.get("noise", 0.0)  # in levels, at the decision point
    if sig > 0:
        w = rng.standard_normal(len(sym))
        rho = spec.get("rho", 0.0)
        if rho:
            n = np.empty(len(sym))
            acc = w[0]
            c = np.sqrt(1 - rho * rho)
            for i in range(len(sym)):
                acc = rho * acc + c * w[i]
                n[i] = acc
        else:
            n = w
        r = r + sig * n
    if spec.get("ge_duty", 0):  # Gilbert-Elliott bursts: a bad state of mean length ge_len symbols
        ln, duty = spec.get("ge_len", 10.0), spec["ge_duty"]
        p_bg = 1.0 / ln
        p_gb = p_bg * duty / (1 - duty)
        bad = np.zeros(len(sym), dtype=bool)
        state = False
        u = rng.random(len(sym))
        for i in range(len(sym)):
            state = (u[i] >= p_bg) if state else (u[i] < p_gb)
            bad[i] = state
        r = r + bad * spec.get("ge_sigma", 2.0) * rng.standard_normal(len(sym))
    return r


def soft_from_levels(x):
    """Per dibit two tap-scale soft values (29l's mapping): the sign bit from the level, the second bit from the
    distance to the +-2 thresholds."""
    sm = np.clip(np.trunc(-x * 12.0), -32, 31)
    sl = np.clip(np.trunc((np.abs(x) - 2.0) * 24.0), -32, 31)
    return np.stack((sm, sl), axis=1).reshape(-1).astype(np.int8)


_CACHE = {}


def info_cached(p):
    if p not in _CACHE:
        if len(_CACHE) > 4096:
            _CACHE.clear()
        _CACHE[p] = bptc_info_bits(p)
    return _CACHE[p]


SYNC_SYM = to_symbols(np.array([(BS_DATA_SYNC >> (47 - i)) & 1 for i in range(48)], dtype=np.uint8))


def run_corpus(spec):
    """One run: returns the record bytes."""
    rng = np.random.default_rng(spec.get("seed", 1))
    n = spec.get("bursts", 1250)
    slots, sent = traffic(rng, n, spec.get("rotation", 4), spec.get("oneoff", 0.0), spec.get("content", "random"),
                          spec.get("mask", MASK_CSBK), spec.get("dominant", 0.0))
    out = bytearray()
    if spec.get("model", "wave") == "bit":
        # 29l's bit-domain model, re-implemented: each info bit +-24 plus Gaussian noise; 'distort' inverts i % 7 == 3
        for s, p in zip(slots, sent):
            b = info_cached(p).astype(float)
            if spec.get("distort"):
                b[3::7] = 1 - b[3::7]
            if spec.get("flip"):  # fixed positions inverted in every burst
                b[spec["flip"]] = 1 - b[spec["flip"]]
            v = (b * 2 - 1) * 24.0 + spec.get("sigma", 0.0) * rng.standard_normal(196)
            v = np.clip(np.trunc(v), -32, 31).astype(np.int8)
            out += bytes([s, 1]) + p + v.tobytes()
        return bytes(out)
    if spec.get("model") == "dibit":
        # 29l's symbol model (dcD rows), re-implemented: no filter, a level shift, noise sigma/60 levels
        for s, p in zip(slots, sent):
            x = to_symbols(info_cached(p)) + spec.get("dc", 0.0) + spec.get("sigma", 0.0) / 60.0 * rng.standard_normal(98)
            out += bytes([s, 1]) + p + soft_from_levels(x).tobytes()
        return bytes(out)
    bits = []
    for p in sent:
        bits.append(rng.integers(0, 2, 24, dtype=np.uint8))  # the CACH: content not modeled
        bits.append(burst_bits(p))
    sym = to_symbols(np.concatenate(bits))
    r = channel(sym, spec, rng).reshape(n, 144)
    rx = spec.get("rx", "fixed")
    for i in range(n):
        x = r[i]
        if rx == "syncnorm":  # offset and gain from the burst's own sync (all outer symbols)
            A = np.stack((SYNC_SYM, np.ones(24)), axis=1)
            g, d = np.linalg.lstsq(A, x[66:90], rcond=None)[0]
            x = (x - d) / g if g > 0.05 else x
        sync_err = int(np.sum((x[66:90] > 0) != (SYNC_SYM > 0)))
        st = np.concatenate((x[61:66], x[90:95]))
        st_true = np.concatenate((sym[i * 144 + 61:i * 144 + 66], sym[i * 144 + 90:i * 144 + 95]))
        st_bits = soft_from_levels(st) > 0
        st_ref = soft_from_levels(st_true) > 0
        deframed = sync_err <= 2 and int(np.sum(st_bits != st_ref)) <= 3
        info = np.concatenate((x[12:61], x[95:144]))
        out += bytes([slots[i], 1 if deframed else 0]) + sent[i] + soft_from_levels(info).tobytes()
    return bytes(out)


def main(argv):
    if len(argv) >= 3 and argv[1] == "vectors":
        n = int(argv[3]) if len(argv) > 3 else 2000
        with open(argv[2], "w", encoding="ascii") as f:
            for cls, p, b in vectors(n):
                f.write(f"{cls} {p.hex()} {b.hex()}\n")
        return 0
    if len(argv) == 3 and argv[1] == "corpus":
        sys.stdout.buffer.write(run_corpus(json.loads(argv[2])))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
