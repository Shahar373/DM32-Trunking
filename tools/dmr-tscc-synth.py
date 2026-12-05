#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 DM32-Trunking contributors
"""A synthetic, standard DMR Tier III control channel (TSCC), built independently of the firmware.

Written from ETSI TS 102 361-1 (bursts, BPTC, slot type, CACH, sync, 4FSK) and TS 102 361-4 (C_ALOHA, C_SYScode)
only. It shares no code with RadioFoundry; tests/tools/tscc_ref.c checks every layer against the firmware's own
decoders, so a disagreement shows which side is wrong. The system, IDs and frequencies are invented.

  dmr-tscc-synth.py bursts [--frames N] [--cc 1] [--model large --net 3 --site 1] [--fault F]   JSON lines, one per slot
  dmr-tscc-synth.py iq OUT.cs16 [--rate 960000] [--seconds 2.4] [...]                          4FSK baseband, a loop
      [--format cs16|cf32] [--offset-hz F] [--dev-scale K] [--ppm P] [--cn-db C] [--invert]   controlled impairments
  dmr-tscc-synth.py tap OUT.s16 [--rate 8000] [--dc-hz F] [--hpf-hz F] [--clip-hz F] [...]     a discriminator output
  dmr-tscc-synth.py corpus                                                                     named single bursts
  dmr-tscc-synth.py check                                                                      self-check, demodulates
  dmr-tscc-synth.py plan                                                                       the bench's frequencies

Faults (for the bench's negative cases): none, no_mask (the CSBK CRC without its mask), flip (one info bit always
wrong), noise (random info bits). Nothing here transmits: the IQ file is for a later, separately approved bench run.
"""
import argparse
import json
import math
import random
import struct
import sys

# ---- Bits ----


