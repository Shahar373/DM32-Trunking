#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.12 receive corpus: DMR control-channel scenarios with the expected result at every receive layer.

SYNTHETIC. Built from ETSI TS 102 361-1 (burst, sync, slot type, BPTC, CRC) and 361-4 (CSBK, C_ALOHA) with the
encoders of tools/dmr-tscc-synth.py, which share no code with the firmware. The system, IDs and frequencies are
invented. Nothing here transmits.

Layers, as the radio receives a control burst (research/29k section 3):
  L1 sync        the BS data sync word, compared as sent (the chip's threshold is not documented: the reference
                 here allows SYNC_MAX_DIST differing bits)
  L2 slot type   Golay(20,8): color code and data type, 3 errors corrected
  L3 BPTC        BPTC(196,96), row and column Hamming, iterated
  L4 chip CRC    CRC-16 with the data type's mask: what the modem's CRC flag would say
  L5 driver      the event the modem driver hands the radio core (kind, slot, CC, CRC flag, 12 octets)
  L6 core CRC    the standard check made again in software on the octets (B.3.12)
  L7 engine      what the Tier III engine must do: count, drop, camp, hunt (dmr-trunking.md 6, 6.2)

Expected results at L1..L6 come from this file's own reference decoder (independent of the firmware). L7 comes from
the engine's written rules (overlay docs/spec/dmr-trunking.md 6.1, 6.2), not from running the engine: the host
harness tests/rxpath/rxPathTest.c replays L5 into the real radio core and engine and compares.

  dmr-rx-corpus.py build [--out DIR]     write corpus.txt (for the harness) and corpus.json (every layer)
  dmr-rx-corpus.py check                 self-check: the known answers of the standards, then every case's layers
"""
import argparse
import importlib.util
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


synth = _load("tscc_synth", "dmr-tscc-synth.py")

# ---- Known answers from the standards and public catalogues (not computed by any code under test) ----

# 361-1 Table 9.2: the sync patterns (48 bits)
SYNC = {"bs_voice": 0x755FD7DF75F7, "bs_data": 0xDFF57D75DF5D, "ms_voice": 0x7F7D5DD57DFD,
        "ms_data": 0xD5D7F77FD757}
# The CRC-16 catalogue's CRC-16/GSM (poly 0x1021, init 0, no reflection, xorout 0xFFFF): check value of
# "123456789" = 0xCE3C. 361-1 B.3.12's CCITT CRC is this, then XOR the data type's mask (Table B.21)
CRC16_GSM_CHECK = 0xCE3C
MASKS = {"csbk": 0xA5A5, "mbc_header": 0xAAAA, "data_header": 0xCCCC, "voice_lc_header": 0x9696,
         "terminator_lc": 0x9999, "pi_header": 0x6969, "rate34_last": 0xF0F0}
# 361-1 Table 6.12: data types
DT = {"pi": 0, "voice_lc": 1, "term_lc": 2, "csbk": 3, "mbc_header": 4, "mbc_cont": 5, "data_header": 6,
      "rate12": 7, "rate34": 8, "idle": 9, "rate1": 10}
DT_MASK = {DT["csbk"]: MASKS["csbk"], DT["mbc_header"]: MASKS["mbc_header"], DT["data_header"]: MASKS["data_header"]}
# 361-4: CSBKO values
OP_C_ALOHA, OP_C_BCAST = 25, 40

SYNC_MAX_DIST = 4        # the reference receiver's sync tolerance (the chip's is undocumented)
SLOT_MS = 30

# The system the harness stages (invented): Small model, network 5, site 1, PAR A, color code 2. The same values as
# upstream's radio-core harness, so its staged-system helpers fit
SYSTEM = {"model": "small", "net": 5, "site": 1, "par": 1, "cc": 2}


def crc16_gsm(data):
    """An independent bitwise CRC-16/GSM, not synth's: used only to anchor the known answer."""
    r = 0
    for b in data:
        r ^= b << 8
        for _ in range(8):
            r = ((r << 1) ^ 0x1021) if r & 0x8000 else (r << 1)
            r &= 0xFFFF
    return r ^ 0xFFFF


