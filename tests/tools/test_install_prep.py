# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-install-prep.py on synthetic files: a fake 1 MB dump, a fake "stock file" (the expected SHA-256 is pointed
at it, as no real stock file can be in the repository) and a fake image carrying the strings stubtool's board check
looks for.

  python3 -m unittest discover -s tests/tools -v      (make test-tools)
"""
import contextlib
import hashlib
import importlib.util
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UP = os.path.join(ROOT, "upstream", "RadioFoundry")
spec = importlib.util.spec_from_file_location("prep", os.path.join(ROOT, "tools", "dm32-install-prep.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
ORIG_STOCK_SHA = m.STOCK_SHA256


def files(app_len=0xD54EC, image_len=435768, vendor_entry=False):
    app = bytes((i * 7 + 3) & 0xFF for i in range(app_len))
    if vendor_entry:            # the stock DM32.NRF.01.049 application's first word, as on the owner's radio
        app = bytes.fromhex("2c1101c02064") + app[6:]
    stock = b"BFUV32-V2" + b"\xff" * (0x100 - 9) + app
    prog = bytearray(b"\x5a" * 0xC000) + app
    prog += b"\xff" * (0x100000 - len(prog))
    image = bytearray(bytes((i * 13 + 1) & 0xFF for i in range(image_len)))
    image[1000:1000 + 21] = b"RadioFoundry\0DM-32UV\0"
    m.STOCK_SHA256 = hashlib.sha256(stock).hexdigest()
    return bytes(prog), stock, bytes(image)


def run(prog, stock, image, image_sha=None, board_check=lambda img: None):
    lines = []
    fails, out = m.check(prog, stock, image, image_sha or hashlib.sha256(image).hexdigest(), board_check, lines.append)
    return fails, out, lines


class Check(unittest.TestCase):
    def tearDown(self):
        m.STOCK_SHA256 = ORIG_STOCK_SHA

    def test_good(self):
        prog, stock, image = files()
        fails, out, lines = run(prog, stock, image)
        self.assertEqual(fails, 0, "\n".join(lines))
        self.assertEqual(out["app_from_dump.bin"], prog[0xC000:])
        exp = out["expected_progmem.bin"]
        self.assertEqual(len(exp), 0x100000)
        self.assertEqual(exp[:0xC000], prog[:0xC000])                          # bootloader untouched
        n = -(-len(image) // 4096) * 4096
        self.assertEqual(exp[0xC000:0xC000 + len(image)], image)
        self.assertEqual(exp[0xC000 + len(image):0xC000 + n], b"\xff" * (n - len(image)))   # write_image's padding
        self.assertEqual(exp[0xC000 + n:], prog[0xC000 + n:])                  # stock sectors above are kept

    def test_wrong_image_sha(self):
        prog, stock, image = files()
        fails, out, _ = run(prog, stock, image, image_sha="00" * 32)
        self.assertEqual((fails, out), (1, {}))

    def test_wrapped_image_refused(self):
        prog, stock, image = files()
        wrapped = b"BFUV32-V2" + image[9:]
        fails, _, lines = run(prog, stock, wrapped)
        self.assertEqual(fails, 1)
        self.assertTrue(any(x.startswith("[FAIL] lab image is raw") for x in lines))

    def test_too_big(self):
        prog, stock, image = files(image_len=0xF4001)
        fails, _, _ = run(prog, stock, image)
        self.assertEqual(fails, 1)

    def test_other_board(self):
        prog, stock, image = files()
        fails, _, lines = run(prog, stock, image, board_check=lambda img: "for the DM-1801 Pro" if img == image else None)
        self.assertEqual(fails, 1)
        self.assertTrue(any(x.startswith("[FAIL] lab image is a RadioFoundry build") for x in lines))

    def test_restore_file_refused_by_board_check(self):
        prog, stock, image = files()
        fails, _, lines = run(prog, stock, image, board_check=lambda img: None if img == image else "for the DM-1801 Pro")
        self.assertEqual(fails, 1)
        self.assertTrue(any(x.startswith("[FAIL] restore file") for x in lines))

    def test_dump_is_not_this_stock(self):
        prog, stock, image = files()
        prog = prog[:0x20000] + b"\x00" + prog[0x20001:]
        fails, _, lines = run(prog, stock, image)
        self.assertEqual(fails, 1)
        self.assertTrue(any("equals the stock image" in x and x.startswith("[FAIL]") for x in lines))

    def test_stock_sha(self):
        prog, stock, image = files()
        m.STOCK_SHA256 = "11" * 32
        fails, _, _ = run(prog, stock, image)
        self.assertEqual(fails, 1)

    def test_codec_magic_in_dump(self):
        prog, stock, image = files()
        prog = prog[:0xE8000] + b"DDRC" + prog[0xE8004:]
        fails, _, _ = run(prog, stock, image)
        self.assertEqual(fails, 1)


class FirstBoot(unittest.TestCase):
    def test_kinds(self):
        q = bytearray(b"\xff" * 0x1000000)
        self.assertEqual(m.first_boot(bytes(q))[0], "blank")
        q[0x711000 + 0x300:0x711000 + 0x308] = b"\x12\x34\x56\x78\x9a\xbc\xde\xf0"
        self.assertEqual(m.first_boot(bytes(q))[0], "foreign")
        q[0x719000:0x719004] = b"OJNL"
        self.assertEqual(m.first_boot(bytes(q))[0], "ours")
        q2 = bytearray(b"\xff" * 0x1000000)
        q2[0x71B000] = 0                                     # just past the region: not looked at
        self.assertEqual(m.first_boot(bytes(q2))[0], "blank")


@unittest.skipUnless(os.path.isfile(os.path.join(UP, "stub", "stubtool.py")), "upstream submodule not checked out")
class Rehearse(unittest.TestCase):
    """The install and the restore written to upstream's emulated radio, before the real radio is touched."""

    def setUp(self):
        sys.path.insert(0, os.path.join(UP, "stub"))
        import stubtool
        self.st = stubtool

    def tearDown(self):
        m.STOCK_SHA256 = ORIG_STOCK_SHA

    def prepared(self, **kw):
        prog, stock, image = files(**kw)
        fails, out, lines = run(prog, stock, image)
        self.assertEqual(fails, 0, "\n".join(lines))
        return prog, image, out

    def test_stock_vendor_entry_refusal_found_and_handled(self):
        prog, image, out = self.prepared(vendor_entry=True)
        lines = []
        fails = m.rehearse(self.st, m.load_wrapper(), prog, image, out, lines.append)
        self.assertEqual(fails, 0, "\n".join(lines))
        text = "\n".join(lines)
        self.assertIn("STAGE_MAGIC, here the stock application's entry word", text)
        self.assertIn("plain upstream stubtool --write-app on this flash: REFUSED before writing", text)
        self.assertIn("[PASS] rehearsal: install through tools/dm32-stubtool.py leaves exactly expected_progmem.bin", text)
        self.assertIn("[PASS] rehearsal: restore (route A, app_from_dump.bin) leaves exactly the backup", text)

    def test_without_the_board_aware_front_end_the_rehearsal_fails(self):
        prog, image, out = self.prepared(vendor_entry=True)
        import types
        plain = types.SimpleNamespace(install=lambda st, out=None: None)      # upstream's write_image as it is
        st = self.st
        saved = st.Radio.write_image
        st.Radio.write_image = getattr(st.Radio, "_dm32_orig_write_image", saved)
        try:
            lines = []
            fails = m.rehearse(st, plain, prog, image, out, lines.append)
        finally:
            st.Radio.write_image = saved
        self.assertGreaterEqual(fails, 1)
        self.assertTrue(any(x.startswith("[FAIL] rehearsal: install") and "first stage" in x for x in lines))

    def test_no_vendor_entry(self):
        prog, image, out = self.prepared()
        lines = []
        self.assertEqual(m.rehearse(self.st, m.load_wrapper(), prog, image, out, lines.append), 0, "\n".join(lines))
        self.assertIn("accepted", "\n".join(lines))


