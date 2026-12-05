# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.14 research tools (research/data/29m): the independent ETSI encoder against tools/dmr-tscc-synth.py, the
vector classes, the corpus records, the statistics helpers, and (when the overlay tree is built) the two C harnesses."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
D = os.path.join(ROOT, "research", "data", "29m")
OV = os.path.join(ROOT, "build", "overlay", "rx-only-sysmgr")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


try:
    import numpy as np
    synth = load("p1014_synth", os.path.join(D, "p1014_synth.py"))
except ImportError:  # numpy is optional on a CI host (research/29j)
    np = None
stats = load("p1014_stats", os.path.join(D, "p1014_stats.py"))
ref = load("dmr_tscc_synth_ref", os.path.join(ROOT, "tools", "dmr-tscc-synth.py"))


@unittest.skipIf(np is None, "numpy not installed")
class Encoders(unittest.TestCase):
    def test_three_way(self):
        rng = np.random.default_rng(5)
        for _ in range(200):
            p = rng.integers(0, 256, 12, dtype=np.uint8).tobytes()
            rb = int(rng.integers(0, 16))
            self.assertEqual(list(synth.bptc_info_bits(p, rb)), list(ref.bptc_encode(p, rb)))
            d = int(rng.integers(0, 256))
            g = synth.golay_20_8(d)
            self.assertEqual([(g >> (19 - k)) & 1 for k in range(20)], list(ref.golay_20_8(d)))
            self.assertEqual(synth.crc_ccitt(p[:10], 0xA5A5), ref.crc16(p[:10], 0xA5A5))

    def test_burst_layout(self):
        b = synth.burst_bits(synth.with_crc(bytes(10)))
        self.assertEqual(len(b), 264)
        sync = int("".join(str(x) for x in b[108:156]), 2)
        self.assertEqual(sync, synth.BS_DATA_SYNC)
        self.assertEqual(set(abs(synth.SYNC_SYM)), {3.0})  # the sync is outer symbols only

    def test_vector_classes(self):
        for cls, p, burst in synth.vectors(50):
            std = synth.crc_ccitt(p[:10], synth.MASK_CSBK) == (p[10] << 8 | p[11])
            self.assertEqual(std, cls in ("std", "fidother", "opunknown"), cls)
            self.assertEqual(len(burst), 33)

    def test_clean_channel(self):
        rec = np.frombuffer(synth.run_corpus({"bursts": 40, "seed": 2}), dtype=np.int8).reshape(-1, 210)
        self.assertTrue((rec[:, 1] == 1).all())
        for row in rec:
            sent = bytes(row[2:14].astype(np.uint8))
            self.assertTrue(((row[14:] > 0).astype(np.uint8) == synth.bptc_info_bits(sent)).all())

    def test_bit_model_matches_wave_model_when_clean(self):
        a = np.frombuffer(synth.run_corpus({"model": "bit", "bursts": 20, "seed": 4}), dtype=np.int8).reshape(-1, 210)
        b = np.frombuffer(synth.run_corpus({"bursts": 20, "seed": 4}), dtype=np.int8).reshape(-1, 210)
        self.assertTrue(((a[:, 14:] > 0) == (b[:, 14:] > 0)).all())


class Stats(unittest.TestCase):
    def test_intervals(self):
        lo, hi = stats.wilson(998, 1207)
        self.assertTrue(lo < 998 / 1207 < hi and hi - lo < 0.05)
        lo6, hi6 = stats.wilson(998, 1207, deff=6)
        self.assertTrue(lo6 < lo and hi6 > hi)
        self.assertAlmostEqual(stats.zero_bound(1207), 0.00248, places=4)

    def test_g(self):
        self.assertAlmostEqual(stats.g_stat(stats.F_CAT, [c / 1207 for c in stats.F_CAT]), 0.0, places=9)
        self.assertGreater(stats.g_stat(stats.F_CAT, (0.01, 0.01, 0.98)), 1000)

    def test_family(self):
        self.assertEqual(stats.family("repl", {"model": "bit"}, "same"), "STD_CRC+noise")
        self.assertEqual(stats.family("repl", {"model": "bit", "oneoff": 0.2}, "other"), "CRC_MISMATCH+noise+oneoff")
        self.assertEqual(stats.family("wave", {"clip": 2, "dc": 0.5, "rx": "fixed"}, "same"), "STD_CRC+clipping+dc(fixed)")

    def test_field_point_is_not_a_probability(self):
        # the metric of the field point against itself is 0 under every metric: a distance, nothing more
        p = {"comb": stats.F_COMB, "chg": stats.F_CHG, "valid": 0.0}
        m = stats.metrics(p)
        self.assertAlmostEqual(m["euclid2"], 0.0)
        self.assertAlmostEqual(m["g"], 0.0, places=9)