def known_answers():
    """(name, ok, detail) for each anchor."""
    out = []
    out.append(("crc16_gsm_check", crc16_gsm(b"123456789") == CRC16_GSM_CHECK, "%04x" % crc16_gsm(b"123456789")))
    body = bytes(range(10))
    for name, m in (("csbk", MASKS["csbk"]), ("mbc_header", MASKS["mbc_header"]),
                    ("data_header", MASKS["data_header"])):
        out.append(("synth_crc_%s" % name, synth.crc16(body, m) == crc16_gsm(body) ^ m, "mask %04x" % m))
    out.append(("sync_bs_data", synth.int_from_bits(synth.SYNC_BS_DATA) == SYNC["bs_data"], "%012x" % SYNC["bs_data"]))
    # every DMR sync symbol is +3 or -3 (dibits 01 / 11): the property section 7 of the report relies on
    for name, v in SYNC.items():
        bits = synth.bits_from_int(v, 48)
        outer = all(tuple(bits[i:i + 2]) in ((0, 1), (1, 1)) for i in range(0, 48, 2))
        out.append(("sync_%s_outer_only" % name, outer, "24 symbols, all +-3"))
    # Golay(20,8): minimum distance 8 over all 256 codewords (corrects 3)
    words = [synth.int_from_bits(synth.golay_20_8(d)) for d in range(256)]
    dmin = min(bin(a ^ b).count("1") for i, a in enumerate(words) for b in words[i + 1:])
    out.append(("golay_20_8_dmin", dmin == 8, "dmin %d" % dmin))
    return out


# ---- The reference receiver (L1-L4) ----

def _golay_decode(bits20):
    r = synth.int_from_bits(bits20)
    best = min(range(256), key=lambda d: bin(r ^ GOLAY[d]).count("1"))
    return best, bin(r ^ GOLAY[best]).count("1")


GOLAY = [synth.int_from_bits(synth.golay_20_8(d)) for d in range(256)]
_bptc = None


def _bptc_decode(bits196):
    global _bptc
    if _bptc is None:
        _bptc = _load("fsk_analyze", "dmr-4fsk-analyze.py").bptc_decode
    return _bptc(bits196)


def receive(bits264):
    """What a strict standard receiver gets from one burst: a dict per layer."""
    sync = bits264[108:156]
    dist = sum(a != b for a, b in zip(sync, synth.SYNC_BS_DATA))
    r = {"L1_sync": dist <= SYNC_MAX_DIST, "sync_dist": dist}
    if not r["L1_sync"]:
        return r
    st = bits264[98:108] + bits264[156:166]
    word, errs = _golay_decode(st)
    r["L2_slot_type"] = errs <= 3
    r["slot_type_errors"] = errs
    if not r["L2_slot_type"]:
        return r
    r["cc"], r["dt"] = word >> 4, word & 0xF
    payload, _rb, fixed, ok = _bptc_decode(bits264[:98] + bits264[166:])
    r["L3_bptc"] = ok
    r["bptc_fixed"] = fixed
    r["octets"] = payload.hex()
    mask = DT_MASK.get(r["dt"])
    if mask is not None:
        r["L4_chip_crc"] = ok and ((payload[10] << 8) | payload[11]) == synth.crc16(payload[:10], mask)
    return r


# ---- The scenarios ----

def aloha(sysc=None, **kw):
    if sysc is None:
        sysc = synth.syscode(SYSTEM["model"], SYSTEM["net"], SYSTEM["site"], SYSTEM["par"])
    return synth.c_aloha(sysc, **kw)


def pdu(body10, mask=MASKS["csbk"]):
    c = synth.crc16(body10, mask)
    return body10 + bytes([c >> 8, c & 0xFF])


def flip_bits(bits, positions):
    b = list(bits)
    for p in positions:
        b[p] ^= 1
    return b


