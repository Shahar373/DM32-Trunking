#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline research model of the modem's AF phase range (freq_diag, research/29j): what the phase center and
amplitude would read under a carrier offset, a DC bias, an AF gain, a deviation error, noise, AC coupling and
clipping, and whether a center can tell them apart.

Everything this tool produces is SIMULATED unless a fit is given bench data and says so. Its default scale
(counts per Hz) is an illustrative value from other boards' readings, not a DM32 calibration: no output of
`simulate`, `sweep` or `identify` is a hardware measurement, and every record carries "source": "synthetic".

  dm32-freqdiag-model.py simulate [--cfo-hz X] [--dc-counts X] [--af-gain N] [--dev-scale X] [--snr-db X]
                                  [--hp-hz X] [--after-tune-ms X] [--window-ms X] [--k X] [--seed N]
  dm32-freqdiag-model.py sweep --out DIR [--seed N]      datasets (CSV), plots (SVG), summary.json
  dm32-freqdiag-model.py identify [--json OUT]           the Jacobian of (center, amplitude) and its rank
  dm32-freqdiag-model.py fit DATA.csv --source synthetic|bench [--json OUT]
        DATA.csv: offset_hz,phase_max,phase_min[,af_gain][,carrier_hz]  (offset: the generator's, relative)

The model (from public DMR 4FSK, ETSI TS 102 361-1 10.2, and the modem's documented AF receive path): random
symbols at 4800 Bd on deviations +-648 / +-1944 Hz x dev_scale, root-raised-cosine shaped (rolloff 0.2), plus the
carrier offset; an FM discriminator's output in Hz plus white noise (snr_db: outer deviation over noise rms); an
optional first-order DC block (hp_hz, 0 = DC coupled) running since the tune; then counts = gain/0x26 x (k x Hz +
dc_counts), rounded and saturated at +-32 x the gain field (the inferred limit, hrc7000_phase_limit), and the
largest and smallest over one window. Not modeled: the RF chip's IF filter cutting an offset signal, its own AFC,
click noise below the FM threshold, and how the real register windows its peaks (unknown).

Nothing here talks to a radio or transmits. The verdict rules are the firmware's (core/radio/freq_diag.c).
"""
import argparse
import csv
import json
import math
import os
import sys

try:
	import numpy as np
except ImportError:	# the verdict rules need no numpy; the model, the sweep and the fit do
	np = None

SYMBOL_RATE = 4800
FS = 48000
SPS = FS // SYMBOL_RATE
INNER_HZ = 648.0
OUTER_HZ = 1944.0
GAIN_REF = 0x26			# the HR_C7000 boards' default RF_MODE AF gain field
K_ILLUSTRATIVE = 0.36		# counts per Hz at GAIN_REF, NOT a DM32 measurement: set so this model's centered
				# signal at 30 dB reads about +-1150, as receiving boards report (+1216 / -1149)
K_ALT = 0.62			# the same scale from one board's "+250 center at about 400 Hz" (research/29j 4.3):
				# the two readings disagree by 1.7 x, which is the scale's own uncertainty
MIN_SPAN = 32			# core/radio/freq_diag.h FREQ_DIAG_MIN_SPAN
S14_MAX, S14_MIN = 8191, -8192
SYNTHETIC = "synthetic"


def phase_limit(gain):
	"""hrc7000_phase_limit: 32 x the AF gain field, capped at +8191; 0 = not known."""
	return min(32 * gain, S14_MAX)


def center(mx, mn):
	"""freq_diag_center: (max + min) / 2, half away from zero."""
	s = mx + mn
	return int((s + (1 if s >= 0 else -1)) / 2) if s != 0 else 0


def amplitude(mx, mn):
	"""freq_diag_amplitude: (max - min) / 2 rounded down, 0 out of order."""
	return 0 if mx < mn else (mx - mn) // 2


def clip_side(mx, mn, limit):
	"""freqdiag.phase_clip: which extreme sits at the limit. One side clipped: the center is a bound, not a value."""
	lim = limit if limit > 0 else S14_MAX
	hi, lo = mx >= lim, mn <= -lim or mn <= S14_MIN
	return "both" if hi and lo else "max" if hi else "min" if lo else "none"


def classify(mx, mn, limit):
	"""The firmware's verdict on the phase words alone (state, settle, lock and race are the board's)."""
	if mn > mx:
		return "order"
	if clip_side(mx, mn, limit) != "none":	# before flatness: pinned at the limit is clipped, not flat
		return "clipped"
	if mx - mn < MIN_SPAN:
		return "no_af"
	return "ok"


def rrc(beta=0.2, span=8):
	t = np.arange(-span * SPS // 2, span * SPS // 2 + 1) / SPS
	h = np.zeros_like(t)
	for i, x in enumerate(t):
		if abs(x) < 1e-9:
			h[i] = 1 - beta + 4 * beta / math.pi
		elif abs(abs(4 * beta * x) - 1) < 1e-9:
			h[i] = beta / math.sqrt(2) * ((1 + 2 / math.pi) * math.sin(math.pi / (4 * beta)) +
						      (1 - 2 / math.pi) * math.cos(math.pi / (4 * beta)))
		else:
			h[i] = (math.sin(math.pi * x * (1 - beta)) + 4 * beta * x * math.cos(math.pi * x * (1 + beta))) / \
				(math.pi * x * (1 - (4 * beta * x) ** 2))
	return h / h.sum()


_RRC = rrc() if np is not None else None


def simulate(cfo_hz=0.0, dc_counts=0.0, af_gain=GAIN_REF, dev_scale=1.0, snr_db=30.0, hp_hz=0.0,
	     after_tune_ms=1000.0, window_ms=30.0, k=K_ILLUSTRATIVE, seed=1, saturate=True):
	"""One window's PHASE_OUT pair and what the firmware would derive from it. Synthetic. saturate False: only the
	14-bit field's own limits, to isolate an effect from the inferred AF saturation (labeled so in every output)."""
	rng = np.random.default_rng(seed)
	total_ms = after_tune_ms + window_ms
	nsym = int(total_ms * SYMBOL_RATE / 1000) + 16
	sym = rng.choice(np.array([-3.0, -1.0, 1.0, 3.0]), nsym)
	up = np.zeros(nsym * SPS)
	up[::SPS] = sym * SPS
	f = np.convolve(up, _RRC, mode="same") * INNER_HZ * dev_scale + cfo_hz
	sigma = OUTER_HZ / (10 ** (snr_db / 20.0))
	f = f + rng.normal(0.0, sigma, f.size)
	if hp_hz > 0:	# first-order DC block from the tune on: the offset decays out of the AF
		a = 1.0 / (1.0 + 2 * math.pi * hp_hz / FS)
		y = np.empty_like(f)
		prev_x = 0.0
		prev_y = 0.0
		for i, x in enumerate(f):
			prev_y = a * (prev_y + x - prev_x)
			prev_x = x
			y[i] = prev_y
		f = y
	g = af_gain / GAIN_REF
	counts = np.rint(g * (k * f + dc_counts))
	lim = phase_limit(af_gain) if saturate else 0
	hi = lim if lim > 0 else S14_MAX
	lo = -lim if lim > 0 else S14_MIN
	counts = np.clip(counts, lo, hi)
	w = counts[-int(window_ms * FS / 1000):]
	mx, mn = int(w.max()), int(w.min())
	return {"source": SYNTHETIC, "cfo_hz": cfo_hz, "dc_counts": dc_counts, "af_gain": af_gain, "dev_scale": dev_scale,
		"snr_db": snr_db, "hp_hz": hp_hz, "after_tune_ms": after_tune_ms, "window_ms": window_ms, "k": k, "saturate": saturate,
		"phase_max": mx, "phase_min": mn, "phase_center": center(mx, mn), "phase_amplitude": amplitude(mx, mn),
		"phase_limit": lim, "phase_clip": clip_side(mx, mn, lim), "verdict": classify(mx, mn, lim)}


# ---- Sweeps, datasets and plots ----

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]	# categorical slots 1-4, fixed order
INK, INK2, GRID = "#191919", "#666666", "#e5e5e5"


