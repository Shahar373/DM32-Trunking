#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""The records the on-radio System Manager encodes (t3_profile.c, printed by t3mgrTest --records) against the offline
encoder tools/dm32-t3-records.py, byte for byte, and both audited listen-only.

  check_records.py RECORDS.json                  exit 0 when every record matches
  check_records.py --roundtrip T3MGRTEST DIR      every profile in DIR (tools/dm32-t3-profile.py's JSON and CSV
                                                  examples): its records read and saved again by the radio's own code
                                                  (t3mgrTest --roundtrip) are byte for byte the PC tool's, and the
                                                  radio says ready exactly when the PC tool does
"""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_records():
    spec = importlib.util.spec_from_file_location("t3rec", os.path.join(ROOT, "tools", "dm32-t3-records.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def profile(r):
    return {"name": r["name"], "own_id": r["own_id"], "model": r["model"], "net": r["net"], "radio_par": r["radio_par"],
            "cc": r["cc"], "opts": r["opts"],
            "plan": {"base_tx_hz": r["base_tx_hz"], "first_lcn": r["first_lcn"], "sep_code": r["sep_code"],
                     "tx_low": r["tx_low"], "split_hz": r["split_hz"]}}


def check(rows, rec, out=print):
    bad = 0
    for r in rows:
        want_sys = rec.system_record(profile(r)).hex()
        ent = bytearray(rec.chan_record(r["system"], r["ctrl_lcn"], r["rx_hz"], r["tx_hz"], ctrl=True))
        if r.get("plan"):
            ent[3] |= 0x20      # the overlay's flag: the channel's frequencies are the calculated plan's
        want_ent = ent.hex()
        lcn_rx, lcn_tx = rec_lcn(r)
        problems = []
        if r["sys"] != want_sys:
            problems.append("system record %s, offline %s" % (r["sys"], want_sys))
        if r["entry"] != want_ent:
            problems.append("entry %s, offline %s" % (r["entry"], want_ent))
        if (lcn_rx, lcn_tx) != (r["rx_hz"], r["tx_hz"]):
            problems.append("control channel %d/%d Hz, offline %d/%d" % (r["rx_hz"], r["tx_hz"], lcn_rx, lcn_tx))
        if not r["round_trip"] or r["tx"]:
            problems.append("decode: round trip %s, transmit flag %s" % (r["round_trip"], r["tx"]))
        if bytes.fromhex(r["sys"])[1] & 0x03:
            problems.append("header flags 0x%02x: transmit or needs-key set" % bytes.fromhex(r["sys"])[1])
        if problems:
            bad += 1
            out("FAIL system %d (%s): %s" % (r["system"], r["name"], "; ".join(problems)))
        else:
            out("ok   system %d (%s): system record and control entry match dm32-t3-records.py, listen only"
                % (r["system"], r["name"]))
    return bad


def rec_lcn(r):
    spec = importlib.util.spec_from_file_location("t3lab", os.path.join(ROOT, "tools", "dm32-t3-lab.py"))
    lab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lab)
    return tuple(lab.lcn_hz(profile(r), r["ctrl_lcn"]))


def load_profile_tool():
    spec = importlib.util.spec_from_file_location("t3prof", os.path.join(ROOT, "tools", "dm32-t3-profile.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def roundtrip(t3mgr, folder, out=print):
    import subprocess
    import tempfile
    tp = load_profile_tool()
    bad = n = 0
    for name in sorted(os.listdir(folder)):
        if not name.endswith((".json", ".csv")):
            continue
        p = tp.load(os.path.join(folder, name))
        if p is None or tp.check_store(p):
            continue        # a read-back, or a profile the radio would refuse: nothing to store
        n += 1
        recs = tp.records(p)
        ready = not tp.check(p)[1]
        want = ["0x%04X %s" % (k, v.hex()) for k, v in sorted(recs.items())]
        with tempfile.NamedTemporaryFile("w", suffix=".rec", delete=False) as f:
            f.write("\n".join(want) + "\n")
        try:
            got = subprocess.run([t3mgr, "--roundtrip", f.name], capture_output=True, text=True, check=False).stdout
        finally:
            os.unlink(f.name)
        lines = got.split("\n")
        recs_c = [l for l in lines if l.startswith("0x")]
        ready_c = [l for l in lines if l.startswith("ready ")]
        problems = []
        if [l.upper() for l in recs_c] != [l.upper() for l in want]:
            problems.append("records differ: radio %s, PC %s" % (recs_c, want))
        if not ready_c or (ready_c[0].split()[1] == "1") != ready:
            problems.append("ready: radio %s, PC %s" % (ready_c, ready))
        if problems:
            bad += 1
            out("FAIL %s: %s" % (name, "; ".join(problems)))
        else:
            out("ok   %s: %d records byte for byte, %s on both" % (name, len(want), "ready" if ready else "draft"))
    out("# roundtrip: %d of %d profiles match" % (n - bad, n))
    return 1 if bad or not n else 0


def main(argv):
    if len(argv) == 4 and argv[1] == "--roundtrip":
        return roundtrip(argv[2], argv[3])
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    with open(argv[1]) as fh:
        rows = json.load(fh)
    bad = check(rows, load_records())
    print("# records: %d of %d match" % (len(rows) - bad, len(rows)))
    return 1 if bad or not rows else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