INFO_POS = list(range(98)) + list(range(166, 264))
ST_POS = list(range(98, 108)) + list(range(156, 166))


def rev_octets(d):
    return bytes(int("{:08b}".format(x)[::-1], 2) for x in d)


class Scenario:
    def __init__(self, name, group, note, expect):
        self.name, self.group, self.note, self.expect = name, group, note, expect
        self.events = []       # ("B", ts, cc, kind, crc_flag, octets, layers) or ("T", ms)

    def air(self, body12, ts=1, cc=None, dt=DT["csbk"], flips=(), st_flips=(), sync_flips=(), driver=None,
            advance=True, flags=""):
        """One burst on air, received by the reference receiver; L5 is what reaches the driver boundary.
        driver: a function changing the octets between the chip and the core (an interface fault model).
        advance: then one slot time (30 ms) passes; False puts the next burst at the same time (Phase 10.13, F08).
        flags: "isr2" the chip's interrupt reports the burst twice, "q2" its event is queued twice (F08)."""
        cc = SYSTEM["cc"] if cc is None else cc
        b = synth.burst(cc, dt, body12)
        b = flip_bits(b, [INFO_POS[f] for f in flips])
        b = flip_bits(b, [ST_POS[f] for f in st_flips])
        b = flip_bits(b, [108 + f for f in sync_flips])
        r = receive(b)
        if r.get("L2_slot_type") and r.get("L3_bptc") is not None:
            octets = bytes.fromhex(r["octets"])
            if driver is not None:
                octets = driver(octets)
            mask = DT_MASK.get(r["dt"])
            r["L5_event"] = True
            r["L6_core_crc"] = mask is not None and ((octets[10] << 8) | octets[11]) == synth.crc16(octets[:10], mask)
            r["flags"] = flags
            self.events.append(("B", ts, r["cc"], r["dt"], int(bool(r.get("L4_chip_crc"))), octets, r))
        else:
            r["L5_event"] = False
            self.events.append(("N", ts, r))
        if advance:
            self.events.append(("T", SLOT_MS))
        return r

    def restart(self):
        """The driver's receiver restarts (a resync or a retune the engine did not ask for): register boundary only."""
        self.events.append(("R",))

    def hold(self, on):
        """The DMR task stops taking events (on) or runs again (off): register boundary only."""
        self.events.append(("H", 1 if on else 0))

    def raw(self, octets, ts=1, cc=None, dt=DT["csbk"], chip_crc=1, length=12):
        """An event at the driver boundary directly (L5), for interface cases with no air equivalent."""
        cc = SYSTEM["cc"] if cc is None else cc
        self.events.append(("B", ts, cc, dt, chip_crc, octets[:length], {"L5_event": True, "len": length}))
        self.events.append(("T", SLOT_MS))

    def wait(self, ms):
        self.events.append(("T", ms))


