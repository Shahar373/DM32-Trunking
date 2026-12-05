# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Patch 0012 (frequency diagnostics) is read-only and leaves transmit alone, checked on the patch text itself
(firmware/patches/rx-only-sysmgr/0012-*.patch), so the check holds whatever builds: no line it adds writes a
register or a bus, sets the trim or retunes, and no hunk sits in a transmit function or the trim's. The patches
before it are unchanged in the queue (their hashes are in the Phase 10.9 manifest).

  python3 -m unittest -v tests.tools.test_patch_0012_guard
"""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QUEUE = os.path.join(ROOT, "firmware", "patches", "rx-only-sysmgr")

# Calls that write a register, a bus or the radio's tuning, or key the transmitter
WRITES = re.compile(r"\b(hrc7000_wr|hrc7000_codec_wr|hrc7000_audio_bits|fd6818_write|fd6818_set_\w+|rfbus_write|"
		    r"radio_set_ref_trim|ref_trim\s*\(|synth_hz\s*\(|pa_key|pa_ramp|tx_off\s*\(|burst_on|burst_switch|"
		    r"hrc_rfburst_arm|hrc_dac_b_power|DAC_DATA_[ABC]\s*=|REG32\s*\()")
# Functions of the board's radio whose bodies a hunk must not touch: transmit, keying, the trim
TX_FUNCS = ("tx", "tx_off", "tx_end", "burst_on", "burst_off", "burst_switch", "synth_hz", "ref_trim", "pa_key",
	    "pa_ramp", "pa_select", "keyup_plan", "drive_set", "tx_tone", "tx_tail", "tx_tone_key", "dmr_tx_end",
	    "fm_key_down", "dmr_disarm")


def patch_text():
	files = glob.glob(os.path.join(QUEUE, "0012-*.patch"))
	assert len(files) == 1, files
	with open(files[0], encoding="utf-8") as fh:
		return fh.read()


def added_lines(text):
	"""Code lines the patch adds outside tests/ (a host test's fake hooks are named like the real ones)."""
	out = []
	in_test = False
	for line in text.splitlines():
		if line.startswith("diff --git a/"):
			in_test = line.split()[2].startswith("a/tests/")
		elif line.startswith("+") and not line.startswith("+++") and not in_test:
			body = line[1:]
			code = body.split("//", 1)[0]	# comments may name a call
			out.append(code)
	return out


def files_changed(text):
	return re.findall(r"^diff --git a/(\S+) b/", text, re.M)


class Guard(unittest.TestCase):
	def test_no_writes_added(self):
		bad = [l for l in added_lines(patch_text()) if WRITES.search(l)]
		self.assertEqual(bad, [], "patch 0012 adds a write or a transmit call")

	def test_guard_catches(self):
		# Negative control: the scan sees a write, a trim and a retune in added code, and ignores tests and comments
		fake = ("diff --git a/boards/x/r.c b/boards/x/r.c\n+\thrc7000_wr(&modem, C7_RF_MODE, 0);\n"
			"+\tradio_set_ref_trim(-8300);\n+\tfd6818_set_freq(&fd, hz);\n+\t// rfbus_write would be wrong\n"
			"diff --git a/tests/host/t.c b/tests/host/t.c\n+static void tx_off(void) {}\n")
		self.assertEqual(len([l for l in added_lines(fake) if WRITES.search(l)]), 3)

	def test_tx_functions_untouched(self):
		text = patch_text()
		# The hunk header names the function the hunk sits in (git's funcname): none may be a transmit one
		for fn in re.findall(r"^@@ [^@]+ @@ (.*)$", text, re.M):
			m = re.search(r"\b(\w+)\s*\(", fn)
			if m:
				self.assertNotIn(m.group(1), TX_FUNCS, f"a hunk in {fn!r}")

	def test_board_hook_reads_only(self):
		text = patch_text()
		start = text.index("+static void freq_sample(freq_diag_raw_t *r)")
		body = text[start:text.index("+}\n", start)]
		calls = set(re.findall(r"\b(\w+)\s*\(", body.replace("+static void freq_sample", ""))) - {"if", "sizeof"}
		self.assertEqual(calls - {"hal_millis", "hrc7000_rd", "hrc7000_phase_max", "hrc7000_phase_min",
					  "hrc7000_phase_limit", "rfbus_read"}, set())

	def test_scope(self):
		changed = set(files_changed(patch_text()))
		allowed = {"boards/db25d/diag_db25d.c", "boards/db25d/dmr_db25d.c", "boards/dm32/radio_dm32.c",
			   "boards/rt10/diag_rt10.c", "boards/rt10/dmr_rt10.c", "config/features.mk", "core/config.h",
			   "core/debuglink/debuglink.h", "core/debuglink/debuglink_t3.c", "core/debuglink/debuglink_view.c",
			   "core/debuglink/debuglink_view_freqdiag.c", "core/radio/freq_diag.c", "core/radio/freq_diag.h",
			   "docs/spec/debuglink.md", "docs/spec/modem-hrc7000.md", "drivers/modem/hrc7000/hrc7000.h",
			   "hal/hal_radio.h", "tests/host/Makefile", "tests/host/freqDiagTest.c",
			   "tests/host/freqDiagViewTest.c", "tests/host/t3ViewTest.c", "tools/rfoundry_debug.py"}
		self.assertEqual(changed - allowed, set())
		# Nothing in the CRC, access, trunking or no-RF code
		for f in changed:
			self.assertFalse(f.startswith(("core/dmr/", "core/fec/", "platform/")), f)

	def test_off_by_default(self):
		text = patch_text()
		self.assertIn("+CONFIG_FREQ_DIAG ?= n", text)
		self.assertIn("+#define CONFIG_FREQ_DIAG\t\t0", text)

	def test_queue(self):
		names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(QUEUE, "*.patch")))
		# 0012 sits after 0001..0011; later patches (0013 on) may follow it
		self.assertEqual([n[:4] for n in names][:12], [f"{i:04d}" for i in range(1, 13)])


if __name__ == "__main__":
	unittest.main()
