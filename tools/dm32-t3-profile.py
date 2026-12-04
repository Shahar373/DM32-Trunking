#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Tier III System Manager profiles, offline: the PC side of the on-radio editor's profiles (Phase 10, research/29).

A profile is what the radio's System Manager holds for one system (firmware/patches/rx-only-sysmgr, t3_profile.h): the
identity (model, network, category, colour code; each may be "unknown"), the options, an optional calculated plan, the
channel table (up to 8 channels, up to 4 control) and the sites (up to 8). This tool reads and writes such profiles as
JSON or CSV, checks them with the radio's own rules, encodes the codeplug records the radio stores (byte for byte
those of t3_profile.c, checked by tests/sysmgr/check_records.py), decodes records read back, and compares profiles.

  dm32-t3-profile.py validate  PROFILE                 the radio's checks: exit 0 ready, 1 a draft, 2 not valid
  dm32-t3-profile.py fields    PROFILE                 each field: known / unknown / not applicable / required
  dm32-t3-profile.py convert   IN OUT                  JSON <-> CSV (by extension); refuses a profile not valid
  dm32-t3-profile.py records   PROFILE [--first-entry N]   the records, as JSON ({"0x0100": "hex", ...} and decoded)
  dm32-t3-profile.py readback  RECORDS [--system N] [--out FILE]   records read back -> the profile (JSON)
  dm32-t3-profile.py compare   A B                     two profiles or read-backs: exit 0 same, 1 different
  dm32-t3-profile.py compat    RECORDS                 rollback check of an export: what the Phase 9 image (af98e843)
                                                       would hunt and show; exit 0 safe, 1 warnings, 2 a hazard
  dm32-t3-profile.py limits                            the limits the radio enforces

Nothing here talks to a radio or writes one: every command reads and writes local files only. Writing records to a
radio is a separate, approved step (hardware/sysmgr-kit). A profile is always listen only: no field can ask to
transmit, and the record's transmit and key flags are never set.
"""
import argparse
import csv
import io
import json
import os
import struct
import sys

FORMAT = "dm32-t3-profile/1"
SYSTEMS = 8
CHANS = 8                  # RADIO_T3_CHANS: the channels the radio reads
CTRL_MAX = 4               # T3_CTRL_MAX
SITES_MAX = 8              # T3_SITES_MAX
NAME_LEN = 16
SITE_NAME = 12
LCN_MAX = 4094
ID_MAX = 16776415
CPKV_SYSTEM, CPKV_SYS_CHAN = 0x0100, 0x0200
CLASS_CHANNEL, CLASS_SITE, CLASS_PLAN, CLASS_PARKED = 0, 1, 2, 0x80   # CLASS_PARKED: a disabled site's channel
SYS_HDR = 28
BLOCK = struct.Struct("<BHBBHBIHBBIbBB")
HEADER = struct.Struct("<BBBBIHH")
CHAN = struct.Struct("<BBBBHIIB")
EF_CONTROL, EF_CAND, EF_PLAN, EF_OFF = 0x01, 0x10, 0x20, 0x10
GROUP_SYSTEM = 0xFF
CC_SYSTEM = 0xFF
MODELS = ("tiny", "small", "large", "huge")
NET_BITS = (9, 7, 4, 2)
SEP_HZ = (5000, 6250, 10000, 12500, 15000, 20000, 25000, 30000)
OPTIONS = {"all_call": 0x0002, "emergency_any": 0x0004, "monitor": 0x0008, "private": 0x0020, "no_roaming": 0x0200}
UNKNOWN = "unknown"
CSV_COLS = ("type", "field", "value", "lcn", "rx_mhz", "tx_mhz", "role", "cc", "site", "site_id", "enabled", "from_plan")

LIMITS = [
    ("systems (profile slots)", "%d (0-%d)" % (SYSTEMS, SYSTEMS - 1)),
    ("channels per profile", "%d (the radio reads the first %d channel entries)" % (CHANS, CHANS)),
    ("control channels per profile", "%d, at least 1 to start" % CTRL_MAX),
    ("sites per profile", "%d, IDs below 2^(12 - network bits)" % SITES_MAX),
    ("name", "1-%d Latin-1 characters" % NAME_LEN),
    ("site name", "1-%d characters" % SITE_NAME),
    ("LCN", "1-%d, one per site (and per system-wide table)" % LCN_MAX),
    ("RX frequency", "136-174 or 400-480 MHz; unknown only in a draft"),
    ("TX frequency", "100-1000 MHz or unknown (never used: listen only)"),
    ("colour code", "0-15; a channel may use the system's"),
    ("network", "below 2^bits: tiny 512, small 128, large 16, huge 4"),
    ("own ID", "0 (the radio's DMR ID) to %d" % ID_MAX),
    ("options", ", ".join(sorted(OPTIONS)) + " (nothing that registers or transmits)"),
    ("entry keys (whole codeplug)", "255 (0x0200-0x02FE), shared by every system"),
]


class ProfileError(ValueError):
    pass


def mhz(hz):
    return "%d.%05d" % (hz // 1000000, (hz % 1000000) // 10)


def hz_of(v, what):
    """A frequency in MHz (number or text) -> Hz, rounded to 10 Hz as the radio's entry; '' / None / unknown -> 0"""
    if v is None or v == "" or (isinstance(v, str) and v.strip().lower() == UNKNOWN):
        return 0
    try:
        return int(round(float(v) * 100000)) * 10
    except (TypeError, ValueError):
        raise ProfileError("%s: %r is not a frequency in MHz" % (what, v))


