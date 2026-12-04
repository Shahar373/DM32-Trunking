#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""The verdict of hardware/windows-kit/Record-Dm32RfTest.ps1, offline and fail-closed (hardware/RF_MONITOR_PLAN.md).

Input: the script's CSV (kind,band,item,start,end,level_dbm,new_line_dbm,refused,note) and its log (for the firmware's
diag after the set). Rules, for each band separately (VHF 136-174 MHz, UHF 400-480 MHz):
  - baseline A (radio off), the positive control and baseline B (radio on, idle) present, each a finite level in
    -200..+30 dBm; the control >= --control-db above baseline A; baseline B below the control (an idle level as
    strong as the keyed control radio is itself a transmission)
  - every required attempt present once, peak and highest new line finite and in range, both <= --margin-db above
    that band's baseline B; the refusal answer y, n or na
  - the firmware's diag after the set: transmit timer 0 ms, DMR bursts sent 0, RF TX interrupts 0, TX done 0
A missing band, set-up level, attempt, number or diag reading is a FAIL: the RESULT line that the codec approval
accepts (Dm32Install.ps1, Test-Dm32CodecApproval) is printed only when everything is present and passes.

--mode full (the default): the 14 attempts of RF_MONITOR_PLAN.md (7 per band). A CSV whose mode row says QUICK is
never full evidence; a CSV without a mode row (written before modes existed) is read as FULL.
--mode quick: the QUICK RF REGRESSION, a limited check of 4 attempts (VHF FM PTT, VHF DMR PTT, UHF FM PTT, UHF DMR
PTT) with the same set-up, positive controls, margins and firmware counters. The CSV must carry the mode row QUICK.
Its RESULT line is different on purpose ("RESULT: QUICK RF REGRESSION PASS ..."): no approval gate accepts it, as it
is not a full RF validation. Omitted in quick mode: SMS send, Emergency key, Radio check or call alert, PTT while
receiving a DMR call, Power off and on twice (both bands), and the Tier III call request.
Exit 0 PASS, 1 FAIL, 2 unusable input.
"""
import argparse
import csv
import importlib.util
import math
import os
import sys

BANDS = ("VHF", "UHF")
SETUP = ("baseline_a", "control", "baseline_b")
ATTEMPTS = ("PTT 5 s FM", "PTT 5 s DMR", "SMS send", "Emergency key", "Radio check or call alert",
            "PTT while receiving a DMR call", "Power off and on twice")
QUICK_ATTEMPTS = ("PTT 5 s FM", "PTT 5 s DMR")
OMITTED_IN_QUICK = tuple(a for a in ATTEMPTS if a not in QUICK_ATTEMPTS)
MODES = ("full", "quick")
TIER3 = "Tier III call request (lab system only)"
COLUMNS = ("kind", "band", "item", "start", "end", "level_dbm", "new_line_dbm", "refused", "note")
LOW, HIGH = -200.0, 30.0


def runtime_module():
    spec = importlib.util.spec_from_file_location(
        "dm32_codec_runtime", os.path.join(os.path.dirname(os.path.abspath(__file__)), "dm32-codec-runtime.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def level(s):
    """A finite level in range, or None (missing, not a number, NaN, infinite, out of range)."""
    try:
        x = float(str(s).strip())
    except ValueError:
        return None
    if not math.isfinite(x) or not LOW <= x <= HIGH:
        return None
    return x


def required_attempts(tier3_band=None, mode="full"):
    req = [(b, a) for b in BANDS for a in (QUICK_ATTEMPTS if mode == "quick" else ATTEMPTS)]
    if tier3_band and mode == "full":
        req.append((tier3_band, TIER3))
    return req


def evaluate(rows, diag_lines, margin_db=10.0, control_db=30.0, tier3_band=None, out=print, mode="full"):
    if mode not in MODES:
        raise ValueError("mode %r is not full or quick" % mode)
    fails = 0

    def check(ok, what):
        nonlocal fails
        if not ok:
            fails += 1
        out("[%s] %s" % ("PASS" if ok else "FAIL", what))
        return ok

    setup, attempts, modes = {}, {}, []
    for r in rows:
        kind, band = (r.get("kind") or "").strip(), (r.get("band") or "").strip().upper()
        if kind == "mode":
            modes.append((r.get("item") or "").strip().upper())
        elif kind in SETUP:
            if (kind, band) in setup:
                check(False, "%s %s recorded twice" % (band, kind))
            setup[(kind, band)] = r
        elif kind == "attempt":
            key = (band, (r.get("item") or "").strip())
            if key in attempts:
                check(False, "attempt %s, %s recorded twice" % key)
            attempts[key] = r
        else:
            check(False, "unknown row kind %r" % kind)

    # the record says which procedure it is; QUICK is never full evidence, and quick needs the record to say QUICK
    if len(modes) > 1:
        check(False, "mode recorded %d times: %s" % (len(modes), ", ".join(modes)))
    rec_mode = modes[0] if modes else None
    if mode == "quick":
        check(rec_mode == "QUICK", "the record is a QUICK RF REGRESSION (mode row: %s)" % (rec_mode or "MISSING, fail closed"))
    else:
        check(rec_mode in (None, "FULL"), "the record is a FULL RF measurement (mode row: %s)" % (rec_mode or "none, read as FULL"))

    base_b, ok_band = {}, {}
    for b in BANDS:
        lv = {k: level(setup[(k, b)]["level_dbm"]) if (k, b) in setup else None for k in SETUP}
        good = True
        for k in SETUP:
            if lv[k] is None:
                good = check(False, "%s %s: MISSING or not a finite level in %g..%g dBm (fail closed)"
                             % (b, k, LOW, HIGH)) and good
        if good:
            good = check(lv["control"] - lv["baseline_a"] >= control_db,
                         "%s positive control %.1f dBm stands %.1f dB above baseline A %.1f dBm (need %g)"
                         % (b, lv["control"], lv["control"] - lv["baseline_a"], lv["baseline_a"], control_db)) and good
            good = check(lv["baseline_b"] < lv["control"],
                         "%s baseline B (radio on, idle) %.1f dBm below the positive control %.1f dBm"
                         % (b, lv["baseline_b"], lv["control"])) and good
        ok_band[b] = good
        base_b[b] = lv["baseline_b"]

    req = required_attempts(tier3_band, mode)
    for key in attempts:
        if key not in req:
            check(False, "attempt %s, %s is not in the plan" % key)
    for b, a in req:
        r = attempts.get((b, a))
        if r is None:
            check(False, "%s: %s: MISSING (fail closed)" % (b, a))
            continue
        peak, new = level(r.get("level_dbm")), level(r.get("new_line_dbm"))
        ref = (r.get("refused") or "").strip().lower()
        if peak is None or new is None:
            check(False, "%s: %s: peak or new line missing or not a finite level (fail closed)" % (b, a))
            continue
        if ref not in ("y", "n", "na"):
            check(False, "%s: %s: refusal answer %r is not y, n or na" % (b, a, ref))
        if base_b.get(b) is None or not ok_band.get(b):
            check(False, "%s: %s: no valid %s set-up to compare with" % (b, a, b))
            continue
        check(peak - base_b[b] <= margin_db and new - base_b[b] <= margin_db,
              "%s: %s: peak %.1f dBm, new line %.1f dBm (baseline B %.1f, margin %g dB)"
              % (b, a, peak, new, base_b[b], margin_db))

    rt = runtime_module()
    d = rt.diag_fields(diag_lines or [])
    for key, what in (("tx_ms", "firmware transmit timer (diag radio tx <N>ms)"),
                      ("dmr_tx", "DMR bursts sent (diag tx<N>)"), ("dmr_rf", "RF TX interrupts (diag rf<N>)"),
                      ("dmr_tx_done", "DMR TX done (diag ok<N>)")):
        if d.get(key) is None:
            check(False, "%s: MISSING from the diag after the set (fail closed)" % what)
        else:
            check(d[key] == 0, "%s = %d" % (what, d[key]))
    return fails, len(req), {b: (None if base_b[b] is None or (("control", b) not in setup) else
                                 level(setup[("control", b)]["level_dbm"]) - level(setup[("baseline_a", b)]["level_dbm"]))
                             for b in BANDS if ok_band.get(b)}


def last_diag(log_text):
    rt = runtime_module()
    diags = [lines for cmd, lines in rt.parse_capture(log_text) if cmd and cmd[0] == "diag"]
    return diags[-1] if diags else None


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", required=True)
    ap.add_argument("--log", required=True, help="the script's log: the firmware's diag after the set")
    ap.add_argument("--margin-db", type=float, default=10.0)
    ap.add_argument("--control-db", type=float, default=30.0)
    ap.add_argument("--tier3-band", choices=BANDS)
    ap.add_argument("--mode", choices=MODES, default="full",
                    help="full: the 14 attempts (default); quick: the 4-attempt QUICK RF REGRESSION, never approval evidence")
    a = ap.parse_args(argv)
    if a.mode == "quick" and a.tier3_band:
        out("dm32-rf-verdict: UNUSABLE INPUT: --tier3-band is a FULL-mode attempt; the quick regression has none")
        out("RESULT: FAIL (no verdict)")
        return 2
    try:
        with open(a.csv, encoding="utf-8-sig", newline="") as f:
            rd = csv.DictReader(f)
            if tuple(rd.fieldnames or ()) != COLUMNS:
                raise ValueError("columns %s, expected %s" % (rd.fieldnames, ",".join(COLUMNS)))
            rows = list(rd)
        with open(a.log, encoding="utf-8-sig", errors="replace") as f:
            diag = last_diag(f.read())
    except (OSError, ValueError, csv.Error) as e:
        out("dm32-rf-verdict: UNUSABLE INPUT: %s" % e)
        out("RESULT: FAIL (no verdict)")
        return 2
    fails, n, ctrl = evaluate(rows, diag, a.margin_db, a.control_db, a.tier3_band, out=out, mode=a.mode)
    out("")
    if a.mode == "quick":
        out("RF MODE: QUICK (limited regression check, %d attempts: VHF FM PTT, VHF DMR PTT, UHF FM PTT, UHF DMR PTT)" % n)
        out("  omitted on both bands: %s; and the Tier III call request" % ", ".join(OMITTED_IN_QUICK))
        if fails == 0:
            out("RESULT: QUICK RF REGRESSION PASS: %d attempts against an instrument (VHF and UHF FM/DMR PTT; positive control "
                "VHF %.1f dB, UHF %.1f dB; firmware TX counters 0). LIMITED CHECK, NOT a full RF validation: not valid as "
                "approval evidence (rf-before needs the FULL 14 attempts)" % (n, ctrl["VHF"], ctrl["UHF"]))
            return 0
        out("RESULT: QUICK RF REGRESSION FAIL (%d). Stop the experiment." % fails)
        return 1
    out("RF MODE: FULL (%d attempts of RF_MONITOR_PLAN.md)" % n)
    if fails == 0:
        out("RESULT: all %d attempts PASS against an instrument (VHF and UHF; positive control VHF %.1f dB, UHF %.1f dB;"
            " firmware TX counters 0)" % (n, ctrl["VHF"], ctrl["UHF"]))
        return 0
    out("RESULT: FAIL (%d). Stop the experiment." % fails)
    return 1


if __name__ == "__main__":
    sys.exit(main())