def scenarios(seed=12):
    rng = random.Random(seed)
    good = pdu(aloha())
    out = []

    def sc(name, group, note, **expect):
        s = Scenario(name, group, note, expect)
        out.append(s)
        return s

    # -- Valid standard CSBK, both slots, continuous --
    s = sc("valid_aloha_ts1", "valid", "C_ALOHA of the staged system on TS1 every frame", state="camped",
           csbk_min=10, crc_bad=0, rxd_chip_bad=0, rxd_crc_bad=0)
    for _ in range(20):
        s.air(good, ts=1)
        s.wait(SLOT_MS)
    s = sc("valid_aloha_ts2", "valid", "the same on TS2", state="camped", csbk_min=10, crc_bad=0)
    for _ in range(20):
        s.wait(SLOT_MS)
        s.air(good, ts=2)
    s = sc("valid_both_slots", "valid", "a TSCC on both slots", state="camped", csbk_min=20, crc_bad=0)
    for _ in range(20):
        s.air(good, ts=1)
        s.air(good, ts=2)
    s = sc("valid_versions", "valid", "C_ALOHA Version 0..7 (361-4: a strict parser takes every value)",
           state="camped", crc_bad=0, csbk_min=6)
    for v in range(8):
        for _ in range(2):
            s.air(pdu(aloha(version=v)))
            s.wait(SLOT_MS)

    # -- FEC: correctable and not --
    s = sc("fec_correctable", "fec", "1-3 bit errors spread over the BPTC: corrected, CRC good", state="camped",
           crc_bad=0, csbk_min=10)
    for i in range(20):
        s.air(good, flips=[rng.randrange(196) for _ in range(1 + i % 2)])
        s.wait(SLOT_MS)
    s = sc("slot_type_3_errors", "fec", "3 slot type errors: Golay corrects them", state="camped", crc_bad=0,
           csbk_min=10)
    for _ in range(20):
        s.air(good, st_flips=(1, 8, 17))
        s.wait(SLOT_MS)
    s = sc("fec_uncorrectable", "fec", "every BPTC overloaded (28 errors): chip and core CRC fail; never camps",
           state="hunt", csbk=0, crc_bad_min=10, rxd_chip_ok=0, rxd_crc_ok=0)
    for i in range(20):
        s.air(good, flips=tuple(range(i % 7, 196, 7)))
        s.wait(SLOT_MS)
    s = sc("slot_type_overload", "fec", "6 slot type errors: the type is unknown, no event", state="hunt", csbk=0,
           crc_bad=0, rxd_bursts=0)
    for _ in range(20):
        s.air(good, st_flips=(0, 3, 6, 9, 12, 15))
        s.wait(SLOT_MS)

    # -- Sync --
    s = sc("sync_4_errors", "sync", "4 sync bits wrong: inside the reference tolerance", state="camped", crc_bad=0)
    for _ in range(20):
        s.air(good, sync_flips=(0, 11, 23, 40))
        s.wait(SLOT_MS)
    s = sc("sync_lost", "sync", "12 sync bits wrong: no burst framed at all", state="hunt", csbk=0, crc_bad=0,
           rxd_bursts=0)
    for _ in range(20):
        s.air(good, sync_flips=tuple(range(0, 48, 4)))
        s.wait(SLOT_MS)

    # -- CRC conventions: what a non-standard or access-controlled sender looks like (no bypass) --
    al = aloha()
    c = synth.crc16(al, MASKS["csbk"])
    variants = {
        "crc_no_mask": al + bytes([(c ^ 0xA5A5) >> 8, (c ^ 0xA5A5) & 0xFF]),
        "crc_not_inverted": al + bytes([(c ^ 0xFFFF) >> 8, (c ^ 0xFFFF) & 0xFF]),
        "crc_swapped": al + bytes([c & 0xFF, c >> 8]),
        "crc_mbc_mask": pdu(al, MASKS["mbc_header"]),
        "crc_keyed_xor": al + bytes([(c ^ 0x5A3C) >> 8, (c ^ 0x5A3C) & 0xFF]),
    }
    for name, p in variants.items():
        s = sc(name, "crc_convention",
               "a constant non-standard CRC on every PDU: the chip and the core fail it the same way; strict HUNT",
               state="hunt", csbk=0, crc_bad_min=10, crc_taken=0, rxd_chip_ok=0, rxd_crc_ok=0, rxd_res_same_min=5)
        for _ in range(20):
            s.air(p)
            s.wait(SLOT_MS)

    # -- Payload damage that a standard sender through a distorting receiver produces --
    s = sc("payload_scattered", "distortion",
           "random info bit errors beyond BPTC on each copy: residuals scattered, combining has nothing to agree on",
           state="hunt", csbk=0, crc_bad_min=10, crc_taken=0)
    for _ in range(20):
        s.air(good, flips=tuple(rng.sample(range(196), 30)))
        s.wait(SLOT_MS)
    s = sc("payload_systematic", "distortion",
           "the same 30 bits wrong in every copy (a decision-level shift): the same failure every time",
           state="hunt", csbk=0, crc_bad_min=10, crc_taken=0, rxd_rep_bad_min=5)
    same = tuple(rng.sample(range(196), 30))
    for _ in range(20):
        s.air(good, flips=same)
        s.wait(SLOT_MS)
    s = sc("field_signature_mix", "distortion",
           "2 of 100 copies clean, the rest systematic: one good Aloha camps (strict, no repeat rule needed)",
           state="camped", csbk_min=1, crc_taken=0)
    for i in range(100):
        s.air(good if i in (50, 51) else good, flips=() if i in (50, 51) else same)
        s.wait(SLOT_MS)

    # -- Interface faults between the chip and the core (modelled at L5; the chip passed the CRC) --
    for name, fn in (("iface_bit_reversed", rev_octets), ("iface_byte_swapped_pairs",
                                                          lambda d: bytes(d[i ^ 1] for i in range(12))),
                     ("iface_shift_one_octet", lambda d: d[1:] + b"\x00")):
        s = sc(name, "interface", "the chip passed it, the octets changed on the way: chip_ok_crc_bad counts it",
               state="hunt", csbk=0, crc_bad_min=10, rxd_chip_ok_crc_bad_min=10, rxd_chip_bad=0)
        for _ in range(20):
            s.air(good, driver=fn)
            s.wait(SLOT_MS)
    s = sc("iface_truncated", "interface", "an event shorter than a CRC block: counted short, given to no one",
           state="hunt", csbk=0, crc_bad=0, rxd_short_min=10)
    for _ in range(20):
        s.raw(good, length=8)
        s.wait(SLOT_MS)

    # -- Message types --
    s = sc("unknown_opcode", "messages", "standard FID, CSBKO 63, valid CRC: counted, not camped on",
           state="hunt", crc_bad=0, csbk_min=10)
    for _ in range(20):
        s.air(pdu(bytes([0x3F, 0]) + bytes(8)))
        s.wait(SLOT_MS)
    s = sc("vendor_fid", "messages", "manufacturer FID 0x10, valid CRC: counted, the FID named, no camp",
           state="hunt", crc_bad=0, csbk_min=10, other_fid=0x10)
    for _ in range(20):
        s.air(pdu(bytes([0x3B, 0x10]) + bytes(range(8))))
        s.wait(SLOT_MS)
    s = sc("vendor_between_alohas", "messages", "manufacturer CSBKs between standard Alohas: camps, never named",
           state="camped", crc_bad=0, other_fid=0)
    for i in range(30):
        s.air(good if i % 3 == 0 else pdu(bytes([0x3B, 0x10]) + bytes(range(8))))
        s.wait(SLOT_MS)
    s = sc("foreign_system", "messages", "an Aloha of another system: never camps", state="hunt", crc_bad=0,
           foreign_min=1)
    other = pdu(aloha(sysc=synth.syscode("large", 3, 1, 1)))
    for _ in range(20):
        s.air(other)
        s.wait(SLOT_MS)
    s = sc("data_header_mask", "messages", "a data header under its own mask (0xCCCC): not a CRC failure",
           state="hunt", crc_bad=0)
    dh = pdu(bytes([0x02, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x02, 0x81, 0x00]), MASKS["data_header"])
    for _ in range(20):
        s.air(dh, dt=DT["data_header"])
        s.wait(SLOT_MS)

    # -- Color code --
    s = sc("other_cc", "color_code", "a valid Aloha on color code 7: not the staged system's; never camps",
           state="hunt", csbk=0, crc_bad=0)
    for _ in range(20):
        s.air(good, cc=7)
        s.wait(SLOT_MS)

    # -- Duplicates, intermittent, loss --
    # Phase 10.13 F08: this scenario never put two observations at one time: air() moves 30 ms after each burst.
    # Kept under its name for continuity, described as what it does; the same-time cases follow (dup_*)
    s = sc("duplicates", "timing", "each Aloha twice, 30 ms apart (consecutive slot times): both counted",
           state="camped", crc_bad=0, csbk_min=20)
    for _ in range(15):
        s.air(good)
        s.air(good)
    s = sc("intermittent", "timing", "an Aloha every 2 s (under T_Nosig, 5 s): stays camped", state="camped",
           crc_bad=0, hunts_max=1)
    for _ in range(6):
        s.air(good)
        s.wait(2000)
    s = sc("signal_loss", "timing", "camped, then 6 s of nothing (over T_Nosig): hunts again", state="hunt",
           crc_bad=0, csbk_min=5, hunts_min=1)
    for _ in range(10):
        s.air(good)
        s.wait(SLOT_MS)
    s.wait(6000)
    s = sc("loss_and_return", "timing", "signal lost, then back: camps again", state="camped", crc_bad=0)
    for _ in range(10):
        s.air(good)
        s.wait(SLOT_MS)
    s.wait(6000)
    for _ in range(20):
        s.air(good)
        s.wait(SLOT_MS)
    # -- Phase 10.13 F08: duplicates, each kind apart --
    s = sc("dup_same_time", "duplicates", "two identical observations at the same time, then a slot of nothing",
           state="camped", crc_bad=0, csbk_min=20)
    for _ in range(15):
        s.air(good, advance=False)
        s.air(good, advance=False)
        s.wait(2 * SLOT_MS)
    s = sc("dup_processing_delay", "duplicates", "two identical observations at one time, taken 90 ms later "
           "(the DMR task held): register boundary only", state="camped", crc_bad=0, csbk_min=20)
    for _ in range(10):
        s.hold(True)
        s.air(good, advance=False)
        s.air(good, advance=False)
        s.wait(3 * SLOT_MS)
        s.hold(False)
    s.wait(SLOT_MS)     # the call layer takes what the task handed on at its next tick (10 ms): wait for it
    s = sc("repeat_different_times", "duplicates", "the same Aloha 60 ms, 120 ms and 1 s apart: legitimate repeats",
           state="camped", crc_bad=0, csbk_min=12)
    for gap in (2 * SLOT_MS, 4 * SLOT_MS, 1000):
        for _ in range(4):
            s.air(good)
            s.wait(gap - SLOT_MS)
    s = sc("dup_interrupt", "duplicates", "the chip's interrupt reports each burst twice (same RX_TYPE_INFO, same "
           "RX RAM): register boundary only", state="camped", crc_bad=0, csbk_min=15)
    for _ in range(15):
        s.air(good, flags="isr2")
        s.wait(SLOT_MS)
    s = sc("dup_queue_entry", "duplicates", "each burst's event handed to the call layer twice: burst boundary only",
           state="camped", crc_bad=0, csbk_min=15)
    for _ in range(15):
        s.air(good, flags="q2")
        s.wait(SLOT_MS)

    # -- Phase 10.13 F09: receiver lifecycle, register boundary only --
    s = sc("restart_midstream", "lifecycle", "camped, the receiver restarts (no retune by the engine), Alohas go on",
           state="camped", crc_bad=0, csbk_min=15)
    for i in range(20):
        if i == 10:
            s.restart()
        s.air(good)
        s.wait(SLOT_MS)
    s = sc("restart_pending", "lifecycle", "five Alohas waiting in the driver's queue when the receiver restarts: "
           "delivered after it (the driver keeps them, the engine judges)", state="camped", crc_bad=0, csbk_min=15)
    for _ in range(10):
        s.air(good)
        s.wait(SLOT_MS)
    s.hold(True)
    for _ in range(5):
        s.air(good)
        s.wait(SLOT_MS)
    s.restart()
    s.hold(False)
    for _ in range(5):
        s.air(good)
        s.wait(SLOT_MS)
    s = sc("queue_pressure", "lifecycle", "the DMR task held 2.4 s while Alohas and slot ticks fill the driver's "
           "24-entry queue: the overflow is dropped and counted, what fits is delivered, nothing else changes",
           state="camped", crc_bad=0, csbk_min=10)
    for _ in range(10):
        s.air(good)
        s.wait(SLOT_MS)
    s.hold(True)
    for _ in range(40):
        s.air(good)
        s.wait(SLOT_MS)
    s.hold(False)
    for _ in range(10):
        s.air(good)
        s.wait(SLOT_MS)
    return out