def int_of(v, what):
    if isinstance(v, bool):
        raise ProfileError("%s: %r is not a number" % (what, v))
    try:
        return int(v, 0) if isinstance(v, str) else int(v)
    except (TypeError, ValueError):
        raise ProfileError("%s: %r is not a number" % (what, v))


def bool_of(v, what):
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("1", "yes", "true", "on", "y"):
        return True
    if s in ("0", "no", "false", "off", "n", ""):
        return False
    raise ProfileError("%s: %r is not yes/no" % (what, v))


def is_unknown(v):
    return v is None or (isinstance(v, str) and v.strip().lower() == UNKNOWN)


# ---------------------------------------------------------------- the model (t3_profile.h)

def normalize(d):
    """A profile as read (JSON object) -> the model: every field present, unknowns as None. Raises ProfileError for
    what cannot be read at all (wrong types); the radio's rules are check_store / check."""
    if not isinstance(d, dict):
        raise ProfileError("a profile is a JSON object")
    if d.get("format", FORMAT) != FORMAT:
        raise ProfileError("format %r: this tool reads %s" % (d.get("format"), FORMAT))
    for k in ("transmit", "tx_allowed", "register"):
        if d.get(k):
            raise ProfileError("%s requested: refused (a profile is listen only)" % k)
    p = {"format": FORMAT}
    p["system"] = int_of(d.get("system", 0), "system")
    p["name"] = str(d.get("name", ""))
    p["own_id"] = int_of(d.get("own_id", 0), "own_id")
    m = d.get("model")
    if is_unknown(m):
        p["model"] = None
    elif isinstance(m, str) and m.strip().lower() in MODELS:
        p["model"] = MODELS.index(m.strip().lower())
    else:
        p["model"] = int_of(m, "model")
    p["net"] = None if is_unknown(d.get("net")) else int_of(d.get("net"), "net")
    c = d.get("category")
    if is_unknown(c):
        p["category"] = None
    elif str(c).strip().upper() in ("A", "B"):
        p["category"] = str(c).strip().upper()
    else:
        raise ProfileError("category: %r (A, B or unknown)" % c)
    p["cc"] = None if is_unknown(d.get("cc")) else int_of(d.get("cc"), "cc")
    opts = d.get("options", [])
    if isinstance(opts, str):
        opts = [o.strip() for o in opts.replace(";", ",").split(",") if o.strip()]
    if not isinstance(opts, list):
        raise ProfileError("options: a list of %s" % ", ".join(sorted(OPTIONS)))
    p["options"] = [str(o) for o in opts]
    pl = d.get("plan")
    if pl in (None, "", "none"):
        p["plan"] = None
    else:
        if not isinstance(pl, dict):
            raise ProfileError("plan: an object (base_tx_mhz, first_lcn, spacing_hz, split_mhz, tx_below_rx) or null")
        sp = int_of(pl.get("spacing_hz", 12500), "plan.spacing_hz")
        p["plan"] = {"base_tx_hz": hz_of(pl.get("base_tx_mhz"), "plan.base_tx_mhz"),
                     "first_lcn": int_of(pl.get("first_lcn", 1), "plan.first_lcn"),
                     "sep": SEP_HZ.index(sp) if sp in SEP_HZ else -1, "spacing_hz": sp,
                     "split_hz": hz_of(pl.get("split_mhz", 0), "plan.split_mhz"),
                     "tx_low": bool_of(pl.get("tx_below_rx", False), "plan.tx_below_rx")}
        if p["plan"]["base_tx_hz"] == 0:
            raise ProfileError("plan.base_tx_mhz: needed for a calculated plan (use \"plan\": null for table only)")
    sites = d.get("sites", [])
    if not isinstance(sites, list):
        raise ProfileError("sites: a list")
    p["sites"] = []
    for i, s in enumerate(sites):
        if not isinstance(s, dict):
            raise ProfileError("sites[%d]: an object" % i)
        p["sites"].append({"name": str(s.get("name", "")), "id": int_of(s.get("id"), "sites[%d].id" % i),
                           "enabled": bool_of(s.get("enabled", True), "sites[%d].enabled" % i)})
    chans = d.get("channels", [])
    if not isinstance(chans, list):
        raise ProfileError("channels: a list")
    p["channels"] = []
    for i, c in enumerate(chans):
        if not isinstance(c, dict):
            raise ProfileError("channels[%d]: an object" % i)
        what = "channels[%d]" % i
        role = str(c.get("role", "traffic")).strip().lower()
        if role not in ("control", "traffic"):
            raise ProfileError("%s.role: %r (control or traffic)" % (what, c.get("role")))
        cc = c.get("cc", "system")
        p["channels"].append({
            "lcn": int_of(c.get("lcn"), what + ".lcn"),
            "rx_hz": hz_of(c.get("rx_mhz"), what + ".rx_mhz"),
            "tx_hz": hz_of(c.get("tx_mhz"), what + ".tx_mhz"),
            "control": role == "control",
            "cc": CC_SYSTEM if cc in (None, "", "system") else int_of(cc, what + ".cc"),
            "site": None if c.get("site") in (None, "", "system") else str(c.get("site")),
            "from_plan": bool_of(c.get("from_plan", False), what + ".from_plan")})
    return p


TX_MIN, TX_MAX = 100_000_000, 1_000_000_000     # T3P_TX_MIN / T3P_TX_MAX: a known TX, and a plan's base


def plan_base_ok(hz):
    return TX_MIN <= hz <= TX_MAX


