#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Tier III codeplug records, offline: the PC side of the System Manager (research/22) without any write.

Encodes a lab profile (tools/dm32-t3-lab.py) into the settings-area records upstream's firmware reads
(docs/spec/dmr-trunking-codeplug.md, channel-modes.md 7: system 0x0100+n, system channels 0x0200+i, channel tag
0x0400+c-1), decodes any such record, and audits a set of them for listen-only: the system header's transmit flag
(0x02) clear and every Tier III tag's transmit flag (0x01) clear. Built from the spec; tests/tools/test_t3_records.py
checks it byte for byte against upstream's own encoders (rfoundry_debug.DebugLink.t3_*_record).

  dm32-t3-records.py --profile P.json [--system 0] [--channel 1] [--name NAME]   the records, as JSON, with the audit
  dm32-t3-records.py --decode 0x0100 HEX                                         one record decoded

Writing them to a radio is not done here: that is upstream's Codeplug Editor, or a future configurator behind the
install kit's approval rules (research/22 section 3).
"""
import argparse
import importlib.util
import json
import os
import struct
import sys

CPKV_SYSTEM, CPKV_SYS_CHAN, CPKV_SYS_KEY, CPKV_CH_TAG = 0x0100, 0x0200, 0x0300, 0x0400
SYS_NEEDS_KEY, SYS_TX = 0x01, 0x02
SYSTYPE_DMR_TRUNK = KIND_DMR_TRUNK = 1
TAG_TX, TAG_BASE_OWN, TAG_FALLBACK, TAG_NO_FALLBACK = 0x01, 0x02, 0x04, 0x10
HEADER = struct.Struct("<BBBBIHH")          # type, flags, sharing, identity length, own ID, fallback channel, check
BLOCK = struct.Struct("<BHBBHBIHBBIbBB")     # model .. site count (23 octets)
CHAN = struct.Struct("<BBBBHIIB")
TAG = struct.Struct("<BBHB")
RESERVED_OPTS = 0x0001 | 0x0800             # listen only and authentication are the header's flags (spec 1)


def name_check(name):
    """channel-modes.md 3: FNV-1a 32 of the 16-byte NUL-padded name, folded to 16 bits"""
    h = 0x811C9DC5
    for b in name.encode("latin-1")[:16].ljust(16, b"\0"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return (h ^ (h >> 16)) & 0xFFFF


def system_record(p, tx=False):
    pl = p["plan"]
    plan_flags = 1 if pl["tx_low"] else 0
    opts = p["opts"] & ~RESERVED_OPTS
    sites = list(p.get("sites", []))[:8]
    block = BLOCK.pack(p["model"], p["net"], {"a": 1, "b": 2}[p["radio_par"]], p["cc"], opts, p.get("fb_hold_s", 0),
                       pl["base_tx_hz"], pl["first_lcn"], pl["sep_code"], plan_flags, pl["split_hz"],
                       p.get("leave_dbm", 0), 0, len(sites)) + struct.pack("<%dH" % len(sites), *sites)
    head = HEADER.pack(SYSTYPE_DMR_TRUNK, SYS_TX if tx else 0, 0, 4, p["own_id"], 0, 0)
    return head + p["name"].encode("latin-1")[:16].ljust(16, b"\0") + block


def chan_record(system, lcn, rx_hz, tx_hz, ctrl=False, cc=0xFF):
    return CHAN.pack(system, 0, 0xFF, 1 if ctrl else 0, lcn, rx_hz, tx_hz, cc)


def tag_record(system, name, tx=False):
    return TAG.pack(KIND_DMR_TRUNK, system, name_check(name), TAG_TX if tx else 0)


def decode_system(b):
    t, flags, sharing, idlen, own_id, fb_chan, check = HEADER.unpack_from(b, 0)
    name = b[HEADER.size:HEADER.size + 16].rstrip(b"\0").decode("latin-1")
    blk = b[HEADER.size + 16:]
    out = {"type": t, "flags": flags, "transmit": bool(flags & SYS_TX), "needs_key": bool(flags & SYS_NEEDS_KEY),
           "sharing": sharing, "identity_len": idlen, "own_id": own_id, "fallback_channel": fb_chan, "name": name}
    if len(blk) >= BLOCK.size:
        f = BLOCK.unpack_from(blk, 0)
        n = min(f[13], 8, (len(blk) - BLOCK.size) // 2)
        out.update({"model": f[0], "net": f[1], "category": {1: "A", 2: "B"}.get(f[2], f[2]), "cc": f[3],
                    "options": f[4], "fallback_hold_s": f[5] or 30,
                    "plan": {"base_tx_hz": f[6], "first_lcn": f[7], "sep_code": f[8], "tx_low": bool(f[9] & 1),
                             "no_learn": bool(f[9] & 2), "split_hz": f[10]},
                    "leave_dbm": f[11], "power_save": f[12],
                    "sites": list(struct.unpack_from("<%dH" % n, blk, BLOCK.size))})
        out["usable_block"] = True
    else:
        out["usable_block"] = False
    return out


def decode_chan(b):
    if len(b) < CHAN.size:
        return {"skipped": "shorter than an entry"}
    s, cls, grp, flags, lcn, rx, tx, cc = CHAN.unpack_from(b, 0)
    return {"system": s, "class": cls, "group": grp, "control": bool(flags & 1), "lcn": lcn, "rx_hz": rx, "tx_hz": tx,
            "cc": "system's" if cc == 0xFF else cc}


def decode_tag(b):
    kind, system, check, flags = TAG.unpack_from(b, 0)
    return {"kind": kind, "system": system, "name_check": check, "flags": flags, "transmit": bool(flags & TAG_TX),
            "base_own": bool(flags & TAG_BASE_OWN), "own_fallback": bool(flags & TAG_FALLBACK)}


def decode(key, b):
    if CPKV_SYSTEM <= key < CPKV_SYSTEM + 0x100:
        return dict(decode_system(b), record="system %d" % (key - CPKV_SYSTEM))
    if CPKV_SYS_CHAN <= key < CPKV_SYS_CHAN + 0x100:
        return dict(decode_chan(b), record="system channel entry %d" % (key - CPKV_SYS_CHAN))
    if CPKV_SYS_KEY <= key < CPKV_SYS_KEY + 0x100:
        return {"record": "key of system %d" % (key - CPKV_SYS_KEY), "len": len(b)}      # never printed
    if CPKV_CH_TAG <= key < CPKV_CH_TAG + 0x400:
        return dict(decode_tag(b), record="tag of channel %d" % (key - CPKV_CH_TAG + 1))
    return {"record": "not a Tier III key"}


def audit(records):
    """records: {key: bytes}. Returns the reasons it is not listen-only (empty: listen-only)."""
    why = []
    for key, b in sorted(records.items()):
        d = decode(key, b)
        if d["record"].startswith("system ") and "channel" not in d["record"] and d.get("type") == SYSTYPE_DMR_TRUNK:
            if d["transmit"]:
                why.append("0x%04X: the system's transmit flag is set" % key)
            if d.get("options", 0) & 0x0040:
                why.append("0x%04X: register with talkgroups (0x0040) is set" % key)
            if d.get("options", 0) & 0x0080:
                why.append("0x%04X: ambient listening (0x0080) is set" % key)
            if not d["own_id"]:
                why.append("0x%04X: own ID 0: the radio's DMR ID must be set, or the system is unavailable" % key)
        elif d["record"].startswith("tag ") and d.get("kind") == KIND_DMR_TRUNK and d["transmit"]:
            why.append("0x%04X: the trunked channel's transmit flag is set" % key)
    return why


def profile_records(p, system=0, channel=1, channel_name=None):
    lab = load_lab()
    lab.validate(p)
    recs = {CPKV_SYSTEM + system: system_record(p)}
    i = 0
    for lcn in p["control"]:
        rx, tx = lab.lcn_hz(p, lcn)
        recs[CPKV_SYS_CHAN + i] = chan_record(system, lcn, rx, tx, ctrl=True)
        i += 1
    for lcn in p.get("payload", []):
        rx, tx = lab.lcn_hz(p, lcn)
        recs[CPKV_SYS_CHAN + i] = chan_record(system, lcn, rx, tx)
        i += 1
    recs[CPKV_CH_TAG + channel - 1] = tag_record(system, channel_name or p["name"])
    return recs


def load_lab():
    spec = importlib.util.spec_from_file_location("t3lab", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                        "dm32-t3-lab.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--profile")
    ap.add_argument("--system", type=int, default=0)
    ap.add_argument("--channel", type=int, default=1, help="the trunked channel's number in the codeplug (1..)")
    ap.add_argument("--name", help="the trunked channel's name (for the tag's name check); default the system name")
    ap.add_argument("--decode", nargs=2, metavar=("KEY", "HEX"))
    a = ap.parse_args(argv)
    try:
        if a.decode:
            key = int(a.decode[0], 0)
            out(json.dumps(decode(key, bytes.fromhex(a.decode[1])), indent=1))
            return 0
        if not 0 <= a.system <= 7 or a.channel < 1:
            raise ValueError("--system 0-7, --channel from 1")
        lab = load_lab()
        p = lab.load(a.profile)
        recs = profile_records(p, a.system, a.channel, a.name)
    except (ValueError, OSError, struct.error) as e:
        out("dm32-t3-records: REFUSED: %s" % e)
        return 2
    why = audit(recs)
    out(json.dumps({"records": [{"key": "0x%04X" % k, "hex": b.hex(), "decoded": decode(k, b)}
                                for k, b in sorted(recs.items())],
                    "listen_only": not why, "audit": why}, indent=1))
    return 0 if not why else 1


if __name__ == "__main__":
    sys.exit(main())
