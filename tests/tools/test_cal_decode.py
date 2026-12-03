# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-cal-decode.py against upstream's C code: tests/tools/cal_ref.c builds the pinned
drivers/cal/baofeng/baofeng_cal.c for the host, and both must print the same lines for the same page. Synthetic pages
only: plausible ones (BCD frequency tables in band, rising PA rows) and random bytes (wrap-around and clamping paths).

  python3 -m unittest discover -s tests/tools -v      (make test-tools)
"""
import contextlib
import importlib.util
import io
import os
import random
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UP = os.path.join(ROOT, "upstream", "RadioFoundry")
spec = importlib.util.spec_from_file_location("cal", os.path.join(ROOT, "tools", "dm32-cal-decode.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def bcd(v):
    return int(str(v), 16)


def plausible_page(rng):
    p = bytearray(rng.randrange(256) for _ in range(0x1000))
    p[0xFFF] = 2
    p[0x16] = rng.randrange(0x60, 0xA0)                     # tx center
    for t, (lo, hi) in enumerate(((400, 480), (400, 480), (136, 174), (136, 174))):
        fs = sorted(rng.randrange(lo * 100000, hi * 100000) for _ in range(5))
        for i, f in enumerate(fs):
            v = bcd(f)
            o = 0x300 + 20 * t + 4 * i
            p[o:o + 4] = v.to_bytes(4, "little")
    for o in (0x40, 0xD0):                                  # PA rows: low < mid < high
        for i in range(5):
            l_ = rng.randrange(20, 80)
            p[o + i], p[o + 5 + i], p[o + 10 + i] = l_, l_ + rng.randrange(10, 60), l_ + rng.randrange(70, 170)
    return bytes(p)


def random_page(rng):
    p = bytearray(rng.randrange(256) for _ in range(0x1000))
    p[0xFFF] = 2
    return bytes(p)


@unittest.skipUnless(shutil.which("cc") and os.path.isfile(os.path.join(UP, "drivers", "cal", "baofeng", "baofeng_cal.c")),
                     "no C compiler or no upstream submodule")
class AgainstUpstreamC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.ref = os.path.join(cls.tmp, "cal_ref")
        subprocess.run(["cc", "-std=c11", "-O1", "-Wall", "-Werror", "-I", os.path.join(UP, "drivers", "cal", "baofeng"),
                        "-I", os.path.join(UP, "hal"), "-o", cls.ref, os.path.join(ROOT, "tests", "tools", "cal_ref.c"),
                        os.path.join(UP, "drivers", "cal", "baofeng", "baofeng_cal.c")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def compare(self, page, addr):
        f = os.path.join(self.tmp, "page.bin")
        with open(f, "wb") as fh:
            fh.write(page)
        ref = subprocess.run([self.ref, f, hex(addr)], capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(ref[0], "source factory valid 1")
        self.assertEqual(ref[1:], c.report_lines(c.parse(page)))

    def test_plausible_pages(self):
        rng = random.Random(4049)
        for n in range(150):
            self.compare(plausible_page(rng), rng.randrange(0x1000, 0xC9000, 0x1000))

    def test_random_pages(self):
        rng = random.Random(1801)
        for n in range(150):
            self.compare(random_page(rng), 0xB3000)


class Tool(unittest.TestCase):
    def run_main(self, args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = c.main(args)
        return code, out.getvalue()

    def test_plausible_page_passes(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "cal_page.bin")
            with open(f, "wb") as fh:
                fh.write(plausible_page(random.Random(7)))
            code, out = self.run_main(["--page", f, "--addr", "0xB3000"])
        self.assertEqual(code, 0, out)
        self.assertIn("`diag` should show `cal factory txc", out)

    def test_blank_values_fail(self):
        p = bytearray(b"\xFF" * 0x1000)
        p[0xFFF] = 2
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "cal_page.bin")
            with open(f, "wb") as fh:
                fh.write(p)
            code, out = self.run_main(["--page", f])
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] txc 0xFF", out)

    def test_int32_overflow_warned(self):
        p = bytearray(plausible_page(random.Random(11)))
        p[0x40 + 10:0x40 + 15] = bytes([135, 78, 181, 186, 11])   # UHF high row falls by 175 at the top: overflows
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "cal_page.bin")
            with open(f, "wb") as fh:
                fh.write(p)
            code, out = self.run_main(["--page", f])
            _, out2 = self.run_main(["--page", f])
        self.assertIn("[WARN] at 480.0 MHz upstream's PA interpolation overflows int32", out)
        self.assertEqual(out.count("[WARN]"), out2.count("[WARN]"))     # not carried over between runs

    def test_plausible_pages_do_not_overflow(self):
        rng = random.Random(3)
        for _ in range(50):
            c.OVERFLOWS.clear()
            c.report_lines(c.parse(plausible_page(rng)))
            self.assertEqual(c.OVERFLOWS, set())

    def test_wrong_id_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "cal_page.bin")
            with open(f, "wb") as fh:
                fh.write(b"\x00" * 0x1000)
            code, out = self.run_main(["--page", f])
        self.assertEqual(code, 1)
        self.assertIn("last byte is 0, not 2", out)

    def test_q128_scan_takes_the_first(self):
        rng = random.Random(9)
        flash = bytearray(b"\xFF" * 0x1000000)
        first, second = plausible_page(rng), plausible_page(rng)
        flash[0x5000:0x6000] = first
        flash[0xB3000:0xB4000] = second
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "q128.bin")
            with open(f, "wb") as fh:
                fh.write(flash)
            code, out = self.run_main(["--q128", f])
        self.assertIn("0x005000, 0x0B3000", out)
        self.assertIn("page at 0x005000", out)            # the firmware takes the first, as bf_cal_load does
        self.assertIn(c.report_lines(c.parse(first))[0], out)


if __name__ == "__main__":
    unittest.main()
