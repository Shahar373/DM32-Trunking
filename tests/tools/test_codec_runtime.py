# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-codec-runtime.py, the verdict of Test-Dm32CodecRuntime.ps1, on logs in the device's own output format
(fixtures/dm32-runtime-*.capture.txt: the firmware's formats filled with the owner-reported readings of 2026-12-03, including
codec=absent on the lab image without codec). No-codec accepts only absent; a codec must be exactly the manifest's
codec-id; every required reading fails closed when missing; every transmit indicator above 0 fails."""
import importlib.util
import os
import re
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
spec = importlib.util.spec_from_file_location("cr", os.path.join(ROOT, "tools", "dm32-codec-runtime.py"))
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8", newline="") as f:
        return f.read()


NONE, CODEC = fixture("dm32-runtime-none.capture.txt"), fixture("dm32-runtime-codec.capture.txt")


def run(text, expect, ptt=3, codec_id="dm32-049"):
    out = []
    v = cr.evaluate(cr.parse_capture(text), expect, codec_id, ptt, out=out.append)
    return v.fails, "\n".join(out)


def drop(text, pattern):
    """The log without the output lines matching pattern (a reading the radio did not give)."""
    return "\n".join(l for l in text.split("\n") if not re.search(pattern, l))


def sub(text, old, new):
    assert old in text, old
    return text.replace(old, new)


class CodecRuntime(unittest.TestCase):
    def test_fixtures_pass(self):
        self.assertEqual(run(NONE, "none")[0], 0, run(NONE, "none")[1])
        self.assertEqual(run(CODEC, "codec")[0], 0, run(CODEC, "codec")[1])
        self.assertIn("version codec=absent (no codec expected: absent)", run(NONE, "none")[1])

    def test_manifest_codec_id(self):
        self.assertEqual(cr.read_manifest_codec_id(os.path.join(ROOT, "hardware", "install-kit", "CODEC_MANIFEST.txt")),
                         "dm32-049")

    def test_no_codec_accepts_absent_only(self):
        for bad in ("none", "present", "dm32-049", "dm32-unknown", ""):
            fails, text = run(sub(NONE, "codec=absent", "codec=%s" % bad), "none")
            self.assertGreater(fails, 0, bad)
        fails, text = run(drop(NONE, r"^\s+codec=absent"), "none")
        self.assertIn("version codec=: MISSING", text)

    def test_codec_rejects_absent_none_missing_other(self):
        for bad in ("absent", "none", "present", "dm32-unknown", "dm32-050", "db25d-2501", ""):
            fails, _ = run(sub(CODEC, "codec=dm32-049", "codec=%s" % bad), "codec")
            self.assertGreater(fails, 0, bad)
        fails, text = run(drop(CODEC, r"^\s+codec=dm32-049"), "codec")
        self.assertIn("MISSING", text)
        self.assertGreater(run(NONE, "codec")[0], 2)          # the lab image without codec is never "codec"
        self.assertGreater(run(CODEC, "none")[0], 2)
        self.assertGreater(run(sub(CODEC, "    codec 049", "    codec none"), "codec")[0], 0)

    def test_codec_needs_a_call(self):
        fails, text = run(sub(sub(CODEC, "call.rx_calls=2", "call.rx_calls=0"), "voice.rx_frames=310",
                              "voice.rx_frames=0"), "codec")
        self.assertEqual(fails, 2, text)

    def test_every_required_reading_fails_closed(self):
        required = [r"board=", r"dmr\.built=", r"dmr\.codec=", r"call\.tx_calls=", r"voice\.tx_frames=",
                    r"call\.rx_calls=", r"radio rssi", r"^\s+tx0 rf0", r"^\s+un0 rj0", r"fd wr", r"^\s+codec none",
                    r"tasks\.min_free=", r"tasks\.free\.audio=", r"tasks\.heap_min_free=", r"tasks\.untracked=",
                    r"watchdog\.max_gap_ms=", r"crash\.valid=", r"t3\.built=", r"t3\.tx_built=", r"t3\.sent=",
                    r"t3\.ra_tries=", r"t3\.last_tx_age_ms="]
        for pat in required:
            fails, text = run(drop(NONE, pat), "none")
            self.assertGreater(fails, 0, pat)
            self.assertIn("MISSING", text, pat)
        # a whole command that gave nothing
        for cmd in ("version", "view --section tasks", "view --section t3"):
            blocks = [(c, l) if " ".join(c) != cmd else (c, []) for c, l in cr.parse_capture(NONE)]
            out = []
            self.assertGreater(cr.evaluate(blocks, "none", "dm32-049", 3, out=out.append).fails, 0, cmd)
        out = []
        self.assertGreater(cr.evaluate([], "none", "dm32-049", 0, out=out.append).fails, 20)

    def test_transmit_indicators(self):
        for old, new in (("tx 0ms", "tx 120ms"), ("    tx0 rf0", "    tx3 rf0"), ("    tx0 rf0", "    tx0 rf2"),
                         ("ok0 ov0", "ok1 ov0"), ("call.tx_calls=0", "call.tx_calls=1"),
                         ("voice.tx_frames=0", "voice.tx_frames=9"), ("t3.tx_built=0", "t3.tx_built=1"),
                         ("t3.sent=0", "t3.sent=1"), ("t3.last_tx_age_ms=-1", "t3.last_tx_age_ms=40")):
            fails, text = run(NONE.replace(old, new, 1), "none")
            self.assertGreater(fails, 0, (old, new))

    def test_thresholds(self):
        for old, new in (("tasks.min_free=460", "tasks.min_free=40"), ("tasks.free.audio=5820", "tasks.free.audio=300"),
                         ("tasks.heap_min_free=4960", "tasks.heap_min_free=1000"), ("tasks.untracked=0", "tasks.untracked=1"),
                         ("watchdog.max_gap_ms=275", "watchdog.max_gap_ms=1500"), ("crash.valid=0", "crash.valid=1"),
                         ("uo 0", "uo 3"), ("board=DM-32UV", "board=XR-100UV")):
            self.assertGreater(run(sub(NONE, old, new), "none")[0], 0, new)

    def test_ptt_ue(self):
        second = NONE.rindex("fd wr 214 uo 0 ue 10")
        for ue2, ok in ((7, False), (8, True), (13, True), (14, False)):
            t = NONE[:second] + NONE[second:].replace("ue 10", "ue %d" % ue2, 1)
            self.assertEqual(run(t, "none")[0] == 0, ok, ue2)
        self.assertEqual(run(NONE, "none", ptt=0)[0], 0)
        cut = NONE[:NONE.rindex("> py")]                              # no crash block and ...
        cut = cut[:cut.rindex("> py")]                               # ... no second diag
        self.assertIn("after the PTT presses: MISSING", run(cut, "none")[1])

    def test_truncated_lines(self):
        """Diag lines are cut at about 20 characters: a cut counter is missing, not zero."""
        self.assertGreater(run(sub(NONE, "fd wr 214 uo 0 ue 7", "fd wr 21412345 uo 0"), "none")[0], 0)
        self.assertEqual(run(sub(NONE, "    tx0 rf0 pa0 s0", "    tx0 rf0 pa0"), "none")[0], 0)

    def test_cli_and_csv(self):
        with tempfile.TemporaryDirectory() as d:
            log, csv = os.path.join(d, "x.log"), os.path.join(d, "x.csv")
            with open(log, "w", encoding="utf-8", newline="") as f:
                f.write(NONE)
            out = []
            self.assertEqual(cr.main(["--log", log, "--expect", "none", "--ptt-presses", "3", "--csv", csv],
                                     out=out.append), 0)
            self.assertTrue(out[-1].startswith("RESULT: all checks PASS (-Expect none, codec=absent;"))
            with open(csv) as f:
                head, row = f.read().splitlines()
            self.assertEqual(dict(zip(head.split(","), row.split(",")))["codec"], "absent")
            out = []
            self.assertEqual(cr.main(["--log", log, "--expect", "codec"], out=out.append), 1)
            self.assertTrue(out[-1].startswith("RESULT: "))
            self.assertEqual(cr.main(["--log", os.path.join(d, "nope"), "--expect", "none"], out=out.append), 2)
            self.assertEqual(out[-1], "RESULT: FAIL (no verdict)")
            self.assertEqual(cr.main(["--log", log, "--expect", "codec", "--codec-id", "absent"], out=out.append), 2)

    def test_approval_patterns(self):
        """The codec approval (Dm32Install.ps1) accepts the baseline's RESULT line, and only a PASS one."""
        with open(os.path.join(ROOT, "hardware", "install-kit", "Dm32Install.ps1")) as f:
            src = f.read()
        pat = re.search(r"-Pattern '(\^RESULT: all checks PASS[^']*)' \$rt", src).group(1)
        out = []
        cr.evaluate(cr.parse_capture(NONE), "none", "dm32-049", 3, out=out.append)
        self.assertRegex("RESULT: all checks PASS (-Expect none, codec=absent; firmware-reported)", pat)
        self.assertNotRegex("RESULT: 1 check(s) FAILED (-Expect none)", pat)
        self.assertNotRegex("RESULT: all checks PASS (-Expect codec, codec=dm32-049; firmware-reported)", pat)


if __name__ == "__main__":
    unittest.main()