def lcn_hz(p, lcn):
    """(rx, tx) of lcn on the profile's plan, None where it gives none (t3p_lcn_hz, Phase 10.2): no plan, a base
    outside 100-1000 MHz, LCN 0 / past 4094 / below the plan, a TX past 1000 MHz, a split at or past the TX below it,
    an RX past 32 bits. Never a negative or wrapped value"""
    pl = p["plan"]
    if (pl is None or not plan_base_ok(pl["base_tx_hz"]) or not 1 <= lcn <= LCN_MAX or lcn < pl["first_lcn"]
            or not 0 <= pl["sep"] <= 7):
        return None
    tx = pl["base_tx_hz"] + (lcn - pl["first_lcn"]) * SEP_HZ[pl["sep"]]
    if tx > TX_MAX or (not pl["tx_low"] and pl["split_hz"] >= tx):
        return None
    rx = tx + pl["split_hz"] if pl["tx_low"] else tx - pl["split_hz"]
    return (rx, tx) if rx <= 0xFFFFFFFF else None


def apply_plan(p):
    """Channels from the plan take its frequencies; one it gives none is unresolved (0), never an older value"""
    for c in p["channels"]:
        if c["from_plan"]:
            c["rx_hz"], c["tx_hz"] = lcn_hz(p, c["lcn"]) or (0, 0)


def off_plan(c, rx, tx):
    """A channel taken off the plan keeps rx and tx only where they are valid (t3_profile.c off_plan)"""
    c["rx_hz"] = rx if in_band(rx) else 0
    c["tx_hz"] = tx if c["rx_hz"] and TX_MIN <= tx <= TX_MAX else 0
    c["from_plan"] = False


def in_band(hz):
    return 136000000 <= hz <= 174000000 or 400000000 <= hz <= 480000000


def chan_tag(i, c):
    return "channel %d (LCN %d)" % (i + 1, c["lcn"])


def site_names(p):
    return {s["name"]: i for i, s in enumerate(p["sites"])}


def group_on(p, site):
    if site is None:
        return True
    i = site_names(p).get(site)
    return i is not None and p["sites"][i]["enabled"]


def check_store(p):
    """What may not be stored at all (t3p_check_store): human-readable reasons; empty: storable (maybe as a draft)"""
    e = []
    if not p["name"]:
        e.append("name: empty (give the profile a name)")
    elif len(p["name"].encode("latin-1", "replace")) > NAME_LEN:
        e.append("name: longer than %d characters" % NAME_LEN)
    if not 0 <= p["system"] < SYSTEMS:
        e.append("system: %d, must be 0-%d" % (p["system"], SYSTEMS - 1))
    if p["model"] is not None and not 0 <= p["model"] <= 3:
        e.append("model: %r, must be tiny, small, large, huge or unknown" % p["model"])
    elif p["model"] is not None and p["net"] is not None and not 0 <= p["net"] < (1 << NET_BITS[p["model"]]):
        e.append("network: %d too big for the %s model (below %d)" % (p["net"], MODELS[p["model"]],
                                                                       1 << NET_BITS[p["model"]]))
    if p["net"] is not None and not 0 <= p["net"] < 0xFFFF:
        e.append("network: %d out of range" % p["net"])
    if p["cc"] is not None and not 0 <= p["cc"] <= 15:
        e.append("colour code: %d, must be 0-15" % p["cc"])
    bad = [o for o in p["options"] if o not in OPTIONS]
    if bad:
        e.append("options: %s not allowed (allowed: %s; nothing that registers or transmits)" %
                 (", ".join(bad), ", ".join(sorted(OPTIONS))))
    if not 0 <= p["own_id"] <= ID_MAX:
        e.append("own ID: %d, must be 0 (the radio's ID) to %d" % (p["own_id"], ID_MAX))
    pl = p["plan"]
    if pl is not None:
        if pl["sep"] < 0:
            e.append("plan: spacing %d Hz not one of %s" % (pl["spacing_hz"], ", ".join(map(str, SEP_HZ))))
        if not 1 <= pl["first_lcn"] <= LCN_MAX:
            e.append("plan: first LCN %d, must be 1-%d" % (pl["first_lcn"], LCN_MAX))
        if not plan_base_ok(pl["base_tx_hz"]):
            e.append("plan: base TX %s MHz not valid (100-1000 MHz)" % mhz(pl["base_tx_hz"]))
    if len(p["channels"]) > CHANS:
        e.append("channels: %d, the radio reads at most %d" % (len(p["channels"]), CHANS))
    if len(p["sites"]) > SITES_MAX:
        e.append("sites: %d, at most %d" % (len(p["sites"]), SITES_MAX))
    seen = {}
    for i, s in enumerate(p["sites"]):
        tag = "site %d (%s)" % (i + 1, s["name"] or "no name")
        if not s["name"]:
            e.append("%s: give the site a name" % tag)
        elif len(s["name"].encode("latin-1", "replace")) > SITE_NAME:
            e.append("%s: name longer than %d characters" % (tag, SITE_NAME))
        if p["model"] is not None and 0 <= p["model"] <= 3 and not 0 <= s["id"] < (1 << (12 - NET_BITS[p["model"]])):
            e.append("%s: ID %d too big for the %s model (below %d)" % (tag, s["id"], MODELS[p["model"]],
                                                                       1 << (12 - NET_BITS[p["model"]])))
        if s["id"] in seen:
            e.append("%s: ID %d also used by site %d" % (tag, s["id"], seen[s["id"]] + 1))
        seen.setdefault(s["id"], i)
        if s["name"] in [t["name"] for t in p["sites"][:i]]:
            e.append("%s: another site has that name" % tag)
    names = site_names(p)
    lcns = {}
    for i, c in enumerate(p["channels"]):
        tag = chan_tag(i, c)
        if not 1 <= c["lcn"] <= LCN_MAX:
            e.append("%s: LCN must be 1-%d" % (tag, LCN_MAX))
        if c["from_plan"] and lcn_hz(p, c["lcn"]) is None:
            e.append("%s: marked from the plan, but %s" % (
                tag, "there is no calculated plan" if pl is None else
                "the LCN is below the plan's first" if 1 <= c["lcn"] < pl["first_lcn"] else
                "the plan gives it no valid frequency (base, split or spacing)"))
        if c["rx_hz"] and not in_band(c["rx_hz"]):
            e.append("%s: RX %s MHz outside 136-174 / 400-480 MHz" % (tag, mhz(c["rx_hz"])))
        if c["tx_hz"] and not 100000000 <= c["tx_hz"] <= 1000000000:
            e.append("%s: TX %s MHz not valid (100-1000 MHz, or unknown)" % (tag, mhz(c["tx_hz"])))
        if c["cc"] != CC_SYSTEM and not 0 <= c["cc"] <= 15:
            e.append("%s: colour code %d, must be 0-15 or the system's" % (tag, c["cc"]))
        if c["site"] is not None and c["site"] not in names:
            e.append("%s: site %r is not in the profile's sites" % (tag, c["site"]))
        key = (c["lcn"], c["site"])
        if key in lcns:
            e.append("%s: LCN %d already used by channel %d of the same %s" %
                     (tag, c["lcn"], lcns[key] + 1, "site" if c["site"] else "system-wide table"))
        lcns.setdefault(key, i)
    nctrl = sum(1 for c in p["channels"] if c["control"])
    if nctrl > CTRL_MAX:
        e.append("control channels: %d, at most %d" % (nctrl, CTRL_MAX))
    return e