def svg_lines(path, title, xlabel, ylabel, series, marks=()):
	"""A static line chart: series = [(name, [(x, y), ...])]; marks = [(x, label)] vertical reference lines."""
	W, H, L, R, T, B = 720, 420, 70, 150, 52, 52
	xs = [x for _, pts in series for x, _ in pts] + [m[0] for m in marks]
	ys = [y for _, pts in series for _, y in pts]
	x0, x1 = min(xs), max(xs)
	y0, y1 = min(ys + [0]), max(ys + [0])
	pad = (y1 - y0) * 0.06 or 1
	y0, y1 = y0 - pad, y1 + pad

	def px(x):
		return L + (x - x0) / (x1 - x0 or 1) * (W - L - R)

	def py(y):
		return T + (y1 - y) / (y1 - y0) * (H - T - B)

	def ticks(a, b, n=6):
		step = 10 ** math.floor(math.log10((b - a) / n or 1))
		for m in (1, 2, 5, 10):
			if (b - a) / (step * m) <= n:
				step *= m
				break
		v = math.ceil(a / step) * step
		out = []
		while v <= b + 1e-9:
			out.append(round(v, 6))
			v += step
		return out

	o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
	     f'font-family="system-ui, sans-serif" font-size="12"><rect width="{W}" height="{H}" fill="#ffffff"/>',
	     f'<text x="{L}" y="22" font-size="15" fill="{INK}" font-weight="600">{title}</text>',
	     f'<text x="{L}" y="40" fill="{INK2}">SIMULATED (synthetic model, research/29j) - not a hardware measurement</text>']
	for v in ticks(y0, y1):
		o.append(f'<line x1="{L}" x2="{W - R}" y1="{py(v):.1f}" y2="{py(v):.1f}" stroke="{GRID}"/>'
			 f'<text x="{L - 6}" y="{py(v) + 4:.1f}" text-anchor="end" fill="{INK2}">{v:g}</text>')
	for v in ticks(x0, x1):
		o.append(f'<text x="{px(v):.1f}" y="{H - B + 18}" text-anchor="middle" fill="{INK2}">{v:g}</text>')
	o.append(f'<line x1="{L}" x2="{W - R}" y1="{H - B}" y2="{H - B}" stroke="{INK2}"/>')
	o.append(f'<text x="{(L + W - R) / 2}" y="{H - 12}" text-anchor="middle" fill="{INK}">{xlabel}</text>')
	o.append(f'<text transform="translate(16 {(T + H - B) / 2}) rotate(-90)" text-anchor="middle" fill="{INK}">{ylabel}</text>')
	for x, label in marks:
		right = px(x) > (L + W - R) / 2	# a label on the right half reads leftward, clear of the legend
		o.append(f'<line x1="{px(x):.1f}" x2="{px(x):.1f}" y1="{T}" y2="{H - B}" stroke="{INK2}" stroke-dasharray="4 3"/>'
			 f'<text x="{px(x) + (-4 if right else 4):.1f}" y="{H - B - 8}" text-anchor="{"end" if right else "start"}" '
			 f'fill="{INK2}">{label}</text>')
	for i, (name, pts) in enumerate(series):
		c = SERIES[i % len(SERIES)]
		d = " ".join(f"{'M' if j == 0 else 'L'}{px(x):.1f},{py(y):.1f}" for j, (x, y) in enumerate(pts))
		o.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2"><title>{name}</title></path>')
		lx, ly = pts[-1]
		o.append(f'<line x1="{W - R + 12}" x2="{W - R + 30}" y1="{T + 8 + 18 * i}" y2="{T + 8 + 18 * i}" stroke="{c}" stroke-width="2"/>'
			 f'<text x="{W - R + 34}" y="{T + 12 + 18 * i}" fill="{INK}">{name}</text>')
	o.append("</svg>\n")
	with open(path, "w", encoding="utf-8") as fh:
		fh.write("\n".join(o))


