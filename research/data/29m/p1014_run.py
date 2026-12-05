#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.14: runs the experiment sets through softRun and writes one row per (set, setting, seed, evaluation).

  p1014_run.py SOFTRUN OUT.tsv [SET ...]      sets: repl sens fixed reach wave combo (default: all)

repl   29l's hypotheses, re-implemented (bit and dibit models), 20 seeds, 29l's sigma list
sens   traffic sensitivity: rotation, one-off share, content, sample size
reach  finer steps: can a CRC mismatch, and can a fixed inversion under the standard CRC, hit the field point?
fixed  message-independent bit inversions: many fixed patterns per weight, and every "i % k == j" pattern
wave   waveform impairments one at a time, two receiver models
combo  random combinations of impairments (a search for a standard-CRC setting that reaches the field counters)
"""
import json
import math
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import p1014_synth as synth

COLS = ("bursts deframed chip_ok taken combined changed stale valid valid_wrong comb_right comb_wrong same_as_chip "
        "kept_differs chip_clean_wrong comb_corrected").split()
SOFTRUN = None


def sets():
    out = []
    sig = (0, 4, 8, 12, 16, 20, 24, 28, 32, 40)
    for s in sig:
        for sd in range(1, 21):
            out.append(("repl", {"model": "bit", "sigma": s}, sd))
            out.append(("repl", {"model": "bit", "sigma": s, "distort": 1}, sd))
            out.append(("repl", {"model": "bit", "sigma": s, "oneoff": 0.2}, sd))
            for dc in (0.6, 0.9, 1.2, 1.5):
                out.append(("repl", {"model": "dibit", "sigma": s, "dc": dc}, sd))
    for rot in (2, 4, 6, 8, 12, 16):
        for q in (0.0, 0.05, 0.1, 0.2, 0.3):
            for s in (0, 12, 14, 16, 18, 20, 24):
                for sd in range(1, 11):
                    out.append(("sens", {"model": "bit", "sigma": s, "rotation": rot, "oneoff": q}, sd))
    for s in (0, 14, 16, 18):
        for q in (0.0, 0.1, 0.2):
            for sd in range(1, 11):
                out.append(("sens", {"model": "bit", "sigma": s, "oneoff": q, "content": "sparse"}, sd))
                out.append(("sens", {"model": "bit", "sigma": s, "oneoff": q, "bursts": 300}, sd))
    for dom in (0.5, 0.7, 0.9):
        for rot in (8, 16, 32):
            for s in (0, 12, 14, 16, 18):
                for q in (0.0, 0.1):
                    for sd in range(1, 7):
                        out.append(("sens", {"model": "bit", "sigma": s, "rotation": rot, "oneoff": q, "dominant": dom}, sd))
    rng = np.random.default_rng(1014)
    for w in (4, 8, 12, 16, 20, 28, 40, 60):
        for i in range(150):
            flip = sorted(int(x) for x in rng.choice(196, w, replace=False))
            out.append(("fixed", {"model": "bit", "sigma": 8, "flip": flip, "bursts": 400, "w": w, "pat": i}, 1))
    for k in range(3, 13):
        for j in range(k):
            flip = list(range(j, 196, k))
            out.append(("fixed", {"model": "bit", "sigma": 8, "flip": flip, "bursts": 400, "w": len(flip), "mod": [k, j]}, 1))
    # Can each rival family hit the field point itself? Finer steps around the closest coarse points
    for sg in (13, 14, 14.5, 15, 15.5, 16):
        for q in (0.08, 0.1, 0.12, 0.15):
            for sd in range(1, 11):
                out.append(("reach", {"model": "bit", "sigma": sg, "oneoff": q}, sd))
    rr = np.random.default_rng(29)
    pats = [list(range(j, 196, k)) for k, j in ((6, 4), (8, 5), (9, 3))]
    pats += [sorted(int(x) for x in rr.choice(196, 16, replace=False)) for _ in range(40)]
    for i, flip in enumerate(pats):
        for sg in (8, 10):
            for q in (0.1, 0.15):
                for sd in range(1, 4):
                    out.append(("reach", {"model": "bit", "sigma": sg, "oneoff": q, "flip": flip, "pat": i, "w": len(flip)}, sd))
    single = []
    for v in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0):
        single.append({"noise": v})
    for rho in (0.5, 0.9, 0.99, -0.5):
        for v in (0.3, 0.5, 0.7):
            single.append({"rho": rho, "noise": v})
    for duty in (0.05, 0.1, 0.2, 0.4):
        for ln in (5, 20, 60):
            single.append({"ge_duty": duty, "ge_len": ln})
    for v in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6):
        single.append({"isi_post": v})
        single.append({"isi_pre": v})
    for v in (2400, 1600, 1200, 800, 500):
        single.append({"lpf_hz": v})
    for v in (0.5, 0.6, 0.7, 0.8, 0.9, 1.1, 1.2, 1.3, 1.4, 1.6):
        single.append({"dev": v})
    for v in (0.1, 0.2, 0.3, 0.4, 0.5):
        single.append({"imbalance": v})
    for v in (0.1, 0.2, 0.3, 0.4, 0.5):
        single.append({"t_ofs": v})
    for v in (0.05, 0.1, 0.15, 0.2, 0.3):
        single.append({"t_jit": v})
    for v in (0.001, 0.002, 0.004, 0.006):
        single.append({"t_drift": v})
    for v in (3.5, 3.0, 2.5, 2.0, 1.5, 1.0):
        single.append({"clip": v})
        single.append({"clip": v, "dc": 0.5})
    for a in (0.3, 0.6, 0.9):
        for d in (0.25, 0.5, 1.0, 1.5):
            for ph in (0.0, 1.5708, 3.1416):
                single.append({"ray_amp": a, "ray_delay": d, "ray_phase": ph})
    for v in (-1.5, -1.0, -0.6, -0.3, 0.3, 0.6):
        single.append({"k3": v})
    for v in (0.2, 0.4, 0.7, 1.0):
        single.append({"k2": v})
    for v in (0.3, 0.5, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.5, 2.0):
        single.append({"dc": v})
    for v in (50, 150, 300, 600):
        single.append({"hpf_hz": v})
        single.append({"hpf_hz": v, "content": "sparse"})
    for sp in single:
        for rx in ("fixed", "syncnorm"):
            for base in (0.05, 0.25):
                s = dict(sp)
                s["rx"] = rx
                s.setdefault("noise", base)
                if "noise" in sp and base != 0.05:
                    continue
                for sd in range(1, 5):
                    out.append(("wave", s, sd))
    for i in range(400):
        s = {
            "dc": round(float(rng.uniform(-1.2, 1.2)), 3), "dev": round(float(rng.uniform(0.6, 1.4)), 3),
            "isi_post": round(float(rng.uniform(0, 0.35)), 3), "t_ofs": round(float(rng.uniform(-0.25, 0.25)), 3),
            "t_jit": round(float(rng.uniform(0, 0.12)), 3), "k3": round(float(rng.uniform(-0.8, 0.3)), 3),
            "noise": round(float(rng.uniform(0.05, 0.4)), 3), "rotation": int(rng.choice((4, 8))),
            "content": str(rng.choice(("random", "sparse"))),
        }
        if rng.random() < 0.5:
            s["clip"] = round(float(rng.uniform(2.0, 4.0)), 2)
        if rng.random() < 0.4:
            s["hpf_hz"] = int(rng.choice((100, 300, 600)))
        if rng.random() < 0.4:
            s.update(ray_amp=round(float(rng.uniform(0.1, 0.8)), 2), ray_delay=round(float(rng.uniform(0.1, 1.2)), 2),
                     ray_phase=round(float(rng.uniform(0, 6.28)), 2))
        for rx in ("fixed", "syncnorm"):
            t = dict(s)
            t["rx"] = rx
            out.append(("combo", t, 1))
            out.append(("combo", t, 2))
    return out


def one(job):
    name, spec, seed = job
    s = dict(spec)
    s["seed"] = seed * 7919 + (0 if name == "repl" else 104729)
    w = s.pop("w", None)
    mod = s.pop("mod", None)
    pat = s.pop("pat", None)
    rec = synth.run_corpus(s)
    res = subprocess.run([SOFTRUN], input=rec, capture_output=True, check=True).stdout.decode().splitlines()
    shown = {k: v for k, v in spec.items() if k != "flip"}
    if w is not None:
        shown["w"] = w
    if mod is not None:
        shown["mod"] = mod
    if pat is not None:
        shown["pat"] = pat
    return [f"{name}\t{json.dumps(shown, sort_keys=True)}\t{seed}\t{line}" for line in res]


def main(argv):
    global SOFTRUN
    SOFTRUN = argv[1]
    want = set(argv[3:])
    jobs = [j for j in sets() if not want or j[0] in want]
    print(f"{len(jobs)} runs", file=sys.stderr)
    with open(argv[2], "w", encoding="ascii") as f, ProcessPoolExecutor(initializer=_init, initargs=(SOFTRUN,)) as ex:
        f.write("set\tspec\tseed\teval\t" + "\t".join(COLS) + "\n")
        for i, rows in enumerate(ex.map(one, jobs, chunksize=8)):
            f.write("\n".join(rows) + "\n")
            if i % 1000 == 0:
                print(i, file=sys.stderr, flush=True)
    return 0


def _init(path):
    global SOFTRUN
    SOFTRUN = path


if __name__ == "__main__":
    assert math.pi > 3
    sys.exit(main(sys.argv))
