#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.14: the statistical comparison of model runs with the field counters, independent of how 29l did it.

  p1014_stats.py RUNS.tsv [RUNS2.tsv ...] --ref research/data/29l/fieldDiscriminator.tsv --out DIR

29l compared by hand: the Euclidean distance between (combined/taken, changed/taken) of a table row and the field
point, among rows with no valid CSBK. This tool recomputes that and asks what else gives the same answer or another:
other metrics, feature sets, seeds, traffic, sample size. A distance is a distance: none of these numbers is a
probability that a hypothesis is true.

Field (29e section 15.1, the 61 s window): taken 1207, combined 998, changed 202, stale 0, valid CSBK 0.
The window before it (the counters at its start): 589 / 489 / 105.
"""
import argparse
import collections
import csv
import json
import math
import os
import random

FIELD = {"taken": 1207, "combined": 998, "changed": 202, "valid": 0}
BEFORE = {"taken": 589, "combined": 489, "changed": 105}
F_COMB = FIELD["combined"] / FIELD["taken"]
F_CHG = FIELD["changed"] / FIELD["taken"]
# The three exclusive outcomes of a taken burst
F_CAT = (FIELD["taken"] - FIELD["combined"], FIELD["combined"] - FIELD["changed"], FIELD["changed"])
BOX = 0.05  # a setting "reaches" the field when both ratios are within this and its valid rate is within the bound


def wilson(k, n, z=1.96, deff=1.0):
    """Wilson interval for k of n, with the sample shrunk by a design effect (correlated bursts)."""
    n = n / deff
    k = k / deff
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def zero_bound(n, deff=1.0, conf=0.95):
    """Upper bound on a rate after 0 events in n trials."""
    return 1 - (1 - conf) ** (deff / n)


def g_stat(obs, p):
    """Multinomial likelihood-ratio statistic of counts obs against probabilities p (2 degrees of freedom here)."""
    n = sum(obs)
    g = 0.0
    for o, q in zip(obs, p):
        if o > 0:
            g += 2 * o * math.log(o / (n * max(q, 1e-9)))
    return g


def p_chi2_2(x):
    return math.exp(-x / 2)  # the survival function of chi-square with 2 degrees of freedom


def family(setname, spec, ev):
    """The hypothesis class a run belongs to."""
    conv = "CRC_MISMATCH" if ev == "other" else "STD_CRC"
    if setname == "reach" and "flip" in spec or setname == "reach" and "w" in spec:
        return f"{conv}+fixed_inversion+noise+oneoff"
    if setname in ("repl", "sens", "reach"):
        if spec.get("distort"):
            return f"{conv}+fixed_inversion_29l(i%7==3)"
        if spec.get("model") == "dibit":
            return f"{conv}+dc_shift_dibit"
        return f"{conv}+noise" + ("+oneoff" if spec.get("oneoff") else "")
    if setname == "fixed":
        return f"{conv}+fixed_inversion_" + ("periodic" if "mod" in spec else "random")
    if setname == "combo":
        return f"{conv}+combined_impairments({spec.get('rx')})"
    keys = [k for k in ("rho", "ge_duty", "isi_post", "isi_pre", "lpf_hz", "dev", "imbalance", "t_ofs", "t_jit", "t_drift",
                        "clip", "ray_amp", "k3", "k2", "dc", "hpf_hz") if k in spec]
    name = {"rho": "correlated_noise", "ge_duty": "burst_noise", "isi_post": "isi", "isi_pre": "isi", "lpf_hz": "isi_lowpass",
            "dev": "deviation", "imbalance": "amplitude_imbalance", "t_ofs": "timing_offset", "t_jit": "timing_jitter",
            "t_drift": "timing_drift", "clip": "clipping", "ray_amp": "multipath", "k3": "nonlinear", "k2": "nonlinear",
            "dc": "dc_shift", "hpf_hz": "af_highpass"}
    n = name[keys[0]] if keys else "white_noise"
    if "clip" in spec and "dc" in spec:
        n = "clipping+dc"
    return f"{conv}+{n}({spec.get('rx')})"


def load(paths):
    groups = collections.defaultdict(list)
    for path in paths:
        with open(path, encoding="ascii") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                groups[(r["set"], r["spec"], r["eval"])].append({k: int(v) for k, v in r.items() if k not in ("set", "spec", "eval")})
    return groups


def point(rs):
    t = sum(r["taken"] for r in rs)
    b = sum(r["bursts"] for r in rs)
    c = sum(r["combined"] for r in rs)
    return {
        "taken": t, "bursts": b, "seeds": len(rs),
        "comb": c / t if t else 0.0, "chg": sum(r["changed"] for r in rs) / t if t else 0.0,
        # every CSBK the engine would count valid: the chip's own good ones and the combiner's (the field's t3.csbk)
        "valid": sum(r["valid"] + r["chip_ok"] for r in rs) / b if b else 0.0,
        "chip_ok": sum(r["chip_ok"] for r in rs) / b if b else 0.0,
        "deframed": sum(r["deframed"] for r in rs) / b if b else 0.0,
        "comb_wrong": sum(r["comb_wrong"] for r in rs) / c if c else 0.0,
        "same_as_chip": sum(r["same_as_chip"] for r in rs) / c if c else 0.0,
        "kept_differs": sum(r["kept_differs"] for r in rs) / c if c else 0.0,
        "corrected": sum(r.get("comb_corrected", 0) for r in rs) / c if c else 0.0,
    }


def metrics(p, w_valid=1.0):
    """Distances from the field point. valid is a rate per burst; the field's is 0."""
    cat = (1 - p["comb"], p["comb"] - p["chg"], p["chg"])
    return {
        "euclid2": math.hypot(p["comb"] - F_COMB, p["chg"] - F_CHG),
        "euclid3": math.sqrt((p["comb"] - F_COMB) ** 2 + (p["chg"] - F_CHG) ** 2 + (w_valid * p["valid"]) ** 2),
        "l1": abs(p["comb"] - F_COMB) + abs(p["chg"] - F_CHG) + w_valid * p["valid"],
        "g": g_stat(F_CAT, cat),
    }