def check(p):
    """(errors, draft reasons): errors -> not valid; draft reasons -> stored, but it cannot start (t3p_check)"""
    errs = check_store(p)
    if errs:
        return errs, []
    d = []
    for f, label in (("model", "model"), ("net", "network"), ("category", "category"), ("cc", "colour code")):
        if p[f] is None:
            d.append("%s: unknown (required before starting)" % label)
    if p["sites"] and not any(s["enabled"] for s in p["sites"]):
        d.append("sites: every site is disabled (enable one, or remove the sites for any site)")
    seen = {}
    ctrl = 0
    for i, c in enumerate(p["channels"]):
        if not group_on(p, c["site"]):
            continue
        if not c["rx_hz"]:
            d.append("%s: RX frequency unknown (required: the radio would read this channel)" % chan_tag(i, c))
        j = seen.get(c["lcn"])
        if j is not None and p["channels"][j]["rx_hz"] != c["rx_hz"]:
            d.append("%s: LCN %d is also channel %d at another frequency, both read by the radio (it keeps one table: "
                     "disable one site)" % (chan_tag(i, c), c["lcn"], j + 1))
        seen.setdefault(c["lcn"], i)
        ctrl += 1 if c["control"] else 0
    if ctrl == 0:
        d.append("no control channel on the system or an enabled site (required before starting)")
    return [], d


def field_status(p):
    """[(field, status, value)]: status known / unknown (required) / not applicable"""
    def st(v):
        return "unknown (required before starting)" if v is None else "known"
    out = [("name", "known" if p["name"] else "missing (required)", p["name"]),
           ("model", st(p["model"]), MODELS[p["model"]] if p["model"] is not None and 0 <= p["model"] <= 3 else UNKNOWN),
           ("network", st(p["net"]), UNKNOWN if p["net"] is None else p["net"]),
           ("category", st(p["category"]), p["category"] or UNKNOWN),
           ("colour code", st(p["cc"]), UNKNOWN if p["cc"] is None else p["cc"]),
           ("own ID", "known", "radio's DMR ID" if p["own_id"] == 0 else p["own_id"]),
           ("calculated plan", "known" if p["plan"] else "not applicable (table only)",
            mhz(p["plan"]["base_tx_hz"]) if p["plan"] else "none"),
           ("sites", "known" if p["sites"] else "not applicable (any site)", len(p["sites"])),
           ("transmit", "not applicable (listen only)", "never")]
    for i, c in enumerate(p["channels"]):
        out.append(("%s RX" % chan_tag(i, c), "known" if c["rx_hz"] else "unknown (required before starting)",
                    mhz(c["rx_hz"]) if c["rx_hz"] else UNKNOWN))
        out.append(("%s TX" % chan_tag(i, c), "known" if c["tx_hz"] else "unknown (not applicable: listen only)",
                    mhz(c["tx_hz"]) if c["tx_hz"] else UNKNOWN))
    return out


# ---------------------------------------------------------------- records (t3_profile.c)

def groups(p):
    """site name -> group: the site's place in the list (as the radio gives a new site the lowest free group)"""
    return {s["name"]: i for i, s in enumerate(p["sites"])}


