# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Tests of tools/verify-dm32-backup.py on synthetic files (no real dump, codec or calibration is used or needed).

The codec-window check compares a SHA-256 of real stock code, which these tests can't contain, so each test that
needs a known build points that build's window entry at the hash of synthetic bytes it writes there.

  python3 -m unittest discover -s tests/tools -v      (make test-tools)
"""
import contextlib
import importlib.util
import io
import os
import shutil
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("verify", os.path.join(ROOT, "tools", "verify-dm32-backup.py"))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

ORIG_WINDOWS = list(v.CODE_WINDOWS)


def progmem(profile="nrf049", fill=0x5A):
    """A 1 MB program flash whose codec window, for `profile`, holds synthetic bytes; the entry's hash is set to them."""
    p = bytearray(b"\x11" * v.PROGMEM_SIZE)
    v.CODE_WINDOWS[:] = ORIG_WINDOWS
    if profile is None:
        return bytes(p)
    i = next(k for k, w in enumerate(v.CODE_WINDOWS) if w[0] == profile)
    prof, name, addr, n, _ = v.CODE_WINDOWS[i]
    off = addr - 0x03000000
    win = bytes((fill + j) & 0xFF for j in range(n))
    p[off:off + n] = win
    v.CODE_WINDOWS[i] = (prof, name, addr, n, v.sha(win))
    return bytes(p)


def dataflash(cal_pages=(0x5000,), header=v.CAL_HEADER):
    d = bytearray(b"\xff" * v.DATA_SIZE)
    d[0x1000:0x1010] = b"codeplug-ish...."
    for a in cal_pages:
        d[a:a + 8] = header
        d[a + 8:a + 64] = bytes(range(56))
        d[a + v.PAGE - 1] = v.CAL_ID
    return bytes(d)


