# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-sysmgr-p109-prep.py (PROPOSED): the update from the installed Phase 10.3 image to Phase 10.9, profile A
(rx-only-sysmgr.cfg) or B (rx-only-diag.cfg), with the same codec slot, the 111-sector window (--keep-from 0x7B000),
the primary rollback to Phase 10.3, the secondary recovery to Phase 10, every interruption, the refusals and the return
to stock, rehearsed with upstream's real stubtool.Radio on its FakeRadio. The codec, backup and data flash are
synthetic; the application images are the built ones when build/ holds them, stand-ins of the same sizes otherwise.
No stock file, codec or radio."""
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


pq = load("sysmgrp109", "dm32-sysmgr-p109-prep.py")
pp = pq.p103
sp = pq.sp
w = load("dm32stub109", "dm32-stubtool.py")
NRF = tu.NRF
P10_PKG = "install-package/dm32-rx-only-sysmgr-p10-4e1d0140/rfoundry_dm32_rx-only-sysmgr-p10.bin"
P103_PKG = "install-package/dm32-rx-only-sysmgr-p103-7ef684f5/rfoundry_dm32_rx-only-sysmgr-p103.bin"
BUILT = {"A": "fw-variants/rx-only-sysmgr/rfoundry_dm32.bin", "B": "fw-variants/rx-only-diag/rfoundry_dm32.bin"}
SIZE = {"A": 454_392, "B": 449_620}
REAL = {"p10": "4e1d0140dfb544cfe1e6bc9f5137fc26673726567447d9b5e7f195969b9f0765",
        "p103": "7ef684f5eaabdcef1feae4ee6510b2266ff12569151add1a6ffc47c90e612ee9"}
MANIFEST = os.path.join(ROOT, "hardware", "sysmgr-p109-kit", "SYSMGR_P109_MANIFEST.txt")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def image(seed, size, built, want=None):
    b = tu.standin(seed, size, built)
    if want and sha(b) != want:
        b = tu.standin(seed, size)
    return b


def window(*apps):
    return 0xC000 + max(-(-len(a) // 0x1000) for a in apps) * 0x1000


def make_world(profile):
    r = random.Random(109)
    backup = bytearray(r.randrange(256) for _ in range(0x100000))
    backup[0xC000:0xC006] = bytes.fromhex("2c1101c02064")
    backup[0xE7000:] = b"\xff" * (0x100000 - 0xE7000)
    backup = bytes(backup)
    lab = tu.standin(3, 435_700, "fw-variants/rx-only-lab/rfoundry_dm32.bin")
    p10 = image(5, 449_576, P10_PKG, REAL["p10"])
    p103 = image(6, 451_196, P103_PKG, REAL["p103"])
    p109 = image(7 if profile == "A" else 8, SIZE[profile], BUILT[profile])
    code = bytearray(r.randrange(256) for _ in range(NRF["code"][1]))
    struct.pack_into("<2I", code, 0, *hc.CODEC_SIG)
    code = bytes(code)
    tables = bytes(r.randrange(256) for _ in range(NRF["tables"][1]))

    def merge(app):
        return hc.merge(app, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    codec_img, sec, installed, merged = merge(lab), merge(p10), merge(p103), merge(p109)
    codec_state = sp.write_over(sp.write_over(backup, lab), codec_img)
    p10_now = sp.write_over(codec_state, sec)
    now = sp.write_over(p10_now, installed)
    win = window(p10, p103, p109)
    x = profile.lower()
    cman = {"codec-image-sha256": sha(codec_img), "codec-code-sha256": sha(code), "codec-tables-sha256": sha(tables)}
    uman = {"image-sha256": sha(p10), "image-size": str(len(p10))}                    # SYSMGR_UPDATE_MANIFEST.txt
    p103man = {"image-sha256": sha(p103), "image-size": str(len(p103)), "baseline-merged-sha256": sha(sec)}
    man = {"image-sha256-" + x: sha(p109), "image-size-" + x: str(len(p109)), "variant-" + x: "test",
           "baseline-app-sha256": sha(p103), "baseline-app-size": str(len(p103)),
           "baseline-merged-sha256": sha(installed), "baseline-progmem-sha256": sha(now),
           "secondary-app-sha256": sha(p10), "secondary-merged-sha256": sha(sec), "keep-from": "0x%X" % win,
           "update-sectors-max": str((win - 0xC000) // 0x1000),
           "update-sectors-expected-" + x: str(len(pp.sector_diff(p103, p109))),
           "approval-status": "PROPOSED (test)"}
    return dict(backup=backup, p10=p10, p103=p103, p109=p109, codec_img=codec_img, codec_state=codec_state, sec=sec,
                installed=installed, merged=merged, p10_now=p10_now, now=now, cman=cman, uman=uman, p103man=p103man,
                man=man, win=win, profile=profile)


def data(wd, **kw):
    d = dict(backup=wd["backup"], now=wd["now"], installed=wd["installed"], secondary=wd["sec"],
             sysmgr_now=wd["p10_now"], app_from_dump=wd["backup"][0xC000:], p103=wd["p109"])
    d.update(kw)
    return d


class P109Prep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wa, cls.wb = make_world("A"), make_world("B")
        cls.lay = sp.codec_check.board_layout(UP)

    def do_check(self, wd, d=None, **man):
        out = []
        m = pq.profile_manifest(dict(wd["man"], **man), wd["profile"])
        fails, files = pp.check(d or data(wd), m, wd["p103man"], wd["uman"], wd["cman"], self.lay, out.append)
        return fails, files, out

    def test_window_is_111_sectors(self):
        for wd in (self.wa, self.wb):
            self.assertEqual(wd["win"], 0x7B000)
        self.assertEqual(-(-len(self.wa["p109"]) // 0x1000), 111)
        self.assertEqual(-(-len(self.wb["p109"]) // 0x1000), 110)

    def test_check_and_rehearse_both_profiles(self):
        for wd in (self.wa, self.wb):
            with self.subTest(profile=wd["profile"]):
                fails, files, out = self.do_check(wd)
                self.assertEqual(fails, 0, "\n".join(out))
                out = []
                n = pp.rehearse(stubtool, w, data(wd), files, wd["win"], (wd["codec_img"], wd["codec_state"]),
                                out.append)
                text = "\n".join(out)
                self.assertEqual(n, 0, text)
                for r in "abcdefghijklmn":
                    self.assertIn("rehearsal %s" % r, text)
                after = files[pp.OUT_EXPECTED]
                self.assertEqual(after[:0xC000], wd["backup"][:0xC000])
                self.assertEqual(after[0x7B000:], wd["now"][0x7B000:])
                self.assertTrue(all(0xC000 <= a < 0x7B000 for a in files["diff"]))

    def test_refusals(self):
        wd = self.wa
        for man, d in [({"image-sha256-a": "0" * 64}, {}), ({"baseline-merged-sha256": "0" * 64}, {}),
                       ({"baseline-progmem-sha256": "0" * 64}, {}), ({"secondary-merged-sha256": "0" * 64}, {}),
                       ({"keep-from": "0x7C000"}, {}), ({"update-sectors-expected-a": "1"}, {}),
                       ({}, {"now": wd["p10_now"]}),                 # the radio is not at Phase 10.3
                       ({}, {"secondary": wd["installed"]})]:       # the secondary is not Phase 10
            with self.subTest(man=man, d=sorted(d)):
                self.assertGreater(self.do_check(wd, data(wd, **d), **man)[0], 0)
        # profile B's image against profile A's manifest keys
        self.assertGreater(self.do_check(wd, data(wd, p103=self.wb["p109"]))[0], 0)

    def test_relabel_is_single_pass(self):
        tr = pq.relabel("B")
        self.assertEqual(tr("the installed Phase 10 image; Phase 9; Phase 10.3; Phase 10.1"),
                         "the installed Phase 10.3 image; Phase 10; Phase 10.9 (profile B); Phase 10.1")
        self.assertEqual(tr("expected_p103_progmem.bin expected_p10_progmem.bin expected_sysmgr_progmem.bin"),
                         "expected_p109b_progmem.bin expected_p103_progmem.bin expected_p10_progmem.bin")

    def test_git_manifest(self):
        """The Git manifest: PROPOSED, the installed Phase 10.3 image as baseline, Phase 10 as the secondary, both
        profiles inside the 111-sector window, the built images when build/ holds them."""
        man = sp.read_manifest(MANIFEST)
        p103 = sp.read_manifest(os.path.join(ROOT, "hardware", "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"))
        self.assertTrue(man["approval-status"].startswith("PROPOSED"))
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
        for x in "ab":
            self.assertLessEqual(-(-int(man["image-size-" + x]) // 0x1000), 111)
            built = os.path.join(ROOT, "build", BUILT[x.upper()])
            if os.path.exists(built):
                with open(built, "rb") as f:
                    b = f.read()
                if sha(b) == man["image-sha256-" + x]:
                    p103_app = os.path.join(ROOT, "build", P103_PKG)
                    if os.path.exists(p103_app):
                        with open(p103_app, "rb") as f:
                            old = f.read()
                        self.assertEqual(str(len(pp.sector_diff(old, b))), man["update-sectors-expected-" + x])

    def test_cli(self):
        wd = self.wb
        with tempfile.TemporaryDirectory() as d:
            fw, out = os.path.join(d, "fw"), os.path.join(d, "out")
            os.makedirs(fw)
            paths = {}
            for name, b in (("progmem.bin", wd["backup"]), ("fw/expected_p103_progmem.bin", wd["now"]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr-p103_codec.bin", wd["installed"]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr-p10_codec.bin", wd["sec"]),
                            ("fw/expected_p10_progmem.bin", wd["p10_now"]),
                            ("fw/app_from_dump.bin", wd["backup"][0xC000:]), ("p109b.bin", wd["p109"])):
                paths[name] = os.path.join(d, name)
                with open(paths[name], "wb") as f:
                    f.write(b)
            mans = {}
            for k, kv in (("m", wd["man"]), ("p", wd["p103man"]), ("u", wd["uman"]), ("c", wd["cman"])):
                mans[k] = os.path.join(d, k + ".txt")
                with open(mans[k], "w") as f:
                    f.write("".join("%s: %s\n" % x for x in kv.items()))
            argv = ["--profile", "B", "--upstream", UP, "--progmem", paths["progmem.bin"], "--fw", fw, "--image",
                    paths["p109b.bin"], "--out", out, "--manifest", mans["m"], "--p103-manifest", mans["p"],
                    "--update-manifest", mans["u"], "--codec-manifest", mans["c"]]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = pq.main(argv)
            self.assertEqual(rc, 0, buf.getvalue())
            n = pq.names("B")
            with open(os.path.join(out, n["prep"])) as f:
                text = f.read()
            self.assertIn(n["ready"], text)
            self.assertIn("PROPOSED", text)
            self.assertIn("rollback-image-sha256: %s" % sha(wd["installed"]), text)
            self.assertIn("recovery-image-sha256: %s" % sha(wd["sec"]), text)
            self.assertIn("expected_p109b_progmem.bin", text)
            self.assertNotIn("Phase 9", text)
            with open(os.path.join(out, n["update"]), "rb") as f:
                self.assertEqual(f.read(), wd["merged"])
            with open(os.path.join(out, n["expected"]), "ab") as f:
                f.write(b"x")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pq.main(argv), 1)          # a different file is never overwritten
            os.remove(paths["fw/expected_p103_progmem.bin"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pq.main(argv), 2)


if __name__ == "__main__":
    unittest.main()
