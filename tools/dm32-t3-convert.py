#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline replay converter: a DMR decoder's log of a Tier III site into the replay site the host tests read.

The site format is upstream's replay JSONL (tests/host/t3ReplayTest.c, lines 7-24) and this project's manifest
(simulation/t3rec.h): one JSONL file per channel, a manifest naming the TSCC and the payload channel with the
system's plan. simulation/t3sim, tests/simcore and `make -C simulation replay` read it. Only synthetic logs and
authorised laboratory captures are accepted, and a capture says which it is in its header (below).

  dm32-t3-convert.py LOG --out DIR [--profile P.json] [--format csv|text] [--add-crc]
  dm32-t3-convert.py --to-csv MANIFEST OUT.csv        a site back to the CSV log format (fixtures, round trips)
  dm32-t3-convert.py --self-test

The log. Header lines start with '#'; "# key: value" lines are its metadata:
  source: synthetic | lab           required. synthetic: made-up IDs and frequencies (t3gen, a hand-written case)
  authorisation: TEXT               lab only, required: who authorised the capture of that system, under what
  captured: DATE                    lab only, required
  receiver: TEXT                    lab only, required: what recorded it (a decoder, an SDR, a DM-32UV's debug link)
  site: LABEL                       optional: a label for the site, never its real name or location
Then one record a line.
  csv  (--format csv, the default for .csv): a header row "ms,hz,slot,cc,type,hex", then
       ms      time from the start of the capture, ms
       hz      the MS receive frequency the record was heard on
       slot    1 or 2 (0: not known, short LC only)
       cc      0-15
       type    CSBK, MBC_H, MBC_C (12 octets: 10 and the CRC), VLC, TLC (a voice LC header, a terminator with LC:
               12 octets, the LC and its RS(12,9) parity), VOICE, VOICE_A (the superframe's first burst: no hex; a
               VOICE may give its embedded LC fragment as LCSS:8 hex digits, e.g. 1:0f122e12), SLC (the 28-bit short
               LC, 7 hex digits)
  text (--format text, the default otherwise):  SECONDS MHZ TS<slot> CC<cc> TYPE [HEX]
--add-crc: CSBK and MBC_H records of 10 octets get their CRC-CCITT with the ETSI mask (0xA5A5, 0xAAAA) appended;
without it they are refused. A CRC that does not match is kept, as on air (the engine checks it), and counted.

The output, in DIR: tscc.jsonl and payload.jsonl (the channel with the most voice), manifest.txt, convert.json (what
was read, refused and counted). The system's plan and identity come from --profile (tools/dm32-t3-lab.py's format):
required for a lab capture; a synthetic log defaults to t3gen's site. A lab capture holds real IDs: its output must go
outside this repository or under its ignored build/ directory, and is refused anywhere else. A site from a capture has
no ground truth (calls.tsv): t3sim then runs its send and hunt checks only.
Exit: 0 converted, 2 usage or unreadable, 3 refused (metadata, authorisation, output path), 4 no usable record.
"""
import argparse
import csv
import importlib.util
import io
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TYPES = ("CSBK", "MBC_H", "MBC_C", "VLC", "TLC", "VOICE", "VOICE_A", "SLC")
MASK = {"CSBK": 0xA5A5, "MBC_H": 0xAAAA}
LAB_KEYS = ("authorisation", "captured", "receiver")


class Refused(Exception):
    pass


def lab_module():
    spec = importlib.util.spec_from_file_location("t3lab", os.path.join(ROOT, "tools", "dm32-t3-lab.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def crc_ccitt(data):
    """CRC-CCITT (x^16+x^12+x^5+1, preset 0, not reflected, inverted), as ETSI TS 102 361-1 B.3.8 and upstream's
    dmr_crc_ccitt"""
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc ^ 0xFFFF


def with_crc(d10, mask):
    c = crc_ccitt(d10) ^ mask
    return d10 + bytes([c >> 8, c & 0xFF])


def crc_ok(d12, kind):
    return kind in MASK and with_crc(d12[:10], MASK[kind]) == d12


def iso(ms):
    """upstream's replay time stamp; simulation/t3rec.h reads day, hours, minutes and seconds"""
    day, rest = divmod(int(ms), 86_400_000)
    h, rest = divmod(rest, 3_600_000)
    m, rest = divmod(rest, 60_000)
    return "2026-01-%02dT%02d:%02d:%06.3f" % (day + 1, h, m, rest / 1000.0)