def system_record(p):
    pl = p["plan"] or {"base_tx_hz": 0, "first_lcn": 0, "sep": 0, "tx_low": False, "split_hz": 0}
    opts = 0
    for o in p["options"]:
        opts |= OPTIONS[o]
    ids = [s["id"] for s in p["sites"] if s["enabled"]]
    block = BLOCK.pack(0xFF if p["model"] is None else p["model"], 0xFFFF if p["net"] is None else p["net"],
                       0 if p["category"] is None else {"A": 1, "B": 2}[p["category"]],
                       0xFF if p["cc"] is None else p["cc"], opts, 0, pl["base_tx_hz"], pl["first_lcn"],
                       max(pl["sep"], 0), 1 if pl["tx_low"] else 0, pl["split_hz"], 0, 0, len(ids))
    head = HEADER.pack(1, 0, 0, 4, p["own_id"], 0, 0)
    return head + p["name"].encode("latin-1")[:NAME_LEN].ljust(NAME_LEN, b"\0") + block + \
        struct.pack("<%dH" % len(ids), *ids)


def chan_entry(p, c, ready):
    g = GROUP_SYSTEM if c["site"] is None else groups(p)[c["site"]]
    flags = (EF_CONTROL if ready else EF_CAND) if c["control"] else 0
    flags |= EF_PLAN if c["from_plan"] else 0
    # a disabled site's channel is parked (class 0x80): no loader reads it, Phase 9's included (t3p_encode_chan)
    parked = c["site"] is not None and not p["sites"][g]["enabled"]
    return CHAN.pack(p["system"], CLASS_PARKED if parked else CLASS_CHANNEL, g, flags, c["lcn"], c["rx_hz"],
                     c["tx_hz"], c["cc"])


def site_entry(p, i):
    s = p["sites"][i]
    return struct.pack("<BBBBH", p["system"], 1, i, 0 if s["enabled"] else EF_OFF, s["id"]) + \
        s["name"].encode("latin-1")[:SITE_NAME].ljust(SITE_NAME, b"\0")


def records(p, first_entry=0):
    """{key: bytes}: the system record and its entries, channels then sites, numbered from first_entry (a radio's save
    takes the lowest free numbers: on an empty codeplug, these). Raises ProfileError when the profile is not valid."""
    errs = check_store(p)
    if errs:
        raise ProfileError("not valid: " + "; ".join(errs))
    apply_plan(p)
    ready = not check(p)[1]
    recs = {CPKV_SYSTEM + p["system"]: system_record(p)}
    k = first_entry
    for c in p["channels"]:
        recs[CPKV_SYS_CHAN + k] = chan_entry(p, c, ready)
        k += 1
    for i in range(len(p["sites"])):
        recs[CPKV_SYS_CHAN + k] = site_entry(p, i)
        k += 1
    if k > 0xFF:
        raise ProfileError("entries past 0x02FE: first entry %d is too high" % first_entry)
    return recs


