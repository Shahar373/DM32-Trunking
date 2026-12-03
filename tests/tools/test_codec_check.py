# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-codec-check.py on merged images made by upstream's own hrc7000_codec.merge (unmodified), with a
synthetic codec in the NRF-049 profile's layout: random bytes, no stock file and no codec anywhere. Then tampered
copies: a changed application byte, bad padding, a bad CRC, a wrong tag, a slot past the program flash."""
import contextlib
import io
import os
import random
import struct
import sys
import tempfile
import unittest
import importlib.util

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UP = os.path.join(ROOT, "upstream", "RadioFoundry")
sys.path.insert(0, os.path.join(UP, "tools"))
import hrc7000_codec as hc  # noqa: E402

spec = importlib.util.spec_from_file_location("codeccheck", os.path.join(ROOT, "tools", "dm32-codec-check.py"))
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)

LAB = os.path.join(ROOT, "build", "fw-variants", "rx-only-lab", "rfoundry_dm32.bin")
NRF = [p for p in hc.PROFILES.values() if p["name"] == "DM32.01.01.049 NRF build"][0]


def synthetic_merge(lab, tag=None):
    r = random.Random(49)
    prof = dict(NRF)
    if tag is not None:
        prof["tag"] = tag
    code = bytearray(r.randrange(256) for _ in range(prof["code"][1]))
    struct.pack_into("<2I", code, 0, *hc.CODEC_SIG)
    code = bytes(code)
    tables = bytes(r.randrange(256) for _ in range(prof["tables"][1]))
    return hc.merge(lab, prof, code, tables, hc.synthetic_map(prof, code))


def lab_image():
    if os.path.exists(LAB):
        with open(LAB, "rb") as f:
            return f.read()
    r = random.Random(1)
    return bytes(r.randrange(256) for _ in range(300_000))


class CodecCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lab = lab_image()
        cls.lay = cc.board_layout(UP)
        cls.merged = synthetic_merge(cls.lab)

    def run_check(self, merged, lab=None, lab_sha=None):
        out = []
        return cc.check(merged, self.lab if lab is None else lab, self.lay, lab_sha, out.append), out

    def test_layout_matches_board(self):
        self.assertEqual(self.lay["slot"], (0x030E8000, 0x03100000))
        self.assertEqual(self.lay["app_base"], cc.APP_BASE)

    def test_pass(self):
        fails, out = self.run_check(self.merged)
        self.assertEqual(fails, [], "\n".join(out))
        self.assertFalse(any(len(l) > 300 for l in out), "no bytes dumped")

    def test_manifest(self):
        if not os.path.exists(LAB):
            self.skipTest("lab image not built")
        sha = cc.manifest_sha(os.path.join(ROOT, "hardware", "install-kit", "MANIFEST.txt"))
        fails, _ = self.run_check(self.merged, lab_sha=sha)
        self.assertEqual(fails, [])

    def test_tampered(self):
        slot_off = self.lay["slot"][0] - cc.APP_BASE
        m = bytearray(self.merged)
        m[100] ^= 1
        self.assertTrue(any("identical" in f for f in self.run_check(bytes(m))[0]))
        m = bytearray(self.merged)
        m[len(self.lab) + 10] = 0
        self.assertTrue(any("0xFF" in f for f in self.run_check(bytes(m))[0]))
        m = bytearray(self.merged)
        m[slot_off + cc.HEADER_LEN + 50] ^= 0x80
        self.assertTrue(any("CRC" in f for f in self.run_check(bytes(m))[0]))
        m = bytearray(self.merged)
        struct.pack_into("<I", m, slot_off, 0x12345678)
        self.assertTrue(any("magic" in f for f in self.run_check(bytes(m))[0]))
        self.assertTrue(any("beyond" in f for f in self.run_check(self.merged + b"\0" * 0x20000)[0]))
        self.assertTrue(any("stock tag" in f for f in self.run_check(synthetic_merge(self.lab, tag=50))[0]))
        self.assertTrue(any("header" in f for f in self.run_check(self.lab)[0]))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            mp, lp = os.path.join(d, "m.bin"), os.path.join(d, "l.bin")
            with open(mp, "wb") as f:
                f.write(self.merged)
            with open(lp, "wb") as f:
                f.write(self.lab)
            out = []
            self.assertEqual(cc.main(["--merged", mp, "--lab", lp], out=out.append), 0)
            self.assertIn("RESULT: PASS", out[-1])
            with open(mp, "r+b") as f:
                f.seek(7)
                f.write(b"\0")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cc.main(["--merged", mp, "--lab", lp], out=out.append), 1)
            self.assertEqual(cc.main(["--merged", os.path.join(d, "none"), "--lab", lp], out=out.append), 2)


if __name__ == "__main__":
    unittest.main()
