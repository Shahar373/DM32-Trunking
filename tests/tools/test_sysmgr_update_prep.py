# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-sysmgr-update-prep.py: the Phase 10 update from the installed integrated image (Phase 9 application +
codec slot) to the Phase 10 application with the same slot, its interruption, the rollback to the installed image, the
refusals, the older fallback and the return to stock, rehearsed with upstream's real stubtool.Radio on its FakeRadio.
The codec is synthetic (random bytes in the NRF-049 profile's layout, merged by upstream's own hrc7000_codec.merge);
the backup and the data flash are synthetic. The application images are the built ones when build/ holds them (the
lab image from build/fw-variants, the Phase 9 and Phase 10 images from their packages), stand-ins otherwise. No stock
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
import stubtool  # noqa: E402
import hrc7000_codec as hc  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


up = load("sysmgrupdate", "dm32-sysmgr-update-prep.py")
sp = up.sp
w = load("dm32stub4", "dm32-stubtool.py")
NRF = [p for p in hc.PROFILES.values() if p["name"] == "DM32.01.01.049 NRF build"][0]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def standin(seed, size, built=None):
    if built and os.environ.get("DM32_STANDINS_ONLY") != "1" and os.path.exists(os.path.join(ROOT, "build", built)):
        with open(os.path.join(ROOT, "build", built), "rb") as f:
            return f.read()
    r = random.Random(seed)       # RadioFoundry's start word and board name, then random bytes
    return bytes.fromhex("80c02070") + b"RadioFoundry\0DM-32UV\0" + bytes(r.randrange(256) for _ in range(size))