class VerifyBackup(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="verify-dm32-")	# outside any Git tree
        v.CODE_WINDOWS[:] = ORIG_WINDOWS

    def tearDown(self):
        shutil.rmtree(self.dir)
        v.CODE_WINDOWS[:] = ORIG_WINDOWS

    def put(self, name, data):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = v.main(list(args))
        return code, out.getvalue()

    def backup(self, prof="nrf049", cal=(0x5000,)):
        p = progmem(prof)
        d = dataflash(cal)
        return (self.put("read1/progmem.bin", p), self.put("read1/q128.bin", d), self.put("read2/progmem.bin", p),
                self.put("read2/q128.bin", d))

    def test_good_backup_passes_and_sums_include_cal_page(self):
        p1, q1, p2, q2 = self.backup()
        cal = os.path.join(self.dir, "cal_page.bin")
        sums = os.path.join(self.dir, "SHA256SUMS.txt")
        code, out = self.run_main("--progmem", p1, "--q128", q1, "--second-progmem", p2, "--second-q128", q2,
                                  "--cal-out", cal, "--sums", sums)
        self.assertEqual(code, 0, out)
        self.assertIn("[PASS] codec window identifies DM32.NRF.01.049", out)
        self.assertIn("[PASS] exactly one calibration page, at 0x005000", out)
        self.assertTrue(os.path.exists(cal))
        with open(sums) as f:
            lines = f.read().splitlines()
        names = [ln.split("  ", 1)[1] for ln in lines]
        self.assertEqual(names, ["read1/progmem.bin", "read1/q128.bin", "read2/progmem.bin", "read2/q128.bin",
                                 "cal_page.bin"])
        self.assertEqual(lines[-1].split()[0], v.sha(v.read(cal)))

    def test_fanti_window_counts_as_nrf049(self):
        p = progmem("nrf049")
        v.CODE_WINDOWS[1] = v.CODE_WINDOWS[0][:2] + (v.CODE_WINDOWS[1][2],) + v.CODE_WINDOWS[0][3:]
        self.assertEqual(v.identify_build(p)[0], "nrf049")

    def test_other_build_fails(self):
        p1, q1, _, _ = self.backup(prof="nrfb050")
        code, out = self.run_main("--progmem", p1)
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] codec window identifies DM32.NRF.01.049", out)
        self.assertIn("DM32.NRFB.01.050", out)

    def test_unknown_build_fails(self):
        p1, _, _, _ = self.backup(prof=None)
        code, out = self.run_main("--progmem", p1)
        self.assertEqual(code, 1)
        self.assertIn("no known build matched", out)

    def test_expect_any_only_reports(self):
        p1, _, _, _ = self.backup(prof=None)
        code, out = self.run_main("--progmem", p1, "--expect-build", "any")
        self.assertEqual(code, 0, out)

    def test_two_calibration_pages_fail_and_nothing_is_extracted(self):
        _, q1, _, _ = self.backup(cal=(0x5000, 0x9000))
        cal = os.path.join(self.dir, "cal_page.bin")
        code, out = self.run_main("--q128", q1, "--cal-out", cal)
        self.assertEqual(code, 1)
        self.assertIn("found 2", out)
        self.assertIn("candidate at 0x005000", out)
        self.assertIn("candidate at 0x009000", out)
        self.assertFalse(os.path.exists(cal))

    def test_no_calibration_page_fails(self):
        _, q1, _, _ = self.backup(cal=())
        code, out = self.run_main("--q128", q1)
        self.assertEqual(code, 1)
        self.assertIn("found 0", out)

    def test_wrong_calibration_header_fails(self):
        q = self.put("q.bin", dataflash((0x5000,), header=b"\x00" * 8))
        code, out = self.run_main("--q128", q)
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] calibration header", out)

    def test_existing_cal_page_is_compared_not_overwritten(self):
        _, q1, _, _ = self.backup()
        cal = self.put("cal_page.bin", b"something else")
        code, out = self.run_main("--q128", q1, "--cal-out", cal)
        self.assertEqual(code, 1)
        self.assertIn("DIFFERENT from the page: not overwritten", out)
        self.assertEqual(v.read(cal), b"something else")
        os.remove(cal)
        self.run_main("--q128", q1, "--cal-out", cal)
        code, out = self.run_main("--q128", q1, "--cal-out", cal)
        self.assertEqual(code, 0, out)
        self.assertIn("identical to the page", out)

    def test_reads_that_differ_fail_with_offset(self):
        p1, q1, _, _ = self.backup()
        d = bytearray(v.read(q1))
        d[0x123456] ^= 1
        q2 = self.put("read2/q128.bin", bytes(d))
        code, out = self.run_main("--q128", q1, "--second-q128", q2)
        self.assertEqual(code, 1)
        self.assertIn("first at offset 0x123456", out)

    def test_wrong_sizes_and_blank_fail(self):
        p = self.put("p.bin", b"\xff" * 1000)
        code, out = self.run_main("--progmem", p, "--expect-build", "any")
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] program flash size", out)
        self.assertIn("[FAIL] program flash is not blank", out)

    def test_stock_comparison(self):
        p = bytearray(progmem("nrf049"))
        img = bytes(p[v.APP_OFFSET:v.APP_OFFSET + 0x1000])
        stock = self.put("stock.bin", b"BFUV32-V2" + b"\0" * (v.STOCK_HEADER - 9) + img)
        pm = self.put("p.bin", bytes(p))
        code, out = self.run_main("--progmem", pm, "--stock", stock)
        # the synthetic file is not the real NRF-049 file, so its SHA-256 check fails; the image comparison passes
        self.assertEqual(code, 1)
        self.assertIn("NOT the DM32_NRF_049_20251017.bin", out)
        self.assertIn("[PASS] stock file header BFUV32-V2", out)
        self.assertIn("[PASS] application area", out)

    def test_refuses_outputs_inside_a_git_tree(self):
        _, q1, _, _ = self.backup()
        inside = os.path.join(ROOT, "build", "cal_page.bin")
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                v.main(["--q128", q1, "--cal-out", inside])
        self.assertFalse(os.path.exists(inside))


if __name__ == "__main__":
    unittest.main()