@unittest.skipUnless(np is not None and shutil.which("cc") and os.path.isdir(os.path.join(OV, "core", "dmr", "fec")),
                     "needs numpy, cc and the overlay tree (tools/overlay.sh rx-only-sysmgr)")
class Harness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        core = os.path.join(OV, "core")
        fec = os.path.join(core, "dmr", "fec")
        cls.soft = os.path.join(cls.tmp, "softRun")
        subprocess.run(["cc", "-O2", "-I" + core, "-o", cls.soft, os.path.join(D, "softRun.c"),
                        os.path.join(fec, "dmrSoftComb.c"), os.path.join(fec, "dmrFec.c")], check=True)
        cls.conf = os.path.join(cls.tmp, "bptcConfusion")
        subprocess.run(["cc", "-O2", "-I" + core, "-o", cls.conf, os.path.join(D, "bptcConfusion.c"), os.path.join(fec, "dmrFec.c"),
                        os.path.join(core, "dmr", "trunk", "t3_pdu.c"), os.path.join(core, "dmr", "call", "dmr_lc.c")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def run_soft(self, spec):
        out = subprocess.run([self.soft], input=synth.run_corpus(spec), capture_output=True, check=True).stdout.decode()
        cols = "eval bursts deframed chip_ok taken combined changed stale valid valid_wrong comb_right comb_wrong same_as_chip kept_differs chip_clean_wrong".split()
        return {ln.split("\t")[0]: dict(zip(cols[1:], map(int, ln.split("\t")[1:]))) for ln in out.splitlines()}

    def test_clean(self):
        r = self.run_soft({"model": "bit", "bursts": 400, "seed": 9})
        self.assertEqual(r["same"]["chip_ok"], 400)  # a standard network: every burst valid, none taken
        self.assertEqual(r["same"]["taken"], 0)
        o = r["other"]  # a convention the receiver does not hold: intact, combined, never valid
        self.assertEqual((o["chip_ok"], o["valid"], o["comb_wrong"]), (0, 0, 0))
        self.assertGreater(o["combined"], 380)
        self.assertEqual(o["same_as_chip"], o["combined"])

    def test_integrity_is_never_relaxed(self):
        # whatever the damage, a payload counted valid passed the unchanged CRC; with a mismatch none ever does
        for spec in ({"model": "bit", "sigma": 16}, {"model": "bit", "sigma": 8, "flip": list(range(4, 196, 6))}):
            r = self.run_soft(dict(spec, bursts=400, seed=3))
            self.assertEqual(r["other"]["valid"], 0)

    def test_fixed_inversion_is_all_or_nothing(self):
        # the decoder's outcome depends on the error pattern alone (a linear code): one fixed pattern makes every
        # message decode right, or every message decode clean to another codeword, or none decode
        seen = set()
        for k, j in ((6, 4), (7, 3), (4, 1)):
            r = self.run_soft({"model": "bit", "bursts": 300, "seed": 5, "flip": list(range(j, 196, k))})["same"]
            share = r["combined"] / r["taken"] if r["taken"] else -1.0
            self.assertTrue(share > 0.95 or share < 0.05, (k, j, share))
            if share > 0.95:
                self.assertEqual(r["comb_right"], 0)
                self.assertEqual(r["valid"], 0)
            seen.add(share > 0.95)
        self.assertEqual(seen, {True, False})  # 29l's single pattern (7, 3) is of the kind that never decodes

    def test_confusion_layers(self):
        vec = os.path.join(self.tmp, "v.txt")
        with open(vec, "w", encoding="ascii") as f:
            for cls, p, b in synth.vectors(500):
                f.write(f"{cls} {p.hex()} {b.hex()}\n")
        out = subprocess.run([self.conf, vec, "2"], capture_output=True, check=True).stdout.decode().splitlines()
        rows = {ln.split("\t")[0]: ln.split("\t") for ln in out if "\t" in ln and not ln.startswith(("class", "pattern", "w\t"))}
        self.assertEqual(rows["std"][1:], ["100", "100", "0", "0", "100", "0", "100"])
        self.assertEqual(rows["altcrc"][5], "0")     # valid FEC, integrity refused
        self.assertEqual(rows["mbcmask"][5:7], ["0", "100"])
        self.assertEqual(rows["fidother"][5:], ["100", "0", "0"])   # valid integrity, refused as not supported
        self.assertEqual(rows["opunknown"][5:], ["100", "0", "0"])
        rnd = [ln.split("\t") for ln in out if ln.startswith("random\t")]
        by_w = {int(r[1]): r for r in rnd}
        self.assertEqual(by_w[3][3], by_w[3][2])                 # up to 3 errors: always right
        self.assertGreater(int(by_w[40][4]), 0)                  # heavy damage: some decode clean to another codeword
        self.assertTrue(all(r[6] == "0" for r in rnd))           # and none of those passed the CSBK check here


if __name__ == "__main__":
    unittest.main()
