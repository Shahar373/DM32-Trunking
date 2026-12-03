# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""The stable baseline (hardware/install-kit/BASELINE.md) and the manifests the kits trust agree; the upstream pin is
the baseline's. A change to any of them is a new baseline and must update BASELINE.md in the same commit."""
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KIT = os.path.join(ROOT, "hardware", "install-kit")


def kv(path, block_only=False):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if block_only:
        text = re.search(r"```\n(.*?)```", text, re.S).group(1)
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([a-z0-9-]+):\s*(\S+)", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


class Baseline(unittest.TestCase):
    def setUp(self):
        self.base = kv(os.path.join(KIT, "BASELINE.md"), block_only=True)
        self.man = kv(os.path.join(KIT, "MANIFEST.txt"))
        self.cman = kv(os.path.join(KIT, "CODEC_MANIFEST.txt"))

    def test_lab_image(self):
        self.assertEqual(self.man["image-sha256"], self.base["lab-image-sha256"])
        self.assertEqual(self.cman["app-sha256"], self.base["lab-image-sha256"])

    def test_codec_image(self):
        for k in ("codec-image-sha256", "recovery-sha256", "codec-id", "keep-below"):
            self.assertEqual(self.cman[k], self.base[k], k)

    def test_upstream_pin(self):
        with open(os.path.join(ROOT, "upstream", "RadioFoundry.pin")) as f:
            self.assertEqual(f.read().split()[0], self.base["upstream-pin"])


if __name__ == "__main__":
    unittest.main()