def bits_from_int(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def int_from_bits(b):
    v = 0
    for x in b:
        v = (v << 1) | x
    return v


def bits_from_bytes(data):
    return [(b >> (7 - i)) & 1 for b in data for i in range(8)]


def bytes_from_bits(b):
    return bytes(int_from_bits(b[i:i + 8]) for i in range(0, len(b), 8))


def poly_rem(bits, gen_bits):
    """The remainder of bits(x) * x^deg / g(x), g given MSB first with its leading 1."""
    deg = len(gen_bits) - 1
    work = list(bits) + [0] * deg
    for i in range(len(bits)):
        if work[i]:
            for j, g in enumerate(gen_bits):
                work[i + j] ^= g
    return work[-deg:]


# ---- CRC-CCITT and masks (361-1 B.3.7, B.3.12) ----

G_CCITT = bits_from_int(0x11021, 17)
MASK_CSBK = 0xA5A5


def crc16(data10, mask):
    r = int_from_bits(poly_rem(bits_from_bytes(data10), G_CCITT))
    return (r ^ 0xFFFF) ^ mask


# ---- CSBKs (361-4 7.1) ----

MODELS = {"tiny": (0, 9, 3), "small": (1, 7, 5), "large": (2, 4, 8), "huge": (3, 2, 10)}


def syscode(model, net, site, par):
    m, nb, sb = MODELS[model]
    if net >= 1 << nb or site >= 1 << sb:
        raise ValueError("net or site out of range for the model")
    return int_from_bits(bits_from_int(m, 2) + bits_from_int(net, nb) + bits_from_int(site, sb) + bits_from_int(par, 2))


def c_aloha(sysc, ms_addr=0, nrand_wait=6, backoff=1, version=2, mask=0, service_fn=0, reg=0, tsccas=0,
            site_ts_sync=0, offset=0, active=0):
    b = [1, 0] + bits_from_int(25, 6)            # LB, PF, CSBKO C_ALOHA
    b += bits_from_int(0, 8)                     # FID: standard
    b += [0, tsccas, site_ts_sync] + bits_from_int(version, 3) + [offset, active]
    b += bits_from_int(mask, 5) + bits_from_int(service_fn, 2) + bits_from_int(nrand_wait, 4) + [reg]
    b += bits_from_int(backoff, 4) + bits_from_int(sysc, 16) + bits_from_int(ms_addr, 24)
    assert len(b) == 80
    return bytes_from_bits(b)


def csbk_with_crc(body10, fault="none", rng=None):
    c = crc16(body10, MASK_CSBK)
    if fault == "no_mask":
        c ^= MASK_CSBK
    out = bytearray(body10 + bytes([c >> 8, c & 0xFF]))
    if fault == "flip":
        out[3] ^= 0x10
    elif fault == "noise":
        out[:] = bytes(rng.randrange(256) for _ in range(12))
    return bytes(out)


# ---- BPTC(196,96) (361-1 B.1.1, B.3.4, B.3.5) ----


def hamming_15_11(d):
    p0 = d[0] ^ d[1] ^ d[2] ^ d[3] ^ d[5] ^ d[7] ^ d[8]
    p1 = d[1] ^ d[2] ^ d[3] ^ d[4] ^ d[6] ^ d[8] ^ d[9]
    p2 = d[2] ^ d[3] ^ d[4] ^ d[5] ^ d[7] ^ d[9] ^ d[10]
    p3 = d[0] ^ d[1] ^ d[2] ^ d[4] ^ d[6] ^ d[7] ^ d[10]
    return list(d) + [p0, p1, p2, p3]


def hamming_13_9(d):
    p0 = d[0] ^ d[1] ^ d[3] ^ d[5] ^ d[6]
    p1 = d[0] ^ d[1] ^ d[2] ^ d[4] ^ d[6] ^ d[7]
    p2 = d[0] ^ d[1] ^ d[2] ^ d[3] ^ d[5] ^ d[7] ^ d[8]
    p3 = d[0] ^ d[2] ^ d[4] ^ d[5] ^ d[8]
    return list(d) + [p0, p1, p2, p3]


def bptc_encode(payload12, rbits=0):
    """96 info bits (I(95) first) and R(3)-R(0) into the 196 transmitted (interleaved) bits."""
    info = bits_from_bytes(payload12)
    r = bits_from_int(rbits, 4)
    data = r[1:] + info                          # R(2), R(1), R(0), then I(95)..I(0): 99 bits in rows 0-8
    rows = [hamming_15_11(data[11 * k:11 * k + 11]) for k in range(9)]
    cols = [hamming_13_9([rows[k][c] for k in range(9)]) for c in range(15)]
    matrix = [[cols[c][k] for c in range(15)] for k in range(13)]
    flat = [r[0]] + [x for row in matrix for x in row]   # R(3), then the 195 matrix bits row by row
    out = [0] * 196
    for i in range(196):
        out[(i * 181) % 196] = flat[i]
    return out


def bptc_decode_plain(bits196):
    """No correction: just the inverse, for the self-check."""
    flat = [0] * 196
    for i in range(196):
        flat[i] = bits196[(i * 181) % 196]
    m = flat[1:]
    data = [m[15 * k + c] for k in range(9) for c in range(11)]
    return bytes_from_bits(data[3:]), int_from_bits([flat[0]] + data[:3])


# ---- Slot type: Golay(20,8,7) (361-1 B.3.1) ----

G_GOLAY = bits_from_int(0xC75, 12)               # x^11 + x^10 + x^6 + x^5 + x^4 + x^2 + 1, Golay(23,12)


def golay_20_8(data8):
    """Golay(20,8): the (24,12) extended Golay code shortened by four leading zeros: 8 data, 11 parity, 1 overall."""
    msg = [0, 0, 0, 0] + bits_from_int(data8, 8)
    par = poly_rem(msg, G_GOLAY)
    word = msg + par
    word.append(sum(word) & 1)
    return word[4:]


def slot_type_bits(cc, dt):
    return golay_20_8((cc << 4) | dt)


# ---- CACH (361-1 4.5, 9.1.4, B.2.3, B.3.3, B.3.5, B.4.1) ----

G_H74 = bits_from_int(0b1011, 4)                 # x^3 + x + 1
G_H1712 = bits_from_int(0b100101, 6)             # x^5 + x^2 + 1
G_CRC8 = bits_from_int(0x107, 9)                 # x^8 + x^2 + x + 1
TACT_POS = (0, 4, 8, 12, 14, 18, 22)


def tact(at, tc, lcss):
    d = [at, tc] + bits_from_int(lcss, 2)
    return d + poly_rem(d, G_H74)


def cach(at, tc, lcss, payload17):
    t = tact(at, tc, lcss)
    out, ti, pi = [], 0, 0
    for i in range(24):
        if i in TACT_POS:
            out.append(t[ti])
            ti += 1
        else:
            out.append(payload17[pi])
            pi += 1
    return out


def short_lc_payloads(slc28):
    """Short LC (28 bits) and its CRC-8 into four 17-bit CACH payloads (B.2.3)."""
    d = bits_from_int(slc28, 28)
    d += poly_rem(d, G_CRC8)
    rows = [d[12 * k:12 * k + 12] for k in range(3)]
    rows = [r + poly_rem(r, G_H1712) for r in rows]
    rows.append([rows[0][c] ^ rows[1][c] ^ rows[2][c] for c in range(17)])
    seq = [rows[k][c] for c in range(17) for k in range(4)]
    return [seq[17 * i:17 * i + 17] for i in range(4)]


# ---- Sync and the burst (361-1 9.1.1, 9.1.2, 9.3.6) ----

SYNC_BS_DATA = bits_from_int(0xDFF57D75DF5D, 48)
DT_CSBK = 3


def burst(cc, dt, payload12, rbits=0):
    info = bptc_encode(payload12, rbits)
    st = slot_type_bits(cc, dt)
    return info[:98] + st[:10] + SYNC_BS_DATA + st[10:] + info[98:]


def tscc_slots(frames, cc, sysc, fault="none", seed=1, ms_addr=0):
    """2 x frames slots of a continuous BS outbound: CACH + a C_ALOHA burst on both timeslots, the CACH carrying a
    Null short LC (SLCO 0) in four parts. Yields dicts with the bits and what they hold."""
    rng = random.Random(seed)
    slc = short_lc_payloads(0)
    lcss_seq = (1, 3, 3, 2)
    for n in range(2 * frames):
        tc = n & 1
        part = n % 4
        c = cach(0, tc, lcss_seq[part], slc[part])
        body = c_aloha(sysc, ms_addr=ms_addr)
        pdu = csbk_with_crc(body, fault, rng)
        yield {"slot": n, "tc": tc, "cach": c, "pdu": pdu, "burst": burst(cc, DT_CSBK, pdu)}



def pdu_from(body10, mask=MASK_CSBK):
    c = crc16(body10, mask)
    return body10 + bytes([c >> 8, c & 0xFF])


def corpus():
    """Named single bursts for differential runs of two decoders: what each case holds and what a strict standard
    receiver must make of it. Invented identities only (system Large/3/1, MS 0)."""
    sysc = syscode("large", 3, 1, 1)
    al = c_aloha(sysc)
    good = pdu_from(al)
    cases = []

    def add(name, pdu, expect, cc=1, dt=DT_CSBK, flips=(), rbits=0, note="", st_flips=()):
        b = burst(cc, dt, pdu, rbits)
        info_pos = list(range(98)) + list(range(166, 264))
        st_pos = list(range(98, 108)) + list(range(156, 166))
        for f in flips:                        # f indexes the 196 BPTC bits as sent
            b[info_pos[f]] ^= 1
        for f in st_flips:                     # f indexes the 20 slot type bits as sent
            b[st_pos[f]] ^= 1
        cases.append({"name": name, "burst": bytes_from_bits(b).hex(), "pdu": pdu.hex(), "cc": cc, "dt": dt,
                      "rbits": rbits, "flips": list(flips), "st_flips": list(st_flips), "expect": expect,
                      "note": note})

    c = crc16(al, MASK_CSBK)
    add("aloha_valid", good, "accept")
    add("bcast_valid", pdu_from(bytes.fromhex("a8000011223344556677")), "accept", note="C_BCAST, made-up payload")
    add("unknown_op_valid", pdu_from(bytes([0x3F, 0]) + bytes(8)), "accept_unknown", note="standard FID, CSBKO 63")
    add("vendor_fid_valid", pdu_from(bytes([0x3B, 0x10]) + bytes(range(8))), "accept_vendor",
        note="FID 0x10, invented body: CRC valid, content not interpretable by a standard parser")
    add("crc_no_mask", al + bytes([(c ^ MASK_CSBK) >> 8, (c ^ MASK_CSBK) & 0xFF]), "reject")
    nm = c ^ 0xFFFF
    add("crc_not_inverted", al + bytes([nm >> 8, nm & 0xFF]), "reject")
    add("crc_swapped", al + bytes([c & 0xFF, c >> 8]), "reject")
    add("crc_mbc_mask", pdu_from(al, 0xAAAA), "reject", note="valid only under the MBC header mask")
    bad = bytearray(good)
    bad[3] ^= 0x10
    add("payload_flip_after_crc", bytes(bad), "reject")
    add("fec_1bit", good, "accept", flips=(5,))
    add("fec_2bit_two_rows", good, "accept", flips=(5, 100))
    add("fec_3bit_spread", good, "accept", flips=(5, 60, 150))
    add("fec_overload", good, "reject", flips=tuple(range(0, 196, 7)), note="28 bit errors: beyond BPTC")
    add("rbits_set", good, "accept", rbits=0b1010, note="reserved R bits non-zero")
    add("cc2", good, "accept_other_cc", cc=2)
    add("dt_data_header", pdu_from(al, 0xCCCC), "accept_data_header", dt=6,
        note="slot type data header; CRC under the data header mask")
    add("all_zero_pdu", bytes(12), "reject")
    add("slot_type_3bit", good, "accept", st_flips=(0, 9, 15), note="Golay(20,8) corrects 3")
    add("slot_type_overload", good, "reject_slot_type", st_flips=(0, 3, 6, 9, 12, 15),
        note="6 slot type errors: the burst's type is unknown, nothing may be taken from it")
    for v in range(8):                         # 361-4's Version field (3 bits): a strict parser takes every value
        add("aloha_version_%d" % v, pdu_from(c_aloha(sysc, version=v)), "accept", note="C_ALOHA Version %d" % v)
    return cases


# ---- 4FSK (361-1 10.2): dibit to symbol, RRC 0.2, FM with the outer deviation 1944 Hz ----

DIBIT = {(0, 1): 3, (0, 0): 1, (1, 0): -1, (1, 1): -3}
SYMBOL_RATE = 4800
DEV_PER_LEVEL = 648.0


def symbols(bits):
    return [DIBIT[(bits[i], bits[i + 1])] for i in range(0, len(bits), 2)]


def rrc_taps(sps, span=8, beta=0.2):
    n = span * sps
    taps = []
    for i in range(-n // 2, n // 2 + 1):
        t = i / sps
        if abs(t) < 1e-12:
            v = 1 - beta + 4 * beta / math.pi
        elif abs(abs(4 * beta * t) - 1) < 1e-9:
            v = beta / math.sqrt(2) * ((1 + 2 / math.pi) * math.sin(math.pi / (4 * beta)) +
                                       (1 - 2 / math.pi) * math.cos(math.pi / (4 * beta)))
        else:
            v = (math.sin(math.pi * t * (1 - beta)) + 4 * beta * t * math.cos(math.pi * t * (1 + beta))) / \
                (math.pi * t * (1 - (4 * beta * t) ** 2))
        taps.append(v)
    s = sum(taps)
    return [x * sps / s for x in taps]


def _cyclic_filter(x, taps):
    """Circular convolution, centered: the signal is a loop. numpy when it is there, plain Python otherwise."""
    half = len(taps) // 2
    try:
        import numpy as np
        n = len(x)
        h = np.zeros(n)
        for k, t in enumerate(taps):
            h[(k - half) % n] += t
        return list(np.real(np.fft.ifft(np.fft.fft(np.asarray(x, dtype=float)) * np.fft.fft(h))))
    except ImportError:
        n = len(x)
        nz = [(j, v) for j, v in enumerate(x) if v != 0.0]
        out = [0.0] * n
        for j, v in nz:
            for k, t in enumerate(taps):
                out[(j + k - half) % n] += v * t
        return out


def modulate(sym, rate, dev_scale=1.0, offset_hz=0.0, ppm=0.0):
    """Complex baseband, a cyclic loop: the symbols wrap so the file repeats without a seam. Returns the IQ samples
    and the instantaneous frequency in Hz. The lab's controlled impairments: dev_scale (the deviation against the
    standard's), offset_hz (a carrier offset), ppm (the symbol clock against the sample clock)."""
    sps = rate // SYMBOL_RATE
    if sps * SYMBOL_RATE != rate:
        raise ValueError("rate must be a multiple of 4800")
    taps = rrc_taps(sps)
    up = [0.0] * (len(sym) * sps)
    for i, s in enumerate(sym):
        up[i * sps] = float(s)
    freq = [v * DEV_PER_LEVEL * dev_scale + offset_hz for v in _cyclic_filter(up, taps)]
    if ppm:                                     # the symbols run (1 + ppm) fast: resample the loop, linearly
        n = len(freq)
        m = int(round(n / (1 + ppm * 1e-6)))
        k = n / m
        freq = [freq[int(j * k) % n] * (1 - (j * k - int(j * k))) + freq[(int(j * k) + 1) % n] * (j * k - int(j * k))
                for j in range(m)]
    # The loop's total phase must be a whole number of turns, or the seam is a phase jump that breaks a symbol each
    # time the generator wraps: a constant offset well under 1 Hz (rate / 2n at most) closes it.
    turns = sum(freq) / rate
    off = (round(turns) - turns) * rate / len(freq)
    freq = [f + off for f in freq]
    iq, phase = [], 0.0
    for f in freq:
        phase += 2 * math.pi * f / rate
        iq.append((math.cos(phase), math.sin(phase)))
    return iq, freq


def demod_symbols(freq, rate):
    """An ideal FM discriminator's output through the matched RRC (the pair is a raised cosine: no intersymbol
    interference at the symbol centers), sampled there and sliced to the four levels."""
    sps = rate // SYMBOL_RATE
    taps = rrc_taps(sps)
    g = sum(taps)
    y = _cyclic_filter(freq, [t / g for t in taps])
    out = []
    for i in range(0, len(y), sps):
        v = y[i] / DEV_PER_LEVEL
        out.append(3 if v >= 2 else 1 if v >= 0 else -1 if v >= -2 else -3)
    return out


def fm_discriminate(iq, rate):
    """The instantaneous frequency of IQ samples (a loop), from the phase step between samples."""
    out = []
    n = len(iq)
    for k in range(n):
        i0, q0 = iq[k - 1]
        i1, q1 = iq[k]
        out.append(math.atan2(q1 * i0 - i1 * q0, i1 * i0 + q1 * q0) * rate / (2 * math.pi))
    return out


def add_noise(iq, rate, cn_db, seed=3):
    """Complex white noise for a carrier-to-noise ratio cn_db in 12.5 kHz (the signal has unit amplitude)."""
    rng = random.Random(seed)
    sigma = math.sqrt(10 ** (-cn_db / 10.0) * rate / 12500.0 / 2)
    return [(i + rng.gauss(0, sigma), q + rng.gauss(0, sigma)) for i, q in iq]


def af_tap(freq, rate, out_rate=8000, hpf_hz=0.0, dc_hz=0.0, clip_hz=0.0):
    """What a receiver's discriminator path hands on: the frequency in Hz, band-limited and resampled to out_rate
    (a windowed sinc), with an optional DC offset (a carrier or AF-bias error), a first-order high-pass (AC
    coupling) and a symmetric clip (an AF stage or ADC at its limit)."""
    ratio = out_rate / rate
    cut = min(1.0, ratio) * 0.9
    half = int(math.ceil(8 / cut))
    n = len(freq)
    m = int(round(n * ratio))
    out = []
    for j in range(m):
        t = j / ratio
        c = int(math.floor(t))
        acc = wsum = 0.0
        for i in range(c - half + 1, c + half + 1):
            u = (t - i) * cut
            sv = 1.0 if abs(u) < 1e-12 else math.sin(math.pi * u) / (math.pi * u)
            w = sv * (0.5 + 0.5 * math.cos(math.pi * (t - i) / half))
            acc += freq[i % n] * w
            wsum += w
        out.append(acc / wsum + dc_hz)
    if hpf_hz > 0:
        a = 1.0 / (1.0 + 2 * math.pi * hpf_hz / out_rate)
        y, prev_x, prev_y = [], out[0], 0.0
        for _ in range(2):                        # twice round the loop: the filter settles, the file is seamless
            y = []
            for x in out:
                prev_y = a * (prev_y + x - prev_x)
                prev_x = x
                y.append(prev_y)
        out = y
    if clip_hz > 0:
        out = [max(-clip_hz, min(clip_hz, v)) for v in out]
    return out


# ---- Commands ----


def stream_bits(frames, cc, sysc, fault, ms_addr=0):
    out = []
    for s in tscc_slots(frames, cc, sysc, fault, ms_addr=ms_addr):
        out += s["cach"] + s["burst"]
    return out


def cmd_bursts(a):
    sysc = syscode(a.model, a.net, a.site, a.par)
    for s in tscc_slots(a.frames, a.cc, sysc, a.fault, ms_addr=a.ms_addr):
        print(json.dumps({"slot": s["slot"], "tc": s["tc"], "cc": a.cc, "dt": DT_CSBK,
                          "cach": "%06x" % int_from_bits(s["cach"]), "pdu": s["pdu"].hex(),
                          "burst": bytes_from_bits(s["burst"]).hex(), "syscode": sysc}))
    return 0


def _frames(seconds):
    frames = max(2, int(round(seconds / 0.060)))
    return frames + frames % 2                   # an even count: the short LC's four parts end on a whole loop


def cmd_iq(a):
    sysc = syscode(a.model, a.net, a.site, a.par)
    frames = _frames(a.seconds)
    iq, _ = modulate(symbols(stream_bits(frames, a.cc, sysc, a.fault, a.ms_addr)), a.rate, a.dev_scale, a.offset_hz,
                     a.ppm)
    if a.invert:
        iq = [(i, -q) for i, q in iq]           # conjugate: every frequency negated, the symbols inverted
    if a.cn_db is not None:
        iq = add_noise(iq, a.rate, a.cn_db)
    amp = 10 ** (a.level_db / 20.0)
    full = 2047 if a.format == "cs16" else 1.0   # cs16: Pluto's 12-bit DAC range in a 16-bit word
    with open(a.out, "wb") as f:
        for i, q in iq:
            i, q = max(-1.0, min(1.0, i * amp)), max(-1.0, min(1.0, q * amp))   # clipped at full scale
            if a.format == "cs16":
                f.write(struct.pack("<hh", int(round(i * full)), int(round(q * full))))
            else:
                f.write(struct.pack("<ff", i, q))
    print(f"# {a.out}: {len(iq)} samples at {a.rate} S/s ({len(iq) / a.rate:.3f} s, {frames} frames), {a.format}, "
          f"loop, syscode 0x{sysc:04x}, CC {a.cc}, fault {a.fault}, {a.level_db} dBFS, offset {a.offset_hz} Hz, "
          f"deviation x{a.dev_scale}, clock {a.ppm} ppm, C/N {a.cn_db}, inverted {a.invert}")
    return 0


def cmd_tap(a):
    """A discriminator output as a receiver's audio path would give it: 16-bit real samples, a.hz_full_scale Hz at
    full scale, for the analyzer and for comparison with the radio's own 8 kHz receive tap."""
    sysc = syscode(a.model, a.net, a.site, a.par)
    frames = _frames(a.seconds)
    _, freq = modulate(symbols(stream_bits(frames, a.cc, sysc, a.fault, a.ms_addr)), 48000, a.dev_scale, 0.0, a.ppm)
    v = af_tap(freq, 48000, a.rate, a.hpf_hz, a.dc_hz, a.clip_hz)
    with open(a.out, "wb") as f:
        for x in v:
            f.write(struct.pack("<h", max(-32768, min(32767, int(round(x / a.hz_full_scale * 32767))))))
    print(f"# {a.out}: {len(v)} samples at {a.rate} S/s, s16 real, {a.hz_full_scale} Hz full scale, "
          f"DC {a.dc_hz} Hz, high-pass {a.hpf_hz} Hz, clip {a.clip_hz} Hz, deviation x{a.dev_scale}")
    return 0


def cmd_corpus(_a):
    for c in corpus():
        print(json.dumps(c))
    return 0


def cmd_check(_a):
    fails = 0
    # CRC: the published CRC-16/GSM check value
    r = int_from_bits(poly_rem(bits_from_bytes(b"123456789"), G_CCITT)) ^ 0xFFFF
    if r != 0xCE3C:
        print(f"FAIL crc16 check {r:04x}")
        fails += 1
    # BPTC: the inverse gives the payload and R bits back
    rng = random.Random(7)
    for _ in range(50):
        p = bytes(rng.randrange(256) for _ in range(12))
        rb = rng.randrange(16)
        if bptc_decode_plain(bptc_encode(p, rb)) != (p, rb):
            print("FAIL bptc roundtrip")
            fails += 1
            break
    # Golay(20,8): minimum distance 7 over all 256 words
    words = [int_from_bits(golay_20_8(d)) for d in range(256)]
    dmin = min(bin(words[i] ^ words[j]).count("1") for i in range(256) for j in range(i + 1, 256))
    if dmin < 7:                                 # 361-1 calls it (20,8,7); with the overall parity bit it is 8
        print(f"FAIL golay dmin {dmin}")
        fails += 1
    # 4FSK: modulate two frames and demodulate them back to the same symbols
    sysc = syscode("large", 3, 1, 1)
    bits = stream_bits(2, 1, sysc, "none")
    sym = symbols(bits)
    rate = 48000
    iq, _ = modulate(sym, rate)
    back = demod_symbols(fm_discriminate(iq, rate), rate)   # from the IQ itself, not the modulator's frequency
    errs = sum(1 for x, y in zip(sym, back) if x != y)
    if errs:
        print(f"FAIL 4fsk {errs} symbol errors")
        fails += 1
    # The sync is where the burst puts it
    b0 = list(tscc_slots(1, 1, sysc))[0]["burst"]
    if b0[108:156] != SYNC_BS_DATA:
        print("FAIL sync position")
        fails += 1
    print("# dmr-tscc-synth check: " + ("PASS" if fails == 0 else f"{fails} FAILED"))
    return 1 if fails else 0


def cmd_plan(_a):
    print("# Closed bench only, with its own written approval. Invented system; lab frequency from the approval.")
    print("# Profile: Large, net 3, site 1, Par A (C_SYScode below), CC 1, one control channel = the bench frequency,")
    print("# listen only, Own ID a lab ID. Pluto: cyclic buffer of the iq file, lowest gain, >= 60 dB attenuation.")
    print(f"# C_SYScode 0x{syscode('large', 3, 1, 1):04x}")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--cc", type=int, default=1)
        p.add_argument("--model", choices=sorted(MODELS), default="large")
        p.add_argument("--net", type=int, default=3)
        p.add_argument("--site", type=int, default=1)
        p.add_argument("--par", type=int, default=1)
        p.add_argument("--fault", choices=("none", "no_mask", "flip", "noise"), default="none")
        p.add_argument("--ms-addr", type=lambda v: int(v, 0), default=0,
                       help="C_ALOHA's MS address field (invented; changes the burst's DC content)")

    p = sub.add_parser("bursts")
    common(p)
    p.add_argument("--frames", type=int, default=4)
    p = sub.add_parser("iq")
    common(p)
    p.add_argument("out")
    p.add_argument("--rate", type=int, default=960000)
    p.add_argument("--seconds", type=float, default=2.4)
    p.add_argument("--level-db", type=float, default=-6.0)
    p.add_argument("--format", choices=("cs16", "cf32"), default="cs16")
    p.add_argument("--offset-hz", type=float, default=0.0)
    p.add_argument("--dev-scale", type=float, default=1.0)
    p.add_argument("--ppm", type=float, default=0.0)
    p.add_argument("--cn-db", type=float)
    p.add_argument("--invert", action="store_true")
    p = sub.add_parser("tap")
    common(p)
    p.add_argument("out")
    p.add_argument("--rate", type=int, default=8000)
    p.add_argument("--seconds", type=float, default=0.96)
    p.add_argument("--hz-full-scale", type=float, default=4000.0)
    p.add_argument("--dc-hz", type=float, default=0.0)
    p.add_argument("--hpf-hz", type=float, default=0.0)
    p.add_argument("--clip-hz", type=float, default=0.0)
    p.add_argument("--dev-scale", type=float, default=1.0)
    p.add_argument("--ppm", type=float, default=0.0)
    sub.add_parser("corpus")
    sub.add_parser("check")
    sub.add_parser("plan")
    a = ap.parse_args(argv)
    return {"bursts": cmd_bursts, "iq": cmd_iq, "tap": cmd_tap, "corpus": cmd_corpus, "check": cmd_check,
            "plan": cmd_plan}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