# ---- Output ----

def write(out_dir, seed=12):
    os.makedirs(out_dir, exist_ok=True)
    scs = scenarios(seed)
    lines = ["# Phase 10.12 receive corpus (SYNTHETIC; tools/dmr-rx-corpus.py build). One scenario per S line.",
             "# C model net site par cc | S name | B ts cc dt chip_crc len octets [flags] | T ms | X key value",
             "# Phase 10.13: R receiver restart | H 1/0 the DMR task held / running (register boundary only)"]
    sysd = dict(SYSTEM)
    lines.append("C %d %d %d %d %d" % (synth.MODELS[sysd["model"]][0], sysd["net"], sysd["site"], sysd["par"],
                                         sysd["cc"]))
    js = {"source": "synthetic", "system": SYSTEM, "known_answers": [], "scenarios": []}
    for name, ok, detail in known_answers():
        js["known_answers"].append({"name": name, "ok": ok, "detail": detail})
    for s in scs:
        lines.append("S %s" % s.name)
        ev = []
        for e in s.events:
            if e[0] == "B":
                _, ts, cc, dt, chip, octets, layers = e
                fl = layers.get("flags", "")
                lines.append(("B %d %d %d %d %d %s" % (ts, cc, dt, chip, len(octets), octets.hex() or "-")) +
                             (" " + fl if fl else ""))
                ev.append({"k": "burst", "ts": ts, "layers": layers})
            elif e[0] == "R":
                lines.append("R")
                ev.append({"k": "restart"})
            elif e[0] == "H":
                lines.append("H %d" % e[1])
                ev.append({"k": "hold", "on": e[1]})
            elif e[0] == "N":
                ev.append({"k": "lost", "ts": e[1], "layers": e[2]})
            else:
                lines.append("T %d" % e[1])
        for k, v in s.expect.items():
            lines.append("X %s %s" % (k, v if not isinstance(v, str) else v))
        js["scenarios"].append({"name": s.name, "group": s.group, "note": s.note, "expect": s.expect, "events": ev})
    with open(os.path.join(out_dir, "corpus.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "corpus.json"), "w") as f:
        json.dump(js, f, indent=1, sort_keys=True)
        f.write("\n")
    return scs


def layer_summary(s):
    """Counts of each layer's outcome over a scenario's bursts."""
    n = {"bursts": 0, "sync": 0, "slot_type": 0, "bptc": 0, "chip_crc": 0, "event": 0, "core_crc": 0}
    for e in s.events:
        if e[0] not in ("B", "N"):
            continue
        r = e[-1]
        if "L1_sync" not in r and e[0] == "B":
            n["event"] += 1     # a raw L5 event
            continue
        n["bursts"] += 1
        n["sync"] += bool(r.get("L1_sync"))
        n["slot_type"] += bool(r.get("L2_slot_type"))
        n["bptc"] += bool(r.get("L3_bptc"))
        n["chip_crc"] += bool(r.get("L4_chip_crc"))
        n["event"] += bool(r.get("L5_event"))
        n["core_crc"] += bool(r.get("L6_core_crc"))
    return n


def cmd_check(_a):
    bad = 0
    for name, ok, detail in known_answers():
        print("%-28s %s  %s" % (name, "PASS" if ok else "FAIL", detail))
        bad += not ok
    for s in scenarios():
        print("%-26s %s" % (s.name, layer_summary(s)))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", default=os.path.join(HERE, "..", "research", "data", "p1012-rx-corpus"))
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        scs = write(a.out)
        print("%d scenarios -> %s" % (len(scs), os.path.abspath(a.out)))
        return 0
    return cmd_check(a)


if __name__ == "__main__":
    sys.exit(main())
