# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-sysmgr-p103-prep.py: the update from the installed Phase 10 image to Phase 10.3 with the same codec
slot, the 111-sector window (--keep-from 0x7B000), the primary rollback to Phase 10, the secondary recovery to Phase 9,
every interruption, the refusals and the return to stock, rehearsed with upstream's real stubtool.Radio on its
FakeRadio. The codec, backup and data flash are synthetic. The application images are the built ones when build/ holds
them (the packages of Phase 9 and Phase 10, the Phase 10.3 build), stand-ins of the same sizes otherwise. No stock
file, codec or radio."""
import contextlib
import hashlib
import importlib.util
import io
import os
import random
import struct
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UP = os.path.join(ROOT, "upstream", "RadioFoundry")
sys.path.insert(0, os.path.join(UP, "stub"))
sys.path.insert(0, os.path.join(UP, "tools"))
sys.path.insert(0, os.path.dirname(__file__))
import stubtool  # noqa: E402
import hrc7000_codec as hc  # noqa: E402
import test_sysmgr_update_prep as tu  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


pp = load("sysmgrp103", "dm32-sysmgr-p103-prep.py")
sp = pp.sp
w = load("dm32stub103", "dm32-stubtool.py")
NRF = tu.NRF
P9_PKG = "install-package/dm32-rx-only-sysmgr-bbcce04a/rfoundry_dm32_rx-only-sysmgr.bin"
P10_PKG = "install-package/dm32-rx-only-sysmgr-p10-4e1d0140/rfoundry_dm32_rx-only-sysmgr-p10.bin"
P103_BUILD = "fw-variants/rx-only-sysmgr/rfoundry_dm32.bin"
REAL = {"p10": "4e1d0140dfb544cfe1e6bc9f5137fc26673726567447d9b5e7f195969b9f0765",
        "p103": "7ef684f5eaabdcef1feae4ee6510b2266ff12569151add1a6ffc47c90e612ee9"}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def image(seed, size, built, want=None):
    """The built image when build/ holds it (and, with want, it is that image), else a stand-in of that size."""
    b = tu.standin(seed, size, built)
    if want and sha(b) != want:
        b = tu.standin(seed, size)
    return b


def window(*apps):
    return 0xC000 + max(-(-len(a) // 0x1000) for a in apps) * 0x1000


def make_world():
    r = random.Random(103)
    backup = bytearray(r.randrange(256) for _ in range(0x100000))
    backup[0xC000:0xC006] = bytes.fromhex("2c1101c02064")
    backup[0xE7000:] = b"\xff" * (0x100000 - 0xE7000)
    backup = bytes(backup)
    lab = tu.standin(3, 435_700, "fw-variants/rx-only-lab/rfoundry_dm32.bin")
    p9 = tu.standin(4, 442_532, P9_PKG)
    p10 = image(5, 449_576, P10_PKG, REAL["p10"])
    p103 = image(6, 451_196, P103_BUILD, REAL["p103"])
    code = bytearray(r.randrange(256) for _ in range(NRF["code"][1]))
    struct.pack_into("<2I", code, 0, *hc.CODEC_SIG)
    code = bytes(code)
    tables = bytes(r.randrange(256) for _ in range(NRF["tables"][1]))

    def merge(app):
        return hc.merge(app, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    codec_img, sec, installed, p103_merged = merge(lab), merge(p9), merge(p10), merge(p103)
    codec_state = sp.write_over(sp.write_over(backup, lab), codec_img)
    sysmgr_now = sp.write_over(codec_state, sec)
    now = sp.write_over(sysmgr_now, installed)
    win = window(p9, p10, p103)
    cman = {"codec-image-sha256": sha(codec_img), "codec-code-sha256": sha(code), "codec-tables-sha256": sha(tables)}
    sman = {"image-sha256": sha(p9), "image-size": str(len(p9))}
    uman = {"image-sha256": sha(p10), "image-size": str(len(p10)), "baseline-merged-sha256": sha(sec)}
    man = {"image-sha256": sha(p103), "image-size": str(len(p103)), "baseline-app-sha256": sha(p10),
           "baseline-app-size": str(len(p10)), "baseline-merged-sha256": sha(installed),
           "baseline-progmem-sha256": sha(now), "secondary-app-sha256": sha(p9), "secondary-merged-sha256": sha(sec),
           "keep-from": "0x%X" % win, "update-sectors-max": str((win - 0xC000) // 0x1000),
           "update-sectors-expected": str(len(pp.sector_diff(p10, p103)))}
    return dict(backup=backup, p9=p9, p10=p10, p103=p103, codec_img=codec_img, codec_state=codec_state, sec=sec,
                installed=installed, p103_merged=p103_merged, sysmgr_now=sysmgr_now, now=now, cman=cman, sman=sman,
                uman=uman, man=man, win=win)


def data(wd, **kw):
    d = dict(backup=wd["backup"], now=wd["now"], installed=wd["installed"], secondary=wd["sec"],
             sysmgr_now=wd["sysmgr_now"], app_from_dump=wd["backup"][0xC000:], p103=wd["p103"])
    d.update(kw)
    return d


class P103Prep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = make_world()
        cls.lay = sp.codec_check.board_layout(UP)

    def do_check(self, d=None, **man):
        out = []
        m = {k: man.pop(k) for k in ("uman", "sman", "cman") if k in man}
        fails, files = pp.check(d or data(self.w), dict(self.w["man"], **man), m.get("uman", self.w["uman"]),
                                m.get("sman", self.w["sman"]), m.get("cman", self.w["cman"]), self.lay, out.append)
        return fails, files, out

    def test_window_is_111_sectors(self):
        """Stand-in or built, the three applications are 109, 110 and 111 sectors: the window ends at 0x7B000."""
        self.assertEqual(self.w["win"], 0x7B000)
        self.assertEqual(-(-len(self.w["p103"]) // 0x1000), 111)
        self.assertEqual(-(-len(self.w["p10"]) // 0x1000), 110)
        self.assertEqual(-(-len(self.w["p9"]) // 0x1000), 109)

    @unittest.skipUnless(all(os.path.exists(os.path.join(ROOT, "build", p)) for p in (P10_PKG, P103_BUILD)),
                         "the built Phase 10 and Phase 10.3 images are not in build/")
    def test_real_images_sector_count(self):
        """With the real images: every one of the 111 application sectors changes, and the manifest says so."""
        if (sha(self.w["p10"]), sha(self.w["p103"])) != (REAL["p10"], REAL["p103"]):
            self.skipTest("build/ holds other images")
        diff = pp.sector_diff(self.w["p10"], self.w["p103"])
        self.assertEqual(len(diff), 111)
        self.assertEqual((min(diff), max(diff) + 0x1000), (0xC000, 0x7B000))
        man = sp.read_manifest(os.path.join(ROOT, "hardware", "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"))
        self.assertEqual(man["update-sectors-expected"], "111")
        self.assertEqual(man["keep-from"], "0x7B000")
        self.assertEqual(man["update-sectors-max"], "111")
        self.assertEqual((man["image-sha256"], man["baseline-app-sha256"]), (REAL["p103"], REAL["p10"]))

    def test_manifest_against_the_other_manifests(self):
        """The Git manifest names the Phase 10 image of SYSMGR_UPDATE_MANIFEST.txt as its baseline and the Phase 9
        image of SYSMGR_MANIFEST.txt (and the 10.1 rollback target) as its secondary recovery."""
        hw = os.path.join(ROOT, "hardware")
        man = sp.read_manifest(os.path.join(hw, "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"))
        uman = sp.read_manifest(os.path.join(hw, "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"))
        sman = sp.read_manifest(os.path.join(hw, "sysmgr-kit", "SYSMGR_MANIFEST.txt"))
        self.assertEqual(man["baseline-app-sha256"], uman["image-sha256"])
        self.assertEqual(man["baseline-app-size"], uman["image-size"])
        self.assertEqual(man["baseline-firmware-git"], uman["firmware-git"])
        self.assertEqual(man["secondary-merged-sha256"], uman["baseline-merged-sha256"])
        self.assertEqual(man["secondary-app-sha256"], sman["image-sha256"])
        self.assertEqual(man["secondary-firmware-git"], uman["baseline-firmware-git"])
        self.assertEqual(man["codec-slot"], "0xE8000")
        n = -(-int(man["image-size"]) // 0x1000)
        self.assertEqual(int(man["keep-from"], 0), 0xC000 + n * 0x1000)
        self.assertEqual(int(man["update-sectors-max"]), n)

    def test_check_and_rehearse(self):
        fails, files, out = self.do_check()
        self.assertEqual(fails, 0, "\n".join(out))
        out = []
        n = pp.rehearse(stubtool, w, data(self.w), files, self.w["win"], (self.w["codec_img"], self.w["codec_state"]),
                        out.append)
        text = "\n".join(out)
        self.assertEqual(n, 0, text)
        for r in "abcdefghijklmn":
            self.assertIn("rehearsal %s" % r, text)
        self.assertEqual(text.count("rehearsal d:"), 3)
        self.assertNotIn("[SKIP]", text)
        self.assertNotIn("[FAIL]", text)

    def test_update_touches_only_the_window(self):
        _, files, _ = self.do_check()
        after = files[pp.OUT_EXPECTED]
        self.assertEqual(after[:0xC000], self.w["backup"][:0xC000])
        self.assertEqual(after[0x7B000:], self.w["now"][0x7B000:])
        self.assertEqual(after[0xE8000:], self.w["now"][0xE8000:])
        self.assertTrue(all(0xC000 <= a < 0x7B000 for a in files["diff"]))
        self.assertEqual(len(files["diff"]), int(self.w["man"]["update-sectors-expected"]))
        self.assertIn(0x7A000, files["diff"])          # the sector Phase 10's window never wrote
        self.assertEqual(after[0xC000:0xC000 + len(self.w["p103"])], self.w["p103"])
        self.assertEqual(pp.derive(self.w["p103"], self.w["installed"]), self.w["p103_merged"])

    def test_old_window_would_refuse(self):
        """The Phase 10.1 window (0x7A000, 110 sectors) cannot carry this update: refused before the first write."""
        _, files, _ = self.do_check()
        state = w.install(stubtool, w.State(None, 0x7A000), out=lambda s: None)
        fake, radio = sp.emulated_radio(stubtool, self.w["now"], sp.data_flash(31))
        with self.assertRaises(stubtool.DumpError) as e:
            radio.write_image(files["update"])
        self.assertIn("keep-from 0x7A000", str(e.exception))
        self.assertFalse(state.started)
        self.assertEqual(fake.images["progmem"], self.w["now"])
        self.assertGreater(self.do_check(**{"keep-from": "0x7A000"})[0], 0)
        self.assertGreater(self.do_check(**{"update-sectors-max": "110"})[0], 0)

    def test_refusals(self):
        wd = self.w
        bad = bytearray(wd["installed"])
        bad[0xE8000 - 0xC000 + 200] ^= 1                     # the installed slot is not the owner's codec
        bad = bytes(bad)
        cases = [
            ({"image-sha256": "0" * 64}, {}),
            ({"image-size": "451197"}, {}),
            ({"baseline-merged-sha256": "0" * 64}, {}),
            ({"baseline-progmem-sha256": "0" * 64}, {}),
            ({"baseline-app-sha256": "0" * 64}, {}),
            ({"secondary-merged-sha256": "0" * 64}, {}),
            ({"secondary-app-sha256": "0" * 64}, {}),
            ({"keep-from": "0x7C000"}, {}),
            ({"keep-from": "0xE8000"}, {}),
            ({"update-sectors-max": "112"}, {}),
            ({"update-sectors-expected": "110"}, {}),
            ({"baseline-merged-sha256": sha(bad)}, {"installed": bad}),
            ({}, {"now": wd["sysmgr_now"]}),                  # the radio is not at Phase 10
            ({}, {"secondary": wd["installed"]}),             # the secondary is not Phase 9
            ({}, {"sysmgr_now": wd["now"]}),
            ({}, {"app_from_dump": wd["backup"][0xD000:]}),
        ]
        for man, d in cases:
            with self.subTest(man=man, d=sorted(d)):
                self.assertGreater(self.do_check(data(wd, **d), **man)[0], 0)
        # a Phase 9 image with another codec slot than the installed one
        other = bytearray(wd["sec"])
        other[-100] ^= 1
        other = bytes(other)
        self.assertGreater(self.do_check(data(wd, secondary=other), **{"secondary-merged-sha256": sha(other)},
                                         uman=dict(wd["uman"], **{"baseline-merged-sha256": sha(other)}))[0], 0)
        too_big = wd["p103"] + b"\0" * (0xE8000 - 0xC000 - len(wd["p103"]) + 1)
        self.assertGreater(self.do_check(data(wd, p103=too_big), **{"image-sha256": sha(too_big),
                                                                    "image-size": str(len(too_big))})[0], 0)

    def test_cli(self):
        wd = self.w
        with tempfile.TemporaryDirectory() as d:
            fw, out = os.path.join(d, "fw"), os.path.join(d, "out")
            os.makedirs(fw)
            paths = {}
            for name, b in (("progmem.bin", wd["backup"]), ("fw/expected_p10_progmem.bin", wd["now"]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr-p10_codec.bin", wd["installed"]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr_codec.bin", wd["sec"]),
                            ("fw/expected_sysmgr_progmem.bin", wd["sysmgr_now"]),
                            ("fw/app_from_dump.bin", wd["backup"][0xC000:]),
                            ("fw/rfoundry_dm32_rx-only-lab_codec.bin", wd["codec_img"]),
                            ("fw/expected_codec_progmem.bin", wd["codec_state"]), ("p103.bin", wd["p103"])):
                paths[name] = os.path.join(d, name)
                with open(paths[name], "wb") as f:
                    f.write(b)
            mans = {}
            for k, kv in (("m", wd["man"]), ("u", wd["uman"]), ("s", wd["sman"]), ("c", wd["cman"])):
                mans[k] = os.path.join(d, k + ".txt")
                with open(mans[k], "w") as f:
                    f.write("".join("%s: %s\n" % x for x in kv.items()))
            argv = ["--upstream", UP, "--progmem", paths["progmem.bin"], "--fw", fw, "--image", paths["p103.bin"],
                    "--out", out, "--manifest", mans["m"], "--update-manifest", mans["u"], "--sysmgr-manifest",
                    mans["s"], "--codec-manifest", mans["c"]]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = pp.main(argv)
            self.assertEqual(rc, 0, buf.getvalue())
            with open(os.path.join(out, pp.OUT_PREP)) as f:
                text = f.read()
            self.assertIn(pp.READY, text)
            self.assertIn("update-sectors: %s (0xC000..0x7B000)" % wd["man"]["update-sectors-expected"], text)
            self.assertIn("rollback-image-sha256: %s" % sha(wd["installed"]), text)
            self.assertIn("recovery-image-sha256: %s" % sha(wd["sec"]), text)
            self.assertIn("keep-from: 0x7B000 (update window 0xC000..0x7B000, 111 sectors at most)", text)
            with open(os.path.join(out, pp.OUT_IMAGE), "rb") as f:
                self.assertEqual(f.read(), wd["p103_merged"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pp.main(argv), 0)          # identical files are left alone
            with open(os.path.join(out, pp.OUT_EXPECTED), "ab") as f:
                f.write(b"x")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pp.main(argv), 1)          # a different one is never overwritten
            os.remove(paths["fw/expected_p10_progmem.bin"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pp.main(argv), 2)          # a missing input


if __name__ == "__main__":
    unittest.main()