def write_csv(path, rows):
	with open(path, "w", newline="", encoding="utf-8") as fh:
		w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
		w.writeheader()
		w.writerows(rows)


def sweep(out, seed=1):
	os.makedirs(out, exist_ok=True)
	summary = {"source": SYNTHETIC, "k_counts_per_hz": K_ILLUSTRATIVE,
		   "note": "SIMULATED: k is illustrative (other boards), not a DM32 calibration", "datasets": {}}
	cfos = list(range(-4500, 4501, 150))

	# 1. center against carrier offset at three AF gains: linear, then saturated at 32 x gain
	rows, series = [], []
	for gain in (0x1C, 0x26, 0x4C):
		pts = []
		for c in cfos:
			r = simulate(cfo_hz=c, af_gain=gain, seed=seed)
			rows.append(r)
			pts.append((c, r["phase_center"]))
		series.append((f"gain 0x{gain:02X}", pts))
	pts = []
	for c in cfos:
		r = simulate(cfo_hz=c, saturate=False, seed=seed)
		r["af_gain_note"] = "no saturation (reference)"
		pts.append((c, r["phase_center"]))
	series.append(("no saturation (0x26)", pts))
	write_csv(os.path.join(out, "cfo_gain.csv"), rows)
	svg_lines(os.path.join(out, "cfo_gain.svg"), "Phase center against carrier offset, three AF gains",
		  "relative carrier offset (Hz)", "phase center (counts)", series,
		  marks=[(3911, "+3911 Hz (bench)"), (-3911, "-3911 Hz")])
	lin = [r for r in rows if r["af_gain"] == GAIN_REF and r["verdict"] == "ok"]
	lin4c = [r for r in rows if r["af_gain"] == 0x4C and r["verdict"] == "ok"]
	summary["datasets"]["cfo_gain"] = {
		"rows": len(rows),
		"ok_range_hz_gain_0x26": [min(r["cfo_hz"] for r in lin), max(r["cfo_hz"] for r in lin)] if lin else None,
		"ok_range_hz_gain_0x4C": [min(r["cfo_hz"] for r in lin4c), max(r["cfo_hz"] for r in lin4c)] if lin4c else None,
		"verdict_at_3911_gain_0x26": next(r["verdict"] for r in rows if r["af_gain"] == GAIN_REF and r["cfo_hz"] == 3900),
		"center_at_3900_gain_0x26": next(r["phase_center"] for r in rows if r["af_gain"] == GAIN_REF and r["cfo_hz"] == 3900),
		"amplitude_at_3900_gain_0x26": next(r["phase_amplitude"] for r in rows if r["af_gain"] == GAIN_REF and r["cfo_hz"] == 3900)}

	# 2. a DC bias moves the center as an offset does: the same line, shifted
	rows, series = [], []
	for dc in (-150, 0, 150):
		pts = []
		for c in cfos:
			r = simulate(cfo_hz=c, dc_counts=dc, saturate=False, seed=seed)
			rows.append(r)
			pts.append((c, r["phase_center"]))
		series.append((f"DC {dc:+d} counts", pts))
	write_csv(os.path.join(out, "cfo_dc.csv"), rows)
	svg_lines(os.path.join(out, "cfo_dc.svg"), "A DC bias shifts the center like a carrier offset (no saturation)",
		  "relative carrier offset (Hz)", "phase center (counts)", series)
	eq = (simulate(cfo_hz=150 / K_ILLUSTRATIVE, snr_db=200, saturate=False, seed=seed)["phase_center"],
	      simulate(dc_counts=150, snr_db=200, saturate=False, seed=seed)["phase_center"])
	summary["datasets"]["cfo_dc"] = {"rows": len(rows), "center_cfo_242hz_vs_dc_150": list(eq)}

	# 3. noise: the midrange estimator's spread and the amplitude's growth (several seeds per point)
	rows, s_std, s_amp = [], [], []
	for snr in range(6, 41, 2):
		cs, amps = [], []
		for sd in range(20):
			r = simulate(cfo_hz=500, snr_db=snr, seed=seed + sd, saturate=False)
			rows.append(r)
			cs.append(r["phase_center"])
			amps.append(r["phase_amplitude"])
		s_std.append((snr, float(np.std(cs))))
		s_amp.append((snr, float(np.mean(amps))))
	write_csv(os.path.join(out, "snr.csv"), rows)
	svg_lines(os.path.join(out, "snr_center_std.svg"), "Spread of the phase center against noise (500 Hz offset, no saturation)",
		  "SNR (outer deviation / noise rms, dB)", "center std over 20 windows (counts)", [("center std", s_std)])
	svg_lines(os.path.join(out, "snr_amplitude.svg"), "Noise inflates the amplitude (500 Hz offset, no saturation)",
		  "SNR (outer deviation / noise rms, dB)", "mean amplitude (counts)", [("amplitude", s_amp)])
	# The data alone, no noise: which symbols and overshoots happen to make the extremes moves the midrange
	quiet = [simulate(cfo_hz=500, snr_db=200, saturate=False, seed=seed + sd)["phase_center"] for sd in range(40)]
	summary["datasets"]["snr"] = {"rows": len(rows), "center_std_at_10db": round(dict(s_std).get(10), 2),
				      "center_std_at_30db": round(dict(s_std).get(30), 2),
				      "center_std_data_only": round(float(np.std(quiet)), 2),
				      "center_mean_data_only_minus_true": round(float(np.mean(quiet)) - 500 * K_ILLUSTRATIVE, 2)}

	# 4. deviation error: the amplitude scales, the center does not
	rows, s_c, s_a = [], [], []
	for i in range(0, 9):
		ds = 0.8 + 0.05 * i
		r = simulate(cfo_hz=500, dev_scale=ds, seed=seed, saturate=False)
		rows.append(r)
		s_c.append((ds, r["phase_center"]))
		s_a.append((ds, r["phase_amplitude"]))
	write_csv(os.path.join(out, "deviation.csv"), rows)
	svg_lines(os.path.join(out, "deviation.svg"), "Deviation error moves the amplitude, not the center (no saturation)",
		  "deviation scale", "counts", [("center", s_c), ("amplitude", s_a)])
	summary["datasets"]["deviation"] = {"rows": len(rows)}

	# 5. AC coupling: an offset decays out of the AF after the tune (corner unknown on this radio)
	rows, series = [], []
	for hp in (0.0, 2.0, 8.0):
		pts = []
		for t in (5, 10, 20, 40, 60, 80, 100, 150, 200, 300, 500):
			cs = []
			for sd in range(12):	# the mean of 12 data sequences: the data's own spread hides the trend otherwise
				r = simulate(cfo_hz=1000, hp_hz=hp, after_tune_ms=t, seed=seed + sd, saturate=False)
				rows.append(r)
				cs.append(r["phase_center"])
			pts.append((t, float(np.mean(cs))))
		series.append((f"DC block {hp:g} Hz" if hp else "DC coupled", pts))
	write_csv(os.path.join(out, "ac_coupling.csv"), rows)
	svg_lines(os.path.join(out, "ac_coupling.svg"), "Center after a tune, 1000 Hz offset, with and without a DC block (no saturation)",
		  "time since tune (ms)", "mean phase center, 12 sequences (counts)", series, marks=[(100, "settle 100 ms")])
	summary["datasets"]["ac_coupling"] = {"rows": len(rows)}

	# 7. an unmodulated carrier keeps its whole range for the offset: the linear range a calibration needs
	rows, series = [], []
	for name, ds in (("DMR 4FSK", 1.0), ("unmodulated carrier", 0.0)):
		pts = []
		for c in cfos:
			r = simulate(cfo_hz=c, dev_scale=ds, seed=seed)
			r["signal"] = name
			rows.append(r)
			pts.append((c, r["phase_center"]))
		series.append((name, pts))
	write_csv(os.path.join(out, "cw_vs_4fsk.csv"), rows)
	svg_lines(os.path.join(out, "cw_vs_4fsk.svg"), "Center against offset: 4FSK clips early, a plain carrier does not",
		  "relative carrier offset (Hz)", "phase center (counts)", series, marks=[(3911, "+3911 Hz")])
	okcw = [r["cfo_hz"] for r in rows if r["signal"] == "unmodulated carrier" and r["verdict"] == "ok"]
	ok4 = [r["cfo_hz"] for r in rows if r["signal"] == "DMR 4FSK" and r["verdict"] == "ok"]
	summary["datasets"]["cw_vs_4fsk"] = {"rows": len(rows), "ok_range_hz_cw": [min(okcw), max(okcw)] if okcw else None,
					     "ok_range_hz_4fsk": [min(ok4), max(ok4)] if ok4 else None}

	# 6. the scale itself: the two other-board readings give k 1.7 x apart
	rows, series = [], []
	for kk in (K_ILLUSTRATIVE, K_ALT):
		pts = []
		for c in cfos:
			r = simulate(cfo_hz=c, k=kk, saturate=False, seed=seed)
			rows.append(r)
			pts.append((c, r["phase_center"]))
		series.append((f"k {kk:g} counts/Hz", pts))
	write_csv(os.path.join(out, "scale_k.csv"), rows)
	svg_lines(os.path.join(out, "scale_k.svg"), "The same offsets under the two scales other boards suggest (no saturation)",
		  "relative carrier offset (Hz)", "phase center (counts)", series)
	summary["datasets"]["scale_k"] = {"rows": len(rows)}

	summary["identify"] = identify()
	with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as fh:
		json.dump(summary, fh, indent=1, sort_keys=True)
		fh.write("\n")
	return summary