def iso_ms(t):
    date, clock = t.split("T")
    h, m, s = clock.split(":")
    return ((int(date.split("-")[2]) - 1) * 24 * 3600 + int(h) * 3600 + int(m) * 60) * 1000 + round(float(s) * 1000)


def read_log(text, fmt):
    """(metadata, records, problems): records as dicts ms, hz, slot, cc, type, hex (bytes or None), line"""
    meta, recs, problems = {}, [], []
    body = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            kv = line[1:].strip()
            if ":" in kv:
                k, v = kv.split(":", 1)
                meta[k.strip().lower()] = v.strip()
            continue
        body.append((n, line))
    if fmt == "csv":
        rows = list(csv.reader(io.StringIO("\n".join(l for _, l in body))))
        if not rows or [c.strip().lower() for c in rows[0][:6]] != ["ms", "hz", "slot", "cc", "type", "hex"]:
            raise Refused('a csv log starts with the header row "ms,hz,slot,cc,type,hex"')
        items = [(body[i][0], r) for i, r in enumerate(rows) if i > 0]
    else:
        items = [(n, l.split()) for n, l in body]
    for n, f in items:
        try:
            if fmt == "csv":
                f = [c.strip() for c in f] + [""] * (6 - len(f))
                ms, hz, slot, cc, kind, hx = int(f[0]), int(f[1]), int(f[2] or 0), int(f[3] or 0), f[4].upper(), f[5]
            else:
                ms = round(float(f[0]) * 1000)
                hz = round(float(f[1]) * 1e6)
                if not f[2].upper().startswith("TS") or not f[3].upper().startswith("CC"):
                    raise ValueError("expected TS<n> CC<n>")
                slot, cc, kind = int(f[2][2:]), int(f[3][2:]), f[4].upper()
                hx = f[5] if len(f) > 5 else ""
        except (ValueError, IndexError) as e:
            problems.append("line %d: %s" % (n, e))
            continue
        if kind not in TYPES:
            problems.append("line %d: type %s is not one of %s" % (n, kind, ", ".join(TYPES)))
            continue
        if ms < 0 or hz <= 0 or slot not in (0, 1, 2) or not 0 <= cc <= 15 or (kind != "SLC" and slot == 0):
            problems.append("line %d: time, frequency, slot (1-2) or color code (0-15) out of range" % n)
            continue
        data = None
        if kind == "VOICE" and hx:
            try:
                lcss, frag = hx.split(":")
                data = (int(lcss), bytes.fromhex(frag))
                if not 0 <= data[0] <= 3 or len(data[1]) != 4:
                    raise ValueError
            except ValueError:
                problems.append("line %d: a VOICE's embedded fragment is LCSS:8 hex digits" % n)
                continue
        elif kind not in ("VOICE", "VOICE_A"):
            try:
                data = bytes.fromhex(hx) if kind != "SLC" else int(hx, 16)
            except ValueError:
                problems.append("line %d: %s needs its hex" % (n, kind))
                continue
            if kind == "SLC" and not 0 <= data < 1 << 28:
                problems.append("line %d: a short LC is 28 bits" % n)
                continue
        recs.append({"ms": ms, "hz": hz, "slot": slot, "cc": cc, "type": kind, "data": data, "line": n})
    return meta, recs, problems


def check_meta(meta):
    src = meta.get("source", "").lower()
    if src not in ("synthetic", "lab"):
        raise Refused('the log has no "# source: synthetic" or "# source: lab" line: only synthetic logs and '
                      "authorised laboratory captures are converted")
    if src == "lab":
        missing = [k for k in LAB_KEYS if not meta.get(k)]
        if missing:
            raise Refused("a lab capture needs %s in its header: no authorisation, no conversion" %
                          ", ".join("# %s:" % k for k in missing))
    return src


def check_out(out, src):
    """A lab capture's real IDs never land in the tracked tree"""
    if src != "lab":
        return
    out = os.path.realpath(out)
    root = os.path.realpath(ROOT)
    if out == root or out.startswith(root + os.sep):
        if not (out + os.sep).startswith(os.path.join(root, "build") + os.sep):
            raise Refused("a lab capture's site holds real IDs: write it outside the repository or under build/ "
                          "(ignored), not to %s" % out)


