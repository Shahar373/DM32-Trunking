# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Patch 0014 (DMR soft combining: keep sums to one receive context, take a stage only whole, research/29l) checked on
the patch text itself (firmware/patches/rx-only-sysmgr/0014-*.patch): it touches only the combiner, the two drivers
that feed it, its spec section and its tests; in the drivers it adds only the receive context (rx_ctx, soft_ctx) and
passes it to the take; nothing it adds sets crc_ok, names the accept-invalid-CRC option, a transmit call or a tune,
and the combiner keeps refusing to offer a burst's own decode.

  python3 -m unittest -v tests.tools.test_patch_0014_guard
"""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QUEUE = os.path.join(ROOT, "firmware", "patches", "rx-only-sysmgr")
ALLOWED = {"core/dmr/fec/dmrSoftComb.c", "core/dmr/fec/dmrSoftComb.h", "docs/spec/dmr-modem.md",
           "drivers/modem/hrc7000/hrc7000_dmr.c", "drivers/modem/hrc7000/hrc7000_dmr.h",
           "drivers/modem/hrc_common/hrc6000_dmr.c", "drivers/modem/hrc_common/hrc6000_dmr.h",
           "tests/host/dmrSoftCombTest.c", "tests/host/hrc7000DmrTest.c"}
DRIVER_ADD = re.compile(r"^(e->rx_ctx\+\+;|slot->soft_ctx = e->rx_ctx;|uint8_t (rx_ctx|soft_ctx);|"
                        r"\(void\)dmrSoftCombTake\(c, s->soft_tag, s->soft_ctx, burst->ts == 2 \? 1u : 0u, "
                        r"burst->payload\);)$")
FORBIDDEN = re.compile(r"crc_ok\s*=|ACCEPT_BAD_CRC|crc_taken|rx_seen|unverified|\btx\w*\s*\(|tune\s*\(|send\w*\s*\(")


def patch_text():
	files = glob.glob(os.path.join(QUEUE, "0014-*.patch"))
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

	def test_driver_change(self):
		for f in ("drivers/modem/hrc7000/hrc7000_dmr", "drivers/modem/hrc_common/hrc6000_dmr"):
			code = [(s, c) for g, s, c in hunks(patch_text()) if g.startswith(f) and c]
			self.assertEqual([c for s, c in code if s == "+" and not DRIVER_ADD.match(c)], [], f)
			self.assertEqual([c for s, c in code if s == "-" and "dmrSoftCombTake" not in c], [], f)

	def test_nothing_forbidden_added(self):
		bad = [c for f, s, c in hunks(patch_text()) if s == "+" and not f.startswith("tests/") and FORBIDDEN.search(c)]
		self.assertEqual(bad, [])

	def test_own_decode_still_refused(self):
		# The combiner offers only a joined set's decode, never one burst's: the line that refuses a new set stays
		removed = [c for f, s, c in hunks(patch_text()) if s == "-" and f == "core/dmr/fec/dmrSoftComb.c"]
		self.assertNotIn("if (set == NULL) {", removed)

	def test_guard_catches(self):
		fake = "diff --git a/core/x.c b/core/x.c\n+\tb->crc_ok = true;\n+\t// tune(ms) in a comment\n"
		self.assertEqual([c for f, s, c in hunks(fake) if FORBIDDEN.search(c)], ["b->crc_ok = true;"])


if __name__ == "__main__":
	unittest.main()