def from_records(recs, system=0):
    """Records read back ({key: bytes}) -> the profile of one system, as the radio reads it (t3p_decode,
    t3p_add_entry, t3p_settle): entries in key order, channels (parked or not) then sites; a parked channel whose
    site is gone is dropped; entries it does not hold are counted"""
    b = recs.get(CPKV_SYSTEM + system)
    if b is None:
        raise ProfileError("no system record 0x%04X in the read-back" % (CPKV_SYSTEM + system))
    if len(b) < SYS_HDR + BLOCK.size or b[0] != 1:
        raise ProfileError("0x%04X is not a Tier III system record" % (CPKV_SYSTEM + system))
    t, flags, _, _, own_id, _, _ = HEADER.unpack_from(b, 0)
    if flags & 0x03:
        raise ProfileError("0x%04X: transmit or key flag set (flags 0x%02X): not a listen-only profile"
                           % (CPKV_SYSTEM + system, flags))
    f = BLOCK.unpack_from(b, SYS_HDR)
    p = {"format": FORMAT, "system": system, "name": b[12:28].rstrip(b"\0").decode("latin-1"), "own_id": own_id,
         "model": f[0] if f[0] <= 3 else None, "net": None if f[1] == 0xFFFF else f[1],
         "category": {1: "A", 2: "B"}.get(f[2]), "cc": f[3] if f[3] <= 15 else None,
         "options": [o for o, v in sorted(OPTIONS.items()) if f[4] & v],
         "plan": None if f[6] == 0 else {"base_tx_hz": f[6], "first_lcn": f[7], "sep": f[8] & 7,
                                         "spacing_hz": SEP_HZ[f[8] & 7], "split_hz": f[10], "tx_low": bool(f[9] & 1)},
         "sites": [], "channels": [], "kept_entries": 0}
    block_ids = [struct.unpack_from("<H", b, SYS_HDR + BLOCK.size + 2 * i)[0]
                 for i in range(min(f[13], SITES_MAX, (len(b) - SYS_HDR - BLOCK.size) // 2))]
    ents = sorted((k - CPKV_SYS_CHAN, v) for k, v in recs.items()
                  if CPKV_SYS_CHAN <= k < CPKV_SYS_CHAN + 0xFF and len(v) >= 4 and v[0] == system)
    site_by_group = {}
    for at, e in ents:
        if e[1] == 1 and len(e) >= 6 and e[2] < SITES_MAX and e[2] not in site_by_group and len(p["sites"]) < SITES_MAX:
            name = e[6:6 + SITE_NAME].split(b"\0")[0].decode("latin-1") or "SITE %d" % struct.unpack_from("<H", e, 4)[0]
            site_by_group[e[2]] = name
            p["sites"].append({"name": name, "id": struct.unpack_from("<H", e, 4)[0], "enabled": not e[3] & EF_OFF})
    if not p["sites"]:
        p["sites"] = [{"name": "SITE %d" % i, "id": i, "enabled": True} for i in block_ids]
    for at, e in ents:
        if e[1] in (CLASS_CHANNEL, CLASS_PARKED) and len(e) >= CHAN.size and len(p["channels"]) < CHANS:
            _, cls, g, fl, lcn, rx, tx, cc = CHAN.unpack_from(e, 0)
            have = g in site_by_group if site_by_group else g < len(p["sites"])
            if cls == CLASS_PARKED and not have:
                continue                                    # orphan: t3p_settle drops it, the next save deletes it
            c = {"lcn": lcn, "rx_hz": rx, "tx_hz": tx, "control": bool(fl & (EF_CONTROL | EF_CAND)),
                 "cc": cc, "site": None if g == GROUP_SYSTEM else site_by_group.get(g, "group %d" % g),
                 "from_plan": bool(fl & EF_PLAN)}
            if c["from_plan"] and lcn_hz(p, lcn) is None:
                off_plan(c, rx, tx)                         # t3p_settle: the plan is gone, what the entry holds if valid
            p["channels"].append(c)
        elif not (e[1] == 1 and len(e) >= 6 and e[2] < SITES_MAX):
            p["kept_entries"] += 1
    return p


# ---------------------------------------------------------------- JSON and CSV

def to_json(p):
    """The model -> the file form (MHz, names, "unknown")"""
    d = {"format": FORMAT, "system": p["system"], "name": p["name"], "own_id": p["own_id"],
         "model": UNKNOWN if p["model"] is None else MODELS[p["model"]] if 0 <= p["model"] <= 3 else p["model"],
         "net": UNKNOWN if p["net"] is None else p["net"], "category": p["category"] or UNKNOWN,
         "cc": UNKNOWN if p["cc"] is None else p["cc"], "options": list(p["options"])}
    pl = p["plan"]
    d["plan"] = None if pl is None else {"base_tx_mhz": mhz(pl["base_tx_hz"]), "first_lcn": pl["first_lcn"],
                                         "spacing_hz": pl["spacing_hz"], "split_mhz": mhz(pl["split_hz"]),
                                         "tx_below_rx": pl["tx_low"]}
    d["sites"] = [dict(s) for s in p["sites"]]
    d["channels"] = [{"lcn": c["lcn"], "rx_mhz": mhz(c["rx_hz"]) if c["rx_hz"] else UNKNOWN,
                      "tx_mhz": mhz(c["tx_hz"]) if c["tx_hz"] else UNKNOWN,
                      "role": "control" if c["control"] else "traffic",
                      "cc": "system" if c["cc"] == CC_SYSTEM else c["cc"], "site": c["site"] or "system",
                      "from_plan": c["from_plan"]} for c in p["channels"]]
    if p.get("kept_entries"):
        d["kept_entries"] = p["kept_entries"]
    return d


def to_csv(p):
    d = to_json(p)
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(CSV_COLS)
    for k in ("format", "system", "name", "own_id", "model", "net", "category", "cc"):
        w.writerow(["system", k, d[k]] + [""] * 9)
    w.writerow(["system", "options", ";".join(d["options"])] + [""] * 9)
    if d["plan"]:
        for k in ("base_tx_mhz", "first_lcn", "spacing_hz", "split_mhz", "tx_below_rx"):
            v = d["plan"][k]
            w.writerow(["plan", k, ("yes" if v else "no") if isinstance(v, bool) else v] + [""] * 9)
    for s in d["sites"]:
        w.writerow(["site", "", "", "", "", "", "", "", s["name"], s["id"], "yes" if s["enabled"] else "no", ""])
    for c in d["channels"]:
        w.writerow(["channel", "", "", c["lcn"], c["rx_mhz"], c["tx_mhz"], c["role"], c["cc"], c["site"], "", "",
                    "yes" if c["from_plan"] else "no"])
    return f.getvalue()


def from_csv(text):
    rows = list(csv.DictReader(io.StringIO(text)))
    d = {"sites": [], "channels": []}
    plan = {}
    for n, r in enumerate(rows, 2):
        t = (r.get("type") or "").strip().lower()
        if t == "system":
            d[r["field"].strip()] = r.get("value", "")
        elif t == "plan":
            plan[r["field"].strip()] = r.get("value", "")
        elif t == "site":
            d["sites"].append({"name": r.get("site", ""), "id": r.get("site_id", ""), "enabled": r.get("enabled", "yes")})
        elif t == "channel":
            d["channels"].append({"lcn": r.get("lcn", ""), "rx_mhz": r.get("rx_mhz", ""), "tx_mhz": r.get("tx_mhz", ""),
                                  "role": r.get("role", "") or "traffic", "cc": r.get("cc", "") or "system",
                                  "site": r.get("site", "") or None, "from_plan": r.get("from_plan", "no")})
        elif t:
            raise ProfileError("CSV line %d: type %r (system, plan, site or channel)" % (n, r.get("type")))
    d["plan"] = plan or None
    if isinstance(d.get("options"), str):
        d["options"] = [o for o in d["options"].split(";") if o]
    for k in ("system", "own_id"):
        if d.get(k) == "":
            del d[k]
    return d


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    return raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")


def load(path):
    text = read_text(path)
    if path.lower().endswith(".csv"):
        return normalize(from_csv(text))
    d = json.loads(text)
    if isinstance(d, dict) and ("records" in d or any(str(k).lower().startswith("0x01") for k in d)):
        return None     # a read-back, not a profile
    return normalize(d)


def read_records(path):
    d = json.loads(read_text(path))
    if isinstance(d, dict) and isinstance(d.get("records"), list):
        d = {r["key"]: r["hex"] for r in d["records"]}
    if not isinstance(d, dict):
        raise ProfileError("a read-back is a JSON object of key: hex")
    out = {}
    for k, v in d.items():
        key = int(k, 0) if isinstance(k, str) else int(k)
        if 0x0300 <= key < 0x0400:
            continue    # a system's key: never read or printed
        out[key] = bytes.fromhex(v)
    return out


def load_any(path, system=None):
    p = load(path)
    if p is None:
        recs = read_records(path)
        n = system if system is not None else min((k - CPKV_SYSTEM for k in recs if CPKV_SYSTEM <= k < CPKV_SYSTEM + SYSTEMS),
                                                  default=0)
        p = from_records(recs, n)
    apply_plan(p)
    return p


def compare(a, b):
    """Human-readable differences between two profiles (the model's fields, channels by position)"""
    ja, jb = to_json(a), to_json(b)
    out = []
    for k in ("system", "name", "own_id", "model", "net", "category", "cc", "options", "plan"):
        if ja.get(k) != jb.get(k):
            out.append("%s: %r -> %r" % (k, ja.get(k), jb.get(k)))
    for what in ("sites", "channels"):
        la, lb = ja[what], jb[what]
        for i in range(max(len(la), len(lb))):
            if i >= len(la):
                out.append("%s %d: only in the second: %s" % (what[:-1], i + 1, json.dumps(lb[i])))
            elif i >= len(lb):
                out.append("%s %d: only in the first: %s" % (what[:-1], i + 1, json.dumps(la[i])))
            else:
                for k in la[i]:
                    if la[i][k] != lb[i].get(k):
                        out.append("%s %d %s: %r -> %r" % (what[:-1], i + 1, k, la[i][k], lb[i].get(k)))
    if ja.get("kept_entries", 0) != jb.get("kept_entries", 0):
        out.append("entries the editor does not hold: %d -> %d" % (ja.get("kept_entries", 0), jb.get("kept_entries", 0)))
    return out


# ---------------------------------------------------------------- rollback to Phase 9 (research/29a)

def phase9_channels(recs, n):
    """What the Phase 9 loader (radio_t3_load) takes for system n: class 0 entries in key order, the first CHANS
    with a whole body, whatever their site; a control channel is the CONTROL flag only (a draft's candidate is not)"""
    out = []
    for k in sorted(recs):
        e = recs[k]
        if CPKV_SYS_CHAN <= k < CPKV_SYS_CHAN + 0xFF and len(e) >= CHAN.size and e[0] == n and e[1] == CLASS_CHANNEL:
            _, _, g, fl, lcn, rx, _, _ = CHAN.unpack_from(e, 0)
            out.append({"key": k, "group": g, "lcn": lcn, "rx_hz": rx, "control": bool(fl & EF_CONTROL)})
            if len(out) == CHANS:
                break
    return out


def compat(recs, out):
    """Rollback check of exported records: for each system, what Phase 9 would hunt against what Phase 10 does.
    Returns 0 (safe), 1 (warnings: Phase 9 shows or keeps something differently, nothing starts that should not)
    or 2 (a hazard: Phase 9 would hunt or map a channel Phase 10 keeps off)"""
    rc = 0
    systems = sorted(k - CPKV_SYSTEM for k in recs if CPKV_SYSTEM <= k < CPKV_SYSTEM + SYSTEMS)
    known = set(CPKV_SYSTEM + n for n in systems)
    for n in systems:
        b = recs[CPKV_SYSTEM + n]
        if len(b) < SYS_HDR + BLOCK.size or b[0] != 1:
            continue            # not a Tier III record: neither image's System Manager reads it
        p = from_records(recs, n)
        tag = "system %d %r" % (n, p["name"])
        off_groups, on_groups = set(), set()
        ents = {k: v for k, v in recs.items() if CPKV_SYS_CHAN <= k < CPKV_SYS_CHAN + 0xFF and len(v) >= 4
                and v[0] == n}
        for v in ents.values():
            if v[1] == CLASS_SITE and len(v) >= 6:
                (off_groups if v[3] & EF_OFF else on_groups).add(v[2])
        p9 = phase9_channels(recs, n)
        p9_ctrl = [c for c in p9 if c["control"]]
        hazard, warn = [], []
        for c in p9:
            if c["group"] in off_groups:
                hazard.append("entry 0x%04X LCN %d %s MHz: a disabled site's channel stored unparked (class 0): Phase 9"
                              " would %s it" % (c["key"], c["lcn"], mhz(c["rx_hz"]),
                                                "hunt on" if c["control"] else "map"))
        draft = [k for k, v in ents.items() if v[1] == CLASS_CHANNEL and len(v) >= CHAN.size and v[3] & EF_CAND]
        unknown = [f for f in ("model", "net", "category", "cc") if p[f] is None]
        if unknown or draft:
            warn.append("a draft (%s): Phase 9 never starts it (no control channel) and shows coerced values for "
                        "unknown fields; do not edit or save it from Phase 9" %
                        ", ".join((["unknown " + "/".join(unknown)] if unknown else []) +
                                  (["%d candidate control channel(s)" % len(draft)] if draft else [])))
        parked = sorted(k for k, v in ents.items() if v[1] == CLASS_PARKED)
        if parked:
            warn.append("%d parked channel entr%s (a disabled site's): Phase 9 ignores them (safe); a delete from "
                        "Phase 9 leaves them, Phase 10 drops them on its next save" %
                        (len(parked), "y" if len(parked) == 1 else "ies"))
        if on_groups or off_groups:
            lcns = [c["lcn"] for c in p9]
            dup = sorted(set(l for l in lcns if lcns.count(l) > 1))
            warn.append("%d site(s), %d disabled: Phase 9 ignores sites and hunts the enabled sites' channels as one "
                        "table%s" % (len(on_groups | off_groups), len(off_groups),
                                     "; LCN %s in more than one site: Phase 9 maps only the first" %
                                     ", ".join(map(str, dup)) if dup else ""))
        other = sorted(set(v[1] for v in ents.values()) - {CLASS_CHANNEL, CLASS_SITE, CLASS_PLAN, CLASS_PARKED})
        if other:
            warn.append("entry class(es) %s: neither image's editor reads them; Phase 9 keeps them" %
                        ", ".join("0x%02X" % c for c in other))
        out("%s: Phase 9 would load %d channel(s), %d control (%s); Phase 10 holds %d channel(s), %d site(s)" %
            (tag, len(p9), len(p9_ctrl), "starts" if p9_ctrl else "never starts", len(p["channels"]),
             len(p["sites"])))
        for h in hazard:
            out("  HAZARD %s" % h)
        for w_ in warn:
            out("  WARN %s" % w_)
        rc = max(rc, 2 if hazard else 1 if warn else 0)
    orphans = sorted(k for k, v in recs.items() if CPKV_SYS_CHAN <= k < CPKV_SYS_CHAN + 0xFF and len(v) >= 1
                     and CPKV_SYSTEM + v[0] not in known)
    if orphans:
        out("  WARN %d entr%s of systems without a record (%s): ignored by both images" %
            (len(orphans), "y" if len(orphans) == 1 else "ies", ", ".join("0x%04X" % k for k in orphans[:8])))
        rc = max(rc, 1)
    if not systems:
        out("no Tier III system records in the export")
    out("RESULT: %s" % {0: "SAFE: Phase 9 reads these profiles as Phase 10 does",
                        1: "SAFE WITH WARNINGS: nothing Phase 10 keeps off would start under Phase 9",
                        2: "HAZARD: Phase 9 would hunt or map a disabled site's channels. Open each such profile in "
                           "Phase 10 and save it (parks them), export again, then roll back"}[rc])
    return rc


def report(p, out):
    errs, draft = check(p)
    for e in errs:
        out("ERROR %s" % e)
    for d in draft:
        out("DRAFT %s" % d)
    if errs:
        out("RESULT: NOT VALID (%d error(s)): the radio refuses to store it" % len(errs))
        return 2
    if draft:
        out("RESULT: DRAFT (%d item(s) missing): stored, but it cannot start until complete" % len(draft))
        return 1
    out("RESULT: READY: %d channel(s), %d control, %d site(s), listen only" %
        (len(p["channels"]), sum(1 for c in p["channels"] if c["control"]), len(p["sites"])))
    return 0


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("validate", "fields", "convert", "records", "readback", "compare", "compat",
                                           "limits"))
    ap.add_argument("files", nargs="*")
    ap.add_argument("--first-entry", type=int, default=0)
    ap.add_argument("--system", type=int)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    need = {"validate": 1, "fields": 1, "convert": 2, "records": 1, "readback": 1, "compare": 2, "compat": 1,
            "limits": 0}[a.command]
    if len(a.files) != need:
        out("dm32-t3-profile: %s takes %d file(s)" % (a.command, need))
        return 2
    try:
        if a.command == "limits":
            for k, v in LIMITS:
                out("%-30s %s" % (k, v))
            return 0
        if a.command == "compat":
            return compat(read_records(a.files[0]), out)
        if a.command == "compare":
            pa, pb = load_any(a.files[0], a.system), load_any(a.files[1], a.system)
            lines = compare(pa, pb)
            for l in lines:
                out(l)
            out("RESULT: %s" % ("identical" if not lines else "%d difference(s)" % len(lines)))
            return 0 if not lines else 1
        if a.command == "readback":
            p = load_any(a.files[0], a.system)
            text = json.dumps(to_json(p), indent=1)
            if a.out:
                write(a.out, text)
            else:
                out(text)
            return report(p, out) if a.out else 0
        p = load_any(a.files[0], a.system)
        if a.command == "validate":
            return report(p, out)
        if a.command == "fields":
            for f, st, v in field_status(p):
                out("%-28s %-40s %s" % (f, st, v))
            return 0
        if a.command == "records":
            recs = records(p, a.first_entry)
            out(json.dumps({"profile": p["name"], "ready": not check(p)[1],
                            "records": [{"key": "0x%04X" % k, "hex": v.hex()} for k, v in sorted(recs.items())]},
                           indent=1))
            return 0
        # convert
        errs = check_store(p)
        if errs:
            for e in errs:
                out("ERROR %s" % e)
            out("RESULT: NOT VALID: not converted")
            return 2
        dst = a.files[1]
        write(dst, to_csv(p) if dst.lower().endswith(".csv") else json.dumps(to_json(p), indent=1) + "\n")
        out("wrote %s" % dst)
        return report(p, out)
    except (OSError, ValueError, KeyError, TypeError, struct.error) as e:
        out("dm32-t3-profile: REFUSED: %s" % e)
        return 2


def write(path, text):
    """A profile or read-back file: never a firmware image or a dump (this tool writes text files only)"""
    if not path.lower().endswith((".json", ".csv")):
        raise ProfileError("refusing to write %s: profiles are .json or .csv files" % path)
    with open(path, "w", newline="\n") as f:
        f.write(text)


if __name__ == "__main__":
    sys.exit(main())
