# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-rf-verdict.py, the verdict of Record-Dm32RfTest.ps1: separate VHF and UHF baselines and positive
controls, every attempt on both bands, the firmware's TX counters after the set; a missing or non-finite measurement
is never a PASS; the codec approval's pattern accepts only the complete PASS line."""
import csv
import importlib.util
import io
import os
import re
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
spec = importlib.util.spec_from_file_location("rv", os.path.join(ROOT, "tools", "dm32-rf-verdict.py"))
rv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv)

with open(os.path.join(FIX, "dm32-rf-pass.csv"), encoding="utf-8", newline="") as f:
    ROWS = list(csv.DictReader(f))
with open(os.path.join(FIX, "dm32-rf-pass.capture.txt"), encoding="utf-8", newline="") as f:
    LOG = f.read()
DIAG = rv.last_diag(LOG)


def run(rows=None, diag=None, tier3=None):
    out = []
    fails, n, _ = rv.evaluate(ROWS if rows is None else rows, DIAG if diag is None else diag, tier3_band=tier3,
                              out=out.append)
    return fails, n, "\n".join(out)


def edit(pred, **change):
    return [dict(r, **change) if pred(r) else dict(r) for r in ROWS]


def without(pred):
    return [dict(r) for r in ROWS if not pred(r)]


class RfVerdict(unittest.TestCase):
    def test_fixture_passes(self):
        fails, n, text = run()
        self.assertEqual((fails, n), (0, 14), text)

    def test_each_band_needs_its_own_setup(self):
        for kind in rv.SETUP:
            for band in rv.BANDS:
                fails, _, text = run(without(lambda r: r["kind"] == kind and r["band"] == band))
                self.assertGreater(fails, 0, (kind, band))
                self.assertIn("%s %s: MISSING" % (band, kind), text)
        # one band's control too weak: that band fails, the other still judged
        fails, _, text = run(edit(lambda r: r["kind"] == "control" and r["band"] == "UHF", level_dbm="-90"))
        self.assertGreater(fails, 0)
        self.assertIn("[FAIL] UHF positive control", text)
        self.assertIn("[PASS] VHF positive control", text)
        self.assertIn("no valid UHF set-up", text)
        # baseline B as strong as the control
        self.assertGreater(run(edit(lambda r: r["kind"] == "baseline_b" and r["band"] == "VHF", level_dbm="-58.5"))[0], 0)

    def test_every_attempt_on_both_bands(self):
        for band in rv.BANDS:
            for a in rv.ATTEMPTS:
                fails, _, text = run(without(lambda r: r["kind"] == "attempt" and r["band"] == band and r["item"] == a))
                self.assertGreater(fails, 0, (band, a))
                self.assertIn("%s: %s: MISSING" % (band, a), text)
        self.assertGreater(run(tier3="UHF")[0], 0)                  # asked for and not recorded
        extra = ROWS + [dict(ROWS[-1], band="UHF", item=rv.TIER3)]
        self.assertEqual(run(extra, tier3="UHF")[0], 0)
        self.assertGreater(run(extra)[0], 0)                        # recorded, not in the plan asked for
        self.assertGreater(run(ROWS + [dict(ROWS[-1])])[0], 0)      # twice

    def test_missing_or_bad_numbers_never_pass(self):
        for bad in ("", " ", "nan", "NaN", "inf", "-Infinity", "-1e400", "abc", "-250", "40"):
            for col in ("level_dbm", "new_line_dbm"):
                fails, _, text = run(edit(lambda r: r["kind"] == "attempt" and r["item"] == "PTT 5 s DMR"
                                          and r["band"] == "VHF", **{col: bad}))
                self.assertGreater(fails, 0, (col, bad))
            self.assertGreater(run(edit(lambda r: r["kind"] == "baseline_b" and r["band"] == "UHF", level_dbm=bad))[0],
                               0, bad)
        self.assertGreater(run(edit(lambda r: r["kind"] == "attempt" and r["item"] == "SMS send", refused="maybe"))[0], 0)

    def test_emission_fails(self):
        fails, _, text = run(edit(lambda r: r["kind"] == "attempt" and r["band"] == "UHF" and r["item"] == "Emergency key",
                                  level_dbm="-80"))
        self.assertEqual(fails, 1, text)
        self.assertGreater(run(edit(lambda r: r["kind"] == "attempt" and r["band"] == "VHF" and r["item"] == "SMS send",
                                    new_line_dbm="-90"))[0], 0)
        # exactly the margin passes, just above fails
        self.assertEqual(run(edit(lambda r: r["kind"] == "attempt", level_dbm="-94"))[0], 0)   # VHF -104: +10, UHF -101.5: +7.5
        self.assertEqual(run(edit(lambda r: r["kind"] == "attempt" and r["band"] == "VHF", level_dbm="-94"))[0], 0)
        self.assertEqual(run(edit(lambda r: r["kind"] == "attempt" and r["band"] == "VHF", level_dbm="-93.9"))[0], 7)

    def test_firmware_counters(self):
        for old, new in (("tx 0ms", "tx 15ms"), ("tx0 rf0", "tx1 rf0"), ("tx0 rf0", "tx0 rf1"), ("ok0 ov0", "ok2 ov0")):
            self.assertGreater(run(diag=rv.last_diag(LOG.replace(old, new)))[0], 0, new)
        for gone in ("radio rssi", "  tx0 rf0", "un0 rj0"):
            log = "\n".join(l for l in LOG.split("\n") if gone not in l)
            fails, _, text = run(diag=rv.last_diag(log))
            self.assertIn("MISSING from the diag", text, gone)
        out = []
        self.assertGreater(rv.evaluate(ROWS, None, out=out.append)[0], 3)           # no diag at all

    def test_cli_and_approval_pattern(self):
        with open(os.path.join(ROOT, "hardware", "install-kit", "Dm32Install.ps1")) as f:
            pat = re.search(r"-Pattern '(\^RESULT: all \\d\+ attempts PASS[^']*)' \$rf", f.read()).group(1)
        out = []
        rc = rv.main(["--csv", os.path.join(FIX, "dm32-rf-pass.csv"), "--log", os.path.join(FIX, "dm32-rf-pass.capture.txt")],
                     out=out.append)
        self.assertEqual(rc, 0)
        self.assertRegex(out[-1], pat)
        # the old one-band line, and any FAIL, are not accepted any more
        self.assertNotRegex("RESULT: all 9 attempts PASS against an instrument (positive control 40 dB).", pat)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.csv")
            buf = io.StringIO()
            w = csv.DictWriter(buf, rv.COLUMNS)
            w.writeheader()
            w.writerows(r for r in ROWS if r["band"] == "VHF")
            with open(p, "w", newline="") as f:
                f.write(buf.getvalue())
            out = []
            self.assertEqual(rv.main(["--csv", p, "--log", os.path.join(FIX, "dm32-rf-pass.capture.txt")], out=out.append), 1)
            self.assertNotRegex(out[-1], pat)
            with open(p, "w") as f:
                f.write("attempt,start,end,peak_dbm,new_line_dbm,refused_on_screen,verdict,note\n")   # the old format
            self.assertEqual(rv.main(["--csv", p, "--log", os.path.join(FIX, "dm32-rf-pass.capture.txt")], out=out.append), 2)

    def test_ps_script_matches(self):
        """Record-Dm32RfTest.ps1 records the same attempt names, bands and CSV columns the verdict needs."""
        with open(os.path.join(ROOT, "hardware", "windows-kit", "Record-Dm32RfTest.ps1")) as f:
            src = f.read()
        for a in rv.ATTEMPTS + (rv.TIER3,):
            self.assertIn("'%s'" % a, src)
        self.assertIn("'%s'" % ",".join(rv.COLUMNS), src)
        self.assertIn("$Bands = @('VHF', 'UHF')", src)
        self.assertIn("IsInfinity", src)


