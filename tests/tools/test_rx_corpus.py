# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.12 receive corpus (tools/dmr-rx-corpus.py, research/29k): the standards' known answers hold, every
scenario's reference layers say what its group claims, the committed corpus is what the tool writes today, and no
scenario expects a failed CRC to be taken.

  python3 -m unittest -v tests.tools.test_rx_corpus
"""
import importlib.util
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("rx_corpus", os.path.join(ROOT, "tools", "dmr-rx-corpus.py"))
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)
DATA = os.path.join(ROOT, "research", "data", "p1012-rx-corpus")


class KnownAnswers(unittest.TestCase):
	def test_all_pass(self):
		bad = [(n, d) for n, ok, d in rc.known_answers() if not ok]
		self.assertEqual(bad, [])

	def test_crc_catalogue(self):
		self.assertEqual(rc.crc16_gsm(b"123456789"), 0xCE3C)


class Layers(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.sc = {s.name: s for s in rc.scenarios()}

	def lay(self, name):
		return rc.layer_summary(self.sc[name])

	def test_valid_passes_every_layer(self):
		for name in ("valid_aloha_ts1", "valid_aloha_ts2", "valid_both_slots", "fec_correctable",
			     "slot_type_3_errors", "sync_4_errors"):
			n = self.lay(name)
			self.assertEqual(n["core_crc"], n["bursts"], name)

	def test_first_failing_layer(self):
		# (scenario, layer that must be 0 while the one before it is not)
		cases = [("sync_lost", "sync", None), ("slot_type_overload", "slot_type", "sync"),
			 ("fec_uncorrectable", "bptc", "slot_type"), ("crc_no_mask", "chip_crc", "bptc"),
			 ("crc_keyed_xor", "chip_crc", "bptc"), ("iface_bit_reversed", "core_crc", "chip_crc"),
			 ("iface_shift_one_octet", "core_crc", "chip_crc")]
		for name, fails, before in cases:
			n = self.lay(name)
			self.assertEqual(n[fails], 0, name)
			if before:
				self.assertEqual(n[before], n["bursts"], name)

	def test_no_scenario_takes_a_failed_crc(self):
		for s in self.sc.values():
			self.assertNotIn("crc_taken_min", s.expect, s.name)
			self.assertEqual(s.expect.get("crc_taken", 0), 0, s.name)

	def test_failures_never_camp(self):
		for name in ("crc_no_mask", "crc_not_inverted", "crc_swapped", "crc_mbc_mask", "crc_keyed_xor",
			     "payload_scattered", "payload_systematic", "iface_bit_reversed", "other_cc", "foreign_system"):
			self.assertEqual(self.sc[name].expect.get("state"), "hunt", name)


class Committed(unittest.TestCase):
	def test_committed_corpus_is_current(self):
		with tempfile.TemporaryDirectory() as d:
			rc.write(d)
			for f in ("corpus.txt", "corpus.json"):
				with open(os.path.join(d, f), "rb") as a, open(os.path.join(DATA, f), "rb") as b:
					self.assertEqual(a.read(), b.read(), f)

	def test_marked_synthetic(self):
		with open(os.path.join(DATA, "corpus.txt"), encoding="ascii") as fh:
			self.assertIn("SYNTHETIC", fh.readline())


if __name__ == "__main__":
	unittest.main()
