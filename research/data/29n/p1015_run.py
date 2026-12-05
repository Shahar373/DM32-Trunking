#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Phase 10.15: every table of research/29n from the tools in this folder. Needs numpy, cc and the overlay tree.

  p1015_run.py OVERLAY BUILD OUT_DIR

Writes scenarios.tsv (the diagnostic's counts per scenario, seed 1, 1200 bursts), medians.tsv (corrections and
chip distance per scenario over 5 seeds), threshold.tsv (the confidence threshold at sigma 16), stalecomb.tsv (the
production combiner with a stale tap, 5 seeds) and driver.txt (the driver characterization on the two trees)."""
import os
import statistics
import subprocess
import sys

D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D)
import p1015_gen as gen  # noqa: E402


def build(ov, b):
    core, fec = os.path.join(ov, "core"), os.path.join(ov, "core", "dmr", "fec")
    os.makedirs(b, exist_ok=True)
    cc = ["cc", "-std=gnu99", "-O2", "-Wall", "-Wextra", "-Wshadow", "-Werror", "-I" + core]
    subprocess.run(cc + ["-o", os.path.join(b, "p1015_cli"), os.path.join(D, "p1015_cli.c"), os.path.join(D, "p1015_diag.c"),
                         os.path.join(fec, "dmrFec.c")], check=True)
    subprocess.run(cc + ["-o", os.path.join(b, "p1015_chip"), os.path.join(D, "p1015_chip.c"), os.path.join(fec, "dmrFec.c")],
                   check=True)
    subprocess.run(cc + ["-o", os.path.join(b, "staleComb"), os.path.join(D, "staleComb.c"), os.path.join(fec, "dmrSoftComb.c"),
                         os.path.join(fec, "dmrFec.c")], check=True)


def driver_build(tree, out):
    h = os.path.join(tree, "drivers", "modem", "hrc7000")
    subprocess.run(["cc", "-std=gnu99", "-g", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wshadow", "-I" + os.path.join(tree, "core"),
                    "-I" + os.path.join(tree, "drivers"), "-I" + os.path.join(tree, "hal"), "-D__attribute__(x)=", "-o", out,
                    os.path.join(D, "staleTapDrv.c"), os.path.join(h, "hrc7000_dmr.c"), os.path.join(h, "hrc7000_cach.c"),
                    os.path.join(h, "hrc7000.c"), os.path.join(tree, "core", "dmr", "fec", "dmrFec.c"),
                    os.path.join(tree, "core", "dmr", "fec", "dmrSoftComb.c")], check=True)


def records(b, spec, seed=1, n=1200):
    raw = gen.run(dict(spec), seed, n)
    return subprocess.run([os.path.join(b, "p1015_chip")], input=raw, capture_output=True, check=True).stdout


def cli(b, rec, *args):
    return subprocess.run([os.path.join(b, "p1015_cli"), *args], input=rec, capture_output=True, check=True).stdout.decode()


def main(argv):
    ov, b, out = argv[1], argv[2], argv[3]
    os.makedirs(out, exist_ok=True)
    build(ov, b)
    with open(os.path.join(out, "scenarios.tsv"), "w") as f:
        for name in gen.SCENARIOS:
            for line in cli(b, records(b, gen.NAMED[name])).splitlines():
                f.write(f"{name}\t{line}\n")
    with open(os.path.join(out, "medians.tsv"), "w") as f:
        f.write("scenario\tbursts\tfresh_verified\tdecode_fail\tmedian_corrections\tp90_corrections\tmedian_chip_dist"
                "\tcrc_bad\tconfident_c2\n")
        for name in gen.SCENARIOS:
            corr, chip, fails, ver, bad, conf, nb = [], [], 0, 0, 0, 0, 0
            for seed in range(1, 6):
                for line in cli(b, records(b, gen.NAMED[name], seed), "-b").splitlines():
                    p = line.split("\t")
                    if p[0] != "B":
                        continue
                    nb += 1
                    c, chd, ok, verified, confident = int(p[5]), int(p[7]), int(p[8]), int(p[10]), int(p[11])
                    bad += not ok
                    conf += confident
                    chip.append(chd)
                    if verified:
                        ver += 1
                        if c < 0:
                            fails += 1
                        else:
                            corr.append(c)
            q = sorted(corr)
            f.write(f"{name}\t{nb}\t{ver}\t{fails}\t{statistics.median(q) if q else '-'}\t"
                    f"{q[int(0.9 * (len(q) - 1))] if q else '-'}\t{statistics.median(chip)}\t{bad}\t{conf}\n")
    with open(os.path.join(out, "threshold.tsv"), "w") as f:
        f.write("conf_max\tgroups\tconfident_failures\tdominant\tdominant_share\n")
        rec = records(b, gen.NAMED["crcmis16"])
        for c in (2, 4, 8, 12, 16, 20):
            g = [l.split("\t") for l in cli(b, rec, "-c", str(c)).splitlines() if l.startswith("G")]
            fail = sum(int(x[5]) for x in g)
            dom = sum(int(x[7]) for x in g if x[6] == "1")
            f.write(f"{c}\t{len(g)}\t{fail}\t{dom}\t{dom / fail if fail else 0:.3f}\n")
    with open(os.path.join(out, "stalecomb.tsv"), "w") as f:
        f.write("conv\tsigma\tstale\tguard\ttaken\tcombined\tchanged\tvalid\tvalid_wrong\tcombined_ratio\tchanged_ratio\n")
        rows = [(c, s, st, False) for c in ("nonstd", "std") for s in (14, 16, 18) for st in (0.0, 0.1, 0.2, 0.4)]
        rows += [(c, s, 1.0, True) for c in ("nonstd", "std") for s in (14, 16)]  # a frozen tap
        for conv, sg, st, chain in rows:
                    tot = {}
                    for seed in range(1, 6):
                        rec = records(b, {"conv": conv, "sigma": sg, "stale": st, "oneoff": 0.1, "chain": chain}, seed)
                        res = subprocess.run([os.path.join(b, "staleComb")], input=rec, capture_output=True,
                                             check=True).stdout.decode()
                        for line in res.splitlines():
                            p = line.split("\t")
                            a = tot.setdefault(p[0], [0] * 6)
                            for k in range(6):
                                a[k] += int(p[1 + k])
                    for g, a in sorted(tot.items()):
                        f.write(f"{conv}\t{sg}\t{'frozen' if chain else st}\t{g}\t{a[0]}\t{a[1]}\t{a[2]}\t{a[4]}\t{a[5]}\t"
                                f"{a[1] / a[0] if a[0] else 0:.3f}\t{a[2] / a[0] if a[0] else 0:.3f}\n")
    lines = []
    trees = [("29fce304 (Patch 0014)", ov)]
    old = os.path.join(b, "tree-31278dd3")
    if not os.path.isdir(old):
        os.makedirs(old)
        arc = subprocess.run(["git", "-C", ov, "archive", "31278dd3", "core", "drivers", "hal"], capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", old], input=arc, check=True)
    trees.insert(0, ("31278dd3 (installed)", old))
    for label, tree in trees:
        exe = os.path.join(b, "staleTapDrv-" + label.split()[0])
        driver_build(tree, exe)
        r = subprocess.run([exe], capture_output=True)
        lines.append(f"== {label}: exit {r.returncode}\n{r.stdout.decode()}")
    with open(os.path.join(out, "driver.txt"), "w") as f:
        f.write("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
