# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-sysmgr-prep.py and the --keep-from guard of tools/dm32-stubtool.py: the System Manager upgrade from the
codec baseline, its interruption, the rollback, the refusals and the return to stock, rehearsed with upstream's real
stubtool.Radio on its FakeRadio. The codec is synthetic (random bytes in the NRF-049 profile's layout, merged by
upstream's own hrc7000_codec.merge into both images); the backup and the data flash are synthetic. The application
images are the built ones when build/fw-variants holds them, stand-ins otherwise. No stock file, codec or radio."""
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


sp = load("sysmgrprep", "dm32-sysmgr-prep.py")
w = load("dm32stub3", "dm32-stubtool.py")
V = os.path.join(ROOT, "build", "fw-variants")
NRF = [p for p in hc.PROFILES.values() if p["name"] == "DM32.01.01.049 NRF build"][0]
SMAN = os.path.join(ROOT, "hardware", "sysmgr-kit", "SYSMGR_MANIFEST.txt")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def image(variant, seed, size):
    p = os.path.join(V, variant, "rfoundry_dm32.bin")
    if os.path.exists(p):
        with open(p, "rb") as f:
            return f.read()
    r = random.Random(seed)       # a stand-in: RadioFoundry's start word and board name, then random bytes
    return bytes.fromhex("80c02070") + b"RadioFoundry\0DM-32UV\0" + bytes(r.randrange(256) for _ in range(size))


def make_world():
    r = random.Random(28)
    backup = bytearray(r.randrange(256) for _ in range(0x100000))
    backup[0xC000:0xC006] = bytes.fromhex("2c1101c02064")     # the stock entry word
    backup[0xE7000:] = b"\xff" * (0x100000 - 0xE7000)
    backup = bytes(backup)
    lab, sysmgr = image("rx-only-lab", 3, 435_700), image("rx-only-sysmgr", 4, 442_500)
    code = bytearray(r.randrange(256) for _ in range(NRF["code"][1]))
    struct.pack_into("<2I", code, 0, *hc.CODEC_SIG)
    code = bytes(code)
    tables = bytes(r.randrange(256) for _ in range(NRF["tables"][1]))
    codec_img = hc.merge(lab, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    merged = hc.merge(sysmgr, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    man = {"image-sha256": sha(lab)}
    cman = {"app-sha256": sha(lab), "codec-image-sha256": sha(codec_img), "codec-code-sha256": sha(code),
            "codec-tables-sha256": sha(tables), "keep-below": "0x%X" % (0xC000 + sp.sectors(len(lab)))}
    sman = {"image-sha256": sha(sysmgr), "image-size": str(len(sysmgr)), "baseline-app-sha256": sha(lab),
            "baseline-codec-image-sha256": sha(codec_img), "keep-from": "0xE8000"}
    files = sp.expected_files(backup, lab, codec_img, merged)
    return dict(backup=backup, lab=lab, sysmgr=sysmgr, codec_img=codec_img, merged=merged, man=man, cman=cman,
                sman=sman, codec_state=files["codec_state"])


class SysmgrPrep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = make_world()
        cls.lay = sp.codec_check.board_layout(UP)

    def do_check(self, **kw):
        a = dict(backup=self.w["backup"], codec_state=self.w["codec_state"], app_from_dump=self.w["backup"][0xC000:],
                 lab=self.w["lab"], codec_img=self.w["codec_img"], sysmgr=self.w["sysmgr"], merged=self.w["merged"],
                 man=self.w["man"], cman=self.w["cman"], sman=self.w["sman"], lay=self.lay)
        a.update(kw)
        out = []
        fails, files = sp.check(out=out.append, **a)
        return fails, files, out

    def test_check_and_rehearse(self):
        fails, files, out = self.do_check()
        self.assertEqual(fails, 0, "\n".join(out))
        out = []
        keep_below = int(self.w["cman"]["keep-below"], 0)
        n = sp.rehearse(stubtool, w, self.w["backup"], self.w["lab"], self.w["codec_img"], self.w["merged"], files,
                        0xE8000, keep_below, out.append)
        text = "\n".join(out)
        self.assertEqual(n, 0, text)
        for r in "abcdefghi":
            self.assertIn("rehearsal %s" % r, text)
        self.assertEqual(text.count("rehearsal d:"), 3)

    def test_upgrade_touches_only_the_application(self):
        _, files, _ = self.do_check()
        up, base = files["expected_sysmgr_progmem.bin"], self.w["codec_state"]
        self.assertEqual(up[:0xC000], self.w["backup"][:0xC000])
        self.assertEqual(up[0xE8000:], base[0xE8000:])
        self.assertTrue(files["diff"])
        self.assertTrue(all(0xC000 <= a < 0xE8000 for a in files["diff"]))
        self.assertEqual(up[0xC000:0xC000 + len(self.w["sysmgr"])], self.w["sysmgr"])

    def test_refusals(self):
        bad = bytearray(self.w["merged"])
        bad[0xE8000 - 0xC000 + 200] ^= 1                    # a codec slot not the installed one
        self.assertGreater(self.do_check(merged=bytes(bad))[0], 0)
        bad = bytearray(self.w["merged"])
        bad[100] ^= 1                                       # an application not the manifest's
        self.assertGreater(self.do_check(merged=bytes(bad))[0], 0)
        self.assertGreater(self.do_check(codec_state=self.w["backup"])[0], 0)     # the radio not at the baseline
        self.assertGreater(self.do_check(sman=dict(self.w["sman"], **{"image-sha256": "0" * 64}))[0], 0)
        self.assertGreater(self.do_check(sman=dict(self.w["sman"], **{"keep-from": "0xE7000"}))[0], 0)
        self.assertGreater(self.do_check(cman=dict(self.w["cman"], **{"codec-image-sha256": "0" * 64}))[0], 0)
        too_big = self.w["sysmgr"] + b"\0" * (0xE8000 - 0xC000 - len(self.w["sysmgr"]) + 1)
        self.assertGreater(self.do_check(sysmgr=too_big)[0], 0)

    def test_keep_from_front_end(self):
        """Through the front end's command line and upstream's real main() on a FakeRadio: the upgrade over the lab
        image without codec is refused (exit 2, nothing written), over the codec baseline it is done (exit 0)."""
        univ = stubtool.stub_univ_image()
        lay = stubtool.univ_layout(univ)
        installed = sp.write_over(self.w["backup"], self.w["lab"])
        for flash, want in ((installed, 2), (self.w["codec_state"], 0)):
            fake = stubtool.FakeRadio({"progmem": bytes(flash), "q128": b"\xff" * 0x1000000},
                                      stub_len=(len(univ) + stubtool.BLOCK - 1) // stubtool.BLOCK * stubtool.BLOCK)
            fake.univ = {"run": 0x30000, "end": lay[1], "board": 0, "flags": 0, "honor": True}
            saved = stubtool.open_port
            with tempfile.TemporaryDirectory() as d:
                img = os.path.join(d, "sysmgr_codec.bin")
                with open(img, "wb") as f:
                    f.write(self.w["merged"])
                out = []
                stubtool.open_port = lambda serial, path: fake
                try:
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        rc = w.main(["--upstream", UP, "COM9", "--board", "dm32", "--slow-cable", "--baud", "off",
                                     "--write-app", img, "--keep-from", "0xE8000"], out=out.append, st=stubtool)
                finally:
                    stubtool.open_port = saved
            text = "\n".join(out)
            self.assertEqual(rc, want, text)
            if want == 2:
                self.assertEqual(fake.images["progmem"], installed)
                self.assertNotIn("WRITE BEGINS", text)
            else:
                self.assertEqual(fake.images["progmem"], sp.write_over(self.w["codec_state"], self.w["merged"]))

    def test_keep_from_args(self):
        self.assertEqual(w.take_keep_from(["--write-app", "x", "--keep-from", "0xE8000"]), (["--write-app", "x"], 0xE8000))
        for bad in (["--write-app", "x", "--keep-from", "0xE8001"], ["--keep-from", "0xE8000"],
                    ["--write-app", "x", "--keep-from=0x100000"]):
            with self.assertRaises(w.Refused):
                w.take_keep_from(bad)
        out = []
        rc = w.main(["--upstream", UP, "COM9", "--board", "dm32", "--write-app", "x", "--keep-below", "0xE8000",
                     "--keep-from", "0xE8000"], out=out.append, st=stubtool)
        self.assertEqual(rc, 2)
        self.assertIn("leave nothing to write", "\n".join(out))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            fw = os.path.join(d, "fw")
            os.makedirs(fw)
            paths = {}
            for name, b in (("progmem.bin", self.w["backup"]), ("fw/expected_codec_progmem.bin", self.w["codec_state"]),
                            ("fw/app_from_dump.bin", self.w["backup"][0xC000:]),
                            ("fw/rfoundry_dm32_rx-only-lab.bin", self.w["lab"]),
                            ("fw/rfoundry_dm32_rx-only-lab_codec.bin", self.w["codec_img"]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr.bin", self.w["sysmgr"]),
                            ("fw/rfoundry_dm32_rx-only-sysmgr_codec.bin", self.w["merged"])):
                paths[name] = os.path.join(d, name)
                with open(paths[name], "wb") as f:
                    f.write(b)
            mans = {}
            for k, kv in (("m", self.w["man"]), ("c", self.w["cman"]), ("s", self.w["sman"])):
                mans[k] = os.path.join(d, k + ".txt")
                with open(mans[k], "w") as f:
                    f.write("".join("%s: %s\n" % x for x in kv.items()))
            argv = ["--upstream", UP, "--progmem", paths["progmem.bin"], "--fw", fw,
                    "--image", paths["fw/rfoundry_dm32_rx-only-sysmgr.bin"],
                    "--merged", paths["fw/rfoundry_dm32_rx-only-sysmgr_codec.bin"], "--out", fw,
                    "--manifest", mans["m"], "--codec-manifest", mans["c"], "--sysmgr-manifest", mans["s"]]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = sp.main(argv)
            self.assertEqual(rc, 0, buf.getvalue())
            with open(os.path.join(fw, "PREP-SYSMGR.txt")) as f:
                text = f.read()
            self.assertIn("RESULT: sysmgr upgrade ready (offline)", text)
            self.assertIn("sysmgr-codec-image-sha256: %s" % sha(self.w["merged"]), text)
            self.assertIn("rollback-image-sha256: %s" % sha(self.w["codec_img"]), text)
            with open(os.path.join(fw, "expected_sysmgr_progmem.bin"), "rb") as f:
                self.assertEqual(f.read(), sp.write_over(self.w["codec_state"], self.w["merged"]))
            # a second run finds the same file and does not overwrite it; a tampered merge fails and writes nothing
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(sp.main(argv), 0)
            with open(paths["fw/rfoundry_dm32_rx-only-sysmgr_codec.bin"], "r+b") as f:
                f.seek(0xE8000 - 0xC000 + 300)
                f.write(b"\x00\x01")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(sp.main(argv), 1)
            # --out inside a Git working tree is refused
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                sp.main(argv[:-8] + ["--out", os.path.join(ROOT, "build", "x")] + argv[-6:])

    def test_repo_manifest(self):
        """SYSMGR_MANIFEST.txt agrees with the codec baseline's manifests (which it never changes), and with the built
        image when there is one."""
        sman = sp.read_manifest(SMAN)
        kit = os.path.join(ROOT, "hardware", "install-kit")
        man = sp.read_manifest(os.path.join(kit, "MANIFEST.txt"))
        cman = sp.read_manifest(os.path.join(kit, "CODEC_MANIFEST.txt"))
        self.assertEqual(sman["baseline-app-sha256"], man["image-sha256"])
        self.assertEqual(sman["baseline-codec-image-sha256"], cman["codec-image-sha256"])
        self.assertEqual(int(sman["keep-from"], 0), 0xE8000)
        self.assertLessEqual(0xC000 + sp.sectors(int(sman["image-size"])), 0xE8000)
        # this branch builds the Phase 10 image (SYSMGR_UPDATE_MANIFEST.txt); the Phase 9 one is in its package
        p = os.path.join(ROOT, "build", "install-package", "dm32-rx-only-sysmgr-bbcce04a", "rfoundry_dm32_rx-only-sysmgr.bin")
        if os.path.exists(p):
            with open(p, "rb") as f:
                b = f.read()
            self.assertEqual(sha(b), sman["image-sha256"])
            self.assertEqual(len(b), int(sman["image-size"]))

    def test_update_manifest(self):
        """SYSMGR_UPDATE_MANIFEST.txt (Phase 10) names the Phase 9 image as its baseline, the lab image, the older codec
        fallback and the slot, and the built rx-only-sysmgr image when there is one."""
        sman = sp.read_manifest(SMAN)
        uman = sp.read_manifest(os.path.join(os.path.dirname(SMAN), "SYSMGR_UPDATE_MANIFEST.txt"))
        kit = os.path.join(ROOT, "hardware", "install-kit")
        man = sp.read_manifest(os.path.join(kit, "MANIFEST.txt"))
        cman = sp.read_manifest(os.path.join(kit, "CODEC_MANIFEST.txt"))
        self.assertEqual(uman["baseline-app-sha256"], sman["image-sha256"])
        self.assertEqual(uman["lab-app-sha256"], man["image-sha256"])
        self.assertEqual(uman["older-fallback-codec-image-sha256"], cman["codec-image-sha256"])
        self.assertEqual(uman["baseline-merged-sha256"],
                         "af98e84331065369982bf93d9dc2cf8bb7840b61745340d26c105302a9716b9e")
        win = 0xC000 + max(sp.sectors(int(uman["image-size"])), sp.sectors(int(sman["image-size"])))
        self.assertEqual(int(uman["keep-from"], 0), win)              # the update window: 110 sectors, no more
        self.assertEqual(win, 0x7A000)
        self.assertEqual(int(uman["update-sectors-max"]), (win - 0xC000) // 0x1000)
        self.assertEqual(int(uman["codec-slot"], 0), 0xE8000)
        self.assertNotEqual(uman["image-sha256"], sman["image-sha256"])
        # the Phase 10 package image (build/fw-variants holds the current build, Phase 10.3 since the 10.2 fix)
        p = os.path.join(ROOT, "build", "install-package", "dm32-rx-only-sysmgr-p10-4e1d0140",
                         "rfoundry_dm32_rx-only-sysmgr-p10.bin")
        if os.path.exists(p):
            with open(p, "rb") as f:
                b = f.read()
            self.assertEqual(sha(b), uman["image-sha256"])
            self.assertEqual(len(b), int(uman["image-size"]))


if __name__ == "__main__":
    unittest.main()
