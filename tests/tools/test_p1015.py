# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.15 (research/29n): the per-burst receive diagnostic before soft combining (p1015_diag.c), its scenarios,
the stale-tap model on the production combiner, and the production driver's characterization on both overlay trees."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
D = os.path.join(ROOT, "research", "data", "29n")
OV = os.path.join(ROOT, "build", "overlay", "rx-only-sysmgr")

try:
    import numpy  # noqa: F401
    spec = importlib.util.spec_from_file_location("p1015_gen", os.path.join(D, "p1015_gen.py"))
    gen = importlib.util.module_from_spec(spec)
    sys.modules["p1015_gen"] = gen
    spec.loader.exec_module(gen)
except ImportError:  # numpy is optional on a CI host
    gen = None

HAVE = gen is not None and shutil.which("cc") and os.path.isdir(os.path.join(OV, "core", "dmr", "fec"))


def parse(text):
    out = {"C": [], "G": [], "T": None, "Q": None, "B": []}
    for line in text.splitlines():
        p = line.split("\t")
        if p[0] in ("C", "G", "B"):
            out[p[0]].append(p[1:])
        elif p[0] in ("T", "Q"):
            out[p[0]] = [int(x) for x in p[1:]]
    return out


@unittest.skipUnless(HAVE, "needs numpy, cc and the overlay tree (tools/overlay.sh rx-only-sysmgr)")
class Diag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        sys.path.insert(0, D)
        import p1015_run
        p1015_run.build(OV, cls.tmp)
        cls.run_mod = p1015_run

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def diag(self, spec, *args, seed=1, n=1200):
        rec = self.run_mod.records(self.tmp, spec, seed, n)
        return parse(self.run_mod.cli(self.tmp, rec, *args)), rec

    def named(self, name, *args):
        return self.diag(gen.NAMED[name], *args)

    def test_counts_consistent(self):
        for name in gen.SCENARIOS:
            r, _ = self.named(name)
            t = r["T"]
            self.assertEqual(sum(int(c[3]) for c in r["C"]), t[0], name)  # every burst in one context
            self.assertEqual(sum(int(c[4]) for c in r["C"]), t[1], name)
            for c in r["C"]:
                n, fresh, unver = int(c[3]), int(c[5]), int(c[8])
                self.assertEqual(fresh + unver, n, name)
                self.assertEqual(sum(int(x) for x in c[9:15]), fresh, name)  # the histogram: verified bursts only
            # signature groups: confident failures only
            self.assertEqual(sum(int(g[4]) for g in r["G"]) + t[6], sum(int(c[18]) for c in r["C"]), name)

    def test_etsi(self):
        r, _ = self.named("etsi")
        self.assertEqual(r["T"][1], 0)
        self.assertEqual(r["G"], [])
        self.assertEqual(r["Q"][0], 1200)

    def test_crc_mismatch_clean_fec(self):
        r, _ = self.named("crcmis")
        self.assertEqual(r["T"][1], 1200)
        for g in r["G"]:
            fail, sig, dom, distinct, same = (int(x) for x in g[4:9])
            self.assertEqual((sig, distinct, dom), (1, 1, fail))
            self.assertEqual(same, fail - 1)
        for c in r["C"]:
            self.assertGreater(int(c[9]) + int(c[10]), 0.98 * int(c[3]))  # 0-2 corrections
            self.assertEqual(int(c[14]), 0)  # no decode failure

    def test_codeword_offset_looks_like_a_crc_convention(self):
        # The radio-side counts of a CRC convention, a constant codeword added on air, and a codeword that is non-zero
        # in the CRC octets only: only ground truth (Q) tells content intact from content changed
        a, _ = self.named("crcmis")
        b, _ = self.named("cwoff")
        c, _ = self.named("cwoffcrc")
        for r in (a, b, c):
            self.assertEqual(r["T"][1], 1200)
            self.assertEqual({(g[5], g[7]) for g in r["G"]}, {("1", "1")})
        self.assertEqual((a["C"], a["G"], a["T"]), (c["C"], c["G"], c["T"]))  # identical, line for line
        self.assertEqual(a["Q"][0], 1200)
        self.assertEqual(b["Q"][0], 0)
        self.assertEqual(c["Q"][0], 0)

    def test_fixed_non_codeword_fails_to_decode(self):
        r, _ = self.named("fixnc")
        n = sum(int(c[3]) for c in r["C"])
        fails = sum(int(c[14]) for c in r["C"])
        self.assertGreater(fails, 0.9 * n)
        self.assertEqual(r["G"], [])  # nothing confident

    def test_stale_tap_never_verified(self):
        r, _ = self.named("stale")
        right, wrong_ok, stale, stale_ver, fresh_unver = r["Q"]
        self.assertGreater(stale, 300)
        self.assertEqual(stale_ver, 0)
        self.assertEqual(fresh_unver, 0)
        self.assertEqual(sum(int(c[6]) for c in r["C"]), stale)  # b18 clear on every stale burst

    def test_without_b18_nothing_is_verified(self):
        r, _ = self.named("stale_nob18")
        right, wrong_ok, stale, stale_ver, fresh_unver = r["Q"]
        self.assertEqual(stale_ver, 0)
        self.assertEqual(fresh_unver, 1200 - stale)
        disagree = sum(int(c[7]) for c in r["C"])
        self.assertLess(disagree, stale)  # the chip test alone misses a stale tap holding the same message
        self.assertGreater(disagree, 0)

    def test_alternating_groups(self):
        r, _ = self.named("alt")
        self.assertEqual(r["T"][2], 0)  # the radio's res_same: never the same as the failure before
        self.assertEqual(sorted(g[5] for g in r["G"]), ["1", "2"])
        for g in r["G"]:
            fail, same = int(g[4]), int(g[8])
            self.assertEqual(same, fail - 1)

    def test_alternating_kinds(self):
        r, _ = self.named("altkind")
        sig = {g[2]: g[5] for g in r["G"]}
        self.assertEqual(len(set(sig.values())), 2)  # one convention, two residuals: each kind has its own mask

    def test_retune_keeps_signature(self):
        r, _ = self.named("retune")
        self.assertEqual({g[0] for g in r["G"]}, {"0", "1"})
        self.assertEqual({g[5] for g in r["G"]}, {"1"})

    def test_confidence_threshold(self):
        r2, _ = self.named("crcmis16", "-c", "2")
        self.assertEqual(r2["G"], [])
        r12, _ = self.named("crcmis16", "-c", "12")
        fail = sum(int(g[4]) for g in r12["G"])
        dom = sum(int(g[6]) for g in r12["G"] if g[5] == "1")
        self.assertGreater(fail, 100)
        self.assertGreater(dom / fail, 0.9)

    def test_no_residual_or_payload_in_output(self):
        r, rec = self.named("crcmis")
        text = self.run_mod.cli(self.tmp, rec, "-b").lower()
        res = 0x1234 ^ 0xA5A5
        for form in (f"{res:04x}", f"{res:x}", str(res)):
            self.assertNotIn(form, text)
        sent = rec[22:34].hex()  # the first record's octets
        self.assertNotIn(sent[4:20], text.replace("\t", ""))

    def test_stale_on_the_combiner(self):
        sc = os.path.join(self.tmp, "staleComb")

        def run(spec):
            rec = self.run_mod.records(self.tmp, spec)
            out = subprocess.run([sc], input=rec, capture_output=True, check=True).stdout.decode()
            return {p[0]: [int(x) for x in p[1:]] for p in (l.split("\t") for l in out.splitlines())}
        std = run({"conv": "std", "sigma": 16.0, "stale": 0.4, "oneoff": 0.1})
        self.assertGreater(std["asis"][5], 0)  # valid, and not the burst sent
        self.assertEqual(std["b18"][5], 0)
        for st in (0.0, 0.4):
            ns = run({"conv": "nonstd", "sigma": 14.0, "stale": st, "oneoff": 0.1})
            self.assertEqual(ns["asis"][4], 0)  # never valid under a convention the radio does not hold
        a = run({"conv": "nonstd", "sigma": 14.0, "stale": 0.0, "oneoff": 0.1})["asis"]
        b = run({"conv": "nonstd", "sigma": 14.0, "stale": 0.4, "oneoff": 0.1})["asis"]
        self.assertGreater(b[2], a[2])  # changed goes up with a stale tap

    def test_driver_characterization(self):
        exe = os.path.join(self.tmp, "staleTapDrv")
        self.run_mod.driver_build(OV, exe)
        r = subprocess.run([exe], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout.decode())


if __name__ == "__main__":
    unittest.main()
