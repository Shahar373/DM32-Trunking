# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-stubtool.py: the first install's refusal reproduced on a synthetic DM-32UV stock image, through upstream's
real stubtool.Radio and its FakeRadio emulation (boot ROM, stub load, CONFIG echo, sector writes with CRC read-back),
and the board-aware decision that lets the DM-32UV install while the DB25-D keeps its first-stage protection.
No serial port is opened. Upstream is imported unmodified."""
import contextlib
import importlib.util
import io
import os
import random
import sys
import types
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UP = os.path.join(ROOT, "upstream", "RadioFoundry")
sys.path.insert(0, os.path.join(UP, "stub"))
import stubtool  # noqa: E402

spec = importlib.util.spec_from_file_location("dm32stub", os.path.join(ROOT, "tools", "dm32-stubtool.py"))
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

APP = stubtool.APP_START
SEC = stubtool.SECTOR
UPSTREAM_REFUSAL = ("this radio has RadioFoundry's first stage at 0xC000 and the image does not start with it: write the "
                    "install image (rfoundry_<board>_install.bin), not the application alone")
VENDOR_ENTRY = bytes.fromhex("2c1101c02064")      # upstream boot/README.md: "the 6 bytes of the stock entry"


def stock_app(n=6 * SEC):
    """A synthetic stand-in for the stock DM32.NRF.01.049 application: its first word is the vendor entry."""
    r = random.Random(49)
    return VENDOR_ENTRY + bytes(r.randrange(256) for _ in range(n - len(VENDOR_ENTRY)))


def rf_image(board="dm32", n=4 * SEC + 123):
    """A synthetic RadioFoundry application for `board`: RadioFoundry's own start code, the name and the board name."""
    r = random.Random(7)
    img = bytearray(bytes.fromhex("80c02070171000c0") + bytes(r.randrange(256) for _ in range(n - 8)))
    tag = b"RadioFoundry\0" + stubtool.C7_BOARDS[board]["names"][0].encode() + b"\0"
    img[0x800:0x800 + len(tag)] = tag
    return bytes(img)


def progmem_with(app):
    pm = bytearray(b"\xff" * 0x100000)
    pm[:APP] = bytes((i * 7 + 3) & 0xFF for i in range(APP))        # stands for the Baofeng bootloader
    pm[APP:APP + len(app)] = app
    return pm


UNIV = stubtool.stub_univ_image()
LAY = stubtool.univ_layout(UNIV)


