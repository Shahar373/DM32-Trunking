# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Patch 0013 (Tier III crc_bad counts a data header only when its CRC fails) changes a counter, nothing else,
checked on the patch text itself (firmware/patches/rx-only-sysmgr/0013-*.patch): it touches only the engine, its
header comment, the spec and the engine's unit test; the one code line it changes in the engine adds to crc_bad from
the standard check (t3_crc_ok, the data header's mask) and nothing it adds names the accept-invalid-CRC option, the
taken counter, a transmit call or a tune.

  python3 -m unittest -v tests.tools.test_patch_0013_guard
"""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QUEUE = os.path.join(ROOT, "firmware", "patches", "rx-only-sysmgr")
ALLOWED = {"core/dmr/trunk/t3_ms.c", "core/dmr/trunk/t3_ms.h", "docs/spec/dmr-trunking.md", "tests/host/t3MsTest.c"}
FORBIDDEN = re.compile(r"ACCEPT_BAD_CRC|crc_taken|rx_seen|unverified|\btx\w*\s*\(|tune\s*\(|send\w*\s*\(|ra_\w+\s*\(")


def patch_text():
	files = glob.glob(os.path.join(QUEUE, "0013-*.patch"))
	assert len(files) == 1, files
	with open(files[0], encoding="utf-8") as fh:
		return fh.read()


def hunks(text):
	"""(file, sign, code) for each changed line, comments dropped."""
	out = []
	cur = None
	for line in text.splitlines():
		if line.startswith("diff --git a/"):
			cur = line.split()[2][2:]
		elif cur and line[:1] in ("+", "-") and not line.startswith(("+++", "---")):
			out.append((cur, line[0], line[1:].split("//", 1)[0].strip()))
	return out


class Guard(unittest.TestCase):
	def test_files(self):
		files = set(re.findall(r"^diff --git a/(\S+) b/", patch_text(), re.M))
		self.assertEqual(files, ALLOWED)

	def test_engine_change(self):
		code = [(s, c) for f, s, c in hunks(patch_text()) if f == "core/dmr/trunk/t3_ms.c" and c]
		self.assertEqual(code, [("-", "ms->st.crc_bad++;"),
					("+", "ms->st.crc_bad += !t3_crc_ok(d, T3_CRC_MASK_DATA_HDR);")])

	def test_nothing_forbidden_added(self):
		bad = [c for f, s, c in hunks(patch_text()) if s == "+" and not f.startswith("tests/") and FORBIDDEN.search(c)]
		self.assertEqual(bad, [])

	def test_guard_catches(self):
		fake = "diff --git a/core/x.c b/core/x.c\n+\tms->st.crc_taken++;\n+\t// tune(ms) in a comment\n"
		self.assertEqual([c for f, s, c in hunks(fake) if FORBIDDEN.search(c)], ["ms->st.crc_taken++;"])


if __name__ == "__main__":
	unittest.main()