def window(p9, p10):
    return 0xC000 + -(-max(len(p9), len(p10)) // 0x1000) * 0x1000


def make_world():
    r = random.Random(29)
    backup = bytearray(r.randrange(256) for _ in range(0x100000))
    backup[0xC000:0xC006] = bytes.fromhex("2c1101c02064")
    backup[0xE7000:] = b"\xff" * (0x100000 - 0xE7000)
    backup = bytes(backup)
    lab = standin(3, 435_700, "fw-variants/rx-only-lab/rfoundry_dm32.bin")
    p9 = standin(4, 442_500, "install-package/dm32-rx-only-sysmgr-bbcce04a/rfoundry_dm32_rx-only-sysmgr.bin")
    p10 = standin(5, 449_400, "install-package/dm32-rx-only-sysmgr-p10-4e1d0140/rfoundry_dm32_rx-only-sysmgr-p10.bin")
    if p9 == p10:
        p10 = standin(5, 449_400)
    code = bytearray(r.randrange(256) for _ in range(NRF["code"][1]))
    struct.pack_into("<2I", code, 0, *hc.CODEC_SIG)
    code = bytes(code)
    tables = bytes(r.randrange(256) for _ in range(NRF["tables"][1]))
    codec_img = hc.merge(lab, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    installed = hc.merge(p9, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    p10_merged = hc.merge(p10, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    codec_state = sp.write_over(sp.write_over(backup, lab), codec_img)
    now = sp.write_over(codec_state, installed)
    cman = {"codec-image-sha256": sha(codec_img), "codec-code-sha256": sha(code), "codec-tables-sha256": sha(tables)}
    sman = {"image-sha256": sha(p9), "image-size": str(len(p9))}
    uman = {"image-sha256": sha(p10), "image-size": str(len(p10)), "baseline-app-sha256": sha(p9),
            "baseline-merged-sha256": sha(installed), "keep-from": "0x%X" % window(p9, p10),
            "update-sectors-max": str((window(p9, p10) - 0xC000) // 0x1000)}
    return dict(backup=backup, p9=p9, p10=p10, codec_img=codec_img, installed=installed, p10_merged=p10_merged,
                codec_state=codec_state, now=now, cman=cman, sman=sman, uman=uman)


class UpdatePrep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = make_world()
        cls.lay = sp.codec_check.board_layout(UP)

    def do_check(self, **kw):
        a = dict(backup=self.w["backup"], now=self.w["now"], app_from_dump=self.w["backup"][0xC000:],
                 installed=self.w["installed"], p10=self.w["p10"], uman=self.w["uman"], sman=self.w["sman"],
                 cman=self.w["cman"], lay=self.lay)
        a.update(kw)
        out = []
        fails, files = up.check(out=out.append, **a)
        return fails, files, out

    def test_derived_equals_merged(self):
        """The update image derived from the installed slot is what upstream's merge makes from the stock codec."""
        self.assertEqual(up.derive(self.w["p10"], self.w["installed"]), self.w["p10_merged"])

    def test_check_and_rehearse(self):
        fails, files, out = self.do_check()
        self.assertEqual(fails, 0, "\n".join(out))
        out = []
        n = up.rehearse(stubtool, w, self.w["backup"], self.w["now"], self.w["installed"], self.w["backup"][0xC000:],
                        files, int(self.w["uman"]["keep-from"], 0), (self.w["codec_img"], self.w["codec_state"]), out.append)
        text = "\n".join(out)
        self.assertEqual(n, 0, text)
        for r in "abcdefghi":
            self.assertIn("rehearsal %s" % r, text)
        self.assertEqual(text.count("rehearsal d:"), 3)
        self.assertNotIn("[SKIP]", text)

    def test_update_touches_only_the_application(self):
        _, files, _ = self.do_check()
        after = files[up.OUT_EXPECTED]
        self.assertEqual(after[:0xC000], self.w["backup"][:0xC000])
        self.assertEqual(after[0xE8000:], self.w["now"][0xE8000:])
        win = int(self.w["uman"]["keep-from"], 0)
        self.assertTrue(all(0xC000 <= a < win for a in files["diff"]))
        self.assertLessEqual(len(files["diff"]), int(self.w["uman"]["update-sectors-max"]))
        self.assertEqual(after[win:], self.w["now"][win:])
        self.assertEqual(after[0xC000:0xC000 + len(self.w["p10"])], self.w["p10"])

    def test_refusals(self):
        bad = bytearray(self.w["installed"])
        bad[0xE8000 - 0xC000 + 200] ^= 1                     # the installed slot not the owner's codec
        bad = bytes(bad)
        self.assertGreater(self.do_check(installed=bad, uman=dict(self.w["uman"], **{"baseline-merged-sha256": sha(bad)}))[0], 0)
        self.assertGreater(self.do_check(uman=dict(self.w["uman"], **{"image-sha256": "0" * 64}))[0], 0)
        self.assertGreater(self.do_check(uman=dict(self.w["uman"], **{"baseline-merged-sha256": "0" * 64}))[0], 0)
        self.assertGreater(self.do_check(uman=dict(self.w["uman"], **{"keep-from": "0xE7000"}))[0], 0)
        self.assertGreater(self.do_check(uman=dict(self.w["uman"], **{"keep-from": "0xE8000"}))[0], 0)
        self.assertGreater(self.do_check(uman=dict(self.w["uman"], **{"update-sectors-max": "111"}))[0], 0)
        self.assertGreater(self.do_check(sman=dict(self.w["sman"], **{"image-sha256": "0" * 64}))[0], 0)
        self.assertGreater(self.do_check(now=self.w["codec_state"])[0], 0)       # the radio not at the installed image
        self.assertGreater(self.do_check(app_from_dump=self.w["backup"][0xD000:])[0], 0)
        too_big = self.w["p10"] + b"\0" * (0xE8000 - 0xC000 - len(self.w["p10"]) + 1)
        self.assertGreater(self.do_check(p10=too_big, uman=dict(self.w["uman"], **{"image-sha256": sha(too_big),
                                                                                    "image-size": str(len(too_big))}))[0], 0)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            fw, out = os.path.join(d, "fw"), os.path.join(d, "out")
            os.makedirs(fw)
            paths = {}
            for name, b in (("progmem.bin", self.w["backup"]), ("fw/expected_sysmgr_progmem.bin", self.w["now"]),
                            ("fw/app_from_dump.bin", self.w["backup"][0xC000:]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr_codec.bin", self.w["installed"]),
                            ("fw/rfoundry_dm32_rx-only-lab_codec.bin", self.w["codec_img"]),
                            ("fw/expected_codec_progmem.bin", self.w["codec_state"]),
                            ("p10.bin", self.w["p10"])):
                paths[name] = os.path.join(d, name)
                with open(paths[name], "wb") as f:
                    f.write(b)
            mans = {}
            for k, kv in (("u", self.w["uman"]), ("s", self.w["sman"]), ("c", self.w["cman"])):
                mans[k] = os.path.join(d, k + ".txt")
                with open(mans[k], "w") as f:
                    f.write("".join("%s: %s\n" % x for x in kv.items()))
            argv = ["--upstream", UP, "--progmem", paths["progmem.bin"], "--fw", fw, "--image", paths["p10.bin"],
                    "--out", out, "--update-manifest", mans["u"], "--sysmgr-manifest", mans["s"],
                    "--codec-manifest", mans["c"]]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = up.main(argv)
            self.assertEqual(rc, 0, buf.getvalue())
            with open(os.path.join(out, "PREP-SYSMGR-P10.txt")) as f:
                text = f.read()
            self.assertIn("RESULT: sysmgr Phase 10 update ready (offline)", text)
            self.assertIn("rehearsal h:", text)
            with open(os.path.join(out, up.OUT_IMAGE), "rb") as f:
                self.assertEqual(f.read(), self.w["p10_merged"])
            # run again: identical files are left alone, a different one is not overwritten
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(up.main(argv), 0)
            with open(os.path.join(out, up.OUT_EXPECTED), "ab") as f:
                f.write(b"x")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(up.main(argv), 1)


if __name__ == "__main__":
    unittest.main()
