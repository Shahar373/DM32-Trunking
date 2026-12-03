#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Tier III System Manager, offline (research/22 section 3): a plan of several systems, checked, encoded and compared.

A plan (JSON) holds up to 8 systems, each a lab profile (tools/dm32-t3-lab.py) with its system number, and the trunked
channels of the codeplug that use them:

  {"name": "LAB-2026", "systems": [{"system": 0, "name": "SITE-A", ...profile...}, ...],
   "channels": [{"number": 1, "name": "T3 SITE-A", "system": 0}, ...]}

  dm32-sysmgr.py check   PLAN                       every profile and the plan as a whole; exit 0 ok, 1 not listen-only, 2 invalid
  dm32-sysmgr.py records PLAN                       every settings-area record of the plan, as JSON, with the listen-only audit
  dm32-sysmgr.py diff    PLAN --readback FILE       the plan against records read back from a radio or a codeplug
                                                    ({"0x0100": "hex", ...} or the records output); exit 0 same, 1 different
  dm32-sysmgr.py summary PLAN                       one line per system and channel

Nothing here talks to a radio or writes a file: the records are upstream's layouts, byte-identical to its encoders
(tests/tools/test_t3_records.py). Writing them is the web Codeplug Editor's job, or a future configurator behind the
install kit's approval rules. Every system must be listen-only (the system and tag transmit flags clear, the lab
profile's option guards); a read-back that is not listen-only is reported as such.
"""
import argparse
import importlib.util
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SYSTEMS_MAX = 8            # RADIO_T3_SYSTEMS / CODEPLUG_SYSTEMS_RUN
TG_MAX = 32                # T3_TG_MAX
SYS_CHAN_MAX = 0x100       # system channel entries 0x0200..0x02FF
CHANNELS_MAX = 0x400       # channel tags 0x0400..0x07FF


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


lab = _load("t3lab", "dm32-t3-lab.py")
rec = _load("t3rec", "dm32-t3-records.py")


class PlanError(ValueError):
    pass


def read_json(path):
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    return json.loads(text)


def load_plan(path):
    plan = read_json(path)
    if not isinstance(plan, dict) or not isinstance(plan.get("systems"), list):
        raise PlanError('a plan is a JSON object with a "systems" list')
    systems = []
    for i, s in enumerate(plan["systems"]):
        if not isinstance(s, dict):
            raise PlanError("systems[%d] is not an object" % i)
        p = json.loads(json.dumps(lab.DEFAULT))
        p.update(s)
        if isinstance(p.get("opts"), str):
            p["opts"] = int(p["opts"], 0)
        p.setdefault("system", i)
        systems.append(p)
    plan["systems"] = systems
    plan.setdefault("channels", [])
    return plan


def check(plan):
    """(errors, warnings): errors make the plan unusable; warnings are things a person should look at."""
    errs, warns = [], []
    systems = plan["systems"]
    if not systems:
        errs.append("no systems")
    if len(systems) > SYSTEMS_MAX:
        errs.append("%d systems: the radio runs at most %d" % (len(systems), SYSTEMS_MAX))
    seen_num, seen_name, seen_code = {}, {}, {}
    for p in systems:
        tag = "system %s (%s)" % (p.get("system"), p.get("name"))
        try:
            lab.validate(p)
        except lab.ProfileError as e:
            errs.append("%s: %s" % (tag, e))
            continue
        n = p["system"]
        if not isinstance(n, int) or not 0 <= n < SYSTEMS_MAX:
            errs.append("%s: system number must be 0-%d" % (tag, SYSTEMS_MAX - 1))
        elif n in seen_num:
            errs.append("%s: system number %d also used by %s" % (tag, n, seen_num[n]))
        seen_num.setdefault(n, p["name"])
        if not p["name"] or len(p["name"].encode("latin-1", "replace")) > 16:
            errs.append("%s: name must be 1-16 characters" % tag)
        if p["name"] in seen_name:
            errs.append("%s: name also used by system %s" % (tag, seen_name[p["name"]]))
        seen_name.setdefault(p["name"], n)
        if len(p["talkgroups"]) > TG_MAX:
            errs.append("%s: %d talkgroups, the engine holds %d" % (tag, len(p["talkgroups"]), TG_MAX))
        if len(set(p["talkgroups"])) != len(p["talkgroups"]):
            warns.append("%s: a talkgroup is listed twice" % tag)
        if any(not 0 < tg <= 0xFFFFFF for tg in p["talkgroups"]):
            errs.append("%s: talkgroups must be 1..16777215" % tag)
        if any(tg >= 0xFFFEC0 for tg in p["talkgroups"]):
            warns.append("%s: a talkgroup in the reserved range FFFEC0-FFFFFF (research/26 section 4)" % tag)
        lcns = p["control"] + p.get("payload", [])
        if len(set(lcns)) != len(lcns):
            errs.append("%s: an LCN is both control and payload, or listed twice" % tag)
        code = (lab.syscode(p), p["cc"])
        if code in seen_code:
            warns.append("%s: the same system code 0x%04X and colour code %d as system %s: the radio cannot tell "
                         "them apart on air" % (tag, code[0], code[1], seen_code[code]))
        seen_code.setdefault(code, n)
    freqs = {}
    for p in systems:
        try:
            for lcn in p["control"]:
                rx = lab.lcn_hz(p, lcn)[0]
                if rx in freqs and freqs[rx] != p.get("system"):
                    warns.append("system %s: control channel %s MHz is also system %s's" %
                                 (p.get("system"), lab.mhz(rx), freqs[rx]))
                freqs.setdefault(rx, p.get("system"))
        except (KeyError, lab.ProfileError):
            pass
    nchan = sum(len(p.get("control", [])) + len(p.get("payload", [])) for p in systems)
    if nchan > SYS_CHAN_MAX:
        errs.append("%d system channel entries: at most %d" % (nchan, SYS_CHAN_MAX))
    nums = set()
    for c in plan["channels"]:
        if not isinstance(c, dict) or not isinstance(c.get("number"), int) or not 1 <= c["number"] <= CHANNELS_MAX:
            errs.append("channel %r: number must be 1-%d" % (c, CHANNELS_MAX))
            continue
        if c["number"] in nums:
            errs.append("channel %d listed twice" % c["number"])
        nums.add(c["number"])
        if c.get("system") not in seen_num:
            errs.append("channel %d: system %r is not in the plan" % (c["number"], c.get("system")))
        if c.get("transmit"):
            errs.append("channel %d: transmit requested: refused (listen only)" % c["number"])
    for n in seen_num:
        if not any(c.get("system") == n for c in plan["channels"] if isinstance(c, dict)):
            warns.append("system %d: no trunked channel uses it (it can't be selected on the radio)" % n)
    return errs, warns


def records(plan):
    """{key: bytes} for the whole plan: system n at 0x0100+n, the channel entries numbered across all systems in
    plan order, one tag per trunked channel."""
    recs = {}
    i = 0
    for p in plan["systems"]:
        recs[rec.CPKV_SYSTEM + p["system"]] = rec.system_record(p)
        for ctrl, lcns in ((True, p["control"]), (False, p.get("payload", []))):
            for lcn in lcns:
                rx, tx = lab.lcn_hz(p, lcn)
                recs[rec.CPKV_SYS_CHAN + i] = rec.chan_record(p["system"], lcn, rx, tx, ctrl=ctrl)
                i += 1
    for c in plan["channels"]:
        recs[rec.CPKV_CH_TAG + c["number"] - 1] = rec.tag_record(c["system"], c.get("name") or "")
    return recs


def tier3_key(k):
    return rec.CPKV_SYSTEM <= k < rec.CPKV_SYSTEM + 0x100 or rec.CPKV_SYS_CHAN <= k < rec.CPKV_SYS_CHAN + 0x100 or \
        rec.CPKV_CH_TAG <= k < rec.CPKV_CH_TAG + 0x400


def read_records(path):
    """A read-back: {"0x0100": "hex", ...}, or the "records" list that `records` prints. Keys of a system's secret
    (0x0300..) are never compared or printed."""
    d = read_json(path)
    if isinstance(d, dict) and isinstance(d.get("records"), list):
        d = {r["key"]: r["hex"] for r in d["records"]}
    if not isinstance(d, dict):
        raise PlanError("a read-back is a JSON object of key: hex")
    out = {}
    for k, v in d.items():
        key = int(k, 0) if isinstance(k, str) else int(k)
        if rec.CPKV_SYS_KEY <= key < rec.CPKV_SYS_KEY + 0x100:
            continue
        out[key] = bytes.fromhex(v)
    return out


def field_diff(a, b, prefix=""):
    diffs = []
    for k in sorted(set(a) | set(b)):
        va, vb = a.get(k), b.get(k)
        if isinstance(va, dict) and isinstance(vb, dict):
            diffs += field_diff(va, vb, prefix + k + ".")
        elif va != vb:
            diffs.append("%s%s: plan %r, read back %r" % (prefix, k, va, vb))
    return diffs


def diff(plan_recs, back):
    """Lines describing every difference over the Tier III keys; empty: identical."""
    lines = []
    for k in sorted(k for k in set(plan_recs) | set(back) if tier3_key(k)):
        a, b = plan_recs.get(k), back.get(k)
        if a == b:
            continue
        if b is None:
            lines.append("0x%04X missing from the read-back (%s)" % (k, rec.decode(k, a)["record"]))
        elif a is None:
            lines.append("0x%04X only in the read-back (%s)" % (k, rec.decode(k, b)["record"]))
        else:
            fd = field_diff(rec.decode(k, a), rec.decode(k, b))
            lines.append("0x%04X differs (%s): %s" % (k, rec.decode(k, a)["record"],
                                                       "; ".join(fd) or "same fields, other bytes"))
    return lines


def summary(plan):
    lines = []
    for p in plan["systems"]:
        lines.append("system %d %-16s syscode 0x%04X cc %-2d model %s net %d site %d  control %s  payload %s  %d TG  "
                     "own ID %d  listen only" % (p["system"], p["name"], lab.syscode(p), p["cc"],
                                                 lab.MODEL_NAMES[p["model"]], p["net"], p["site"],
                                                 ",".join(map(str, p["control"])), ",".join(map(str, p.get("payload", []))),
                                                 len(p["talkgroups"]), p["own_id"]))
    for c in plan["channels"]:
        lines.append("channel %d %-16s -> system %d" % (c["number"], c.get("name", ""), c["system"]))
    return lines


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("check", "records", "diff", "summary"))
    ap.add_argument("plan")
    ap.add_argument("--readback")
    a = ap.parse_args(argv)
    try:
        plan = load_plan(a.plan)
        errs, warns = check(plan)
    except (OSError, ValueError, KeyError, TypeError) as e:
        out("dm32-sysmgr: REFUSED: %s" % e)
        return 2
    for w in warns:
        out("WARN  %s" % w)
    if errs:
        for e in errs:
            out("ERROR %s" % e)
        out("RESULT: plan INVALID (%d error(s))" % len(errs))
        return 2
    recs = records(plan)
    why = rec.audit(recs)
    if a.command == "check":
        for w in why:
            out("NOT LISTEN-ONLY %s" % w)
        out("RESULT: plan OK: %d system(s), %d record(s), listen-only %s" %
            (len(plan["systems"]), len(recs), "yes" if not why else "NO"))
        return 0 if not why else 1
    if a.command == "summary":
        for l in summary(plan):
            out(l)
        return 0
    if a.command == "records":
        out(json.dumps({"plan": plan.get("name", ""),
                        "records": [{"key": "0x%04X" % k, "hex": b.hex(), "decoded": rec.decode(k, b)}
                                    for k, b in sorted(recs.items())],
                        "listen_only": not why, "audit": why}, indent=1))
        return 0 if not why else 1
    if not a.readback:
        out("dm32-sysmgr: REFUSED: diff needs --readback FILE")
        return 2
    try:
        back = read_records(a.readback)
    except (OSError, ValueError, KeyError, TypeError) as e:
        out("dm32-sysmgr: REFUSED: %s" % e)
        return 2
    lines = diff(recs, back)
    for l in lines:
        out(l)
    back_why = rec.audit({k: v for k, v in back.items() if tier3_key(k)})
    for w in back_why:
        out("READ-BACK NOT LISTEN-ONLY %s" % w)
    out("RESULT: %s; read-back listen-only %s" % ("identical" if not lines else "%d difference(s)" % len(lines),
                                                   "yes" if not back_why else "NO"))
    return 0 if not lines and not back_why else 1


if __name__ == "__main__":
    sys.exit(main())
