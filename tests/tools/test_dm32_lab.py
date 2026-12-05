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
        for k in ("DM32_FAKE_LAB_LOG", "DM32_FAKE_LAB_N", "DM32_FAKE_LAB_TX", "DM32_FAKE_LAB_FW", "DM32_FAKE_LAB_TOOL",
                  "DM32_FAKE_LAB_RESET"):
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
        self.assertEqual(doc["missing_sections"], ["freq_diag", "dmr_call"])
        text = json.dumps(doc)
        for secret in ("8c05", "9990001", "451000000", "0x1234"):
            self.assertNotIn(secret, text)
        with open(os.environ["DM32_FAKE_LAB_LOG"]) as f:
            calls = f.read().split("\n")
        for c in filter(None, calls):
            a = c.split()
            self.assertEqual(a[a.index("--port") + 2], "view", c)       # never anything but a read

    def compare(self, case, after_patch=None, before_patch=None):
        b = self.collect("b", 0)
        a = self.collect("a", 1)
        a["samples"][-1]["t"] = b["samples"][-1]["t"] + 60
        if after_patch:
            a["samples"][-1]["keys"].update(after_patch)
        if before_patch:
            b["samples"][-1]["keys"].update(before_patch)
            with open(os.path.join(self.d, "b.json"), "w") as f:
                json.dump(b, f)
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

    def test_diagnostic_availability_is_recorded(self):
        doc = self.collect("cur", 1)
        self.assertEqual(doc["format"], "dm32-lab-collect/2")
        self.assertEqual(doc["diag"]["t3m.diag"], "5")
        self.assertEqual((doc["diag"]["lab_no_rf"], doc["diag"]["can_tx"], doc["diag"]["dmrrx.built"]), ("1", "1", "1"))
        self.assertEqual(doc["availability"]["dmr_rx"], "section")
        self.assertEqual(doc["availability"]["dmr_call"], "absent")
        keys = doc["samples"][-1]["keys"]
        self.assertIn("dmrrx.err_golay", keys)
        self.assertIn("dmrrx.last_cc", keys)                     # a color code, not an address
        # The installed Phase 10.3 image: no t3_mgr, t3_rx_diag or dmr_rx, said so, nothing invented
        os.environ["DM32_FAKE_LAB_FW"] = "p103"
        doc = self.collect("old", 1)
        self.assertEqual(sorted(doc["missing_sections"]), ["dmr_call", "dmr_rx", "freq_diag", "t3_mgr", "t3_rx_diag"])
        self.assertIsNone(doc["diag"]["t3m.diag"])
        self.assertIsNone(doc["diag"]["lab_no_rf"])
        self.assertFalse(any(k.startswith(("t3rx.", "t3m.", "dmrrx.")) for k in doc["samples"][-1]["keys"]))

    def test_frequency_diagnostics_are_kept(self):
        # Profile C (patch 0012, research/29j): the freq_diag section's raw words, counts and verdict are kept
        os.environ["DM32_FAKE_LAB_FW"] = "p1011"
        doc = self.collect("fd", 2)
        self.assertEqual(doc["diag"]["t3m.diag"], "6")
        self.assertEqual(doc["availability"]["freq_diag"], "section")
        keys = doc["samples"][-1]["keys"]
        for k in ("freqdiag.phase_raw", "freqdiag.phase_reread_raw", "freqdiag.phase_center", "freqdiag.reason",
                  "freqdiag.afc_reg", "freqdiag.afc_status_raw", "freqdiag.user_trim_ppb"):
            self.assertIn(k, keys)
        self.assertEqual(keys["freqdiag.phase_clip"], "max")
        self.assertTrue(lab.MONOTONIC.match("freqdiag.samples"))
        self.assertFalse(any("hz" in k for k in keys if k.startswith("freqdiag.")))

    def test_burst_and_pdu_classes_are_kept(self):
        # t3m.diag 7 (patch 0013, research/29k): the engine's PDU classes and the modem's unusable kinds are counts
        os.environ["DM32_FAKE_LAB_FW"] = "p1012"
        doc = self.collect("p7", 2)
        self.assertEqual(doc["diag"]["t3m.diag"], "7")
        keys = doc["samples"][-1]["keys"]
        for k in ("t3rx.pdu_mbc_hdr", "t3rx.pdu_unknown", "t3rx.pdu_rejected", "t3rx.pdu_mbc_done",
                  "t3rx.pdu_mbc_orphan", "dmrrx.usbd", "dmrrx.dt_reserved", "dmrrx.rc"):
            self.assertIn(k, keys)
            self.assertTrue(lab.MONOTONIC.match(k), k)
        self.assertEqual(keys["dmrrx.usbd"], "2")

    def test_upstream_debug_tool_falls_back_to_the_walk(self):
        # A debug tool without the overlay's section names (the pinned upstream one): the keys come from one full
        # "view" walk, the sections are marked "walk", and every call is still a view
        os.environ["DM32_FAKE_LAB_TOOL"] = "upstream"
        doc = self.collect("up", 1)
        for s in ("t3_mgr", "t3_rx_diag", "dmr_rx"):
            self.assertEqual(doc["availability"][s], "walk", s)
        self.assertEqual(doc["availability"]["t3"], "section")
        keys = doc["samples"][-1]["keys"]
        self.assertIn("t3rx.crc_ok", keys)
        self.assertIn("t3m.diag", keys)
        for bad in ("t3.syscode", "t3.own_id", "t3.rx_hz", "t3rx.last_res", "channel_name"):
            self.assertNotIn(bad, keys)                           # the walk brings every section: still filtered
        with open(os.environ["DM32_FAKE_LAB_LOG"]) as f:
            calls = [c.split() for c in f.read().split("\n") if c]
        self.assertTrue(any(c[-2:] == ["view", "--json"] for c in calls))
        for c in calls:
            self.assertEqual(c[c.index("--port") + 2], "view")

    def test_counter_epoch(self):
        # An engine start between the snapshots clears t3/t3rx: the deltas are not judged
        _, res, rep = self.compare("P1", {"t3m.starts": "2"})
        self.assertEqual(res["AC9_counter_epoch"], "INCONCLUSIVE")
        self.assertEqual(res["AC1_strict_crc"], "INCONCLUSIVE")
        self.assertEqual(rep["overall"], "INCONCLUSIVE")
        # A modem counter that went down (RESET_COUNTERS or a reboot)
        _, res, _ = self.compare("P1", {"t3rx.crc_ok": "10", "t3rx.crc_bad": "290"}, {"dmrrx.bursts": "5000"})
        self.assertEqual((res["AC9_counter_epoch"], res["AC1_strict_crc"]), ("INCONCLUSIVE", "INCONCLUSIVE"))
        # ... but a transmission indicator still fails across a reset (it is read, not differenced)
        _, res, _ = self.compare("P1", {"t3m.starts": "2", "t3.sent": "1"})
        self.assertEqual(res["AC7_zero_tx"], "FAIL")
        _, res, _ = self.compare("P1")
        self.assertEqual(res["AC9_counter_epoch"], "PASS")
        self.assertIn("OBS_modem_rx", res)

    def test_image_without_the_no_rf_guard_fails_ac7(self):
        os.environ["DM32_FAKE_LAB_FW"] = "noguard"
        _, res, _ = self.compare("P1")
        self.assertEqual(res["AC7_zero_tx"], "FAIL")

    def analysis(self, **lv):
        rep = {"bursts": {"crc_checked": 332, "crc_ok": 310, "raw_ber_reencode": 0.012562},
               "levels": {"offset_hz": -3911.1, "offset_levels": round(-3911.1 / 648, 4), "deviation_scale": 0.9906,
                          "outer_inner_ratio": 2.993, "mer_db": 15.01}}
        rep["levels"].update(lv.pop("levels", {}))
        rep["bursts"].update(lv.pop("bursts", {}))
        path = os.path.join(self.d, "ref.json")
        with open(path, "w") as f:
            json.dump(rep, f)
        return path

    def test_reference_gate(self):
        # The Phase 10.9 RF reference capture's figures: not a bench to judge the radio with
        code, text = quiet(lab.main, ["--matrix", self.mx, "reference", self.analysis(), "--freq-hz", "446000000",
                                      "--out", self.d])
        self.assertEqual(code, 1, text)
        with open(os.path.join(self.d, "reference-ref.json")) as f:
            r = json.load(f)
        res = {c["id"]: c["result"] for c in r["criteria"]}
        self.assertEqual(r["overall"], "NOT_READY")
        self.assertEqual((res["AC0_crc"], res["AC0_offset"], res["AC0_mer"]), ("FAIL", "FAIL", "FAIL"))
        self.assertEqual((res["AC0_deviation"], res["AC0_linearity"]), ("PASS", "PASS"))
        self.assertEqual(r["suggested_offset_hz"], 3911)
        self.assertIn("relative", " ".join(r["notes"]))
        self.assertIn("-8.77 ppm", text)
        # A clean, centered capture is ready
        code, _ = quiet(lab.main, ["--matrix", self.mx, "reference", self.analysis(
            levels={"offset_hz": 12.0, "offset_levels": 0.0185, "mer_db": 31.0},
            bursts={"crc_ok": 332}), "--out", self.d])
        self.assertEqual(code, 0)
        # Too few bursts: not judged
        code, _ = quiet(lab.main, ["--matrix", self.mx, "reference", self.analysis(
            levels={"offset_hz": 12.0, "offset_levels": 0.0185, "mer_db": 31.0},
            bursts={"crc_checked": 20, "crc_ok": 20}), "--out", self.d])
        self.assertEqual(code, 3)

    def test_reference_on_synthetic_signals(self):
        # End to end on the generator and the analyzer: the bench offset fails AC0, pre-compensated it passes
        an = lab._load("dmr_4fsk_analyze_ref", "dmr-4fsk-analyze.py")
        s = an.synth
        sysc = s.syscode("large", 3, 1, 1)
        for off, want in ((-3911.1, "NOT_READY"), (0.0, "READY")):
            iq, _ = s.modulate(s.symbols(s.stream_bits(40, 1, sysc, "none")), 48000, offset_hz=off)
            iq = s.add_noise(iq, 48000, 35)
            rep, _ = an.analyze("iq", [complex(i, q) for i, q in iq], 48000)
            _, overall, corr = lab.reference(rep, {"reference": {"min_bursts": 60}})
            self.assertEqual(overall, want, (off, rep.get("levels"), rep.get("bursts", {}).get("crc_ok")))
            if off:
                self.assertAlmostEqual(corr, 3911, delta=40)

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
