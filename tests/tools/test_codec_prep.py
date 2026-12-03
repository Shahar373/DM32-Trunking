# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-codec-prep.py and the --keep-below guard of tools/dm32-stubtool.py: the codec install, its interruption,
the RX-only recovery and the return to stock, rehearsed with upstream's real stubtool.Radio on its FakeRadio. The codec
is synthetic (random bytes in the NRF-049 profile's layout, merged by upstream's own hrc7000_codec.merge); the backup is
synthetic (random bootloader, a stock-like application starting with the vendor entry word). No stock file, codec or
radio anywhere."""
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


cp = load("codecprep", "dm32-codec-prep.py")
w = load("dm32stub2", "dm32-stubtool.py")
LAB = os.path.join(ROOT, "build", "fw-variants", "rx-only-lab", "rfoundry_dm32.bin")
NRF = [p for p in hc.PROFILES.values() if p["name"] == "DM32.01.01.049 NRF build"][0]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def lab_image():
    if os.path.exists(LAB):
        with open(LAB, "rb") as f:
            return f.read()
    r = random.Random(3)          # a stand-in: RadioFoundry's start word, its board name as a C string (upstream's
    # image_board_check looks for "DM-32UV\0"), then random bytes
    return bytes.fromhex("80c02070") + b"RadioFoundry\0DM-32UV\0" + bytes(r.randrange(256) for _ in range(300_000))


def make_world():
    r = random.Random(32)
    backup = bytearray(r.randrange(256) for _ in range(0x100000))
    backup[0xC000:0xC006] = bytes.fromhex("2c1101c02064")     # the stock entry word
    backup[0xE7000:] = b"\xff" * (0x100000 - 0xE7000)
    backup = bytes(backup)
    lab = lab_image()
    code = bytearray(r.randrange(256) for _ in range(NRF["code"][1]))
    struct.pack_into("<2I", code, 0, *hc.CODEC_SIG)
    code = bytes(code)
    tables = bytes(r.randrange(256) for _ in range(NRF["tables"][1]))
    merged = hc.merge(lab, dict(NRF), code, tables, hc.synthetic_map(dict(NRF), code))
    man = {"image-sha256": sha(lab)}
    cman = {"app-sha256": sha(lab), "codec-image-sha256": sha(merged), "codec-image-size": str(len(merged)),
            "codec-code-sha256": sha(code), "codec-code-len": str(len(code)), "codec-tables-sha256": sha(tables),
            "codec-tables-len": str(len(tables)), "recovery-sha256": sha(cp.recovery_image(lab)), "keep-below": "0x77000"}
    installed = cp.write_over(backup, lab)
    return backup, lab, merged, installed, man, cman


class CodecPrep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backup, cls.lab, cls.merged, cls.installed, cls.man, cls.cman = make_world()
        cls.lay = cp.codec_check.board_layout(UP)
        cls.keep = 0xC000 + -(-len(cls.lab) // 0x1000) * 0x1000

    def do_check(self, **kw):
        args = dict(backup=self.backup, installed=self.installed, app_from_dump=self.backup[0xC000:], lab=self.lab,
                    merged=self.merged, man=self.man, cman=self.cman, lay=self.lay)
        args.update(kw)
        out = []
        fails, files = cp.check(out=out.append, **args)
        return fails, files, out

    def test_check_and_rehearse(self):
        fails, files, out = self.do_check()
        self.assertEqual(fails, 0, "\n".join(out))
        out = []
        self.assertEqual(cp.rehearse(stubtool, w, self.backup, self.installed, self.lab, self.merged, files,
                                     self.keep, out.append), 0, "\n".join(out))
        text = "\n".join(out)
        for r in "abcdef":
            self.assertIn("rehearsal %s" % r, text)

    def test_expected_layout(self):
        _, files, _ = self.do_check()
        c = files["expected_codec_progmem.bin"]
        self.assertEqual(c[:0xC000], self.backup[:0xC000])
        self.assertEqual(c[0xC000:0xC000 + len(self.lab)], self.lab)
        self.assertEqual(c[0xE8000:0xE8004], b"DDRC")
        self.assertEqual(files["expected_recovery_progmem.bin"][self.keep:], b"\xff" * (0x100000 - self.keep))
        self.assertEqual(len(files["rx-only-recovery.bin"]), 0xF4000)

    def test_check_refusals(self):
        bad = bytearray(self.merged)
        bad[50] ^= 1
        self.assertGreater(self.do_check(merged=bytes(bad))[0], 0)
        self.assertGreater(self.do_check(installed=self.backup)[0], 0)          # radio not as the lab install left it
        self.assertGreater(self.do_check(cman=dict(self.cman, **{"codec-image-sha256": "0" * 64}))[0], 0)
        self.assertGreater(self.do_check(cman=dict(self.cman, **{"codec-code-sha256": "0" * 64}))[0], 0)
        self.assertGreater(self.do_check(app_from_dump=self.backup[0xC000:-1] + b"\0")[0], 0)

    def test_keep_below_front_end(self):
        """Through the front end's own command line and upstream's real main(), its port opened on a FakeRadio: refused
        over the stock flash (exit 2, nothing written), done over the installed lab image (exit 0)."""
        univ = stubtool.stub_univ_image()
        lay = stubtool.univ_layout(univ)
        for flash, want_rc in ((self.backup, 2), (self.installed, 0)):
            fake = stubtool.FakeRadio({"progmem": bytes(flash), "q128": b"\xff" * 0x1000000},
                                      stub_len=(len(univ) + stubtool.BLOCK - 1) // stubtool.BLOCK * stubtool.BLOCK)
            fake.univ = {"run": 0x30000, "end": lay[1], "board": 0, "flags": 0, "honor": True}
            saved = stubtool.open_port
            with tempfile.TemporaryDirectory() as d:
                img = os.path.join(d, "codec.bin")
                with open(img, "wb") as f:
                    f.write(self.merged)
                out = []
                stubtool.open_port = lambda serial, path: fake
                try:
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        rc = w.main(["--upstream", UP, "COM9", "--board", "dm32", "--slow-cable", "--baud", "off",
                                     "--write-app", img, "--keep-below", "0x%X" % self.keep], out=out.append, st=stubtool)
                finally:
                    stubtool.open_port = saved
            text = "\n".join(out)
            self.assertEqual(rc, want_rc, text)
            if want_rc == 2:
                self.assertEqual(fake.images["progmem"], self.backup)
                self.assertNotIn("WRITE BEGINS", text)
                self.assertIn("NOT WRITTEN", text)
            else:
                self.assertEqual(fake.images["progmem"], cp.write_over(self.installed, self.merged))

    def test_keep_below_args(self):
        self.assertEqual(w.take_keep_below(["--write-app", "x", "--keep-below", "0x77000"]), (["--write-app", "x"], 0x77000))
        for bad in (["--write-app", "x", "--keep-below", "0x77001"], ["--write-app", "x", "--keep-below=0x1000"],
                    ["--keep-below", "0x77000"], ["--write-app", "x", "--keep-below", "zz"]):
            with self.assertRaises(w.Refused):
                w.take_keep_below(bad)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            fw = os.path.join(d, "fw")
            os.makedirs(fw)
            paths = {}
            for name, b in (("progmem.bin", self.backup), ("fw/expected_progmem.bin", self.installed),
                            ("fw/app_from_dump.bin", self.backup[0xC000:]), ("lab.bin", self.lab),
                            ("codec.bin", self.merged)):
                paths[name] = os.path.join(d, name)
                with open(paths[name], "wb") as f:
                    f.write(b)
            m1, m2 = os.path.join(d, "MANIFEST.txt"), os.path.join(d, "CODEC_MANIFEST.txt")
            with open(m1, "w") as f:
                f.write("image-sha256: %s\n" % self.man["image-sha256"])
            with open(m2, "w") as f:
                f.write("".join("%s: %s\n" % kv for kv in self.cman.items()).replace("keep-below: 0x77000",
                                                                                     "keep-below: 0x%X" % self.keep))
            argv = ["--upstream", UP, "--progmem", paths["progmem.bin"], "--fw", fw, "--image", paths["lab.bin"],
                    "--codec-image", paths["codec.bin"], "--out", fw, "--manifest", m1, "--codec-manifest", m2]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cp.main(argv)
            self.assertEqual(rc, 0, buf.getvalue())
            with open(os.path.join(fw, "PREP-CODEC.txt")) as f:
                prep = f.read()
            self.assertIn("RESULT: codec install ready (offline)", prep)
            self.assertIn("codec-image-sha256: %s" % self.cman["codec-image-sha256"], prep)
            with open(os.path.join(fw, "rx-only-recovery.bin"), "rb") as f:
                self.assertEqual(sha(f.read()), self.cman["recovery-sha256"])

    def test_repo_manifest(self):
        """CODEC_MANIFEST.txt agrees with MANIFEST.txt, the codec map, and the lab image when built."""
        cman = cp.read_manifest(os.path.join(ROOT, "hardware", "install-kit", "CODEC_MANIFEST.txt"))
        man = cp.read_manifest(os.path.join(ROOT, "hardware", "install-kit", "MANIFEST.txt"))
        self.assertEqual(cman["app-sha256"], man["image-sha256"])
        import json
        with open(os.path.join(UP, "tools", "rfoundry", "rfoundry", "codec_maps", "dm32", "dm32-nrf-049.json")) as f:
            m = json.load(f)
        self.assertEqual(cman["codec-code-sha256"], m["code"]["sha256"])
        self.assertEqual(int(cman["codec-code-len"]), m["code"]["len"])
        def find(o):
            if isinstance(o, dict):
                if o.get("id") == "tables":
                    return o
                o = list(o.values())
            if isinstance(o, list):
                for x in o:
                    r = find(x)
                    if r:
                        return r
            return None
        tab = find(m)
        self.assertIsNotNone(tab)
        self.assertEqual(cman["codec-tables-sha256"], tab["sha256"])
        self.assertEqual(int(cman["codec-tables-len"]), tab["len"])
        # the merged size the owner reported = application + padding + slot (header, code, tables, 3 relocations)
        self.assertEqual(int(cman["codec-image-size"]), 0xE8000 - 0xC000 + 128 + 83456 + 12152 + 3 * 4)
        self.assertEqual(int(cman["keep-below"], 0), 0xC000 + -(-int(man.get("image-size", "435768")) // 0x1000) * 0x1000)
        if os.path.exists(LAB):
            self.assertEqual(sha(cp.recovery_image(lab_image())), cman["recovery-sha256"])


if __name__ == "__main__":
    unittest.main()
