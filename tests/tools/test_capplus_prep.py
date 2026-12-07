# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-capplus-prep.py (PROPOSED, pending verification): the Capacity Plus pilot's install from the installed
Phase 10.3 image, with the same codec slot, the 111-sector window (--keep-from 0x7B000), the primary rollback to
Phase 10.3, the secondary recovery to Phase 10, every interruption, the refusals and the return to stock, rehearsed
with upstream's real stubtool.Radio on its FakeRadio. The codec, backup and data flash are synthetic; the application
images are the built ones when build/ holds them (the pilot from `make fw-capplus`, Phase 10.3 and Phase 10 where
tools/make-sysmgr-package.sh puts them), stand-ins of the same sizes otherwise. No stock file, codec or radio."""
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


cp = load("capplusprep", "dm32-capplus-prep.py")
pp = cp.p103
sp = cp.sp
w = load("dm32stubcapplus", "dm32-stubtool.py")
NRF = tu.NRF
P10_PKG = "install-package/dm32-rx-only-sysmgr-p10-4e1d0140/rfoundry_dm32_rx-only-sysmgr-p10.bin"
P103_PKG = "install-package/dm32-rx-only-sysmgr-p103-7ef684f5/rfoundry_dm32_rx-only-sysmgr-p103.bin"
PILOT = "fw-capplus/rx-only-capplus/rfoundry_dm32.bin"
REAL = {"p10": "4e1d0140dfb544cfe1e6bc9f5137fc26673726567447d9b5e7f195969b9f0765",
        "p103": "7ef684f5eaabdcef1feae4ee6510b2266ff12569151add1a6ffc47c90e612ee9"}
MANIFEST = os.path.join(ROOT, "hardware", "capplus-kit", "CAPPLUS_MANIFEST.txt")
GIT_MAN = sp.read_manifest(MANIFEST)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def image(seed, size, built, want=None):
    b = tu.standin(seed, size, built)
    if want and sha(b) != want:
        b = tu.standin(seed, size)
    return b


def window(*apps):
    return 0xC000 + max(-(-len(a) // 0x1000) for a in apps) * 0x1000


def make_world(pilot=None):
    r = random.Random(30)
    backup = bytearray(r.randrange(256) for _ in range(0x100000))
    backup[0xC000:0xC006] = bytes.fromhex("2c1101c02064")
    backup[0xE7000:] = b"\xff" * (0x100000 - 0xE7000)
    backup = bytes(backup)
    lab = tu.standin(3, 435_700, "fw-variants/rx-only-lab/rfoundry_dm32.bin")
    p10 = image(5, 449_576, P10_PKG, REAL["p10"])
    p103 = image(6, 451_196, P103_PKG, REAL["p103"])
    if pilot is None:
        pilot = image(30, int(GIT_MAN["image-size"]), PILOT, GIT_MAN["image-sha256"])
    code = bytearray(r.randrange(256) for _ in range(NRF["code"][1]))
    struct.pack_into("<2I", code, 0, *hc.CODEC_SIG)
    code = bytes(code)
    tables = bytes(r.randrange(256) for _ in range(NRF["tables"][1]))

    def merge(app):
        return hc.merge(app, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    codec_img, sec, installed, merged = merge(lab), merge(p10), merge(p103), merge(pilot)
    codec_state = sp.write_over(sp.write_over(backup, lab), codec_img)
    p10_now = sp.write_over(codec_state, sec)
    now = sp.write_over(p10_now, installed)
    win = window(p10, p103, pilot)
    cman = {"codec-image-sha256": sha(codec_img), "codec-code-sha256": sha(code), "codec-tables-sha256": sha(tables)}
    uman = {"image-sha256": sha(p10), "image-size": str(len(p10))}                    # SYSMGR_UPDATE_MANIFEST.txt
    p103man = {"image-sha256": sha(p103), "image-size": str(len(p103)), "baseline-merged-sha256": sha(sec)}
    man = {"image-sha256": sha(pilot), "image-size": str(len(pilot)), "variant": "test",
           "baseline-app-sha256": sha(p103), "baseline-app-size": str(len(p103)),
           "baseline-merged-sha256": sha(installed), "baseline-progmem-sha256": sha(now),
           "secondary-app-sha256": sha(p10), "secondary-merged-sha256": sha(sec), "keep-from": "0x%X" % win,
           "update-sectors-max": str((win - 0xC000) // 0x1000),
           "update-sectors-expected": str(len(pp.sector_diff(p103, pilot))), "approval-status": "PROPOSED (test)"}
    return dict(backup=backup, p10=p10, p103=p103, pilot=pilot, codec_img=codec_img, codec_state=codec_state, sec=sec,
                installed=installed, merged=merged, p10_now=p10_now, now=now, cman=cman, uman=uman, p103man=p103man,
                man=man, win=win)


def data(wd, **kw):
    d = dict(backup=wd["backup"], now=wd["now"], installed=wd["installed"], secondary=wd["sec"],
             sysmgr_now=wd["p10_now"], app_from_dump=wd["backup"][0xC000:], p103=wd["pilot"])
    d.update(kw)
    return d


class CapplusPrep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wd = make_world()
        cls.lay = sp.codec_check.board_layout(UP)

    def do_check(self, wd, d=None, **man):
        out = []
        fails, files = pp.check(d or data(wd), dict(wd["man"], **man), wd["p103man"], wd["uman"], wd["cman"], self.lay,
                                out.append)
        return fails, files, out

    def test_window_is_111_sectors(self):
        self.assertEqual(self.wd["win"], 0x7B000)
        self.assertLessEqual(-(-len(self.wd["pilot"]) // 0x1000), 111)

    def test_check_and_rehearse(self):
        wd = self.wd
        fails, files, out = self.do_check(wd)
        self.assertEqual(fails, 0, "\n".join(out))
        out = []
        n = pp.rehearse(stubtool, w, data(wd), files, wd["win"], (wd["codec_img"], wd["codec_state"]), out.append)
        text = "\n".join(out)
        self.assertEqual(n, 0, text)
        for r in "abcdefghijklmn":
            self.assertIn("rehearsal %s" % r, text)
        # The protected sectors: bootloader, the empty sectors above the window and the codec slot as on the radio now
        after = files[pp.OUT_EXPECTED]
        self.assertEqual(after[:0xC000], wd["backup"][:0xC000])
        self.assertEqual(after[0x7B000:], wd["now"][0x7B000:])
        self.assertEqual(files["update"][0xE8000 - 0xC000:], wd["installed"][0xE8000 - 0xC000:])
        self.assertTrue(all(0xC000 <= a < 0x7B000 for a in files["diff"]))
        self.assertEqual(files["update"], wd["merged"])
        # The way back: the installed Phase 10.3 image over the updated flash is the radio now, inside the window
        self.assertEqual(sp.write_over(after, wd["installed"]), wd["now"])
        self.assertTrue(all(0xC000 <= a < 0x7B000 for a in files["rollback"]))
        self.assertTrue(all(0xC000 <= a < 0x7B000 for a in files["recovery"]))

    def test_refusals(self):
        wd = self.wd
        for man, d in [({"image-sha256": "0" * 64}, {}), ({"baseline-merged-sha256": "0" * 64}, {}),
                       ({"baseline-progmem-sha256": "0" * 64}, {}), ({"secondary-merged-sha256": "0" * 64}, {}),
                       ({"keep-from": "0x7C000"}, {}), ({"update-sectors-max": "112"}, {}),
                       ({"update-sectors-expected": "1"}, {}),
                       ({}, {"now": wd["p10_now"]}),                 # the radio is not at Phase 10.3
                       ({}, {"secondary": wd["installed"]}),         # the secondary is not Phase 10
                       ({}, {"p103": wd["p103"]})]:                  # Phase 10.3 again, not the pilot
            with self.subTest(man=man, d=sorted(d)):
                self.assertGreater(self.do_check(wd, data(wd, **d), **man)[0], 0)

    def test_over_the_window_refused(self):
        """Profile A + the pilot (456,304 B, 112 sectors) does not fit: its window would pass 0x7B000"""
        big = make_world(tu.standin(31, 456_304))
        self.assertEqual(big["win"], 0x7C000)
        self.assertGreater(self.do_check(big, **{"keep-from": "0x7B000", "update-sectors-max": "111"})[0], 0)

    def test_relabel_is_single_pass(self):
        tr = cp.relabel()
        self.assertEqual(tr("the installed Phase 10 image; Phase 9; Phase 10.3; Phase 10.1"),
                         "the installed Phase 10.3 image; Phase 10; Cap+ pilot; Phase 10.1")
        self.assertEqual(tr("expected_p103_progmem.bin expected_p10_progmem.bin expected_sysmgr_progmem.bin"),
                         "expected_capplus_progmem.bin expected_p103_progmem.bin expected_p10_progmem.bin")

    def test_git_manifest(self):
        """The Git manifest: PROPOSED and pending verification, the installed Phase 10.3 image as baseline, Phase 10
        as the secondary, inside the 111-sector window, patch 0015 and the image as built"""
        man = GIT_MAN
        p103 = sp.read_manifest(os.path.join(ROOT, "hardware", "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"))
        self.assertTrue(man["approval-status"].startswith("PROPOSED"))
        self.assertTrue(man["verification-status"].startswith("PENDING"))
        self.assertEqual(man["baseline-app-sha256"], p103["image-sha256"])
        self.assertEqual(man["baseline-app-size"], p103["image-size"])
        self.assertEqual(man["baseline-firmware-git"], p103["firmware-git"])
        self.assertEqual(man["baseline-merged-sha256"],
                         "0a261aa46c94357fcda52dd2b6e2d6a5070bc2bfa79c2b3d8055a222bd92a756")
        self.assertEqual(man["baseline-progmem-sha256"],
                         "60aa73a60e0b4b7fba80560df45145497b5e1e6cfdc95d53f03842ebe8b1a015")
        self.assertEqual(man["secondary-merged-sha256"], p103["baseline-merged-sha256"])
        self.assertEqual(man["secondary-app-sha256"], p103["baseline-app-sha256"])
        self.assertEqual((man["keep-from"], man["update-sectors-max"], man["codec-slot"]), ("0x7B000", "111", "0xE8000"))
        self.assertLessEqual(-(-int(man["image-size"]) // 0x1000), 111)
        patch = os.path.join(ROOT, "firmware", "patches", "rx-only-capplus",
                             "0015-Capacity-Plus-receive-only-rest-channel-observer-CON.patch")
        with open(patch, "rb") as f:
            self.assertEqual(sha(f.read()), man["patch-0015-sha256"])
        with open(patch, encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("From " + man["firmware-git"]))
        built = os.path.join(ROOT, "build", PILOT)
        if os.path.exists(built):
            with open(built, "rb") as f:
                b = f.read()
            self.assertEqual(sha(b), man["image-sha256"], "build/%s is not the manifest's image" % PILOT)
            self.assertEqual(str(len(b)), man["image-size"])
            old = os.path.join(ROOT, "build", P103_PKG)
            if os.path.exists(old):
                with open(old, "rb") as f:
                    self.assertEqual(str(len(pp.sector_diff(f.read(), b))), man["update-sectors-expected"])

    def test_cli(self):
        wd = self.wd
        with tempfile.TemporaryDirectory() as d:
            fw, out = os.path.join(d, "fw"), os.path.join(d, "out")
            os.makedirs(fw)
            paths = {}
            for name, b in (("progmem.bin", wd["backup"]), ("fw/expected_p103_progmem.bin", wd["now"]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr-p103_codec.bin", wd["installed"]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr-p10_codec.bin", wd["sec"]),
                            ("fw/expected_p10_progmem.bin", wd["p10_now"]),
                            ("fw/app_from_dump.bin", wd["backup"][0xC000:]), ("pilot.bin", wd["pilot"])):
                paths[name] = os.path.join(d, name)
                with open(paths[name], "wb") as f:
                    f.write(b)
            mans = {}
            for k, kv in (("m", wd["man"]), ("p", wd["p103man"]), ("u", wd["uman"]), ("c", wd["cman"])):
                mans[k] = os.path.join(d, k + ".txt")
                with open(mans[k], "w") as f:
                    f.write("".join("%s: %s\n" % x for x in kv.items()))
            argv = ["--upstream", UP, "--progmem", paths["progmem.bin"], "--fw", fw, "--image", paths["pilot.bin"],
                    "--out", out, "--manifest", mans["m"], "--p103-manifest", mans["p"], "--update-manifest", mans["u"],
                    "--codec-manifest", mans["c"]]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cp.main(argv)
            self.assertEqual(rc, 0, buf.getvalue())
            with open(os.path.join(out, cp.NAMES["prep"])) as f:
                text = f.read()
            self.assertIn(cp.NAMES["ready"], text)
            self.assertIn("PROPOSED", text)
            self.assertIn("rollback-image-sha256: %s" % sha(wd["installed"]), text)
            self.assertIn("recovery-image-sha256: %s" % sha(wd["sec"]), text)
            self.assertIn("keep-from: 0x7B000", text)
            self.assertIn("expected_capplus_progmem.bin", text)
            self.assertNotIn("Phase 9", text)
            with open(os.path.join(out, cp.NAMES["update"]), "rb") as f:
                self.assertEqual(f.read(), wd["merged"])
            with open(os.path.join(out, cp.NAMES["expected"]), "ab") as f:
                f.write(b"x")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cp.main(argv), 1)          # a different file is never overwritten
            os.remove(paths["fw/expected_p103_progmem.bin"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cp.main(argv), 2)
            bad = list(argv)
            bad[bad.index("--out") + 1] = os.path.join(ROOT, "build", "capplus-prep-test")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cp.main(bad)                                # inside the Git tree: refused before anything is read
            self.assertFalse(os.path.exists(bad[bad.index("--out") + 1]))


if __name__ == "__main__":
    unittest.main()
