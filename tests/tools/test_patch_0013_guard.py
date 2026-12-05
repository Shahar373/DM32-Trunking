# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Patch 0013 (Tier III and DMR receive: count integrity failures apart from refusals, research/29k) changes counters
and the views that print them, nothing else, checked on the patch text itself (firmware/patches/rx-only-sysmgr/
0013-*.patch): it touches only the files listed below; in the engine it removes exactly the two crc_bad increments
that counted a good CRC, adds to crc_bad only from the standard check (t3_crc_ok, the data header's mask), adds
nothing but counters under CONFIG_DMR_RX_STATS, and no control flow; in the driver it adds only rx_* counters under
the same switch; nothing it adds names the accept-invalid-CRC option, the taken counter, a transmit call or a tune.

  python3 -m unittest -v tests.tools.test_patch_0013_guard
"""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QUEUE = os.path.join(ROOT, "firmware", "patches", "rx-only-sysmgr")
ALLOWED = {"core/debuglink/debuglink_t3.c", "core/debuglink/debuglink_view_dmrrx.c", "core/dmr/trunk/t3_ms.c",
           "core/dmr/trunk/t3_ms.h", "core/radio/radio.h", "core/radio/radio_sm.c", "docs/spec/debuglink.md",
           "docs/spec/dmr-trunking.md", "drivers/modem/hrc7000/hrc7000_dmr.c", "drivers/modem/hrc7000/hrc7000_dmr.h",
           "hal/hal_dmr_modem.h", "platform/hrc7000/dmr_glue.c", "tests/host/Makefile", "tests/host/dmrRxViewTest.c",
           "tests/host/hrc7000DmrTest.c", "tests/host/t3MsTest.c", "tests/host/t3ViewTest.c"}
STATS_IF = ("#if CONFIG_DMR_RX_STATS", "#if defined(CONFIG_DMR_RX_STATS) && CONFIG_DMR_RX_STATS", "#endif")
ENGINE_ADD = re.compile(r"^(ms->st\.(mbc_hdr|unknown|rejected|mbc_done|mbc_orphan)\b.*;|ms->st\.crc_bad \+= !crc_good;|"
                        r"bool crc_good = t3_crc_ok\(d, T3_CRC_MASK_DATA_HDR\);)$")
DRIVER_ADD = re.compile(r"^(uint32_t dt = \(rti >> 8\) & 0xFu;|e->st\.rx_(rc|usbd|dt_reserved) \+= [^;]*;)$")
FLOW = re.compile(r"\b(if|else|return|goto|break|continue|for|while|switch)\b")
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
		self.assertEqual([c for s, c in code if s == "-"], ["ms->st.crc_bad++;", "ms->st.crc_bad++;"])
		added = [c for s, c in code if s == "+"]
		self.assertEqual([c for c in added if c not in STATS_IF and not ENGINE_ADD.match(c)], [])
		self.assertEqual([c for c in added if "crc_bad" in c], ["ms->st.crc_bad += !crc_good;"])
		# What is counted as a refusal is the opposite verdict of the same check, and only in a stats build
		self.assertIn("ms->st.rejected += crc_good;", added)

	def test_driver_change(self):
		code = [c for f, s, c in hunks(patch_text()) if f == "drivers/modem/hrc7000/hrc7000_dmr.c" and c]
		self.assertEqual([c for c in code if c not in STATS_IF and not DRIVER_ADD.match(c)], [])

	def test_no_control_flow_added(self):
		bad = [(f, c) for f, s, c in hunks(patch_text()) if s == "+" and f.endswith((".c", ".h")) and
		       not f.startswith("tests/") and not c.startswith("#") and FLOW.search(c)]
		self.assertEqual(bad, [])

	def test_nothing_forbidden_added(self):
		bad = [c for f, s, c in hunks(patch_text()) if s == "+" and not f.startswith("tests/") and FORBIDDEN.search(c)]
		self.assertEqual(bad, [])

	def test_guard_catches(self):
		fake = "diff --git a/core/x.c b/core/x.c\n+\tms->st.crc_taken++;\n+\t// tune(ms) in a comment\n"
		self.assertEqual([c for f, s, c in hunks(fake) if FORBIDDEN.search(c)], ["ms->st.crc_taken++;"])


if __name__ == "__main__":
	unittest.main()