class Main(unittest.TestCase):
    def tearDown(self):
        m.STOCK_SHA256 = ORIG_STOCK_SHA

    def test_writes_outside_git_and_never_overwrites(self):
        prog, stock, image = files()
        with tempfile.TemporaryDirectory() as d:
            paths = {}
            for k, b in (("progmem", prog), ("stock", stock), ("image", image)):
                paths[k] = os.path.join(d, k + ".bin")
                with open(paths[k], "wb") as f:
                    f.write(b)
            out = os.path.join(d, "fw")
            args = ["--upstream", UP, "--progmem", paths["progmem"], "--stock", paths["stock"], "--image", paths["image"],
                    "--image-sha256", hashlib.sha256(image).hexdigest(), "--out", out]
            with contextlib.redirect_stdout(io.StringIO()) as o:
                self.assertEqual(m.main(args), 0, o.getvalue())
            self.assertTrue(os.path.isfile(os.path.join(out, "expected_progmem.bin")))
            with open(os.path.join(out, "PREP.txt")) as f:
                self.assertIn("RESULT: all checks passed", f.read())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(args), 0)                  # same content again: fine
            with open(os.path.join(out, "app_from_dump.bin"), "wb") as f:
                f.write(b"changed")
            with contextlib.redirect_stdout(io.StringIO()) as o:
                self.assertEqual(m.main(args), 1)
            self.assertIn("exists and differs: not overwritten", o.getvalue())
            with open(os.path.join(out, "app_from_dump.bin"), "rb") as f:
                self.assertEqual(f.read(), b"changed")

    def test_real_board_check(self):
        sys.path.insert(0, os.path.join(UP, "stub"))
        import stubtool
        names = stubtool.C7_BOARDS["dm32"]["names"]
        prog, stock, image = files()
        good = bytearray(image)
        good[2000:2000 + len(names[0]) + 1] = names[0].encode() + b"\0"
        fails, _, lines = run(prog, stock, bytes(good), board_check=lambda img: stubtool.image_board_check(img, "dm32"))
        self.assertEqual(fails, 0, "\n".join(lines))
        other = stubtool.C7_BOARDS["dm1801pro"]["names"][0].encode() + b"\0"
        bad = bytearray(bytes(range(256)) * 16) + b"RadioFoundry\0" + other
        fails, _, _ = run(prog, stock, bytes(bad), board_check=lambda img: stubtool.image_board_check(img, "dm32"))
        self.assertEqual(fails, 1)

    def test_out_inside_git_refused(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            m.main(["--upstream", UP, "--progmem", "x", "--stock", "x", "--image", "x", "--image-sha256", "0",
                    "--out", os.path.join(ROOT, "build", "fw")])


if __name__ == "__main__":
    unittest.main()