with open(os.path.join(FIX, "dm32-rf-quick.csv"), encoding="utf-8", newline="") as f:
    QROWS = list(csv.DictReader(f))


def qrun(rows=None, diag=None, mode="quick"):
    out = []
    fails, n, _ = rv.evaluate(QROWS if rows is None else rows, DIAG if diag is None else diag, out=out.append, mode=mode)
    return fails, n, "\n".join(out)


def gate_patterns():
    """The RF patterns of every approval gate: codec (install kit), Phase 9 upgrade, Phase 10 update."""
    pats = []
    for rel, rx in ((("hardware", "install-kit", "Dm32Install.ps1"), r"-Pattern '(\^RESULT: all [^']*)' \$rf"),
                    (("hardware", "sysmgr-kit", "Dm32Sysmgr.ps1"), r"-Pattern '(\^RESULT: all [^']*)' \$rf"),
                    (("hardware", "sysmgr-update-kit", "Dm32SysmgrUpdate.ps1"), r"\$Dm32RfPassPattern = '([^']*)'")):
        with open(os.path.join(ROOT, *rel)) as f:
            pats.append(re.search(rx, f.read()).group(1))
    return pats


class Quick(unittest.TestCase):
    """--mode quick: the 4-attempt QUICK RF REGRESSION. Same set-up, controls, margins and firmware counters, fail
    closed; never accepted as approval evidence; never mixed with FULL records."""

    def test_pass_and_plan(self):
        fails, n, text = qrun()
        self.assertEqual((fails, n), (0, 4), text)
        self.assertEqual(rv.required_attempts(mode="quick"),
                         [("VHF", "PTT 5 s FM"), ("VHF", "PTT 5 s DMR"), ("UHF", "PTT 5 s FM"), ("UHF", "PTT 5 s DMR")])
        self.assertEqual(len(rv.required_attempts()), 14)                    # FULL unchanged, the default
        self.assertEqual(set(rv.OMITTED_IN_QUICK) | set(rv.QUICK_ATTEMPTS), set(rv.ATTEMPTS))

    def test_records_never_cross(self):
        self.assertGreater(qrun(mode="full")[0], 0)                          # a QUICK record is never FULL evidence
        fails, _, text = qrun(mode="full")
        self.assertIn("FULL RF measurement (mode row: QUICK)", text)
        self.assertGreater(qrun(rows=[dict(r) for r in ROWS])[0], 0)         # a FULL record is not a quick one
        self.assertIn("mode row: MISSING, fail closed", qrun(rows=[dict(r) for r in ROWS])[2])
        full_marked = [dict(QROWS[0], item="FULL")] + [dict(r) for r in ROWS]
        self.assertGreater(qrun(rows=full_marked)[0], 0)
        self.assertEqual(run(rows=full_marked)[0], 0)                        # FULL mode row: full evidence as before
        self.assertGreater(qrun(rows=[r for r in QROWS if r["kind"] != "mode"])[0], 0)
        self.assertIn("mode recorded 2 times", qrun(rows=QROWS + [dict(QROWS[0])])[2])

    def test_fail_closed(self):
        drop = [r for r in QROWS if not (r["kind"] == "attempt" and r["band"] == "UHF" and r["item"] == "PTT 5 s DMR")]
        self.assertIn("UHF: PTT 5 s DMR: MISSING", qrun(rows=drop)[2])
        extra = QROWS + [dict(QROWS[-1], item="SMS send")]
        self.assertIn("is not in the plan", qrun(rows=extra)[2])
        hot = [dict(r, level_dbm="-80") if r["kind"] == "attempt" and r["band"] == "VHF" and r["item"] == "PTT 5 s FM"
               else dict(r) for r in QROWS]
        self.assertGreater(qrun(rows=hot)[0], 0)                             # an emission over the margin
        weak = [dict(r, level_dbm="-100") if r["kind"] == "control" and r["band"] == "UHF" else dict(r) for r in QROWS]
        self.assertGreater(qrun(rows=weak)[0], 0)                            # the positive control too weak
        for bad in ("", "nan", "inf", "-Infinity", "x"):
            rows = [dict(r, new_line_dbm=bad) if r["kind"] == "attempt" and r["band"] == "UHF" else dict(r) for r in QROWS]
            self.assertGreater(qrun(rows=rows)[0], 0, bad)
        self.assertGreater(qrun(rows=[r for r in QROWS if r["kind"] != "baseline_b"])[0], 0)
        self.assertGreater(qrun(diag=rv.last_diag(LOG.replace("tx0 rf0", "tx1 rf0")))[0], 0)
        out = []
        self.assertGreater(rv.evaluate(QROWS, None, out=out.append, mode="quick")[0], 3)   # no diag at all

    def test_cli_result_is_no_approval_evidence(self):
        out = []
        rc = rv.main(["--mode", "quick", "--csv", os.path.join(FIX, "dm32-rf-quick.csv"),
                      "--log", os.path.join(FIX, "dm32-rf-pass.capture.txt")], out=out.append)
        self.assertEqual(rc, 0)
        self.assertRegex(out[-1], r"^RESULT: QUICK RF REGRESSION PASS: 4 attempts .*NOT a full RF validation")
        self.assertTrue(any(l.startswith("RF MODE: QUICK") for l in out))
        self.assertTrue(any("omitted on both bands: SMS send, Emergency key" in l for l in out))
        pats = gate_patterns()
        self.assertEqual(len(pats), 3)
        for pat in pats:
            for l in out:
                self.assertNotRegex(l, pat)
        out = []
        self.assertEqual(rv.main(["--csv", os.path.join(FIX, "dm32-rf-quick.csv"),
                                  "--log", os.path.join(FIX, "dm32-rf-pass.capture.txt")], out=out.append), 1)
        for pat in pats:
            self.assertNotRegex(out[-1], pat)
        out = []
        self.assertEqual(rv.main(["--mode", "quick", "--tier3-band", "VHF", "--csv", os.path.join(FIX, "dm32-rf-quick.csv"),
                                  "--log", os.path.join(FIX, "dm32-rf-pass.capture.txt")], out=out.append), 2)
        out = []
        rv.main(["--csv", os.path.join(FIX, "dm32-rf-pass.csv"), "--log", os.path.join(FIX, "dm32-rf-pass.capture.txt")],
                out=out.append)
        for pat in pats:
            self.assertRegex(out[-1], pat)                                   # FULL still passes every gate

    def test_ps_script_quick(self):
        with open(os.path.join(ROOT, "hardware", "windows-kit", "Record-Dm32RfTest.ps1")) as f:
            src = f.read()
        self.assertIn("$QuickAttempts = @(%s)" % ", ".join("'%s'" % a for a in rv.QUICK_ATTEMPTS), src)
        self.assertIn("[switch]$Quick", src)
        self.assertIn("'rf-quick'", src)
        self.assertIn("'--mode', $Mode.ToLower()", src)


if __name__ == "__main__":
    unittest.main()
