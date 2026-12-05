# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.13 (research/29l, F07/F08): the receive corpus says what time it means. A burst written with advance=False
takes no time; the same-time duplicates really are at one time; the old "duplicates" scenario is described as what
it is (30 ms apart); lifecycle lines are written; and a scenario's T lines sum to the time the harness must show.

  python3 -m unittest -v tests.tools.test_rx_corpus_timing
"""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("rc", os.path.join(ROOT, "tools", "dmr-rx-corpus.py"))
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)


def kinds(s):
	return [e[0] for e in s.events]


class Timing(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.sc = {s.name: s for s in rc.scenarios()}

	def test_same_time_pairs(self):
		k = kinds(self.sc["dup_same_time"])
		# B B T per pair: no time between the two observations
		self.assertEqual(k[:3], ["B", "B", "T"])
		self.assertEqual(self.sc["dup_same_time"].events[2][1], 2 * rc.SLOT_MS)

	def test_old_duplicates_described_as_spaced(self):
		s = self.sc["duplicates"]
		self.assertIn("30 ms apart", s.note)
		self.assertEqual(kinds(s)[:4], ["B", "T", "B", "T"])

	def test_flags_and_lifecycle_lines(self):
		self.assertTrue(all(e[6].get("flags") == "isr2" for e in self.sc["dup_interrupt"].events if e[0] == "B"))
		self.assertIn("R", kinds(self.sc["restart_pending"]))
		self.assertEqual([e[1] for e in self.sc["queue_pressure"].events if e[0] == "H"], [1, 0])

	def test_corpus_file_lines(self):
		out = os.path.join(ROOT, "research", "data", "p1012-rx-corpus", "corpus.txt")
		with open(out, encoding="utf-8") as fh:
			text = fh.read()
		self.assertIn("\nR\n", text)
		self.assertIn("\nH 1\n", text)
		self.assertRegex(text, r"\nB 1 \d+ 3 1 12 [0-9a-f]{24} isr2\n")

	def test_time_sums_are_whole_steps(self):
		# The harness steps 5 ms and refuses anything else: every T the corpus writes is a whole number of steps
		for s in self.sc.values():
			for e in s.events:
				if e[0] == "T":
					self.assertEqual(e[1] % 5, 0, s.name)


if __name__ == "__main__":
	unittest.main()
