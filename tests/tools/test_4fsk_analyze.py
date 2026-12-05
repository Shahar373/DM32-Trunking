# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dmr-4fsk-analyze.py on synthetic signals from tools/dmr-tscc-synth.py: it must measure the impairments the
generator put in (offset, deviation, clock, clipping, polarity, AC coupling) and decode the bursts strictly; with the
fixed-threshold model a carrier offset or a clipped receive path must give the radio's signature (sync and slot type
pass, the CRC fails). The plain-Python path (no numpy, as on the Windows CI) must agree with the numpy one.

  python3 -m unittest -v tests.tools.test_4fsk_analyze
"""
import contextlib
import importlib.util
import io
import json
import os
import struct
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


an = _load("dmr_4fsk_analyze", "dmr-4fsk-analyze.py")
s = an.synth
SYSC = s.syscode("large", 3, 1, 1)
PDU = s.pdu_from(s.c_aloha(SYSC))


def iq_signal(frames=6, rate=48000, fault="none", invert=False, cn_db=None, amp=1.0, **mod):
    iq, _ = s.modulate(s.symbols(s.stream_bits(frames, 1, SYSC, fault)), rate, **mod)
    if invert:
        iq = [(i, -q) for i, q in iq]
    if cn_db is not None:
        iq = s.add_noise(iq, rate, cn_db)
    return [complex(max(-1, min(1, i * amp)), max(-1, min(1, q * amp))) for i, q in iq]


def tap_signal(frames=6, **kw):
    _, freq = s.modulate(s.symbols(s.stream_bits(frames, 1, SYSC, "none", kw.pop("ms_addr", 0))), 48000)
    return s.af_tap(freq, 48000, 8000, **kw)


def run(kind, x, rate, **kw):
    out = an.analyze(kind, x, rate, **kw)
    return out if isinstance(out, tuple) else (out, [])


def fails(rep):
    return set(v["check"] for v in rep["verdicts"] if v["result"] != "ok")


class Decoders(unittest.TestCase):
    def test_bptc_corrects_and_golay(self):
        bits = s.bptc_encode(PDU)
        for flips in ((), (5,), (5, 100), (5, 60, 150)):
            b = list(bits)
            for f in flips:
                b[f] ^= 1
            pay, rb, fixed, ok = an.bptc_decode(b)
            self.assertEqual((pay, rb, fixed, ok), (PDU, 0, len(flips), True), flips)
        for d in (0x13, 0x26, 0xF3):
            w = s.golay_20_8(d)
            w[0] ^= 1
            w[7] ^= 1
            w[19] ^= 1
            self.assertEqual(an.golay_decode(w), (d, 3))

    def test_crc_classes(self):
        al = s.c_aloha(SYSC)
        c = s.crc16(al, 0xA5A5)
        self.assertEqual(an.crc_class(PDU, 0xA5A5), "ok")
        self.assertEqual(an.crc_class(al + bytes([(c ^ 0xA5A5) >> 8, (c ^ 0xA5A5) & 255]), 0xA5A5), "no_mask")
        self.assertEqual(an.crc_class(al + bytes([(c ^ 0xFFFF) >> 8, (c ^ 0xFFFF) & 255]), 0xA5A5), "not_inverted")
        self.assertEqual(an.crc_class(al + bytes([c & 255, c >> 8]), 0xA5A5), "swapped")
        self.assertEqual(an.crc_class(s.pdu_from(al, 0xAAAA), 0xA5A5), "other_mask")

    def test_sync_patterns(self):
        # 361-1 Table 9.2: voice and data syncs differ by alternate bits; every sync is all +-3, balanced
        for src in ("bs", "ms", "ts1", "ts2"):
            self.assertEqual(an.SYNCS[src + "_voice"] ^ an.SYNCS[src + "_data"], 0xAAAAAAAAAAAA)
        self.assertEqual(an.SYNCS["bs_data"], int("".join(map(str, s.SYNC_BS_DATA)), 2))
        for v in an.SYNCS.values():
            self.assertEqual(bin(an.SYNC_SIGNS[[k for k in an.SYNCS if an.SYNCS[k] == v][0]]).count("1"), 12)


@unittest.skipIf(an.np is None, "numpy not installed: the plain-Python path is checked in PlainPython")
class Impairments(unittest.TestCase):
    def test_clean(self):
        rep, rows = run("iq", iq_signal(), 48000, expect_pdu=PDU)
        b, lv = rep["bursts"], rep["levels"]
        self.assertEqual(rep["polarity"], "normal")
        self.assertGreaterEqual(b["n"], 10)
        self.assertEqual((b["crc_ok"], b["raw_ber_expected"], b["bptc_fixed_bits"]), (b["crc_checked"], 0.0, 0))
        self.assertLess(abs(lv["offset_hz"]), 20)
        self.assertAlmostEqual(lv["deviation_scale"], 1.0, delta=0.03)
        self.assertAlmostEqual(lv["outer_inner_ratio"], 3.0, delta=0.05)
        self.assertEqual(b["tc_alternation"], 1.0)
        self.assertEqual(rep["sync"]["spacing_144_frac"], 1.0)
        self.assertEqual(fails(rep), set())

    def test_offset_and_deviation_measured(self):
        rep, _ = run("iq", iq_signal(offset_hz=300, dev_scale=0.8), 48000)
        self.assertAlmostEqual(rep["levels"]["offset_hz"], 300, delta=15)
        self.assertAlmostEqual(rep["levels"]["deviation_scale"], 0.8, delta=0.03)
        self.assertTrue({"frequency_offset", "deviation"} <= fails(rep))
        self.assertEqual(rep["bursts"]["crc_ok"], rep["bursts"]["crc_checked"])    # the adaptive slicer copes

    def test_fixed_slicer_gives_the_radio_signature(self):
        # A carrier offset near the 648 Hz margin with a fixed slicer: sync (all +-3, found by sign) and the
        # Golay slot type survive, the BPTC/CRC fails, the residual scattered
        rep, _ = run("iq", iq_signal(frames=8, offset_hz=600, cn_db=20), 48000, slicer="fixed")
        b = rep["bursts"]
        self.assertGreaterEqual(b["slot_type_ok"] / b["n"], 0.9)
        self.assertLessEqual(b["crc_ok"] / b["crc_checked"], 0.2)
        self.assertEqual(set(b["crc_classes"]), {"other"})
        ok, _ = run("iq", iq_signal(frames=8, offset_hz=600, cn_db=20), 48000)
        self.assertGreaterEqual(ok["bursts"]["crc_ok"] / ok["bursts"]["crc_checked"], 0.95)

    def test_bench_offset_and_precompensation(self):
        # Phase 10.9 (research/29i): the RF reference's relative offset, -3911 Hz, is six level steps. The adaptive
        # slicer still decodes it; a fixed-threshold receiver (the HR_C7000 in AF mode has no offset compensation)
        # gets no burst through. The same signal pre-compensated by the generator (--offset-hz +3911 on top of the
        # offset) decodes with the fixed slicer too. SIMULATION only: what it shows about the radio is a hypothesis
        off = -3911.1
        rep, _ = run("iq", iq_signal(frames=8, offset_hz=off, cn_db=30), 48000)
        self.assertAlmostEqual(rep["levels"]["offset_hz"], off, delta=40)
        self.assertIn("frequency_offset", fails(rep))
        self.assertEqual(rep["bursts"]["crc_ok"], rep["bursts"]["crc_checked"])
        fx, _ = run("iq", iq_signal(frames=8, offset_hz=off, cn_db=30), 48000, slicer="fixed")
        self.assertEqual(fx["bursts"].get("crc_ok", 0), 0)
        comp, _ = run("iq", iq_signal(frames=8, offset_hz=off + 3911.1, cn_db=30), 48000, slicer="fixed")
        self.assertEqual(comp["bursts"]["crc_ok"], comp["bursts"]["crc_checked"])
        self.assertGreaterEqual(comp["bursts"]["crc_checked"], 8)

    def test_sync_failure(self):
        # No DMR signal at all (noise only) and a carrier without modulation: no data sync, no burst, no CRC pass
        import random
        rng = random.Random(7)
        noise = [complex(rng.gauss(0, 0.2), rng.gauss(0, 0.2)) for _ in range(48000 // 2)]
        rep, _ = run("iq", noise, 48000)
        self.assertEqual(rep.get("bursts", {}).get("crc_ok", 0), 0)
        self.assertTrue(rep.get("error") or "data_sync" in fails(rep))
        cw = [complex(0.5, 0.0)] * (48000 // 2)
        rep, _ = run("iq", cw, 48000)
        self.assertEqual(rep.get("bursts", {}).get("crc_ok", 0), 0)

    def test_inverted_polarity(self):
        rep, _ = run("iq", iq_signal(invert=True), 48000)
        self.assertEqual(rep["polarity"], "inverted")
        self.assertEqual(rep["bursts"]["crc_ok"], rep["bursts"]["crc_checked"])
        rep, _ = run("iq", iq_signal(invert=True), 48000, polarity="normal")
        self.assertNotIn("bs_data", rep["sync"])                                    # it reads as voice sync
        self.assertIn("bs_voice", rep["sync"])

    def test_clock_drift(self):
        rep, _ = run("iq", iq_signal(frames=10, ppm=200), 48000)
        self.assertAlmostEqual(rep["timing"]["drift_ppm"], 200, delta=25)
        self.assertEqual(rep["bursts"]["crc_ok"], rep["bursts"]["crc_checked"])

    def test_clipping_flagged(self):
        rep, _ = run("iq", iq_signal(amp=4.0), 48000)
        self.assertIn("adc_clipping", fails(rep))
        rep, _ = run("iq", iq_signal(amp=0.5), 48000)
        self.assertNotIn("adc_clipping", fails(rep))

    def test_no_mask_classified(self):
        rep, _ = run("iq", iq_signal(fault="no_mask"), 48000)
        b = rep["bursts"]
        self.assertEqual((b["crc_ok"], b["crc_classes"]), (0, {"no_mask": b["crc_checked"]}))
        self.assertEqual(b["slot_type_ok"], b["n"])

    def test_tap_paths(self):
        hz = 1.0                                   # af_tap's samples are in Hz already
        rep, _ = run("real", tap_signal(), 8000)
        self.assertEqual(rep["bursts"]["crc_ok"], rep["bursts"]["crc_checked"])
        clip, _ = run("real", tap_signal(clip_hz=1500), 8000, hz_per_unit=hz, slicer="fixed")
        self.assertEqual(clip["bursts"]["crc_ok"], 0)
        self.assertEqual(clip["bursts"]["slot_type_ok"], clip["bursts"]["n"])
        self.assertIn("linearity", fails(clip))
        # AC coupling turns the payload's own DC content into an offset: MS address 0 against a balanced one
        hi, _ = run("real", tap_signal(frames=8, hpf_hz=20), 8000, hz_per_unit=hz)
        lo, _ = run("real", tap_signal(frames=8, hpf_hz=20, ms_addr=0xA5A5A5), 8000, hz_per_unit=hz)
        self.assertLess(hi["levels"]["offset_hz"], -200)
        self.assertLess(abs(lo["levels"]["offset_hz"]), 50)


class PlainPython(unittest.TestCase):
    def test_without_numpy(self):
        x = iq_signal(frames=4)
        saved = an.np
        try:
            an.np = None
            rep, _ = run("iq", x, 48000, expect_pdu=PDU)
        finally:
            an.np = saved
        b = rep["bursts"]
        self.assertGreaterEqual(b["n"], 6)
        self.assertEqual((b["crc_ok"], b["raw_ber_expected"]), (b["crc_checked"], 0.0))
        if saved is not None:
            ref, _ = run("iq", x, 48000, expect_pdu=PDU)
            self.assertEqual(ref["bursts"]["crc_ok"], b["crc_ok"])
            self.assertAlmostEqual(ref["levels"]["offset_hz"], rep["levels"]["offset_hz"], delta=5)

    def test_cli_files_and_privacy(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.cs16")
            with open(p, "wb") as f:
                for z in iq_signal(frames=4):
                    f.write(struct.pack("<hh", int(z.real * 2047), int(z.imag * 2047)))
            js, cs = os.path.join(d, "x.json"), os.path.join(d, "x.csv")
            saved = an.np
            try:
                an.np = None
                with contextlib.redirect_stdout(io.StringIO()):
                    code = an.main([p, "--format", "cs16", "--rate", "48000", "--json", js, "--csv", cs])
            finally:
                an.np = saved
            self.assertEqual(code, 0)
            with open(js) as f, open(cs) as g:
                text = f.read() + g.read()
            rep = json.loads(text[:text.rindex("}") + 1])
            self.assertGreater(rep["bursts"]["crc_ok"], 0)
            # counts, levels and opcodes only: never the payload, the system code or a residual value
            for secret in (PDU.hex(), PDU[:10].hex(), "8c05", "8C05"):
                self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