def convert(text, out, fmt="text", profile=None, add_crc=False, log=print):
    meta, recs, problems = read_log(text, fmt)
    src = check_meta(meta)
    check_out(out, src)
    lab = lab_module()
    if profile is None:
        if src == "lab":
            raise Refused("a lab capture needs --profile (the authorised system's plan and identity)")
        p = dict(lab.DEFAULT)
    else:
        p = profile
        errs = lab.validate(p)
        if errs:
            raise Refused("profile: " + "; ".join(errs))
    tscc_lcn = p["control"][0]
    tscc_hz = lab.lcn_hz(p, tscc_lcn)[0]
    counts = {"read": len(recs), "crc_bad": 0, "crc_added": 0, "refused": len(problems), "other_channels": 0}
    good = []
    for r in recs:
        if r["type"] in ("VLC", "TLC") and len(r["data"]) != 12:
            problems.append("line %d: %s is 12 octets (the LC and its RS parity)" % (r["line"], r["type"]))
            counts["refused"] += 1
            continue
        if r["type"] in ("CSBK", "MBC_H", "MBC_C"):
            d = r["data"]
            if len(d) == 10 and add_crc and r["type"] in MASK:
                d = with_crc(d, MASK[r["type"]])
                counts["crc_added"] += 1
            if len(d) != 12:
                problems.append("line %d: %s is 12 octets (10 and the CRC)%s" %
                                (r["line"], r["type"], "; --add-crc appends it" if len(d) == 10 else ""))
                counts["refused"] += 1
                continue
            if r["type"] in MASK and not crc_ok(d, r["type"]):
                counts["crc_bad"] += 1
            r["data"] = d
        good.append(r)
    voice = {}
    for r in good:
        if r["type"].startswith("VOICE") and r["hz"] != tscc_hz:
            voice[r["hz"]] = voice.get(r["hz"], 0) + 1
    pay_hz = max(voice, key=lambda h: (voice[h], -h)) if voice else None
    chans = {tscc_hz: [], **({pay_hz: []} if pay_hz else {})}
    for r in good:
        if r["hz"] in chans:
            chans[r["hz"]].append(r)
        else:
            counts["other_channels"] += 1
    if not chans[tscc_hz]:
        log("dm32-t3-convert: nothing heard on the TSCC (LCN %d, %d Hz)" % (tscc_lcn, tscc_hz))
        return 4, counts, problems
    os.makedirs(out, exist_ok=True)
    tag = {"synthetic": True} if src == "synthetic" else {"lab": meta["authorisation"]}
    t0 = min(r["ms"] for r in good)
    for hz, name in ((tscc_hz, "tscc.jsonl"), (pay_hz, "payload.jsonl")):
        if hz is None:
            continue
        with open(os.path.join(out, name), "w", newline="\n") as fh:
            for r in sorted(chans[hz], key=lambda r: (r["ms"], r["line"])):
                t = iso(r["ms"] - t0)
                if r["type"] == "SLC":
                    o = {"k": "slc", "ok": True, "raw": "%07x" % r["data"], "t": t}
                else:
                    o = {"k": "b", "dt": r["type"], "slot": r["slot"], "cc": r["cc"]}
                    if r["type"] == "VOICE" and r["data"] is not None:
                        o["lcss"], o["e"] = r["data"][0], r["data"][1].hex()
                    elif r["data"] is not None:
                        o["d"] = r["data"].hex()
                    o["t"] = t
                o.update(tag)
                fh.write(json.dumps(o) + "\n")
    pl = p["plan"]
    site = p.get("site", 0)
    with open(os.path.join(out, "manifest.txt"), "w", newline="\n") as fh:
        fh.write("# Tier III site converted by tools/dm32-t3-convert.py from a %s log%s\n" %
                 (src, (": " + meta["site"]) if meta.get("site") else ""))
        if src == "lab":
            fh.write("# authorisation: %s; captured %s with %s\n" % (meta["authorisation"], meta["captured"],
                                                                    meta["receiver"]))
        fh.write("tscc tscc.jsonl %d %d\n" % (tscc_hz, tscc_lcn))
        if pay_hz:
            fh.write("payload payload.jsonl %d\n" % pay_hz)
        fh.write("plan %d %d %d %d %d\n" % (pl["base_tx_hz"], pl["first_lcn"], pl["sep_code"], 1 if pl["tx_low"] else 0,
                                            pl["split_hz"]))
        fh.write("system %d %d %d %d %d\n" % (p["model"], p["net"], site, lab.PAR[p.get("site_par", "ab")], p["cc"]))
        if p.get("talkgroups"):
            fh.write("tg %s\n" % " ".join(str(t) for t in p["talkgroups"]))
        if p.get("payload"):
            fh.write("lcn %s\n" % " ".join(str(c) for c in p["payload"]))
    counts.update({"source": src, "tscc_hz": tscc_hz, "payload_hz": pay_hz, "tscc_records": len(chans[tscc_hz]),
                   "payload_records": len(chans[pay_hz]) if pay_hz else 0, "problems": problems[:50]})
    with open(os.path.join(out, "convert.json"), "w", newline="\n") as fh:
        json.dump(counts, fh, indent=1)
        fh.write("\n")
    log("dm32-t3-convert: %s log, %d records read, %d refused, %d with a bad CRC, %d on other channels; TSCC %d records,"
        " payload %s" % (src, counts["read"], counts["refused"], counts["crc_bad"], counts["other_channels"],
                         counts["tscc_records"], ("%d records on %d Hz" % (counts["payload_records"], pay_hz))
                         if pay_hz else "none"))
    for pr in problems[:10]:
        log("  " + pr)
    return 0, counts, problems


