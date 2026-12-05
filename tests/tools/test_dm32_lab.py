# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-lab.py without a radio: the matrix, signals and offline verify on a small matrix, read-only collection
from a fake rfoundry_debug.py that also serves identity, frequency, payload and residual keys (all must be dropped),
the acceptance criteria on made-up snapshots, and the bench plan's approval gate. Nothing here opens a port.

  python3 -m unittest -v tests.tools.test_dm32_lab
"""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("dm32_lab", os.path.join(ROOT, "tools", "dm32-lab.py"))
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)

FAKE = os.path.join(ROOT, "tests", "windows", "fake", "rfoundry_debug_lab.py")

MINI = {
    "format": "dm32-lab-matrix/1", "title": "test", "criteria": lab.load_matrix()["criteria"],
    "bench_steps": ["step one", "step two"],
    "cases": [
        {"id": "S1", "level": "SIMULATION", "approval": "none", "title": "clean", "expect": "valid",
         "signal": {"kind": "iq", "seconds": 0.36}, "analyze_expect": {"expect": "synth", "min_bursts": 8,
                                                                      "crc_ok_min": 1.0, "ber_max": 0.0}},
        {"id": "S2", "level": "SIMULATION", "approval": "none", "title": "no mask", "expect": "invalid",
         "signal": {"kind": "iq", "fault": "no_mask", "seconds": 0.36},
         "analyze_expect": {"min_bursts": 8, "crc_ok_max": 0.0, "crc_class": "no_mask"}},
        {"id": "S3", "level": "SIMULATION", "approval": "none", "title": "tap clip", "expect": "model",
         "signal": {"kind": "tap", "clip_hz": 1500, "seconds": 0.36},
         "analyze_expect": {"slicer": "fixed", "min_bursts": 8, "slot_type_min": 0.9, "crc_ok_max": 0.1}},
        {"id": "P1", "level": "PHYSICAL", "approval": "bench", "title": "valid", "expect": "valid",
         "signal": {"kind": "iq", "seconds": 0.36}, "bench": ["case step"]},
        {"id": "P2", "level": "PHYSICAL", "approval": "bench", "title": "invalid", "expect": "invalid"},
    ]}


def quiet(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn(*a)
    return code, buf.getvalue()


class Lab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.mx = os.path.join(self.d, "m.json")
        with open(self.mx, "w") as f:
            json.dump(MINI, f)

    def tearDown(self):
        for k in ("DM32_FAKE_LAB_LOG", "DM32_FAKE_LAB_N", "DM32_FAKE_LAB_TX"):
            os.environ.pop(k, None)
        self.tmp.cleanup()

    def test_shipped_matrix(self):
        m = lab.load_matrix()
        ids = [c["id"] for c in m["cases"]]
        self.assertTrue({"S1", "S9", "S10", "P1", "P12"} <= set(ids))
        for c in m["cases"]:
            self.assertIn(c["level"], ("SIMULATION", "HOST", "PHYSICAL"))
            self.assertEqual(c["approval"] == "bench", c["level"] == "PHYSICAL", c["id"])
            if c["level"] == "SIMULATION":
                self.assertIn("analyze_expect", c, c["id"])
        self.assertEqual(quiet(lab.main, ["matrix"])[0], 0)

    def test_signals_and_verify(self):
        out = os.path.join(self.d, "sig")
        self.assertEqual(quiet(lab.main, ["--matrix", self.mx, "signals", "--out", out])[0], 0)
        with open(os.path.join(out, "manifest.json")) as f:
            man = json.load(f)
        self.assertEqual(sorted(e.get("case", "") for e in man["files"]), ["", "P1", "S1", "S2", "S3"])
        code, text = quiet(lab.main, ["--matrix", self.mx, "verify", "--dir", out])
        self.assertEqual(code, 0, text)
        with open(os.path.join(out, "verify.json")) as f:
            v = json.load(f)
        self.assertEqual(v["failed"], 0)
        self.assertEqual(v["passed"], len(lab.synth.corpus()) + 4)
        # a changed file is caught by its SHA-256
        with open(os.path.join(out, "S1.cs16"), "r+b") as f:
            f.seek(1000)
            f.write(b"\x7f\x7f")
        code, text = quiet(lab.main, ["--matrix", self.mx, "verify", "--dir", out])
        self.assertEqual(code, 1)
        self.assertIn("SHA-256", text)

    def collect(self, label, n):
        os.environ["DM32_FAKE_LAB_LOG"] = os.path.join(self.d, "calls.log")
        os.environ["DM32_FAKE_LAB_N"] = str(n)
        code, text = quiet(lab.main, ["collect", "--label", label, "--out", self.d, "--port", "COM9",
                                      "--debug-tool", FAKE, "--every", "0", "--count", "1"])
        self.assertEqual(code, 0, text)
        with open(os.path.join(self.d, label + ".json")) as f:
            return json.load(f)

    def test_collect_is_read_only_and_drops_identity(self):
        doc = self.collect("before", 0)
        keys = doc["samples"][-1]["keys"]
        for bad in ("t3.syscode", "t3.own_id", "t3.call_dst", "t3.rx_hz", "t3.last_tx", "t3rx.last_res",
                    "rssi_dbm", "channel_name"):
            self.assertNotIn(bad, keys)
        self.assertEqual(keys["t3.last_tx_zero"], "1")
        self.assertIn("t3rx.crc_ok", keys)
        self.assertGreaterEqual(doc["dropped_keys"], 7)
        self.assertEqual(doc["missing_sections"], ["dmr_call"])
        text = json.dumps(doc)
        for secret in ("8c05", "9990001", "451000000", "0x1234"):
            self.assertNotIn(secret, text)
        with open(os.environ["DM32_FAKE_LAB_LOG"]) as f:
            calls = f.read().split("\n")
        for c in filter(None, calls):
            a = c.split()
            self.assertEqual(a[a.index("--port") + 2], "view", c)       # never anything but a read

    def compare(self, case, after_patch=None):
        b = self.collect("b", 0)
        a = self.collect("a", 1)
        a["samples"][-1]["t"] = b["samples"][-1]["t"] + 60
        if after_patch:
            a["samples"][-1]["keys"].update(after_patch)
        with open(os.path.join(self.d, "a.json"), "w") as f:
            json.dump(a, f)
        code, text = quiet(lab.main, ["--matrix", self.mx, "compare", os.path.join(self.d, "b.json"),
                                      os.path.join(self.d, "a.json"), "--case", case, "--out", self.d])
        with open(os.path.join(self.d, "compare-%s.json" % case)) as f:
            rep = json.load(f)
        return code, {c["id"]: c["result"] for c in rep["criteria"]}, rep

    def test_valid_case_passes(self):
        code, res, rep = self.compare("P1")
        self.assertEqual(res["AC1_strict_crc"], "PASS")
        self.assertEqual(res["AC2_hw_sw_agree"], "PASS")
        self.assertEqual(res["AC3_hunt_camped"], "PASS")
        self.assertEqual(res["AC4_decode"], "PASS")
        self.assertEqual(res["AC6_memory"], "PASS")
        self.assertEqual(res["AC7_zero_tx"], "PASS")
        self.assertEqual(res["AC5_queues"], "INCONCLUSIVE")              # no overflow counter was readable
        self.assertEqual((code, rep["overall"]), (3, "INCONCLUSIVE"))

    def test_failures(self):
        _, res, _ = self.compare("P1", {"t3rx.crc_ok": "10", "t3rx.crc_bad": "290", "t3.state": "hunt"})
        self.assertEqual((res["AC1_strict_crc"], res["AC3_hunt_camped"]), ("FAIL", "FAIL"))
        _, res, _ = self.compare("P1", {"t3.sent": "1"})
        self.assertEqual(res["AC7_zero_tx"], "FAIL")
        _, res, _ = self.compare("P1", {"t3.last_tx_zero": "0"})
        self.assertEqual(res["AC7_zero_tx"], "FAIL")
        _, res, _ = self.compare("P1", {"t3rx.chip_ok_crc_bad": "30"})
        self.assertEqual(res["AC2_hw_sw_agree"], "FAIL")
        _, res, _ = self.compare("P1", {"tasks.heap_free": "8000"})
        self.assertEqual(res["AC6_memory"], "FAIL")

    def test_invalid_case(self):
        _, res, _ = self.compare("P2", {"t3rx.crc_ok": "0", "t3rx.crc_bad": "300", "t3.csbk": "0", "t3.state": "hunt"})
        self.assertEqual((res["AC8_rejection"], res["AC3_no_camp"]), ("PASS", "PASS"))
        _, res, _ = self.compare("P2", {"t3rx.crc_ok": "3", "t3rx.crc_bad": "297", "t3.csbk": "3"})
        self.assertEqual(res["AC8_rejection"], "FAIL")

    def test_old_firmware_is_inconclusive(self):
        b = self.collect("b", 0)
        a = self.collect("a", 1)
        for doc in (a, b):
            doc["samples"][-1]["keys"] = {k: v for k, v in doc["samples"][-1]["keys"].items()
                                          if not k.startswith("t3rx.")}
        res = dict((r[0], r[1]) for r in lab.evaluate(b["samples"][-1]["keys"], a["samples"][-1]["keys"], 60,
                                                         {"expect": "valid"}, MINI["criteria"]))
        # AC1 from the engine's own counts (the installed Phase 10.3 image has no t3rx section); AC2 needs 0009+
        self.assertEqual((res["AC1_strict_crc"], res["AC2_hw_sw_agree"]), ("PASS", "INCONCLUSIVE"))
        for doc in (a, b):
            for k in ("t3.csbk", "t3.crc_bad"):
                doc["samples"][-1]["keys"].pop(k)
        res = dict((r[0], r[1]) for r in lab.evaluate(b["samples"][-1]["keys"], a["samples"][-1]["keys"], 60,
                                                         {"expect": "valid"}, MINI["criteria"]))
        self.assertEqual(res["AC1_strict_crc"], "INCONCLUSIVE")

    def test_observation(self):
        b = self.collect("b", 0)
        a = self.collect("a", 1)
        a["samples"][-1]["keys"].update({"t3rx.crc_ok": "150", "t3rx.crc_bad": "150"})
        rows = lab.evaluate(b["samples"][-1]["keys"], a["samples"][-1]["keys"], 60, {"expect": "observe"},
                            MINI["criteria"])
        obs = [r for r in rows if r[0] == "OBS_crc_fraction"]
        self.assertEqual(obs[0][1], "INFO")
        self.assertIn("(0.5000)", obs[0][2])
        self.assertNotIn("AC1_strict_crc", [r[0] for r in rows])

    def test_report(self):
        self.compare("P1")
        code, _ = quiet(lab.main, ["report", self.d])
        self.assertEqual(code, 0)
        with open(os.path.join(self.d, "lab-report.json")) as f:
            self.assertEqual(json.load(f)["cases"], {"P1": "INCONCLUSIVE"})

    def test_bench_plan_needs_an_approval_and_runs_nothing(self):
        ap = os.path.join(self.d, "approval.json")
        good = {"approved_by": "bench owner", "date": datetime.date.today().isoformat(), "bench_id": "LAB-1",
                "lab_frequency_hz": 451000000, "frequency_authority": "test", "attenuation_db_at_dm32": 70,
                "isolated": True, "dm32_antenna_port_into_power_attenuator": True, "dm32_firmware_sha256": "ab" * 32,
                "cases": ["P1"]}
        old = (datetime.date.today() - datetime.timedelta(days=15)).isoformat()
        bads = ({}, dict(good, isolated=False), dict(good, attenuation_db_at_dm32=40), dict(good, cases=[]),
                dict(good, approved_by=" "), dict(good, date=old), dict(good, date="05/12/2026"),
                dict(good, lab_frequency_hz=0), dict(good, lab_frequency_hz=900000000),
                dict(good, dm32_firmware_sha256="x"), dict(good, dm32_antenna_port_into_power_attenuator="yes"))
        bads += (os.path.join(ROOT, "hardware", "lab-kit", "approval.template.json"),)   # refused as shipped
        real_run = lab.subprocess.run
        lab.subprocess.run = None                 # any attempt to run something fails the test
        try:
            for bad in bads:
                path = bad if isinstance(bad, str) else ap
                if not isinstance(bad, str):
                    with open(ap, "w") as f:
                        json.dump(bad, f)
                code, text = quiet(lab.main, ["--matrix", self.mx, "bench-plan", "--case", "P1", "--approval", path])
                self.assertEqual(code, 2, bad)
                self.assertIn("REFUSED", text)
            with open(ap, "w") as f:
                json.dump(good, f)
            code, text = quiet(lab.main, ["--matrix", self.mx, "bench-plan", "--case", "P1", "--approval", ap])
            self.assertEqual(code, 0)
            self.assertIn("step one", text)
            self.assertIn("case step", text)
            self.assertIn("runs and keys nothing", text)
        finally:
            lab.subprocess.run = real_run

    def test_committed_corpus_is_the_generators(self):
        # hardware/lab-kit/corpus/corpus.jsonl is what dmr-tscc-synth.py makes: a change to either shows here
        with open(os.path.join(ROOT, "hardware", "lab-kit", "corpus", "corpus.jsonl")) as f:
            committed = [json.loads(line) for line in f]
        self.assertEqual(committed, lab.synth.corpus())
        self.assertEqual(len(committed), 27)
        for c in committed:
            self.assertIn(c["expect"], ("accept", "accept_unknown", "accept_vendor", "accept_other_cc",
                                        "accept_data_header", "reject", "reject_slot_type"))

    def test_lab_profiles_are_listen_only(self):
        prof = os.path.join(ROOT, "hardware", "lab-kit", "profiles")
        names = sorted(os.listdir(prof))
        self.assertEqual(names, ["lab-multi-site.json", "lab-single-site.json"])
        for n in names:
            with open(os.path.join(prof, n)) as f:
                p = json.load(f)
            self.assertEqual((p["format"], p["own_id"], p["model"], p["net"], p["cc"]),
                             ("dm32-t3-profile/1", 0, "large", 3, 1), n)
            self.assertIn("SYNTHETIC", p["comment"])
            self.assertTrue(all(ch["tx_mhz"] == "unknown" for ch in p["channels"]), n)

    def test_no_firmware_or_write_path_in_the_kit(self):
        kit = os.path.join(ROOT, "hardware", "lab-kit")
        for dirpath, _, files in os.walk(kit):
            for name in files:
                self.assertFalse(name.lower().endswith((".bin", ".elf", ".hex", ".img", ".zip", ".cs16", ".s16",
                                                        ".cu8", ".cf32", ".wav")), name)
        with open(os.path.join(kit, "Invoke-Dm32Lab.ps1")) as f:
            ps = f.read()
        for word in ("serial_loader", "stubtool", "Install-", "Restore-", "--write", "ptt"):
            self.assertNotIn(word, ps)
        with open(os.path.join(ROOT, "tools", "dm32-lab.py")) as f:
            src = f.read()
        for word in ("serial_loader", "stubtool", "--write", "flash_write", "air tx", "\"ptt\""):
            self.assertNotIn(word, src)


if __name__ == "__main__":
    unittest.main()