# ---- Identifiability ----

def identify():
	"""Numerical Jacobian of (center, amplitude) over (cfo, dc, gain, dev_scale, k) at a noiseless point."""
	# No saturation at the point (it would hide every derivative), no noise
	base = dict(cfo_hz=300.0, dc_counts=20.0, af_gain=GAIN_REF, dev_scale=1.0, k=K_ILLUSTRATIVE, snr_db=200.0,
		    saturate=False)
	steps = {"cfo_hz": 50.0, "dc_counts": 20.0, "af_gain": 2, "dev_scale": 0.05, "k": 0.03}

	def obs(p):
		r = simulate(seed=7, **p)
		return np.array([(r["phase_max"] + r["phase_min"]) / 2.0, (r["phase_max"] - r["phase_min"]) / 2.0])

	cols = []
	for name, h in steps.items():
		p1, p0 = dict(base), dict(base)
		p1[name] = base[name] + h
		p0[name] = base[name] - h
		cols.append((obs(p1) - obs(p0)) / (2 * h))
	J = np.array(cols).T
	s = np.linalg.svd(J, compute_uv=False)
	rank = int((s > s[0] * 1e-3).sum())
	return {"source": SYNTHETIC, "parameters": list(steps.keys()), "observations": ["center", "amplitude"],
		"jacobian": [[round(float(v), 5) for v in row] for row in J], "singular_values": [round(float(v), 5) for v in s],
		"rank": rank, "unknowns": len(steps),
		"conclusion": f"one (center, amplitude) reading has rank {rank} against {len(steps)} unknowns: a carrier "
			      "offset and a DC bias move the center the same way, and k, the AF gain and the deviation "
			      "scale the amplitude together. A center alone cannot give Hz."}