def radio_for(board, progmem):
    """Power-on with upstream's universal stub (protocol v7, as on the owner's radio), CONFIG for `board`, echo checked."""
    fake = stubtool.FakeRadio({"progmem": bytes(progmem), "q128": b"\xff" * 0x1000000},
                              stub_len=(len(UNIV) + stubtool.BLOCK - 1) // stubtool.BLOCK * stubtool.BLOCK)
    fake.univ = {"run": 0x30000, "end": LAY[1], "board": 0, "flags": 0, "honor": True}
    radio = stubtool.Radio(fake, log=lambda *a: None)
    radio.start(wait=2, board=board, slow=True)
    radio.configure(board)
    if board:
        assert radio.configured is stubtool.C7_BOARDS[board]
    return fake, radio


def orig_write_image():
    return getattr(stubtool.Radio, "_dm32_orig_write_image", stubtool.Radio.write_image)


class UpstreamRefusal(unittest.TestCase):
    """The failure on the owner's radio, reproduced: upstream refuses before writing anything."""

    def test_exact_refusal_on_stock_dm32(self):
        pm = progmem_with(stock_app())
        fake, radio = radio_for("dm32", pm)
        with self.assertRaises(stubtool.DumpError) as e:
            orig_write_image()(radio, rf_image())
        self.assertIn(UPSTREAM_REFUSAL, str(e.exception))
        self.assertEqual(fake.images["progmem"], bytes(pm))         # nothing written
        self.assertEqual(fake.errors, [])

    def test_root_cause_the_board_has_no_first_stage(self):
        self.assertIsNone(stubtool.rfoundryboards.BOARDS["dm32"].first_stage)
        self.assertEqual(stubtool.rfoundryboards.BOARDS["db25d"].first_stage, (4096, stubtool.STAGE_MAGIC))
        self.assertEqual(stubtool.STAGE_MAGIC, VENDOR_ENTRY[:4])
        self.assertNotEqual(rf_image()[:4], stubtool.STAGE_MAGIC)  # a RadioFoundry DM-32 image never starts with it


class BoardAware(unittest.TestCase):
    def setUp(self):
        self.lines = []
        self.state = w.install(stubtool, out=self.lines.append)

    def test_dm32_stock_radio_gets_the_lab_image(self):
        pm = progmem_with(stock_app())
        fake, radio = radio_for("dm32", pm)
        img = rf_image()
        nw, nk = radio.write_image(img)
        n = -(-len(img) // SEC) * SEC
        want = bytearray(pm)
        want[APP:APP + n] = img + b"\xff" * (n - len(img))
        self.assertEqual(fake.images["progmem"], bytes(want))       # image in place, rest of the stock app kept
        self.assertEqual(fake.images["progmem"][:APP], bytes(pm[:APP]))   # bootloader untouched
        self.assertTrue(self.state.started)
        self.assertTrue(any("stock application's entry word" in x for x in self.lines))
        self.assertEqual(fake.errors, [])

    def test_restore_over_the_lab_image_and_again(self):
        stock = stock_app()
        pm = progmem_with(rf_image())
        fake, radio = radio_for("dm32", pm)
        radio.write_image(stock)                                    # head is RadioFoundry's: the check does not apply
        self.assertEqual(fake.images["progmem"][APP:APP + len(stock)], stock)
        nw, nk = radio.write_image(stock)                           # head and image are the vendor entry: no-op
        self.assertEqual(nw, 0)

    def test_db25d_first_stage_protection_kept(self):
        pm = progmem_with(stubtool.STAGE_MAGIC + b"\x00" * 100 + bytes(range(256)) * 20)
        fake, radio = radio_for("db25d", pm)
        before = fake.images["progmem"]
        with self.assertRaises(stubtool.DumpError) as e:
            radio.write_image(rf_image("db25d"))
        self.assertIn("install image", str(e.exception))
        self.assertEqual(fake.images["progmem"], before)
        self.assertFalse(self.state.started)

    def test_generic_profile_unchanged(self):
        pm = progmem_with(stock_app())
        fake, radio = radio_for(None, pm)
        with self.assertRaises(stubtool.DumpError):
            radio.write_image(rf_image())
        self.assertEqual(fake.images["progmem"], bytes(pm))
        self.assertFalse(self.state.started)

    def test_not_radiofoundry_over_vendor_entry_refused(self):
        pm = progmem_with(stock_app())
        fake, radio = radio_for("dm32", pm)
        junk = bytes(range(1, 256)) * 40
        with self.assertRaises(stubtool.DumpError) as e:
            radio.write_image(junk)
        self.assertIn("not a RadioFoundry build", str(e.exception))
        self.assertEqual(fake.images["progmem"], bytes(pm))

    def test_other_boards_image_refused(self):
        pm = progmem_with(stock_app())
        fake, radio = radio_for("dm32", pm)
        with self.assertRaises(stubtool.DumpError) as e:
            radio.write_image(rf_image("dm1801pro"))
        self.assertIn("not for the", str(e.exception))
        self.assertEqual(fake.images["progmem"], bytes(pm))

    def test_replace_stage_never_passed(self):
        pm = progmem_with(stock_app())
        fake, radio = radio_for("dm32", pm)
        with self.assertRaises(stubtool.DumpError):
            radio.write_image(rf_image(), replace_stage=True)
        self.assertEqual(fake.images["progmem"], bytes(pm))

    def test_write_range_still_enforced(self):
        pm = progmem_with(stock_app())
        fake, radio = radio_for("dm32", pm)
        with self.assertRaises(stubtool.DumpError):
            radio.write_image(rf_image(n=0xF4000 + 1))              # past 0x100000
        with self.assertRaises(stubtool.DumpError):
            radio.check_write_range("progmem", 0, SEC, app=True)    # the bootloader stays out of reach
        self.assertEqual(fake.images["progmem"], bytes(pm))

    def test_real_lab_image_if_built(self):
        path = os.path.join(ROOT, "build", "fw-variants", "rx-only-lab", "rfoundry_dm32.bin")
        if not os.path.isfile(path):
            self.skipTest("no lab image (make fw-variants)")
        img = open(path, "rb").read()
        self.assertIsNone(stubtool.image_board_check(img, "dm32"))
        self.assertEqual(w.stage_decision(stubtool, "dm32", stubtool.STAGE_MAGIC, img)[0], True)
        self.assertEqual(w.stage_decision(stubtool, "db25d", stubtool.STAGE_MAGIC, img)[0], False)


class ExitCodes(unittest.TestCase):
    """Refused before writing (2) is told apart from a write that began and did not finish (3)."""

    def fake_st(self, behaviour):
        class DE(Exception):
            pass

        class R:
            configured = None

            def write_image(self, image, progress=None, replace_stage=False):
                if behaviour == "refuse":
                    raise DE("refused by a check")
                self.write_sectors("progmem", image, APP, [APP, APP + SEC])
                if behaviour == "cut":
                    raise DE("0xD000: no clean reply")
                return 2, 0

            def write_sectors(self, mem, data, start, todo, progress=None):
                pass

        def main(rest):
            try:
                R().write_image(b"x")
                return 0
            except DE:
                return 1
        return types.SimpleNamespace(Radio=R, DumpError=DE, C7_BOARDS={}, main=main)

    def run_main(self, behaviour, extra=()):
        lines = []
        rc = w.main(["--upstream", UP, "COM4", "--board", "dm32", "--write-app", "x.bin", *extra],
                    out=lines.append, st=self.fake_st(behaviour))
        return rc, lines

    def test_ok(self):
        self.assertEqual(self.run_main("ok")[0], w.EXIT_OK)

    def test_refused_before_write(self):
        rc, lines = self.run_main("refuse")
        self.assertEqual(rc, w.EXIT_NOT_WRITTEN)
        self.assertIn("NOT WRITTEN", lines[-1])

    def test_interrupted_write(self):
        rc, lines = self.run_main("cut")
        self.assertEqual(rc, w.EXIT_INTERRUPTED)
        self.assertTrue(any("WRITE BEGINS" in x for x in lines))
        self.assertIn("WRITE INTERRUPTED", lines[-1])

    def test_refused_flags(self):
        for flag in ("--force", "--replace-stage", "--boot", "--boot=reset", "--attach", "--write-q128", "--yes"):
            rc, lines = self.run_main("ok", (flag,))
            self.assertEqual(rc, w.EXIT_NOT_WRITTEN, flag)
            self.assertIn("refused", lines[0])

    def test_write_app_needs_board(self):
        lines = []
        rc = w.main(["--upstream", UP, "COM4", "--write-app", "x.bin"], out=lines.append, st=self.fake_st("ok"))
        self.assertEqual(rc, w.EXIT_NOT_WRITTEN)


if __name__ == "__main__":
    unittest.main()
