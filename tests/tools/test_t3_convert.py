# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-t3-convert.py: decoder logs into replay sites. The CRC matches upstream's, the fixtures (a synthetic
text log, a stand-in lab capture with and without its authorisation) convert or are refused as they must, a lab
capture's site cannot land in the tracked tree, and a whole t3gen site goes to CSV and back byte for byte, then
through t3sim with the same result."""
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIX = os.path.join(ROOT, "tests", "tools", "fixtures", "t3-convert")
spec = importlib.util.spec_from_file_location("conv", os.path.join(ROOT, "tools", "dm32-t3-convert.py"))
conv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(conv)


def quiet(*_):
    pass


def read(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return fh.read()


def profile():
    with open(os.path.join(FIX, "lab-profile.json")) as fh:
        return json.load(fh)


class Crc(unittest.TestCase):
    def test_csbk_mask(self):
        # t3gen's Aloha CSBK, built with upstream's own encoder
        d = bytes.fromhex("99000800c64a8f0000007ced")
        self.assertEqual(conv.with_crc(d[:10], conv.MASK["CSBK"]), d)
        self.assertTrue(conv.crc_ok(d, "CSBK"))
        self.assertFalse(conv.crc_ok(d[:11] + b"\x00", "CSBK"))

    def test_time_stamps(self):
        for ms in (0, 59, 61_000, 3_600_000 * 25 + 7):
            self.assertEqual(conv.iso_ms(conv.iso(ms)), ms)


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.t)

    def test_synthetic_text(self):
        rc, c, problems = conv.convert(read("synthetic.capture.txt"), self.t, "text", log=quiet)
        self.assertEqual(rc, 0, problems)
        self.assertEqual((c["refused"], c["crc_bad"], c["other_channels"]), (0, 0, 0))
        self.assertGreater(c["payload_records"], 0)
        with open(os.path.join(self.t, "tscc.jsonl")) as fh:
            first = json.loads(fh.readline())
        self.assertEqual(first, {"k": "b", "dt": "CSBK", "slot": 1, "cc": 5, "d": "99000800c64a8f0000007ced",
                                 "t": "2026-01-01T00:00:00.000", "synthetic": True})
        with open(os.path.join(self.t, "manifest.txt")) as fh:
            man = fh.read()
        self.assertIn("tscc tscc.jsonl 450000000 1", man)
        self.assertIn("payload payload.jsonl 450012500", man)

    def test_lab_authorised(self):
        out = os.path.join(self.t, "lab")
        rc, c, problems = conv.convert(read("lab-authorised.capture.csv"), out, "csv", profile(), add_crc=True, log=quiet)
        self.assertEqual(rc, 0, problems)
        self.assertGreater(c["crc_added"], 0)
        self.assertEqual(c["crc_bad"], 0)
        with open(os.path.join(out, "tscc.jsonl")) as fh:
            first = json.loads(fh.readline())
        self.assertNotIn("synthetic", first)
        self.assertTrue(first["lab"].startswith("STAND-IN"))
        # the same records as the synthetic log once the CRCs are back
        rc2, _, _ = conv.convert(read("synthetic.capture.txt"), os.path.join(self.t, "syn"), "text", log=quiet)
        for f in ("tscc.jsonl", "payload.jsonl"):
            with open(os.path.join(out, f)) as a, open(os.path.join(self.t, "syn", f)) as b:
                strip = lambda l: {k: v for k, v in json.loads(l).items() if k not in ("lab", "synthetic")}
                self.assertEqual([strip(l) for l in a], [strip(l) for l in b])

    def test_lab_without_crc_option(self):
        rc, c, problems = conv.convert(read("lab-authorised.capture.csv"), self.t, "csv", profile(), log=quiet)
        self.assertGreater(c["refused"], 0)
        self.assertTrue(any("--add-crc" in p for p in problems))

    def test_lab_unauthorised_refused(self):
        with self.assertRaises(conv.Refused) as e:
            conv.convert(read("lab-unauthorised.capture.csv"), self.t, "csv", profile(), add_crc=True, log=quiet)
        self.assertIn("authorisation", str(e.exception))

    def test_lab_needs_profile(self):
        with self.assertRaises(conv.Refused):
            conv.convert(read("lab-authorised.capture.csv"), self.t, "csv", None, add_crc=True, log=quiet)

    def test_no_source_refused(self):
        text = "\n".join(l for l in read("synthetic.capture.txt").splitlines() if "source:" not in l)
        with self.assertRaises(conv.Refused):
            conv.convert(text, self.t, "text", log=quiet)

    def test_lab_site_not_in_tracked_tree(self):
        for bad in (os.path.join(ROOT, "tests", "lab-site"), ROOT):
            with self.assertRaises(conv.Refused):
                conv.check_out(bad, "lab")
        conv.check_out(os.path.join(ROOT, "build", "lab-site"), "lab")	# ignored: allowed
        conv.check_out(self.t, "lab")
        conv.check_out(os.path.join(ROOT, "tests", "x"), "synthetic")

    def test_bad_lines_counted(self):
        text = "# source: synthetic\n0.000 450.0 TS1 CC5 CSBK 99000800c64a8f0000007ced\n0.060 450.0 TS3 CC5 CSBK 00\n" \
               "0.120 450.0 TS1 CC5 NOPE\n0.180 450.0 TS1 CC5 CSBK 0011\n"
        rc, c, problems = conv.convert(text, self.t, "text", log=quiet)
        self.assertEqual(rc, 0)
        self.assertEqual((c["read"], c["refused"], c["tscc_records"]), (2, 3, 1))

    def test_voice_lc_records(self):
        text = ("# source: synthetic\n0.000 450.0 TS1 CC5 CSBK 99000800c64a8f0000007ced\n"
                "0.060 450.0 TS1 CC5 VLC 0000008958298adbfbf6b925\n0.120 450.0 TS1 CC5 VOICE 1:0f122e12\n"
                "0.180 450.0 TS1 CC5 VOICE 4:0f122e12\n0.240 450.0 TS1 CC5 TLC 0011\n")
        rc, c, problems = conv.convert(text, self.t, "text", log=quiet)
        self.assertEqual(rc, 0)
        self.assertEqual((c["read"], c["refused"]), (4, 2))     # LCSS 4 (not read) and a short TLC refused
        with open(os.path.join(self.t, "tscc.jsonl")) as fh:
            out = fh.read()
        self.assertIn('"dt": "VLC", "slot": 1, "cc": 5, "d": "0000008958298adbfbf6b925"', out)
        self.assertIn('"dt": "VOICE", "slot": 1, "cc": 5, "lcss": 1, "e": "0f122e12"', out)

    def test_nothing_on_the_tscc(self):
        rc, _, _ = conv.convert("# source: synthetic\n0.000 451.0 TS1 CC5 VOICE\n", self.t, "text", log=quiet)
        self.assertEqual(rc, 4)


class RoundTrip(unittest.TestCase):
    """A whole t3gen site: to CSV, back to a site, the same JSONL; t3sim's verdict the same"""

    @classmethod
    def setUpClass(cls):
        cls.bin = os.path.join(ROOT, "build", "sim")
        r = subprocess.run(["make", "-s", "-C", os.path.join(ROOT, "simulation"), os.path.join(cls.bin, "t3gen"),
                            os.path.join(cls.bin, "t3sim")], capture_output=True, text=True)
        if r.returncode != 0:
            raise unittest.SkipTest("t3gen / t3sim do not build here: " + r.stderr[-200:])

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as t:
            site = os.path.join(t, "site")
            os.makedirs(site)
            subprocess.run([os.path.join(self.bin, "t3gen"), site, "6", "300", "loss=10", "crc=20", "private=20",
                            "absolute=10", "gap=150:12"], check=True, capture_output=True)
            csvp = os.path.join(t, "site.csv")
            conv.site_to_csv(os.path.join(site, "manifest.txt"), csvp)
            out = os.path.join(t, "back")
            with open(csvp) as fh:
                rc, c, problems = conv.convert(fh.read(), out, "csv", log=quiet)
            self.assertEqual(rc, 0, problems)
            self.assertEqual(c["refused"], 0)
            for f in ("tscc.jsonl", "payload.jsonl"):
                with open(os.path.join(site, f)) as a, open(os.path.join(out, f)) as b:
                    self.assertEqual(a.read(), b.read(), f)
            # the call's voice LC over the air (Phase 9): headers, embedded fragments, terminators survive the trip
            with open(os.path.join(out, "payload.jsonl")) as fh:
                pay = fh.read()
            for key in ('"dt": "VLC"', '"dt": "TLC"', '"lcss": 1, "e": "', '"lcss": 3, "e": "', '"lcss": 2, "e": "'):
                self.assertIn(key, pay)
            shutil.copy(os.path.join(site, "calls.tsv"), out)
            runs = [subprocess.run([os.path.join(self.bin, "t3sim"), os.path.join(d, "manifest.txt"), "--min-recall",
                                    "0.98"], capture_output=True, text=True) for d in (site, out)]
            self.assertEqual([r.returncode for r in runs], [0, 0])
            verdict = lambda r: [l for l in r.stdout.splitlines() if l.startswith("t3sim: truth:")]
            self.assertEqual(verdict(runs[0]), verdict(runs[1]))


if __name__ == "__main__":
    unittest.main()