# ---- Fit ----

def fit(rows, source):
	"""Least squares center = slope x offset + intercept on the usable rows; per carrier when two or more carriers
	give an intercept each, intercept = slope x ppm x carrier_MHz + bias separates a reference error from a DC bias."""
	use, dropped = [], {}
	for r in rows:
		mx, mn = int(r["phase_max"]), int(r["phase_min"])
		gain = int(r.get("af_gain") or GAIN_REF)
		v = classify(mx, mn, phase_limit(gain))
		if v != "ok":
			dropped[v] = dropped.get(v, 0) + 1
			continue
		use.append((float(r["offset_hz"]), (mx + mn) / 2.0, float(r.get("carrier_hz") or 0)))
	out = {"source": source, "rows": len(rows), "used": len(use), "dropped": dropped,
	       "calibrated": False}
	if len(use) < 3 or len({u[0] for u in use}) < 2:
		out["error"] = "need at least 3 usable rows at 2 or more offsets"
		return out
	x = np.array([u[0] for u in use])
	y = np.array([u[1] for u in use])
	A = np.vstack([x, np.ones_like(x)]).T
	(slope, icpt), res, _, _ = np.linalg.lstsq(A, y, rcond=None)
	pred = A @ np.array([slope, icpt])
	ss_res = float(((y - pred) ** 2).sum())
	ss_tot = float(((y - y.mean()) ** 2).sum()) or 1.0
	out.update({"counts_per_hz": round(float(slope), 6), "intercept_counts": round(float(icpt), 3),
		    "r2": round(1 - ss_res / ss_tot, 6), "residual_rms_counts": round(math.sqrt(ss_res / len(y)), 3),
		    "offset_for_zero_center_hz": round(float(-icpt / slope), 1) if slope else None})
	carriers = sorted({u[2] for u in use if u[2] > 0})
	if len(carriers) >= 2:
		per = {}
		for c in carriers:
			cx = np.array([u[0] for u in use if u[2] == c])
			cy = np.array([u[1] for u in use if u[2] == c])
			if len(set(cx)) >= 2:
				ca = np.vstack([cx, np.ones_like(cx)]).T
				(_, ci), _, _, _ = np.linalg.lstsq(ca, cy, rcond=None)
				per[c] = float(ci)
		if len(per) >= 2:
			mhz = np.array([c / 1e6 for c in per])
			ic = np.array(list(per.values()))
			B = np.vstack([mhz * slope, np.ones_like(mhz)]).T
			(ppm, bias), _, _, _ = np.linalg.lstsq(B, ic, rcond=None)
			out["per_carrier_intercepts"] = {str(int(c)): round(v, 3) for c, v in per.items()}
			out["relative_ppm"] = round(float(ppm), 4)
			out["dc_bias_counts"] = round(float(bias), 3)
	# Only a bench fit against a generator with a stated absolute accuracy could be called a calibration, and that
	# judgment is a lab record's, not this tool's
	out["note"] = ("SIMULATED data: no calibration" if source == SYNTHETIC else
		       "bench data: a relative fit against the generator used; absolute only with a traceable reference")
	return out


