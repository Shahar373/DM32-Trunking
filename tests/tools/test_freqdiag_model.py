# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-freqdiag-model.py (research/29j): the verdict rules match the firmware's (core/radio/freq_diag.c,
patch 0012) on the same vectors as freqDiagTest; the model's synthetic effects go the way the report says (an
offset and a DC bias are indistinguishable in the center, a deviation error moves only the amplitude, a DC block
removes the offset); every output says it is synthetic; a fit recovers a known line and refuses too little data.

  python3 -m unittest -v tests.tools.test_freqdiag_model
"""
import csv
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("freqdiag_model", os.path.join(ROOT, "tools", "dm32-freqdiag-model.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Rules(unittest.TestCase):
	"""The same vectors as tests/host/freqDiagTest.c in the overlay (patch 0012)."""

	def test_center_amplitude(self):
		self.assertEqual(m.center(1216, -1149), 34)
		self.assertEqual(m.center(-1149, -1216), -1183)
		self.assertEqual((m.center(0, 0), m.center(1, 0), m.center(0, -1)), (0, 1, -1))
		self.assertEqual(m.center(8191, -8192), -1)
		self.assertEqual(m.center(1216, 223), 720)
		self.assertEqual((m.amplitude(1216, -1149), m.amplitude(5, 5), m.amplitude(-5, 5)), (1182, 0, 0))

	def test_limit(self):
		self.assertEqual((m.phase_limit(0x26), m.phase_limit(0x4C), m.phase_limit(0xFF), m.phase_limit(0)),
				 (1216, 2432, 8160, 0))

	def test_verdict(self):
		self.assertEqual(m.classify(900, -800, 1216), "ok")
		self.assertEqual(m.classify(-800, 900, 1216), "order")
		self.assertEqual(m.classify(10, -10, 1216), "no_af")
		self.assertEqual(m.classify(16, -16, 1216), "ok")
		self.assertEqual(m.classify(1216, -1149, 1216), "clipped")
		self.assertEqual(m.classify(1215, -1216, 1216), "clipped")
		self.assertEqual(m.classify(1215, -1215, 1216), "ok")
		self.assertEqual(m.classify(8191, 0, 0), "clipped")
		self.assertEqual(m.classify(0, -8192, 0), "clipped")
		# Pinned at the limit: clipped, not flat
		self.assertEqual(m.classify(1216, 1216, 1216), "clipped")
		self.assertEqual(m.clip_side(1216, 1216, 1216), "max")
		self.assertEqual(m.clip_side(-1216, -1216, 1216), "min")
		self.assertEqual(m.clip_side(1216, -1216, 1216), "both")
		self.assertEqual(m.clip_side(900, -800, 1216), "none")


@unittest.skipIf(m.np is None, "numpy not installed: the rules are still checked in Rules")
class Model(unittest.TestCase):
	def test_synthetic_label(self):
		r = m.simulate()
		self.assertEqual(r["source"], "synthetic")
		self.assertIn("SIMULATED", m.__doc__)

	def test_offset_and_bias_are_the_same_shift(self):
		# Noiseless, unsaturated: an offset of X / k Hz and a bias of X counts give the same center
		a = m.simulate(cfo_hz=150 / m.K_ILLUSTRATIVE, snr_db=200, saturate=False, seed=3)
		b = m.simulate(dc_counts=150, snr_db=200, saturate=False, seed=3)
		self.assertEqual(a["phase_center"], b["phase_center"])
		self.assertEqual(a["phase_amplitude"], b["phase_amplitude"])

	def test_deviation_moves_amplitude_not_center(self):
		lo = m.simulate(cfo_hz=500, dev_scale=0.85, snr_db=200, saturate=False, seed=4)
		hi = m.simulate(cfo_hz=500, dev_scale=1.15, snr_db=200, saturate=False, seed=4)
		self.assertGreater(hi["phase_amplitude"] - lo["phase_amplitude"], 200)
		self.assertLess(abs(hi["phase_center"] - lo["phase_center"]), 60)

	def test_offset_saturates_4fsk_not_carrier(self):
		r = m.simulate(cfo_hz=3911)
		self.assertEqual((r["verdict"], r["phase_clip"], r["phase_max"]), ("clipped", "max", 1216))
		cw = m.simulate(cfo_hz=2000, dev_scale=0.0)
		self.assertEqual(cw["verdict"], "ok")
		self.assertAlmostEqual(cw["phase_center"], 2000 * m.K_ILLUSTRATIVE, delta=15)

	def test_dc_block_removes_offset(self):
		dc = sum(m.simulate(cfo_hz=1000, after_tune_ms=500, saturate=False, seed=s)["phase_center"] for s in range(6)) / 6
		ac = sum(m.simulate(cfo_hz=1000, hp_hz=8, after_tune_ms=500, saturate=False, seed=s)["phase_center"]
			 for s in range(6)) / 6
		self.assertGreater(dc, 250)
		self.assertLess(abs(ac), 100)

	def test_gain_scales_signal_and_limit_together(self):
		a = m.simulate(cfo_hz=100, af_gain=0x26, snr_db=200, seed=5)
		b = m.simulate(cfo_hz=100, af_gain=0x4C, snr_db=200, seed=5)
		self.assertAlmostEqual(b["phase_center"], 2 * a["phase_center"], delta=2)
		self.assertEqual(b["phase_limit"], 2 * a["phase_limit"])

	def test_identify_rank(self):
		r = m.identify()
		self.assertEqual(r["source"], "synthetic")
		self.assertEqual(r["unknowns"], 5)
		self.assertLessEqual(r["rank"], 2)
		cfo, dc = r["jacobian"][0][0], r["jacobian"][0][1]
		self.assertGreater(cfo, 0)
		self.assertGreater(dc, 0)
		self.assertEqual(r["jacobian"][1][0], 0.0)	# the amplitude does not see an offset
		self.assertEqual(r["jacobian"][1][1], 0.0)


@unittest.skipIf(m.np is None, "numpy not installed")
class Fit(unittest.TestCase):
	def rows(self, slope, icpt, offsets, carrier=0):
		out = []
		for x in offsets:
			c = round(slope * x + icpt)
			out.append({"offset_hz": str(x), "phase_max": str(c + 600), "phase_min": str(c - 600), "af_gain": "76",
				    "carrier_hz": str(carrier)})
		return out

	def test_recovers_line(self):
		r = m.fit(self.rows(0.4, 30, range(-1000, 1001, 250)), "synthetic")
		self.assertAlmostEqual(r["counts_per_hz"], 0.4, places=3)
		self.assertAlmostEqual(r["intercept_counts"], 30, delta=1)
		self.assertAlmostEqual(r["offset_for_zero_center_hz"], -75, delta=3)
		self.assertFalse(r["calibrated"])
		self.assertIn("SIMULATED", r["note"])

	def test_drops_clipped_and_flat(self):
		rows = self.rows(0.4, 0, range(-1000, 1001, 500))
		rows.append({"offset_hz": "5000", "phase_max": "2432", "phase_min": "1500", "af_gain": "76"})
		rows.append({"offset_hz": "0", "phase_max": "3", "phase_min": "-3", "af_gain": "76"})
		r = m.fit(rows, "bench")
		self.assertEqual(r["dropped"], {"clipped": 1, "no_af": 1})
		self.assertEqual(r["used"], 5)
		self.assertIn("relative", r["note"])
		self.assertFalse(r["calibrated"])

	def test_two_carriers_split_reference_and_bias(self):
		# intercept = slope x ppm x MHz + bias: 2 ppm and 40 counts at 150 and 470 MHz
		slope, ppm, bias = 0.4, 2.0, 40.0
		rows = []
		for mhz in (150, 470):
			rows += self.rows(slope, slope * ppm * mhz + bias, range(-800, 801, 400), mhz * 1_000_000)
		r = m.fit(rows, "synthetic")
		self.assertAlmostEqual(r["relative_ppm"], ppm, delta=0.05)
		self.assertAlmostEqual(r["dc_bias_counts"], bias, delta=3)

	def test_too_little(self):
		r = m.fit(self.rows(0.4, 0, [0, 0, 0]), "synthetic")
		self.assertIn("error", r)

	def test_cli_fit_and_sweep(self):
		with tempfile.TemporaryDirectory() as d:
			p = os.path.join(d, "data.csv")
			with open(p, "w", newline="") as fh:
				w = csv.DictWriter(fh, fieldnames=["offset_hz", "phase_max", "phase_min", "af_gain", "carrier_hz"])
				w.writeheader()
				w.writerows(self.rows(0.4, 10, range(-600, 601, 300)))
			buf = io.StringIO()
			with redirect_stdout(buf):
				self.assertEqual(m.main(["fit", p, "--source", "bench", "--json", os.path.join(d, "f.json")]), 0)
			self.assertEqual(json.load(open(os.path.join(d, "f.json")))["source"], "bench")
			out = os.path.join(d, "sweep")
			with redirect_stdout(io.StringIO()):
				m.main(["sweep", "--out", out])
			summary = json.load(open(os.path.join(out, "summary.json")))
			self.assertEqual(summary["source"], "synthetic")
			for f in os.listdir(out):
				if f.endswith(".svg"):
					self.assertIn("SIMULATED", open(os.path.join(out, f)).read())
				if f.endswith(".csv"):
					with open(os.path.join(out, f)) as fh:
						self.assertTrue(all(r["source"] == "synthetic" for r in csv.DictReader(fh)))


if __name__ == "__main__":
	unittest.main()
