#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline analysis of a recorded DMR 4FSK signal: levels, offset, timing, sync, and an independent decode.

Written from ETSI TS 102 361-1 (4FSK 10.2, sync 9.1.1, BPTC B.1.1, Golay B.3.1, CACH 9.1.4/B.3.3, CRC B.3.12). It
shares no code with the firmware; the encoders it re-encodes with come from tools/dmr-tscc-synth.py, which
tests/tools/test_tscc_synth.py checks bit for bit against the firmware's decoders.

  dmr-4fsk-analyze.py FILE --format cs16|cu8|cf32|s16|s8|f32|wav --rate HZ [--expect synth|PDUHEX] [--json OUT]
                      [--csv OUT] [--max-seconds S] [--hz-per-unit X] [--polarity auto|normal|inverted]
                      [--slicer adaptive|fixed]

Inputs: complex baseband (cs16 Pluto/SDR, cu8 RTL-style, cf32) is FM-discriminated here; real samples (s16, s8,
f32, a mono WAV, the radio's 8 kHz receive tap) are taken as a discriminator's output in unknown units. A stereo
WAV is I/Q. Any rate: everything is resampled to 48 kHz (10 samples a symbol).

What it reports (JSON, and a CSV with one row per burst): the four level means and spreads, the frequency offset
(Hz for IQ; in level steps, and Hz at nominal deviation, for real input), the deviation and the outer/inner ratio,
MER and eye opening, the symbol timing phase and clock drift, the DC wander, the polarity, every sync pattern's
hits and their spacing, and per data burst: slot type (Golay), BPTC with correction, the standard CRC with the data
type's mask, the failure's residual class (never its value), the CACH TACT and the timeslot alternation. With
--expect it also counts raw bit errors against the known transmitted burst; CRC-valid bursts are re-encoded for a
raw BER either way.

Privacy: it prints counts, levels, opcodes and classes, never a payload, address or residual value. Use it on
synthetic signals and on the closed bench's recordings only; it is not a monitoring tool. Nothing here transmits.
"""
import argparse
import csv
import importlib.util
import json
import math
import os
import struct
import sys
import wave

try:
    import numpy as np
except ImportError:      # pragma: no cover - the Windows CI has no numpy: every path below has a plain one
    np = None

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("dmr_tscc_synth", os.path.join(_HERE, "dmr-tscc-synth.py"))
synth = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(synth)

RATE = 48000
SPS = RATE // synth.SYMBOL_RATE                  # 10
LEVEL_HZ = synth.DEV_PER_LEVEL                   # 648 Hz a level step at nominal deviation (outer 1944 Hz)

# 361-1 Table 9.2. Voice and data syncs of each source differ by 0xAAAAAAAAAAAA: exactly what an inverted
# discriminator does to a dibit's first bit. A polarity error makes a data burst's sync read as voice.
SYNCS = {
    "bs_voice": 0x755FD7DF75F7, "bs_data": 0xDFF57D75DF5D,
    "ms_voice": 0x7F7D5DD57DFD, "ms_data": 0xD5D7F77FD757, "ms_rc": 0x77D55F7DFD77,
    "ts1_voice": 0x5D577F7757FF, "ts1_data": 0xF7FDD5DDFD55,
    "ts2_voice": 0x7DFFD5F55D5F, "ts2_data": 0xD7557F5FF7F5,
}
DATA_SYNCS = ("bs_data", "ms_data", "ts1_data", "ts2_data")
MASK48 = (1 << 48) - 1
SIGN24 = (1 << 24) - 1
# Each sync symbol's sign is its dibit's first bit
SYNC_SIGNS = {k: sum(((v >> (47 - 2 * i)) & 1) << (23 - i) for i in range(24)) for k, v in SYNCS.items()}
# Data types (361-1 Table 9.11) and the CRC-CCITT mask each carries (B.3.12); MBC continuations and the rate 1/2,
# 3/4 and 1 blocks are not checked here (their CRC spans more than one burst, or is CRC-9 per block)
DT_NAMES = {0: "pi_header", 1: "vlc", 2: "tlc", 3: "csbk", 4: "mbc_header", 5: "mbc_cont", 6: "data_header",
            7: "rate12", 8: "rate34", 9: "idle", 10: "rate1", 11: "usbd"}
DT_MASK = {3: 0xA5A5, 4: 0xAAAA, 6: 0xCCCC}
DIBIT_OF = {3: (0, 1), 1: (0, 0), -1: (1, 0), -3: (1, 1)}


# ---- Reading ----

def read_samples(path, fmt, max_seconds=None, rate=None):
    """('iq', [complex]) or ('real', [float]), and the rate (a WAV's own unless given)."""
    if fmt == "wav":
        with wave.open(path, "rb") as w:
            ch, width, wrate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            if max_seconds:
                n = min(n, int(max_seconds * wrate))
            raw = w.readframes(n)
        rate = rate or wrate
        if width == 2:
            v = struct.unpack("<%dh" % (len(raw) // 2), raw)
            v = [x / 32768.0 for x in v]
        elif width == 1:
            v = [(x - 128) / 128.0 for x in raw]
        else:
            raise ValueError("WAV: 8- or 16-bit PCM only")
        if ch == 2:
            return "iq", [complex(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)], rate
        if ch != 1:
            raise ValueError("WAV: mono (discriminator) or stereo (I/Q) only")
        return "real", v, rate
    if not rate:
        raise ValueError("--rate is needed for raw files")
    size = {"cs16": 4, "cu8": 2, "cf32": 8, "s16": 2, "s8": 1, "f32": 4}[fmt]
    with open(path, "rb") as f:
        raw = f.read(int(max_seconds * rate) * size if max_seconds else -1)
    raw = raw[:len(raw) - len(raw) % size]
    if fmt == "cs16":
        v = struct.unpack("<%dh" % (len(raw) // 2), raw)
        return "iq", [complex(v[i], v[i + 1]) / 32768.0 for i in range(0, len(v), 2)], rate
    if fmt == "cu8":
        return "iq", [complex((raw[i] - 127.5) / 127.5, (raw[i + 1] - 127.5) / 127.5)
                      for i in range(0, len(raw), 2)], rate
    if fmt == "cf32":
        v = struct.unpack("<%df" % (len(raw) // 4), raw)
        return "iq", [complex(v[i], v[i + 1]) for i in range(0, len(v), 2)], rate
    if fmt == "s16":
        return "real", [x / 32768.0 for x in struct.unpack("<%dh" % (len(raw) // 2), raw)], rate
    if fmt == "s8":
        return "real", [x / 128.0 for x in struct.unpack("<%db" % len(raw), raw)], rate
    return "real", list(struct.unpack("<%df" % (len(raw) // 4), raw)), rate


# ---- Signal processing (numpy when it is there) ----

def iq_stats(iq):
    """Clipping and envelope: FM is constant-envelope, so a varying |IQ| is noise, interference or overload."""
    n = len(iq)
    if n == 0:
        return {}
    # A clipped component sits at its extreme value: count the samples there. An unclipped FM signal reaches it
    # rarely (about 2% at 11-bit amplitude, from the quantization), a clipped one most of the time
    top = max(max(abs(z.real), abs(z.imag)) for z in iq)
    clip = sum(1 for z in iq if abs(z.real) >= top * 0.9999 or abs(z.imag) >= top * 0.9999) / n if top else 0.0
    amps = [abs(z) for z in iq]
    m = sum(amps) / n
    sd = math.sqrt(sum((a - m) ** 2 for a in amps) / n)
    peak = max(amps)
    return {"clip_frac": round(clip, 6), "amp_mean_dbfs": round(20 * math.log10(m), 2) if m > 0 else None,
            "amp_peak_dbfs": round(20 * math.log10(peak), 2) if peak > 0 else None,
            "amp_cv": round(sd / m, 4) if m > 0 else None}


def discriminate(iq, rate):
    """Instantaneous frequency in Hz from the phase step between samples."""
    if np is not None:
        z = np.asarray(iq, dtype=complex)
        d = np.angle(z[1:] * np.conj(z[:-1])) * rate / (2 * math.pi)
        return list(np.concatenate(([d[0] if len(d) else 0.0], d)))
    out = [0.0]
    for k in range(1, len(iq)):
        a, b = iq[k - 1], iq[k]
        out.append(math.atan2(b.imag * a.real - b.real * a.imag, b.real * a.real + b.imag * a.imag) * rate /
                   (2 * math.pi))
    if len(out) > 1:
        out[0] = out[1]
    return out


def resample(x, rin, rout):
    """Band-limited resampling to rout (FFT with numpy, a windowed sinc without)."""
    if rin == rout:
        return list(x)
    if np is not None:
        a = np.asarray(x, dtype=float)
        n = len(a)
        m = int(round(n * rout / rin))
        spec = np.fft.rfft(a)
        out = np.zeros(m // 2 + 1, dtype=complex)
        k = min(len(spec), len(out))
        out[:k] = spec[:k]
        if m % 2 == 0 and k == len(out) and n > m:
            out[-1] = out[-1].real
        return list(np.fft.irfft(out, m) * (m / n))
    ratio = rout / rin
    cut = min(1.0, ratio) * 0.9                    # of the input's Nyquist
    half = int(math.ceil(8 / cut))
    m = int(round(len(x) * ratio))
    out = []
    for j in range(m):
        t = j / ratio
        c = int(math.floor(t))
        acc = wsum = 0.0
        for i in range(c - half + 1, c + half + 1):
            if 0 <= i < len(x):
                u = (t - i) * cut
                s = 1.0 if abs(u) < 1e-12 else math.sin(math.pi * u) / (math.pi * u)
                w = 0.5 + 0.5 * math.cos(math.pi * (t - i) / half)
                acc += x[i] * s * w
                wsum += s * w
        out.append(acc / wsum if wsum else 0.0)
    return out


def fir_same(x, taps):
    if np is not None:
        return list(np.convolve(np.asarray(x, dtype=float), np.asarray(taps, dtype=float), mode="same"))
    half = len(taps) // 2
    n = len(x)
    out = [0.0] * n
    for k in range(n):
        acc = 0.0
        lo = max(0, k - half)
        hi = min(n, k + len(taps) - half)
        for i in range(lo, hi):
            acc += x[i] * taps[k - i + half]
        out[k] = acc
    return out


def _parabola(ym, y0, yp):
    d = ym - 2 * y0 + yp
    return 0.0 if d == 0 else max(-0.5, min(0.5, 0.5 * (ym - yp) / d))


def best_phase(y, lo, hi):
    e = [0.0] * SPS
    for p in range(SPS):
        s = 0.0
        cnt = 0
        for i in range(lo + p, hi, SPS):
            s += y[i] * y[i]
            cnt += 1
        e[p] = s / cnt if cnt else 0.0
    p = max(range(SPS), key=lambda i: e[i])
    return p + _parabola(e[p - 1], e[p], e[(p + 1) % SPS]), e


def kmeans4(v, init):
    c = list(init)
    for _ in range(30):
        groups = [[], [], [], []]
        for x in v:
            groups[min(range(4), key=lambda i: abs(x - c[i]))].append(x)
        nc = [sum(g) / len(g) if g else c[i] for i, g in enumerate(groups)]
        if nc == c:
            break
        c = nc
    groups = [[], [], [], []]
    for x in v:
        groups[min(range(4), key=lambda i: abs(x - c[i]))].append(x)
    return c, groups


# ---- Independent FEC decoders ----

def _popcount(v):
    return bin(v).count("1")


GOLAY_WORDS = [synth.int_from_bits(synth.golay_20_8(d)) for d in range(256)]
TACT_WORDS = {}
for _at in (0, 1):
    for _tc in (0, 1):
        for _ls in range(4):
            TACT_WORDS[synth.int_from_bits(synth.tact(_at, _tc, _ls))] = (_at, _tc, _ls)


def golay_decode(bits20):
    r = synth.int_from_bits(bits20)
    best = min(range(256), key=lambda d: _popcount(r ^ GOLAY_WORDS[d]))
    return best, _popcount(r ^ GOLAY_WORDS[best])


def tact_decode(cach24):
    r = synth.int_from_bits([cach24[i] for i in synth.TACT_POS])
    w = min(TACT_WORDS, key=lambda c: _popcount(r ^ c))
    return TACT_WORDS[w], _popcount(r ^ w)


def _syndromes(enc, n):
    k = n - 4
    table = {}
    for pos in range(n):
        word = [0] * n
        word[pos] = 1
        table[_syn(enc, word, k)] = pos
    return table


def _syn(enc, word, k):
    p = enc(word[:k])[k:]
    return tuple(a ^ b for a, b in zip(p, word[k:]))


SYN_15 = _syndromes(synth.hamming_15_11, 15)
SYN_13 = _syndromes(synth.hamming_13_9, 13)


def bptc_decode(bits196):
    """BPTC(196,96) with row and column Hamming correction, iterated. Returns (payload12, rbits, corrected, ok)."""
    flat = [0] * 196
    for i in range(196):
        flat[i] = bits196[(i * 181) % 196]
    m = [flat[1 + 15 * k:1 + 15 * k + 15] for k in range(13)]
    fixed = 0
    for _ in range(5):
        changed = False
        for k in range(9):
            s = _syn(synth.hamming_15_11, m[k], 11)
            if any(s) and s in SYN_15:
                m[k][SYN_15[s]] ^= 1
                fixed += 1
                changed = True
        for c in range(15):
            col = [m[k][c] for k in range(13)]
            s = _syn(synth.hamming_13_9, col, 9)
            if any(s) and s in SYN_13:
                m[SYN_13[s]][c] ^= 1
                fixed += 1
                changed = True
        if not changed:
            break
    ok = all(not any(_syn(synth.hamming_15_11, m[k], 11)) for k in range(9)) and \
        all(not any(_syn(synth.hamming_13_9, [m[k][c] for k in range(13)], 9)) for c in range(15))
    data = [m[k][c] for k in range(9) for c in range(11)]
    return synth.bytes_from_bits(data[3:]), synth.int_from_bits([flat[0]] + data[:3]), fixed, ok


def crc_class(d, mask):
    """'ok', or how the received CRC differs from the standard's: the class only, as the firmware's t3_rx_diag."""
    got = (d[10] << 8) | d[11]
    want = synth.crc16(d[:10], mask)
    if got == want:
        return "ok"
    if got == want ^ mask:
        return "no_mask"
    if got == want ^ 0xFFFF:
        return "not_inverted"
    if ((got << 8) | (got >> 8)) & 0xFFFF == want:
        return "swapped"
    if any(m != mask and got == synth.crc16(d[:10], m) for m in DT_MASK.values()):
        return "other_mask"
    return "other"


# ---- The analysis ----

def analyze(kind, x, rate, expect_pdu=None, expect_cc=1, polarity="auto", hz_per_unit=None, max_sign_dist=2,
            slicer="adaptive"):
    """slicer 'adaptive' decides at the midpoints of the measured levels (offset and deviation taken out, as a
    careful receiver would); 'fixed' at 0 and +-1296 Hz, the nominal midpoints, with nothing taken out: a model of a
    receiver without offset compensation (an assumption about the modem, see research/29h)."""
    rep = {"kind": kind, "input_rate": rate, "input_samples": len(x), "seconds": round(len(x) / rate, 4),
           "slicer": slicer}
    if kind == "iq":
        rep["iq"] = iq_stats(x)
        f = discriminate(x, rate)
        units = "hz"
    else:
        f = [v * hz_per_unit for v in x] if hz_per_unit else list(x)
        units = "hz" if hz_per_unit else "arb"
    f = resample(f, rate, RATE)
    taps = synth.rrc_taps(SPS, span=16)               # longer than the generator's 8: less ISI of our own
    g = sum(taps)
    y = fir_same(f, [t / g for t in taps])
    n = len(y)
    edge = 16 * SPS                                   # the filter's start-up
    if n < 2 * edge + 200 * SPS:
        rep["error"] = "too short: at least about 50 ms of signal"
        return rep
    ph, energy = best_phase(y, edge, n - edge)
    rep["timing"] = {"phase_samples_48k": round(ph, 3),
                     "eye_energy_by_phase": [round(e / max(energy), 4) if max(energy) else 0 for e in energy]}
    # Clock drift: the best phase in 100 ms blocks, unwrapped, against time
    blk = 480 * SPS
    phases = []
    for b0 in range(edge, n - edge - blk + 1, blk):
        phases.append(best_phase(y, b0, b0 + blk)[0])
    if len(phases) >= 3:
        un = [phases[0]]
        for p in phases[1:]:
            d = (p - un[-1] + SPS / 2) % SPS - SPS / 2
            un.append(un[-1] + d)
        k = len(un)
        tm = (k - 1) / 2
        slope = sum((i - tm) * (u - sum(un) / k) for i, u in enumerate(un)) / sum((i - tm) ** 2 for i in range(k))
        fit0 = sum(un) / k - slope * tm                  # the fitted phase of block 0
        rep["timing"]["drift_ppm"] = round(-slope / blk * 1e6, 1)   # + : the symbol clock runs fast
    # Symbol-centre samples (linear interpolation at the fractional phase), following the clock drift when there is
    # one: the phase line fitted over the 100 ms blocks
    rate_adj = 0.0
    if "drift_ppm" in rep["timing"] and abs(rep["timing"]["drift_ppm"]) > 20:
        rate_adj = slope / blk
        ph = fit0 - rate_adj * blk / 2                   # ... at the block's start
    v = []
    t = edge + ph % SPS
    while t < n - edge - 1:
        i = int(t)
        a = t - i
        v.append(y[i] * (1 - a) + y[i + 1] * a)
        t += SPS * (1 + rate_adj)
    srt = sorted(v)
    q = [srt[int(f * (len(srt) - 1))] for f in (0.03, 0.5, 0.97)]
    mid, step = (q[0] + q[2]) / 2, (q[2] - q[0]) / 6     # the outer levels near the 3rd and 97th percentiles
    c, groups = kmeans4(v, [mid + k * step for k in (-3, -1, 1, 3)])
    unit = (-3 * c[0] - c[1] + c[2] + 3 * c[3]) / 20.0      # least squares: c = dc + unit * (-3, -1, 1, 3)
    dc = sum(c) / 4.0
    sd = [math.sqrt(sum((q - c[i]) ** 2 for q in grp) / len(grp)) if grp else 0.0 for i, grp in enumerate(groups)]
    lv = {"units": units, "centers": [round(q, 3) for q in c], "spread": [round(q, 3) for q in sd],
          "counts": [len(grp) for grp in groups]}
    if unit <= 0:
        rep["levels"] = lv
        rep["error"] = "no four-level structure"
        return rep
    lv["outer_inner_ratio"] = round((c[3] - c[0]) / (c[2] - c[1]), 3) if c[2] != c[1] else None
    lv["offset_levels"] = round(dc / unit, 4)                 # in level steps (1 step = 648 Hz nominal)
    if units == "hz":
        lv["offset_hz"] = round(dc, 1)
        lv["deviation_outer_hz"] = round((c[3] - c[0]) / 2, 1)
        lv["deviation_inner_hz"] = round((c[2] - c[1]) / 2, 1)
        lv["deviation_scale"] = round(unit / LEVEL_HZ, 4)
    else:
        lv["offset_hz_at_nominal_deviation"] = round(dc / unit * LEVEL_HZ, 1)
    # Normalized to ideal levels; decisions at the midpoints between the measured centers (adaptive slicer)
    th = [(c[0] + c[1]) / 2, (c[1] + c[2]) / 2, (c[2] + c[3]) / 2]
    if slicer == "fixed":
        if units != "hz":
            rep["levels"] = lv
            rep["error"] = "the fixed slicer needs Hz: IQ input, or --hz-per-unit"
            return rep
        th = [-2 * LEVEL_HZ, 0.0, 2 * LEVEL_HZ]
    sym = [-3 if q < th[0] else -1 if q < th[1] else 1 if q < th[2] else 3 for q in v]
    err2 = sum(((q - dc) / unit - s) ** 2 for q, s in zip(v, sym))
    sig2 = sum(s * s for s in sym)
    lv["mer_db"] = round(10 * math.log10(sig2 / err2), 2) if err2 > 0 else 99.0
    eye = []
    for i in range(3):
        lo_edge = c[i] + 3 * sd[i]
        hi_edge = c[i + 1] - 3 * sd[i + 1]
        eye.append((hi_edge - lo_edge) / (c[i + 1] - c[i]) if c[i + 1] != c[i] else -1)
    lv["eye_opening"] = round(min(eye), 3)
    lv["symbol_hist"] = {str(k): sym.count(k) for k in (-3, -1, 1, 3)}
    # DC wander: the residual's mean in 100 ms blocks (an AC-coupled or high-passed path moves it with the data)
    res = [(q - dc) / unit - s for q, s in zip(v, sym)]
    bl = [sum(res[i:i + 480]) / len(res[i:i + 480]) for i in range(0, len(res) - 479, 480)]
    if bl:
        lv["dc_wander_levels"] = round(max(bl) - min(bl), 4)
    rep["levels"] = lv
    rep["symbols"] = len(sym)

    # Polarity: the one under which the data syncs and slot types make sense
    def scan(sy):
        # Found by the signs alone (a sync is all +-3 symbols: a correlator, not the data slicer, finds it); the
        # hard-decision distance over all 48 bits is reported with it
        hits = {k: [] for k in SYNCS}
        sval = val = 0
        for i, s in enumerate(sy):
            d = DIBIT_OF[s]
            val = ((val << 2) | (d[0] << 1) | d[1]) & MASK48
            sval = ((sval << 1) | d[0]) & SIGN24
            if i < 23:
                continue
            for name, pat in SYNC_SIGNS.items():
                if _popcount(sval ^ pat) <= max_sign_dist:
                    hits[name].append((i, _popcount(val ^ SYNCS[name])))
        return hits

    cands = {"normal": sym, "inverted": [-s for s in sym]}
    if polarity != "auto":
        cands = {polarity: cands[polarity]}
    scans = {p: scan(s) for p, s in cands.items()}
    pol = max(scans, key=lambda p: sum(len(scans[p][k]) for k in DATA_SYNCS) * 2 + len(scans[p]["bs_voice"]))
    sym = cands[pol]
    hits = scans[pol]
    rep["polarity"] = pol
    bits = []
    for s in sym:
        bits.extend(DIBIT_OF[s])
    # Keep the best hit of each cluster (a sync seen at neighbouring positions with a larger distance)
    syncs = {}
    for name, hl in hits.items():
        best = []
        for i, dist in hl:
            if best and i - best[-1][0] <= 2:
                if dist < best[-1][1]:
                    best[-1] = (i, dist)
            else:
                best.append((i, dist))
        syncs[name] = best
    rep["sync"] = {k: {"hits": len(vl), "exact": sum(1 for _, d in vl if d == 0)} for k, vl in syncs.items()
                   if vl}
    data_hits = sorted((i, d, k) for k in DATA_SYNCS for i, d in syncs[k])
    gaps = [b[0] - a[0] for a, b in zip(data_hits, data_hits[1:])]
    if gaps:
        rep["sync"]["spacing_144_frac"] = round(sum(1 for gp in gaps if gp == 144) / len(gaps), 4)
        rep["sync"]["spacing_other"] = sorted(set(gp for gp in gaps if gp != 144))[:10]

    # The bursts
    exp_bits = None
    if expect_pdu is not None:
        exp_bits = synth.burst(expect_cc, synth.DT_CSBK, expect_pdu)
    rows = []
    tc_prev = None
    tc_alt = tc_n = 0
    for i, dist, kind_s in data_hits:
        b0 = i - 77                                   # the sync's last symbol is the burst's 78th
        if b0 < 0 or b0 + 132 > len(sym):
            continue
        bb = bits[2 * b0:2 * b0 + 264]
        row = {"symbol": b0, "sync": kind_s, "sync_dist": dist}
        if b0 >= 12:
            (at, tc, lcss), tdist = tact_decode(bits[2 * b0 - 24:2 * b0])
            row.update({"tact_dist": tdist, "tc": tc if tdist <= 1 else None})
            if tdist <= 1:
                if tc_prev is not None:
                    tc_n += 1
                    tc_alt += tc != tc_prev
                tc_prev = tc
        st, sdist = golay_decode(bb[98:108] + bb[156:166])
        row.update({"slot_type_dist": sdist, "cc": st >> 4 if sdist <= 3 else None,
                    "dt": st & 15 if sdist <= 3 else None})
        pay, rb, fixed, ok = bptc_decode(bb[:98] + bb[166:])
        row.update({"bptc_fixed": fixed, "bptc_ok": ok})
        dt = row["dt"]
        if dt in DT_MASK:
            cls = crc_class(pay, DT_MASK[dt])
            row["crc"] = cls
            if cls == "ok":
                if dt in (3, 4):
                    row["op"] = pay[0] & 0x3F
                    row["fid"] = pay[1]
                ref = synth.burst(row["cc"], dt, pay, rb)
                row["raw_err_reencode"] = sum(a != b for a, b in zip(ref, bb))
        if exp_bits is not None:
            row["raw_err_expected"] = sum(a != b for a, b in zip(exp_bits, bb))
            row["sym_err_expected"] = sum(1 for k in range(0, 264, 2) if exp_bits[k:k + 2] != bb[k:k + 2])
        rows.append(row)
    rep["bursts"] = summarize(rows, tc_alt, tc_n)
    rep["verdicts"] = verdicts(rep)
    return rep, rows


def summarize(rows, tc_alt, tc_n):
    s = {"n": len(rows)}
    if not rows:
        return s
    s["slot_type_ok"] = sum(1 for r in rows if r["dt"] is not None)
    s["by_dt"] = {}
    for r in rows:
        if r["dt"] is not None:
            k = DT_NAMES.get(r["dt"], str(r["dt"]))
            s["by_dt"][k] = s["by_dt"].get(k, 0) + 1
    s["cc"] = sorted(set(r["cc"] for r in rows if r["cc"] is not None))
    s["bptc_fixed_bits"] = sum(r["bptc_fixed"] for r in rows)
    s["bptc_uncorrectable"] = sum(1 for r in rows if not r["bptc_ok"])
    checked = [r for r in rows if "crc" in r]
    s["crc_checked"] = len(checked)
    s["crc_ok"] = sum(1 for r in checked if r["crc"] == "ok")
    s["crc_classes"] = {}
    for r in checked:
        if r["crc"] != "ok":
            s["crc_classes"][r["crc"]] = s["crc_classes"].get(r["crc"], 0) + 1
    ops = {}
    for r in checked:
        if "op" in r:
            ops["0x%02x" % r["op"]] = ops.get("0x%02x" % r["op"], 0) + 1
    s["opcodes_ok"] = ops
    re_ = [r["raw_err_reencode"] for r in rows if "raw_err_reencode" in r]
    if re_:
        s["raw_ber_reencode"] = round(sum(re_) / (264.0 * len(re_)), 6)
    ex = [r["raw_err_expected"] for r in rows if "raw_err_expected" in r]
    if ex:
        s["raw_ber_expected"] = round(sum(ex) / (264.0 * len(ex)), 6)
        s["ser_expected"] = round(sum(r["sym_err_expected"] for r in rows) / (132.0 * len(ex)), 6)
    if tc_n:
        s["tc_alternation"] = round(tc_alt / tc_n, 4)
    return s


def verdicts(rep):
    """Symptoms, each mapped to the experiment family it points to (research/29h). Thresholds are this tool's own
    engineering choices for a synthetic bench, not ETSI conformance limits."""
    out = []

    def add(check, result, detail, family):
        out.append({"check": check, "result": result, "detail": detail, "family": family})

    iq = rep.get("iq") or {}
    if iq:
        add("adc_clipping", "warn" if iq["clip_frac"] > 0.1 else "ok", "clip_frac=%s" % iq["clip_frac"],
            "saturation")
        if iq.get("amp_cv") is not None:
            add("envelope", "warn" if iq["amp_cv"] > 0.2 else "ok", "amp_cv=%s" % iq["amp_cv"],
                "saturation/interference/noise")
    lv = rep.get("levels") or {}
    if "offset_levels" in lv:
        o = abs(lv["offset_levels"])
        add("frequency_offset", "fail" if o > 0.7 else "warn" if o > 0.3 else "ok",
            "offset=%s level steps (%s Hz)" % (lv["offset_levels"], lv.get("offset_hz",
                                                                            lv.get("offset_hz_at_nominal_deviation"))),
            "modem_config (AF mode has no offset compensation)")
    if "deviation_scale" in lv:
        d = lv["deviation_scale"]
        add("deviation", "warn" if not 0.85 <= d <= 1.15 else "ok", "scale=%s" % d, "modem_config (AF gain)")
    if lv.get("outer_inner_ratio"):
        r = lv["outer_inner_ratio"]
        add("linearity", "warn" if not 2.7 <= r <= 3.3 else "ok", "outer/inner=%s (3 ideal)" % r,
            "saturation (compression) / modem_config")
    if "mer_db" in lv:
        m = lv["mer_db"]
        add("mer", "fail" if m < 12 else "warn" if m < 20 else "ok", "MER=%s dB" % m, "noise/saturation")
    if "eye_opening" in lv:
        e = lv["eye_opening"]
        add("eye", "fail" if e < 0 else "warn" if e < 0.3 else "ok", "opening=%s" % e, "any")
    if "dc_wander_levels" in lv:
        w = lv["dc_wander_levels"]
        add("dc_wander", "warn" if w > 0.3 else "ok", "wander=%s level steps" % w, "modem_config (AC coupling)")
    tm = rep.get("timing") or {}
    if "drift_ppm" in tm:
        add("clock_drift", "warn" if abs(tm["drift_ppm"]) > 100 else "ok", "%s ppm" % tm["drift_ppm"], "timing")
    sy = rep.get("sync") or {}
    nd = sum(sy.get(k, {}).get("hits", 0) for k in DATA_SYNCS)
    add("data_sync", "fail" if nd == 0 else "ok", "hits=%d polarity=%s" % (nd, rep.get("polarity")), "sync")
    if "spacing_144_frac" in sy:
        add("sync_spacing", "warn" if sy["spacing_144_frac"] < 0.9 else "ok",
            "30 ms spacing %s" % sy["spacing_144_frac"], "sync/timing")
    b = rep.get("bursts") or {}
    if b.get("n"):
        st = b["slot_type_ok"] / b["n"]
        add("slot_type", "warn" if st < 0.95 else "ok", "%d/%d decoded" % (b["slot_type_ok"], b["n"]), "sync/noise")
        if b.get("crc_checked"):
            ok = b["crc_ok"] / b["crc_checked"]
            ber = b.get("raw_ber_expected", b.get("raw_ber_reencode"))
            fam = "decoder_or_convention" if ok < 0.5 and ber is not None and ber < 0.01 else "signal"
            add("crc", "fail" if ok < 0.5 else "warn" if ok < 0.95 else "ok",
                "%d/%d valid, raw BER %s" % (b["crc_ok"], b["crc_checked"], ber), fam)
    return out


def parse_expect(s, cc):
    if s is None:
        return None
    if s == "synth":
        return synth.pdu_from(synth.c_aloha(synth.syscode("large", 3, 1, 1)))
    p = bytes.fromhex(s)
    if len(p) != 12:
        raise ValueError("--expect: 12 octets of hex, or 'synth'")
    return p


CSV_FIELDS = ("symbol", "sync", "sync_dist", "tact_dist", "tc", "slot_type_dist", "cc", "dt", "bptc_fixed",
              "bptc_ok", "crc", "op", "fid", "raw_err_reencode", "raw_err_expected", "sym_err_expected")


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--format", required=True, choices=("cs16", "cu8", "cf32", "s16", "s8", "f32", "wav"))
    ap.add_argument("--rate", type=int)
    ap.add_argument("--expect")
    ap.add_argument("--cc", type=int, default=1)
    ap.add_argument("--polarity", choices=("auto", "normal", "inverted"), default="auto")
    ap.add_argument("--hz-per-unit", type=float)
    ap.add_argument("--max-seconds", type=float, default=10.0)
    ap.add_argument("--slicer", choices=("adaptive", "fixed"), default="adaptive")
    ap.add_argument("--json")
    ap.add_argument("--csv")
    a = ap.parse_args(argv)
    kind, x, rate = read_samples(a.file, a.format, a.max_seconds, a.rate)
    out = analyze(kind, x, rate, parse_expect(a.expect, a.cc), a.cc, a.polarity, a.hz_per_unit, slicer=a.slicer)
    rep, rows = out if isinstance(out, tuple) else (out, [])
    rep["file"] = os.path.basename(a.file)
    rep["format"] = a.format
    rep["numpy"] = np is not None
    text = json.dumps(rep, indent=1, sort_keys=True)
    if a.json:
        with open(a.json, "w") as f:
            f.write(text + "\n")
    if a.csv:
        write_csv(a.csv, rows)
    print(text)
    bad = [v for v in rep.get("verdicts", []) if v["result"] == "fail"]
    return 2 if "error" in rep else 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