def main(argv=None):
	if np is None:
		print("dm32-freqdiag-model: numpy is needed (pip install numpy)", file=sys.stderr)
		return 2
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	sub = ap.add_subparsers(dest="cmd", required=True)
	s = sub.add_parser("simulate")
	s.add_argument("--cfo-hz", type=float, default=0.0)
	s.add_argument("--dc-counts", type=float, default=0.0)
	s.add_argument("--af-gain", type=lambda v: int(v, 0), default=GAIN_REF)
	s.add_argument("--dev-scale", type=float, default=1.0)
	s.add_argument("--snr-db", type=float, default=30.0)
	s.add_argument("--hp-hz", type=float, default=0.0)
	s.add_argument("--after-tune-ms", type=float, default=1000.0)
	s.add_argument("--window-ms", type=float, default=30.0)
	s.add_argument("--k", type=float, default=K_ILLUSTRATIVE)
	s.add_argument("--seed", type=int, default=1)
	w = sub.add_parser("sweep")
	w.add_argument("--out", required=True)
	w.add_argument("--seed", type=int, default=1)
	i = sub.add_parser("identify")
	i.add_argument("--json")
	f = sub.add_parser("fit")
	f.add_argument("data")
	f.add_argument("--source", required=True, choices=[SYNTHETIC, "bench"])
	f.add_argument("--json")
	a = ap.parse_args(argv)
	if a.cmd == "simulate":
		r = simulate(cfo_hz=a.cfo_hz, dc_counts=a.dc_counts, af_gain=a.af_gain, dev_scale=a.dev_scale,
			     snr_db=a.snr_db, hp_hz=a.hp_hz, after_tune_ms=a.after_tune_ms, window_ms=a.window_ms, k=a.k,
			     seed=a.seed)
		print(json.dumps(r, sort_keys=True))
	elif a.cmd == "sweep":
		r = sweep(a.out, a.seed)
		print(json.dumps({"out": a.out, "source": r["source"], "rank": r["identify"]["rank"]}))
	elif a.cmd == "identify":
		r = identify()
		txt = json.dumps(r, indent=1, sort_keys=True)
		if a.json:
			with open(a.json, "w", encoding="utf-8") as fh:
				fh.write(txt + "\n")
		print(txt)
	else:
		with open(a.data, newline="", encoding="utf-8") as fh:
			rows = list(csv.DictReader(fh))
		r = fit(rows, a.source)
		txt = json.dumps(r, indent=1, sort_keys=True)
		if a.json:
			with open(a.json, "w", encoding="utf-8") as fh:
				fh.write(txt + "\n")
		print(txt)
		return 0 if "error" not in r else 1
	return 0


if __name__ == "__main__":
	sys.exit(main())
