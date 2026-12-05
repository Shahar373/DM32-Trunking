#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""The DM-32UV Tier III receive lab, offline parts and read-only collection (research/29g, hardware/lab-kit).

  dm32-lab.py matrix [--matrix FILE]                         the test matrix: level, approval, what passes
  dm32-lab.py signals --out DIR [--bench] [--case ID ...]    synthetic corpus + IQ per case (48 kHz check files;
                                                             --bench adds the 960 kS/s cs16 loops for the bench)
  dm32-lab.py verify --dir DIR                               offline: each check file through the independent
                                                             analyzer, the corpus through its decoders; PASS/FAIL
  dm32-lab.py collect --label L --out DIR --port COMx --debug-tool PATH [--every S] [--count N]
                                                             read-only snapshots of the radio's counters
  dm32-lab.py compare BEFORE.json AFTER.json --case ID [--out DIR]
                                                             counter deltas, rates, the acceptance criteria
  dm32-lab.py reference ANALYSIS.json [--freq-hz F] [--out DIR]
                                                             AC0: is the bench signal itself good enough (the
                                                             analyzer's report on the generator, before any radio)
  dm32-lab.py report DIR                                     every compare in DIR into one CSV and JSON
  dm32-lab.py bench-plan --case ID --approval FILE           prints the bench procedure for an approved case;
                                                             runs nothing, keys nothing

Everything synthetic: invented system (Large model, net 3, sites 1-2), invented MS addresses, a placeholder lab
frequency the approval replaces. collect runs only rfoundry_debug.py's "view" (a read) and keeps only counter keys
from an allowlist: no subscriber or system identity, no frequency, no payload, no residual value. A section the
debug tool or the image does not know is taken from one full "view" walk instead, and the collection records which
sections each image has and its diagnostic version (research/29i section 5). Results are PASS, FAIL or
INCONCLUSIVE; a firmware counter is never an RF measurement (research/29g section 7).
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_MATRIX = os.path.join(ROOT, "hardware", "lab-kit", "lab-matrix.json")


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


synth = _load("dmr_tscc_synth", "dmr-tscc-synth.py")
an = _load("dmr_4fsk_analyze", "dmr-4fsk-analyze.py")


def load_matrix(path=None):
    with open(path or DEFAULT_MATRIX) as f:
        m = json.load(f)
    ids = [c["id"] for c in m["cases"]]
    if len(ids) != len(set(ids)):
        raise ValueError("lab matrix: duplicate case id")
    return m


def case_of(m, cid):
    for c in m["cases"]:
        if c["id"] == cid:
            return c
    raise SystemExit("no case %s in the matrix" % cid)


# ---- matrix ----

def cmd_matrix(a):
    m = load_matrix(a.matrix)
    print("# %s (%d cases). Levels: SIMULATION offline here; HOST host tests; PHYSICAL the closed bench, with its "
          "approval" % (m["title"], len(m["cases"])))
    for c in m["cases"]:
        print("%-5s %-10s %-9s %-14s %s" % (c["id"], c["level"], c["approval"], c.get("expect", "-"), c["title"]))
    return 0


# ---- signals ----

def synth_args(sig):
    """A case's signal as dmr-tscc-synth.py arguments (iq or tap)."""
    out = []
    for k in ("cc", "fault", "model", "net", "site", "par", "offset_hz", "dev_scale", "ppm", "cn_db", "level_db",
              "ms_addr", "dc_hz", "hpf_hz", "clip_hz"):
        if k in sig:
            out += ["--" + k.replace("_", "-"), str(sig[k])]
    if sig.get("invert"):
        out.append("--invert")
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def cmd_signals(a):
    m = load_matrix(a.matrix)
    os.makedirs(a.out, exist_ok=True)
    man = {"format": "dm32-lab-signals/1", "matrix": m["title"], "files": []}
    with open(os.path.join(a.out, "corpus.jsonl"), "w") as f:
        for c in synth.corpus():
            f.write(json.dumps(c, sort_keys=True) + "\n")
    man["files"].append({"file": "corpus.jsonl", "sha256": sha256(os.path.join(a.out, "corpus.jsonl"))})
    for c in m["cases"]:
        sig = c.get("signal")
        if not sig or (a.case and c["id"] not in a.case):
            continue
        kind = sig.get("kind", "iq")
        name = "%s.%s" % (c["id"], "cs16" if kind == "iq" else "s16")
        path = os.path.join(a.out, name)
        args = [kind, path] + synth_args(sig)
        if kind == "iq":
            args += ["--rate", "48000", "--seconds", str(sig.get("seconds", 0.96))]
        else:
            args += ["--seconds", str(sig.get("seconds", 0.96))]
        with open(os.devnull, "w") as dn:
            old, sys.stdout = sys.stdout, dn
            try:
                synth.main(args)
            finally:
                sys.stdout = old
        man["files"].append({"case": c["id"], "file": name, "kind": kind, "rate": 48000 if kind == "iq" else 8000,
                             "args": args[2:], "sha256": sha256(path)})
        if a.bench and kind == "iq" and c["level"] == "PHYSICAL":
            bname = "%s.bench.cs16" % c["id"]
            bargs = ["iq", os.path.join(a.out, bname)] + synth_args(sig) + ["--rate", "960000", "--seconds", "2.4"]
            with open(os.devnull, "w") as dn:
                old, sys.stdout = sys.stdout, dn
                try:
                    synth.main(bargs)
                finally:
                    sys.stdout = old
            man["files"].append({"case": c["id"], "file": bname, "kind": "bench", "rate": 960000,
                                 "args": bargs[2:], "sha256": sha256(os.path.join(a.out, bname))})
    with open(os.path.join(a.out, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1, sort_keys=True)
        f.write("\n")
    print("# %d files in %s (manifest.json has each SHA-256). Synthetic only; nothing transmits." %
          (len(man["files"]), a.out))
    return 0


# ---- verify (offline) ----

def check_analysis(rep, exp):
    """[(check, ok, detail)] of an analysis against a case's analyze_expect."""
    out = []
    b = rep.get("bursts") or {}
    lv = rep.get("levels") or {}
    n = b.get("crc_checked") or 0
    frac = (b.get("crc_ok", 0) / n) if n else None
    if "error" in rep:
        return [("analysis", False, rep["error"])]
    if "min_bursts" in exp:
        out.append(("bursts", b.get("n", 0) >= exp["min_bursts"], "n=%s" % b.get("n")))
    if "crc_ok_min" in exp:
        out.append(("crc_ok_min", frac is not None and frac >= exp["crc_ok_min"], "crc_ok=%s/%s" % (b.get("crc_ok"), n)))
    if "crc_ok_max" in exp:
        out.append(("crc_ok_max", frac is not None and frac <= exp["crc_ok_max"], "crc_ok=%s/%s" % (b.get("crc_ok"), n)))
    if "crc_class" in exp:
        cls = b.get("crc_classes", {})
        out.append(("crc_class", n > 0 and cls.get(exp["crc_class"], 0) == n - b.get("crc_ok", 0) and
                    n - b.get("crc_ok", 0) > 0, "classes=%s" % cls))
    if "slot_type_min" in exp:
        st = b.get("slot_type_ok", 0) / b["n"] if b.get("n") else 0
        out.append(("slot_type_min", st >= exp["slot_type_min"], "slot_type=%s/%s" % (b.get("slot_type_ok"),
                                                                                      b.get("n"))))
    if "polarity" in exp:
        out.append(("polarity", rep.get("polarity") == exp["polarity"], "polarity=%s" % rep.get("polarity")))
    if "offset_hz" in exp:
        o = lv.get("offset_hz", lv.get("offset_hz_at_nominal_deviation"))
        lo, hi = exp["offset_hz"]
        out.append(("offset_hz", o is not None and lo <= o <= hi, "offset=%s" % o))
    if "deviation_scale" in exp:
        d = lv.get("deviation_scale")
        lo, hi = exp["deviation_scale"]
        out.append(("deviation_scale", d is not None and lo <= d <= hi, "scale=%s" % d))
    if "warns" in exp:
        got = set(v["check"] for v in rep.get("verdicts", []) if v["result"] != "ok")
        out.append(("warns", set(exp["warns"]) <= got, "flags=%s" % sorted(got)))
    if "ber_max" in exp:
        ber = b.get("raw_ber_expected", b.get("raw_ber_reencode"))
        out.append(("ber_max", ber is not None and ber <= exp["ber_max"], "ber=%s" % ber))
    return out


def expected_pdu(sig):
    """The C_ALOHA the case's signal carries (its system, site and MS address), for the raw BER against it."""
    sysc = synth.syscode(sig.get("model", "large"), int(sig.get("net", 3)), int(sig.get("site", 1)),
                         int(sig.get("par", 1)))
    return synth.pdu_from(synth.c_aloha(sysc, ms_addr=int(str(sig.get("ms_addr", 0)), 0)))


# A bench case's own file, checked before it goes to the generator: it decodes as the case intends
PREFLIGHT = {"valid": {"expect": "synth", "crc_ok_min": 1.0, "ber_max": 0.0},
             "invalid": {"crc_ok_max": 0.0}, "observe": {}}


def verify_corpus():
    """The named corpus through the analyzer's own decoders (no RF, no compiler): what a strict receiver must do."""
    rows = []
    for c in synth.corpus():
        bb = synth.bits_from_bytes(bytes.fromhex(c["burst"]))
        st, sd = an.golay_decode(bb[98:108] + bb[156:166])
        cc, dt = (st >> 4, st & 15) if sd <= 3 else (None, None)
        pay, _, fixed, ok = an.bptc_decode(bb[:98] + bb[166:])
        crc = an.crc_class(pay, an.DT_MASK[dt]) if dt in an.DT_MASK else None
        e = c["expect"]
        if e == "reject_slot_type":
            good = (cc, dt) != (c["cc"], c["dt"])
        elif e in ("accept", "accept_unknown", "accept_vendor", "accept_other_cc"):
            good = (cc, dt) == (c["cc"], c["dt"]) and crc == "ok" and pay.hex() == c["pdu"]
        elif e == "accept_data_header":
            good = dt == 6 and crc == "ok"        # valid under the data header's own mask, never as a CSBK
        else:
            good = crc not in (None, "ok")
        rows.append({"case": "corpus:" + c["name"], "result": "PASS" if good else "FAIL",
                     "detail": "expect=%s cc=%s dt=%s bptc_fixed=%d crc=%s" % (e, cc, dt, fixed, crc)})
    return rows


def cmd_verify(a):
    m = load_matrix(a.matrix)
    with open(os.path.join(a.dir, "manifest.json")) as f:
        man = json.load(f)
    rows = verify_corpus()
    for ent in man["files"]:
        if "case" not in ent:
            continue
        c = case_of(m, ent["case"])
        label = c["id"] + (":bench" if ent["kind"] == "bench" else "")
        path = os.path.join(a.dir, ent["file"])
        if sha256(path) != ent["sha256"]:
            rows.append({"case": label, "result": "FAIL", "detail": "SHA-256 differs from the manifest"})
            continue
        exp = c.get("analyze_expect")
        if not exp:
            # a bench case's own file: two slots give 33 bursts a second; ask for 70 % after the filter edges
            secs = 2.4 if ent["kind"] == "bench" else float(c.get("signal", {}).get("seconds", 0.96))
            exp = dict(PREFLIGHT.get(c.get("expect"), PREFLIGHT["observe"]), min_bursts=max(4, int(secs * 23)))
        if ent["kind"] == "bench" and an.np is None:
            continue                              # 960 kS/s in plain Python: too slow; the check file stands in
        fmt = "s16" if ent["kind"] == "tap" else "cs16"
        kind, x, rate = an.read_samples(path, fmt, rate=ent["rate"])
        hz = exp.get("hz_per_unit") if kind == "real" else None
        if kind == "real" and exp.get("slicer") == "fixed":
            hz = 4000.0 * 32768 / 32767          # dmr-tscc-synth.py tap: 4000 Hz full scale
        out = an.analyze(kind, x, rate, expected_pdu(c.get("signal", {})) if exp.get("expect") else None,
                         int(c.get("signal", {}).get("cc", 1)), hz_per_unit=hz,
                         slicer=exp.get("slicer", "adaptive"))
        rep = out[0] if isinstance(out, tuple) else out
        checks = check_analysis(rep, exp)
        ok = bool(checks) and all(k[1] for k in checks)
        rows.append({"case": label, "result": "PASS" if ok else "FAIL",
                     "detail": "; ".join("%s %s (%s)" % (k[0], "ok" if k[1] else "NOT MET", k[2]) for k in checks)})
        with open(os.path.join(a.dir, "%s.analysis.json" % label.replace(":", ".")), "w") as f:
            json.dump(rep, f, indent=1, sort_keys=True)
            f.write("\n")
    with open(os.path.join(a.dir, "verify.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=("case", "result", "detail"))
        w.writeheader()
        w.writerows(rows)
    fails = [r for r in rows if r["result"] != "PASS"]
    with open(os.path.join(a.dir, "verify.json"), "w") as f:
        json.dump({"level": "SIMULATION", "rows": rows, "passed": len(rows) - len(fails), "failed": len(fails),
                   "numpy": an.np is not None}, f, indent=1, sort_keys=True)
        f.write("\n")
    for r in rows:
        if r["result"] != "PASS" or a.verbose:
            print("%-5s %-32s %s" % (r["result"], r["case"], r["detail"]))
    print("# verify (SIMULATION): %d PASS, %d FAIL" % (len(rows) - len(fails), len(fails)))
    return 1 if fails else 0


# ---- collect (read-only) ----

SECTIONS = ("core", "t3", "t3_mgr", "t3_rx_diag", "dmr_rx", "freq_diag", "tasks", "dmr_call")
# How a section's keys are recognized in a full walk (an image or a debug tool without the section's name)
SECTION_KEYS = {"core": "state", "t3": "t3.", "t3_mgr": "t3m.", "t3_rx_diag": "t3rx.", "dmr_rx": "dmrrx.",
                "freq_diag": "freqdiag.", "tasks": "tasks.", "dmr_call": "call."}
# What the image says about its own diagnostics (research/29i 5): view version, the overlay's t3m.diag (5 from
# patch 0011; absent before), the receive-only build flag, whether the modem counters are built in
DIAG_KEYS = ("view", "t3m.diag", "lab_no_rf", "can_tx", "t3rx.built", "dmrrx.built", "dmrrx.have")
# The keys kept: counts, states, levels and flags. Everything else (IDs, the system code, frequencies, channel numbers,
# payload hex, a residual value) is dropped before it is written, and only the number dropped is recorded
ALLOW = [re.compile(p) for p in (
    r"^(state|last_tx_ms|last_rx_ms|tx_auto|wakes|view|can_tx|lab_no_rf)$",
    r"^t3\.(built|tx_built|on|state|reg|ticks|csbk|crc_bad|grants|followed|unmapped|returns|hunts|foreign|learned|"
    r"sent|ra_tries|send_fail|at_known|at_busy|last_rx_op|last_rx_age_ms|last_tx_op|last_tx_age_ms|cc|slot|"
    r"lent|lent_calls)$",
    r"^t3m\.[a-z_]+$",
    r"^t3rx\.(?!last_res$)[a-z0-9_]+$",
    r"^dmrrx\.[a-z0-9_]+$",
    # freq_diag (patch 0012, research/29j): raw register words, counts and verdicts; no key is a frequency
    r"^freqdiag\.[a-z_]+$",
    r"^tasks\.[A-Za-z0-9_.]+$",
    r"^call\.[a-z_]*overflows$",
    r"^truncated$",
)]
# Counters that only grow within one epoch (research/29i 5.5): the modem's (cleared by RESET_COUNTERS and a restart),
# the engine's and its tap's (cleared by every engine start, which t3m.starts counts) and the manager's (boot)
MONOTONIC = re.compile(
    r"^(t3\.(csbk|crc_bad|ticks|grants|hunts)|"
    r"t3rx\.(bursts|slot1|slot2|csbk|mbc_hdr|mbc_cont|data_hdr|blocks|short|chip_ok|chip_bad|crc_ok|crc_bad|"
    r"chip_ok_crc_bad|chip_bad_crc_ok|res_[a-z_]+|rep_bad|rssi_n|pdu_[a-z_]+)|"
    r"dmrrx\.(ticks|bursts|acquired|lost|stale|restarts|late_entry|abnormal|voice|lc_header|terminator|csbk|data|"
    r"idle|unusable|crc_bad|err_[a-z0-9]+|overflow|usbd|dt_reserved|rc)|"
    r"freqdiag\.(samples|invalid_samples|rate_limited)|"
    r"t3m\.(listens|busy|loaded|unusable|no_id|starts|started|refused|stops|hunts|sent|scan_ended|reloads))$")
DMRRX_ERRS = ("err_crc8", "err_golay", "err_qr", "err_cs", "err_crc16", "err_rs", "err_block")


def filter_keys(snap):
    keep, dropped = {}, 0
    for k, v in snap.items():
        if any(p.match(k) for p in ALLOW):
            keep[k] = v
        else:
            dropped += 1
    # t3.last_tx is our own last CSBK as hex: kept only as whether it is still all zeros (the TX check)
    if "t3.last_tx" in snap:
        keep["t3.last_tx_zero"] = "1" if set(str(snap["t3.last_tx"])) <= {"0"} else "0"
    return keep, dropped


def view_command(debug_tool, port, section):
    cmd = [sys.executable, debug_tool, "--port", port, "view", "--section", section, "--json"]
    assert cmd[4] == "view"                       # the only command this tool runs: a read
    return cmd


def walk_command(debug_tool, port):
    cmd = [sys.executable, debug_tool, "--port", port, "view", "--json"]
    assert cmd[4] == "view"                       # every section by the firmware's next links: still only a read
    return cmd


def _run_view(cmd, timeout):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:200] or "exit %d" % r.returncode)
    return json.loads(r.stdout)


def poll_section(debug_tool, port, section, timeout=20):
    return _run_view(view_command(debug_tool, port, section), timeout)


def poll_walk(debug_tool, port, timeout=60):
    return _run_view(walk_command(debug_tool, port), timeout)


def in_section(key, section):
    p = SECTION_KEYS[section]
    return key == p if not p.endswith(".") else key.startswith(p)


def diag_summary(keys):
    """The image's own word on its diagnostics, from the kept keys (None: the image does not say)"""
    return {k: keys.get(k) for k in DIAG_KEYS}


def cmd_collect(a):
    os.makedirs(a.out, exist_ok=True)
    doc = {"format": "dm32-lab-collect/2", "label": a.label, "level": "PHYSICAL (firmware-reported)",
           "sections": list(SECTIONS), "samples": [], "missing_sections": [], "dropped_keys": 0,
           "availability": {}, "diag": {}}
    t0 = time.monotonic()
    rank = {"absent": 0, "walk": 1, "section": 2}
    for i in range(a.count):
        snap, failed = {}, []
        for s in SECTIONS:
            try:
                snap.update(poll_section(a.debug_tool, a.port, s))
                got = "section"
            except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
                failed.append(s)
                got = None
                if i == 0:
                    print("# section %s not read by name: %s" % (s, e))
            if got:
                doc["availability"][s] = got
        if failed:
            # One full walk: what this debug tool cannot name, or this image does not number the same, by its keys
            try:
                walk = poll_walk(a.debug_tool, a.port)
            except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
                walk = {}
                if i == 0:
                    print("# full view walk not read: %s" % e)
            for s in failed:
                part = {k: v for k, v in walk.items() if in_section(k, s) or (s == "core" and "." not in k)}
                if part and (s != "core" or "state" in part):
                    snap.update(part)
                    got = "walk"
                else:
                    got = "absent"
                if rank[got] > rank[doc["availability"].get(s, "absent")] or s not in doc["availability"]:
                    doc["availability"][s] = got
        keep, dropped = filter_keys(snap)
        doc["dropped_keys"] = max(doc["dropped_keys"], dropped)
        doc["samples"].append({"t": round(time.time(), 3), "mono": round(time.monotonic() - t0, 3), "keys": keep})
        doc["diag"] = diag_summary(keep)
        if i + 1 < a.count:
            time.sleep(a.every)
    path = os.path.join(a.out, "%s.json" % a.label)
    last = doc["samples"][-1]["keys"] if doc["samples"] else {}
    doc["missing_sections"] = [s for s in SECTIONS if doc["availability"].get(s, "absent") == "absent"]
    with open(path, "w") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(os.path.join(a.out, "%s.csv" % a.label), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("key", "value"))
        for k in sorted(last):
            w.writerow((k, last[k]))
    print("# %s: %d snapshot(s), %d keys kept, %d dropped by the allowlist, missing sections: %s" %
          (path, len(doc["samples"]), len(last), doc["dropped_keys"], ", ".join(doc["missing_sections"]) or "none"))
    walked = [s for s in SECTIONS if doc["availability"].get(s) == "walk"]
    if walked:
        print("# read from the full view walk (the debug tool or the image lacks the name): %s" % ", ".join(walked))
    dg = doc["diag"]
    print("# diagnostics: view %s, t3m.diag %s, lab_no_rf %s, can_tx %s, t3rx.built %s, dmrrx.built %s" %
          tuple(dg.get(k) if dg.get(k) is not None else "absent" for k in
                ("view", "t3m.diag", "lab_no_rf", "can_tx", "t3rx.built", "dmrrx.built")))
    if dg.get("t3m.diag") is None:
        print("# no t3m.diag: an image before patch 0011 (installed Phase 10.3 has neither t3_mgr nor t3_rx_diag)")
    return 0 if doc["samples"] and len(doc["missing_sections"]) < len(SECTIONS) else 2


# ---- compare and the acceptance criteria ----

def num(v, default=None):
    if v is None:
        return default
    try:
        return int(str(v), 0)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return default


def evaluate(before, after, seconds, case, crit):
    """The acceptance criteria (research/29g section 6) on two snapshots. [(id, result, detail)]."""
    b, f = before, after

    def d(k):
        x, y = num(b.get(k)), num(f.get(k))
        return None if x is None or y is None else y - x

    exp = case.get("expect", "observe")
    res = []
    # AC9 one counter epoch: a counter that went down, or an engine start between the snapshots (each start clears
    # t3.* and t3rx.*), makes every delta meaningless. Those criteria are then INCONCLUSIVE, not PASS or FAIL
    went_down = sorted(k for k in f if MONOTONIC.match(k) and (d(k) or 0) < 0)
    restarted = (d("t3m.starts") or 0) != 0
    if went_down or restarted:
        why = []
        if restarted:
            why.append("t3m.starts +%d: the engine started again (t3/t3rx cleared)" % d("t3m.starts"))
        if went_down:
            why.append("went down: %s (RESET_COUNTERS, a restart or a reboot)" % ", ".join(went_down[:6]))
        res.append(("AC9_counter_epoch", "INCONCLUSIVE", "; ".join(why)))
        for cid in {"valid": ("AC1_strict_crc", "AC2_hw_sw_agree", "AC4_decode"),
                    "invalid": ("AC8_rejection", "AC2_hw_sw_agree")}.get(exp, ("AC2_hw_sw_agree",)):
            res.append((cid, "INCONCLUSIVE", "counters from two epochs (AC9)"))
        res.extend(r for r in _absolute(b, f, case, crit) if r[0] not in ("AC5_queues",))
        res.append(("AC5_queues", "INCONCLUSIVE", "counters from two epochs (AC9)"))
        return res
    res.append(("AC9_counter_epoch", "PASS" if any(MONOTONIC.match(k) for k in f) else "INCONCLUSIVE",
                "no counter went down, no engine start between the snapshots"))
    minb = crit.get("min_bursts", 100)
    bursts = d("t3rx.bursts")
    # AC1 strict CRC (valid signal) / AC8 rejection (corrupted)
    ok_, bad = d("t3rx.crc_ok"), d("t3rx.crc_bad")
    csbk = d("t3.csbk")
    src = "t3rx"
    if ok_ is None and csbk is not None and d("t3.crc_bad") is not None:
        # an image without the t3_rx_diag section (Phase 10.3): the engine's own counts, after its settling filter
        src = "t3.csbk/t3.crc_bad (engine counts: no t3rx section)"
        ok_, bad = csbk, d("t3.crc_bad")
        bursts = ok_ + bad
    enough = bursts is not None and bursts >= minb and seconds >= crit.get("min_seconds", 30)
    if exp == "valid":
        if ok_ is None or bad is None or not enough:
            res.append(("AC1_strict_crc", "INCONCLUSIVE", "t3rx counts missing or under %d bursts / %s s" %
                        (minb, crit.get("min_seconds", 30))))
        else:
            fr = ok_ / (ok_ + bad) if ok_ + bad else 0
            res.append(("AC1_strict_crc", "PASS" if fr >= crit["crc_ok_pass"] else "FAIL" if fr < crit["crc_ok_fail"]
                        else "INCONCLUSIVE", "crc_ok %d of %d (%.4f), from %s" % (ok_, ok_ + bad, fr, src)))
    elif exp == "invalid":
        if ok_ is None or csbk is None or not enough:
            res.append(("AC8_rejection", "INCONCLUSIVE", "t3rx counts missing or too few bursts"))
        else:
            res.append(("AC8_rejection", "PASS" if ok_ == 0 and csbk == 0 and (bad or 0) > 0 else "FAIL",
                        "crc_ok +%d, t3.csbk +%d, crc_bad +%s (must be 0, 0, >0), from %s" % (ok_, csbk, bad, src)))
    elif ok_ is not None and bad is not None:
        # an observation (a sweep step): the fraction is the measurement, not a verdict
        fr = ok_ / (ok_ + bad) if ok_ + bad else 0
        res.append(("OBS_crc_fraction", "INFO", "crc_ok %d of %d (%.4f) over %.0f s, from %s" %
                    (ok_, ok_ + bad, fr, seconds, src)))
    # AC2 the modem's flag against the standard check
    a1, a2 = d("t3rx.chip_ok_crc_bad"), d("t3rx.chip_bad_crc_ok")
    tot = (d("t3rx.chip_ok") or 0) + (d("t3rx.chip_bad") or 0)
    if a1 is None or a2 is None or not enough or tot == 0:
        res.append(("AC2_hw_sw_agree", "INCONCLUSIVE", "t3rx counts missing or too few bursts"))
    else:
        dis = (a1 + a2) / tot
        res.append(("AC2_hw_sw_agree", "PASS" if dis <= crit["disagree_max"] else "FAIL",
                    "disagree %d+%d of %d (%.4f)" % (a1, a2, tot, dis)))
    # AC3 HUNT -> CAMPED
    st = f.get("t3.state")
    if exp == "valid":
        res.append(("AC3_hunt_camped", "PASS" if st == "camped" else "INCONCLUSIVE" if st is None else "FAIL",
                    "final state %s" % st))
    elif exp == "invalid":
        res.append(("AC3_no_camp", "PASS" if st == "hunt" else "INCONCLUSIVE" if st is None else "FAIL",
                    "final state %s (a corrupted signal must not camp)" % st))
    # AC4 the synthetic message decoded (C_ALOHA, opcode 25)
    if exp == "valid":
        gop = num(f.get("t3rx.good_op"))
        res.append(("AC4_decode", "PASS" if gop == crit["valid_opcode"] and (csbk or 0) > 0 else
                    "INCONCLUSIVE" if gop is None else "FAIL", "t3rx.good_op %s, t3.csbk +%s" % (f.get("t3rx.good_op"),
                                                                                                 csbk)))
    # AC5 queues: no overflow counter moved
    ov = {k: d(k) for k in f if k.endswith("overflows")}
    moved = {k: v for k, v in ov.items() if v}
    res.append(("AC5_queues", "INCONCLUSIVE" if not ov else "FAIL" if moved else "PASS",
                "overflow counters %s" % (moved or ("none moved (%d read)" % len(ov)))))
    # The modem's own counts (dmr_rx, patch 0011): what the HR_C7000 framed, an observation only
    if "dmrrx.bursts" in f and "dmrrx.bursts" in b:
        errs = ", ".join("%s +%d" % (e[4:], d("dmrrx." + e)) for e in DMRRX_ERRS if d("dmrrx." + e))
        res.append(("OBS_modem_rx", "INFO", "framed +%s, acquired +%s, lost +%s, stale +%s, csbk +%s, crc_bad +%s, "
                    "unusable +%s, failed checks: %s; in_sync %s" % (
                        d("dmrrx.bursts"), d("dmrrx.acquired"), d("dmrrx.lost"), d("dmrrx.stale"), d("dmrrx.csbk"),
                        d("dmrrx.crc_bad"), d("dmrrx.unusable"), errs or "none", f.get("dmrrx.in_sync"))))
    res.extend(_absolute(b, f, case, crit))
    return res


def _absolute(b, f, case, crit):
    """The criteria read from the snapshots' values, not their deltas (meaningful across a counter reset)"""
    res = []

    def d(k):
        x, y = num(b.get(k)), num(f.get(k))
        return None if x is None or y is None else y - x

    # AC6 memory: the heap does not shrink, every stack keeps its margin
    h0, h1 = num(b.get("tasks.heap_free")), num(f.get("tasks.heap_free"))
    mf = num(f.get("tasks.min_free"))
    if h0 is None or h1 is None or mf is None:
        res.append(("AC6_memory", "INCONCLUSIVE", "tasks section missing"))
    else:
        ok = h1 >= h0 - crit["heap_drop_max"] and mf >= crit["stack_min_free"]
        res.append(("AC6_memory", "PASS" if ok else "FAIL", "heap_free %d -> %d, least stack free %d (%s)" %
                    (h0, h1, mf, f.get("tasks.min_task"))))
    # AC7 zero DM32 TX (firmware-reported; the RF proof is the SDR on the radio's TX frequency)
    alarms = []
    if num(f.get("t3.tx_built"), 0) != 0:
        alarms.append("t3.tx_built")
    for k in ("t3.sent", "t3.ra_tries"):
        if (d(k) or 0) != 0 or num(f.get(k), 0) != 0:
            alarms.append(k)
    if num(f.get("t3.last_tx_age_ms"), -1) != -1:
        alarms.append("t3.last_tx_age_ms")
    if f.get("t3.last_tx_zero", "1") != "1":
        alarms.append("t3.last_tx")
    if num(f.get("last_tx_ms"), 0) != 0:
        alarms.append("last_tx_ms")
    if num(f.get("t3m.sent"), 0) != 0:
        alarms.append("t3m.sent")
    if f.get("lab_no_rf") == "0":
        alarms.append("lab_no_rf=0 (not a receive-only lab image)")
    have = any(k in f for k in ("t3.sent", "last_tx_ms"))
    res.append(("AC7_zero_tx", "FAIL" if alarms else "PASS" if have else "INCONCLUSIVE",
                "TX indicators: %s" % (", ".join(alarms) or "none (firmware-reported, not an RF measurement)")))
    return res


def cmd_compare(a):
    m = load_matrix(a.matrix)
    case = case_of(m, a.case)
    with open(a.before) as fb, open(a.after) as fa:
        db, da = json.load(fb), json.load(fa)
    sb, sa = db["samples"][-1], da["samples"][-1]
    seconds = sa["t"] - sb["t"]
    rates = {}
    for k in sorted(sa["keys"]):
        x, y = num(sb["keys"].get(k)), num(sa["keys"].get(k))
        if isinstance(x, int) and isinstance(y, int) and (MONOTONIC.match(k) or (
                (k.startswith("t3rx.") or k.startswith("t3.")) and not k.endswith(("_ms", ".state", ".op")))):
            rates[k] = {"delta": y - x, "per_s": round((y - x) / seconds, 3) if seconds > 0 else None}
    res = evaluate(sb["keys"], sa["keys"], seconds, case, m["criteria"])
    overall = "FAIL" if any(r[1] == "FAIL" for r in res) else "INCONCLUSIVE" if any(r[1] == "INCONCLUSIVE"
                                                                                       for r in res) else "PASS"
    out = {"format": "dm32-lab-compare/1", "case": case["id"], "title": case["title"], "level": case["level"],
           "seconds": round(seconds, 3), "before": a.before, "after": a.after, "overall": overall,
           "criteria": [{"id": r[0], "result": r[1], "detail": r[2]} for r in res], "deltas": rates,
           "note": "Firmware-reported counters on a closed bench; a PASS here is not an RF measurement."}
    od = a.out or os.path.dirname(os.path.abspath(a.after))
    os.makedirs(od, exist_ok=True)
    base = os.path.join(od, "compare-%s" % case["id"])
    with open(base + ".json", "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(base + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("case", "criterion", "result", "detail"))
        for r in res:
            w.writerow((case["id"],) + r)
    for r in res:
        print("%-13s %-17s %s" % (r[1], r[0], r[2]))
    print("# %s %s: %s over %.1f s (%s)" % (case["id"], case["title"], overall, seconds, base + ".json"))
    return {"PASS": 0, "INCONCLUSIVE": 3, "FAIL": 1}[overall]


REFERENCE_DEFAULTS = {"min_bursts": 100, "crc_ok_min": 0.99, "offset_levels_max": 0.3, "deviation": [0.85, 1.15],
                      "outer_inner": [2.7, 3.3], "mer_db_min": 20.0}
LEVEL_HZ = 648.0


def reference(rep, crit, freq_hz=None):
    """AC0: the bench signal as the analyzer saw it on the reference receiver, before any radio is judged
    (research/29i 3). [(id, result, detail)], the overall verdict and a suggested correction. The thresholds are
    this kit's engineering choices for a closed bench (the analyzer's own "ok" bounds), not ETSI limits."""
    c = dict(REFERENCE_DEFAULTS, **crit.get("reference", {}))
    res = []
    b, lv = rep.get("bursts") or {}, rep.get("levels") or {}
    n, ok = b.get("crc_checked", 0), b.get("crc_ok", 0)
    if n < c["min_bursts"]:
        res.append(("AC0_crc", "INCONCLUSIVE", "%d CSBK checked, under %d" % (n, c["min_bursts"])))
    else:
        fr = ok / n
        res.append(("AC0_crc", "PASS" if fr >= c["crc_ok_min"] else "FAIL", "%d of %d valid (%.2f %%), need %.0f %%" %
                    (ok, n, 100 * fr, 100 * c["crc_ok_min"])))
    off = lv.get("offset_hz", lv.get("offset_hz_at_nominal_deviation"))
    ol = lv.get("offset_levels")
    corr = None
    if ol is None or off is None:
        res.append(("AC0_offset", "INCONCLUSIVE", "no offset measured"))
    else:
        ppm = " (%.2f ppm at the lab frequency)" % (off / freq_hz * 1e6) if freq_hz else ""
        res.append(("AC0_offset", "PASS" if abs(ol) <= c["offset_levels_max"] else "FAIL",
                    "%+.1f Hz = %+.3f level steps%s, need within %.2f steps (%.0f Hz)" %
                    (off, ol, ppm, c["offset_levels_max"], c["offset_levels_max"] * LEVEL_HZ)))
        if abs(ol) > c["offset_levels_max"]:
            corr = round(-off)
    ds = lv.get("deviation_scale")
    if ds is None:
        res.append(("AC0_deviation", "INCONCLUSIVE", "no deviation measured (IQ input needed)"))
    else:
        lo, hi = c["deviation"]
        res.append(("AC0_deviation", "PASS" if lo <= ds <= hi else "FAIL", "scale %s, need %s..%s" % (ds, lo, hi)))
    r = lv.get("outer_inner_ratio")
    if r is None:
        res.append(("AC0_linearity", "INCONCLUSIVE", "no outer/inner ratio"))
    else:
        lo, hi = c["outer_inner"]
        res.append(("AC0_linearity", "PASS" if lo <= r <= hi else "FAIL", "outer/inner %s, need %s..%s" % (r, lo, hi)))
    m = lv.get("mer_db")
    if m is None:
        res.append(("AC0_mer", "INCONCLUSIVE", "no MER"))
    else:
        res.append(("AC0_mer", "PASS" if m >= c["mer_db_min"] else "FAIL", "%s dB, need %s dB" % (m, c["mer_db_min"])))
    overall = "NOT_READY" if any(x[1] == "FAIL" for x in res) else "INCONCLUSIVE" if any(
        x[1] == "INCONCLUSIVE" for x in res) else "READY"
    return res, overall, corr


def cmd_reference(a):
    m = load_matrix(a.matrix)
    with open(a.analysis) as f:
        rep = json.load(f)
    res, overall, corr = reference(rep, m["criteria"], a.freq_hz)
    notes = ["The offset is relative: generator against this receiver. Neither device's absolute frequency is known "
             "unless both were checked against a reference (GPSDO or counter), and the DM32's own offset is not "
             "measured here.",
             "READY means the bench signal is fit to test the radio with; it says nothing about the radio."]
    if corr is not None:
        notes.append("Suggested: generate the loop again with dmr-tscc-synth.py iq --offset-hz %+d (pre-compensates "
                     "against this receiver only), or retune the generator by %+d Hz; then analyze again." %
                     (corr, corr))
    out = {"format": "dm32-lab-reference/1", "analysis": a.analysis, "overall": overall,
           "criteria": [{"id": r[0], "result": r[1], "detail": r[2]} for r in res], "suggested_offset_hz": corr,
           "notes": notes, "level": "PHYSICAL (reference receiver)" if a.physical else "SIMULATION or file"}
    od = a.out or os.path.dirname(os.path.abspath(a.analysis))
    os.makedirs(od, exist_ok=True)
    path = os.path.join(od, "reference-%s.json" % os.path.splitext(os.path.basename(a.analysis))[0])
    with open(path, "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    for r in res:
        print("%-13s %-15s %s" % (r[1], r[0], r[2]))
    for n_ in notes:
        print("# " + n_)
    print("# AC0 bench reference: %s (%s)" % (overall, path))
    return {"READY": 0, "INCONCLUSIVE": 3, "NOT_READY": 1}[overall]


def cmd_report(a):
    rows = []
    for name in sorted(os.listdir(a.dir)):
        if name.startswith("compare-") and name.endswith(".json"):
            with open(os.path.join(a.dir, name)) as f:
                c = json.load(f)
            for r in c["criteria"]:
                rows.append({"case": c["case"], "level": c["level"], "overall": c["overall"], "criterion": r["id"],
                             "result": r["result"], "detail": r["detail"]})
    with open(os.path.join(a.dir, "lab-report.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=("case", "level", "overall", "criterion", "result", "detail"))
        w.writeheader()
        w.writerows(rows)
    summary = {}
    for r in rows:
        summary.setdefault(r["case"], r["overall"])
    with open(os.path.join(a.dir, "lab-report.json"), "w") as f:
        json.dump({"cases": summary, "rows": rows}, f, indent=1, sort_keys=True)
        f.write("\n")
    for k, v in sorted(summary.items()):
        print("%-6s %s" % (k, v))
    print("# %d case(s): lab-report.csv, lab-report.json" % len(summary))
    return 0


# ---- the bench plan (prints; runs nothing) ----

APPROVAL_FIELDS = ("approved_by", "date", "bench_id", "lab_frequency_hz", "frequency_authority",
                   "attenuation_db_at_dm32", "isolated", "dm32_antenna_port_into_power_attenuator",
                   "dm32_firmware_sha256", "cases")
APPROVAL_MAX_AGE_DAYS = 14
# The DM-32UV's receive ranges (docs/sysmgr-profiles: 136-174 and 400-480 MHz)
LAB_BANDS_HZ = ((136000000, 174000000), (400000000, 480000000))


def check_approval(path, cid, today=None):
    """An approval file (LAB_GUIDE_HE.md): every field present and plausible. The tool cannot check the bench
    itself; the person who signs does, and the operator reads the steps back to them."""
    import datetime
    with open(path) as f:
        ap = json.load(f)
    missing = [k for k in APPROVAL_FIELDS if k not in ap]
    if missing:
        return None, "approval: missing %s" % ", ".join(missing)
    for k in ("approved_by", "bench_id", "frequency_authority"):
        if not isinstance(ap[k], str) or not ap[k].strip():
            return None, "approval: %s is empty" % k
    try:
        d = datetime.date.fromisoformat(str(ap["date"]))
    except ValueError:
        return None, "approval: date is not YYYY-MM-DD"
    age = ((today or datetime.date.today()) - d).days
    if age < 0 or age > APPROVAL_MAX_AGE_DAYS:
        return None, "approval: dated %s, more than %d days old or in the future" % (d, APPROVAL_MAX_AGE_DAYS)
    hz = ap["lab_frequency_hz"]
    if not isinstance(hz, int) or not any(lo <= hz <= hi for lo, hi in LAB_BANDS_HZ):
        return None, "approval: lab_frequency_hz must be the approved frequency in Hz, 136-174 or 400-480 MHz"
    if ap["isolated"] is not True or ap["dm32_antenna_port_into_power_attenuator"] is not True:
        return None, "approval: the bench must be isolated, the DM32's antenna port into the power attenuator"
    if not isinstance(ap["attenuation_db_at_dm32"], (int, float)) or ap["attenuation_db_at_dm32"] < 60:
        return None, "approval: at least 60 dB between the generator and the DM32"
    if not re.fullmatch(r"[0-9A-Fa-f]{64}", str(ap["dm32_firmware_sha256"])):
        return None, "approval: dm32_firmware_sha256 is not a SHA-256 (the image on the radio, from its install log)"
    if not isinstance(ap["cases"], list) or cid not in ap["cases"]:
        return None, "approval: case %s is not approved" % cid
    return ap, None


def cmd_bench_plan(a):
    m = load_matrix(a.matrix)
    c = case_of(m, a.case)
    if c["level"] != "PHYSICAL":
        print("# %s is %s: nothing for the bench" % (c["id"], c["level"]))
        return 0
    ap, err = check_approval(a.approval, c["id"])
    if err:
        print("REFUSED: " + err)
        return 2
    print("# Bench plan for %s, %s. Printed only: this tool runs and keys nothing." % (c["id"], c["title"]))
    print("# Approved by %s on %s, bench %s, %d Hz (%s), %s dB at the DM32, firmware %s." % (
        ap["approved_by"], ap["date"], ap["bench_id"], ap["lab_frequency_hz"], ap["frequency_authority"],
        ap["attenuation_db_at_dm32"], ap["dm32_firmware_sha256"][:12]))
    for i, step in enumerate(m["bench_steps"], 1):
        print("%2d. %s" % (i, step))
    for i, step in enumerate(c.get("bench", []), len(m["bench_steps"]) + 1):
        print("%2d. %s" % (i, step))
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--matrix")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("matrix")
    p = sub.add_parser("signals")
    p.add_argument("--out", required=True)
    p.add_argument("--bench", action="store_true")
    p.add_argument("--case", action="append")
    p = sub.add_parser("verify")
    p.add_argument("--dir", required=True)
    p.add_argument("--verbose", action="store_true")
    p = sub.add_parser("collect")
    p.add_argument("--label", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--port", required=True)
    p.add_argument("--debug-tool", required=True)
    p.add_argument("--every", type=float, default=5.0)
    p.add_argument("--count", type=int, default=1)
    p = sub.add_parser("compare")
    p.add_argument("before")
    p.add_argument("after")
    p.add_argument("--case", required=True)
    p.add_argument("--out")
    p = sub.add_parser("reference")
    p.add_argument("analysis", help="dmr-4fsk-analyze.py --json report of the reference receiver's capture")
    p.add_argument("--freq-hz", type=float, help="the lab frequency, for the offset in ppm")
    p.add_argument("--physical", action="store_true", help="the analysis is of a real bench capture")
    p.add_argument("--out")
    p = sub.add_parser("report")
    p.add_argument("dir")
    p = sub.add_parser("bench-plan")
    p.add_argument("--case", required=True)
    p.add_argument("--approval", required=True)
    a = ap.parse_args(argv)
    return {"matrix": cmd_matrix, "signals": cmd_signals, "verify": cmd_verify, "collect": cmd_collect,
            "compare": cmd_compare, "reference": cmd_reference, "report": cmd_report, "bench-plan": cmd_bench_plan}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