def site_to_csv(manifest, out_csv, source="synthetic"):
    """A site (tscc and payload JSONL) back to the CSV log format"""
    d = os.path.dirname(os.path.abspath(manifest))
    chans = []
    with open(manifest) as fh:
        for line in fh:
            f = line.split()
            if f and f[0] in ("tscc", "payload"):
                chans.append((os.path.join(d, f[1]), int(f[2])))
    rows = []
    for path, hz in chans:
        with open(path) as fh:
            for n, line in enumerate(fh):
                o = json.loads(line)
                ms = iso_ms(o["t"])
                if o["k"] == "slc":
                    if o.get("ok"):
                        rows.append((ms, hz, n, [ms, hz, 0, 0, "SLC", o["raw"]]))
                else:
                    hx = "%d:%s" % (o["lcss"], o["e"]) if "e" in o else o.get("d", "")
                    rows.append((ms, hz, n, [ms, hz, o["slot"], o["cc"], o["dt"], hx]))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    with open(out_csv, "w", newline="") as fh:
        fh.write("# source: %s\n# site: converted back from %s\n" % (source, os.path.basename(d)))
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["ms", "hz", "slot", "cc", "type", "hex"])
        for r in rows:
            w.writerow(r[3])
    return len(rows)


def self_test():
    # A CSBK from t3gen's site (Aloha), its CRC; a tiny text log through the whole path
    d = bytes.fromhex("99000800c64a8f000000")
    assert with_crc(d, MASK["CSBK"]).hex() == "99000800c64a8f0000007ced"
    assert iso_ms(iso(90_061_234)) == 90_061_234
    text = "# source: synthetic\n0.000 450.0000 TS1 CC5 CSBK 99000800c64a8f0000007ced\n0.240 450.0000 TS0 CC0 SLC 24a8c00\n"
    with tempfile.TemporaryDirectory() as t:
        rc, c, _ = convert(text, t, "text", log=lambda *_: None)
        assert rc == 0 and c["tscc_records"] == 2 and c["crc_bad"] == 0
        try:
            convert("# source: lab\n" + text.split("\n", 1)[1], t, "text", log=lambda *_: None)
            raise AssertionError("a lab capture without authorisation was converted")
        except Refused:
            pass
    print("dm32-t3-convert: self-test passed")
    return 0


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--profile")
    ap.add_argument("--format", choices=("csv", "text"))
    ap.add_argument("--add-crc", action="store_true")
    ap.add_argument("--to-csv", nargs=2, metavar=("MANIFEST", "OUT_CSV"))
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.to_csv:
        n = site_to_csv(*a.to_csv)
        out("dm32-t3-convert: %d records to %s" % (n, a.to_csv[1]))
        return 0
    if not a.log or not a.out:
        ap.print_usage(sys.stderr)
        return 2
    try:
        with open(a.log, encoding="utf-8") as fh:
            text = fh.read()
        profile = None
        if a.profile:
            with open(a.profile, encoding="utf-8") as fh:
                profile = json.load(fh)
    except (OSError, ValueError) as e:
        out("dm32-t3-convert: %s" % e)
        return 2
    fmt = a.format or ("csv" if a.log.lower().endswith(".csv") else "text")
    try:
        rc, _, _ = convert(text, a.out, fmt, profile, a.add_crc, log=out)
    except Refused as e:
        out("dm32-t3-convert: refused: %s" % e)
        return 3
    return rc


if __name__ == "__main__":
    sys.exit(main())