def reaches(p, bound):
    return p["taken"] > 0 and abs(p["comb"] - F_COMB) <= BOX and abs(p["chg"] - F_CHG) <= BOX and p["valid"] <= bound


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--ref")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    groups = load(a.runs)
    rnd = random.Random(1014)
    md = []

    # 1. The field numbers and their uncertainty
    md.append("## Field counters and their uncertainty\n")
    md.append("| Quantity | Value | 95 % interval, independent bursts | design effect 6 | design effect 20 |\n|---|---|---|---|---|")
    for name, k in (("combined / taken", FIELD["combined"]), ("changed / taken", FIELD["changed"]),
                    ("combined, unchanged / taken", FIELD["combined"] - FIELD["changed"])):
        iv = [wilson(k, FIELD["taken"], deff=d) for d in (1, 6, 20)]
        md.append(f"| {name} | {k / FIELD['taken']:.3f} | " + " | ".join(f"{lo:.3f}–{hi:.3f}" for lo, hi in iv) + " |")
    md.append("| valid / taken (0 seen): upper bound | 0 | " + " | ".join(f"≤ {zero_bound(FIELD['taken'], d):.4f}" for d in (1, 6, 20)) + " |")
    pb, pf = BEFORE["combined"] / BEFORE["taken"], F_COMB
    se = math.sqrt(pb * (1 - pb) / BEFORE["taken"] + pf * (1 - pf) / FIELD["taken"])
    xb, xf = BEFORE["changed"] / BEFORE["taken"], F_CHG
    se2 = math.sqrt(xb * (1 - xb) / BEFORE["taken"] + xf * (1 - xf) / FIELD["taken"])
    md.append(f"\nEarlier window (589 taken): combined {pb:.3f}, changed {xb:.3f}; difference from the 61 s window "
              f"z = {(pb - pf) / se:+.2f} and {(xb - xf) / se2:+.2f} (independent-burst standard errors).\n")

    # 2. Replication of 29l's table
    if a.ref:
        ref = {}
        with open(a.ref, encoding="ascii") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                ref[(r["hyp"], int(r["sigma"]))] = r
        rows = []
        for (setname, sp, ev), rs in groups.items():
            if setname != "repl":
                continue
            s = json.loads(sp)
            if s.get("model") == "dibit":
                hyp = f"dc{s['dc']:.1f}" if ev == "same" else None
            elif s.get("distort"):
                hyp = "distort" if ev == "same" else None
            elif s.get("oneoff"):
                hyp = "keyedmix" if ev == "other" else None
            else:
                hyp = "std" if ev == "same" else "keyed"
            if hyp is None:
                continue
            p = point(rs)
            per = [(r["combined"] / r["taken"]) if r["taken"] else 0.0 for r in rs]
            m = sum(per) / len(per)
            sd = math.sqrt(sum((x - m) ** 2 for x in per) / (len(per) - 1))
            q = ref[(hyp, s["sigma"])]
            rows.append((hyp, s["sigma"], float(q["combined/taken"]), p["comb"], sd, float(q["changed/taken"]), p["chg"],
                         float(q["valid"]), sum(r["valid"] for r in rs) / len(rs)))
        rows.sort()
        with open(os.path.join(a.out, "replication.tsv"), "w", encoding="ascii") as f:
            f.write("hyp\tsigma\tcombined_29l\tcombined_indep\tseed_sd\tchanged_29l\tchanged_indep\tvalid_29l\tvalid_indep\n")
            for r in rows:
                f.write("\t".join(str(round(x, 4)) if isinstance(x, float) else str(x) for x in r) + "\n")
        md.append("## Independent replication of 29l's table\n")
        md.append("| Hypothesis rows | Points | Largest difference in combined/taken | in changed/taken |\n|---|---|---|---|")
        for prefix in ("std", "keyed", "keyedmix", "distort", "dc"):
            sel = [r for r in rows if (r[0].startswith("dc") if prefix == "dc" else r[0] == prefix)]
            md.append(f"| {prefix} | {len(sel)} | {max(abs(r[2] - r[3]) for r in sel):.3f} | {max(abs(r[5] - r[6]) for r in sel):.3f} |")
        md.append("")

    # 3. Ranking by family under several metrics
    fam = collections.defaultdict(list)
    for (setname, sp, ev), rs in groups.items():
        s = json.loads(sp)
        if (setname == "fixed" or "pat" in s) and ev == "other":
            continue  # a fixed inversion and a CRC mismatch together: not a separate question
        fam[family(setname, s, ev)].append((sp, rs, point(rs)))
    bound = zero_bound(FIELD["taken"])
    with open(os.path.join(a.out, "points.tsv"), "w", encoding="ascii") as f:  # one row per setting, seeds pooled
        f.write("family\tspec\tseeds\ttaken_per_burst\tdeframed\tchip_ok\tcombined\tchanged\tvalid_rate\tcomb_wrong\t"
                "same_as_chip\tkept_differs\teuclid2\n")
        for name in sorted(fam):
            for sp, _rs, q in fam[name]:
                f.write(f"{name}\t{sp}\t{q['seeds']}\t{q['taken'] / q['bursts']:.3f}\t{q['deframed']:.3f}\t{q['chip_ok']:.3f}\t"
                        f"{q['comb']:.3f}\t{q['chg']:.3f}\t{q['valid']:.4f}\t{q['comb_wrong']:.3f}\t{q['same_as_chip']:.3f}\t"
                        f"{q['kept_differs']:.3f}\t{metrics(q)['euclid2']:.3f}\n")
    out_rows = []
    for name, items in fam.items():
        best = {}
        for mname in ("euclid2", "euclid3", "l1", "g"):
            cand = [(metrics(p)[mname], sp, rs, p) for sp, rs, p in items if p["taken"] > 0]
            if not cand:  # nothing was ever taken in this family (every burst valid, or none deframed)
                cand = [(float("inf"), "", [], None)]
            if mname == "euclid2":  # 29l's rule: only rows with (about) no valid CSBK
                cand = [c for c in cand if c[3] is not None and c[3]["valid"] <= bound] or [(float("inf"), "", [], None)]
            best[mname] = min(cand, key=lambda c: c[0])
        d, sp, rs, p = best["euclid2"]
        lo = hi = float("nan")
        if p is not None and len(rs) >= 4:  # bootstrap over seeds
            ds = []
            for _ in range(400):
                smp = [rs[rnd.randrange(len(rs))] for _ in rs]
                ds.append(metrics(point(smp))["euclid2"])
            ds.sort()
            lo, hi = ds[10], ds[389]
        n_reach = sum(1 for _sp, _rs, q in items if reaches(q, bound))
        out_rows.append((name, len(items), d, lo, hi, best["euclid3"][0], best["l1"][0], best["g"][0], n_reach,
                         sp, p))
    out_rows.sort(key=lambda r: r[2])
    with open(os.path.join(a.out, "ranking.tsv"), "w", encoding="ascii") as f:
        f.write("family\tsettings\teuclid2_valid0\tboot_lo\tboot_hi\teuclid3\tl1\tG\tsettings_reaching_field\tbest_spec\t"
                "best_combined\tbest_changed\tbest_valid_rate\tbest_comb_wrong\tbest_same_as_chip\n")
        for r in out_rows:
            p = r[10]
            tail = [f"{p['comb']:.3f}", f"{p['chg']:.3f}", f"{p['valid']:.4f}", f"{p['comb_wrong']:.3f}", f"{p['same_as_chip']:.3f}"] if p else ["", "", "", "", ""]
            f.write("\t".join([r[0], str(r[1])] + [f"{x:.3f}" for x in r[2:8]] + [str(r[8]), r[9]] + tail) + "\n")
    md.append("## Ranking by hypothesis family\n")
    md.append(f"Reach = both ratios within ±{BOX} of the field and a valid rate within the 95 % zero-count bound ({bound:.4f}).\n")
    md.append("| Family | Settings | 29l metric (valid ≈ 0 rows) | seed bootstrap 95 % | euclid3 | L1 | G | Settings reaching the field | Combined decodes that are wrong at the best point |\n|---|---|---|---|---|---|---|---|---|")
    for r in out_rows:
        p = r[10]
        md.append(f"| {r[0]} | {r[1]} | {r[2]:.3f} | {r[3]:.3f}–{r[4]:.3f} | {r[5]:.3f} | {r[6]:.3f} | {r[7]:.0f} | {r[8]} | "
                  + (f"{p['comb_wrong']:.2f}" if p else "—") + " |")
    md.append("")

    # 4. Which settings reach the field point, by family: the identifiability table
    md.append("## Settings that reach the field point\n")
    md.append("| Family | Setting | combined | changed | valid rate | combined wrong | set decode = chip payload | bits corrected per set decode |\n|---|---|---|---|---|---|---|---|")
    shown = collections.Counter()
    for name, items in sorted(fam.items()):
        for sp, _rs, p in sorted(items, key=lambda it: metrics(it[2])["euclid2"]):
            if reaches(p, bound) and shown[name] < 4:
                shown[name] += 1
                md.append(f"| {name} | `{sp}` | {p['comb']:.3f} | {p['chg']:.3f} | {p['valid']:.4f} | {p['comb_wrong']:.2f} | {p['same_as_chip']:.2f} | {p['corrected']:.1f} |")
    md.append("")

    # 5. Fixed inversion patterns: how often does one pattern give "combined high, valid none" under the standard CRC?
    fx = collections.defaultdict(list)
    for (setname, sp, ev), rs in groups.items():
        if setname == "fixed" and ev == "same":
            s = json.loads(sp)
            fx[("periodic" if "mod" in s else "random", s["w"] if "mod" not in s else 0)].append(point(rs))
    if fx:
        md.append("## Fixed inversion patterns under the standard CRC (bit model, sigma 8)\n")
        md.append("| Patterns | Weight | n | combined > 0.8 and no valid CSBK | chip mostly decodes right | changed/taken among those (mean, max) |\n|---|---|---|---|---|---|")
        for k in sorted(fx):
            ps = fx[k]
            hit = [p for p in ps if p["comb"] > 0.8 and p["valid"] == 0]
            ok = sum(1 for p in ps if p["chip_ok"] > 0.5)
            ch = [p["chg"] for p in hit]
            md.append(f"| {k[0]} | {k[1] or 'i % k == j, k 3–12'} | {len(ps)} | {len(hit)} ({len(hit) / len(ps):.2f}) | {ok} | "
                      + (f"{sum(ch) / len(ch):.3f}, {max(ch):.3f}" if ch else "—") + " |")
        md.append("")
    with open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8") as f:
        f.write("<!-- SPDX-License-Identifier: MIT -->\n<!-- Generated by p1014_stats.py; do not edit -->\n\n" + "\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
