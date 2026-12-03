#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""A synthetic DMR Tier III lab system, for an authorised lab only: one profile, three consistent views of it.

The profile (JSON, or the built-in default) describes a made-up site: system code (model, net, site), colour code,
the fixed channel plan, the control channel(s), payload channels, talkgroups and the radio's DMR ID. From it this tool
prints:

  --stage       the upstream debug-link command that stages the system in the radio's RAM, listen only
                (`rfoundry_debug.py --port P t3 setup ... --opts 0x21 --no-start`; nothing written to flash)
  --codeplug    the values to enter in upstream's Codeplug Editor (Systems tab), with the system's transmit flag and
                the channel tag's transmit flag CLEAR (listen only)
  --sim         how the same site is replayed through the engine on the host (simulation/t3gen, t3ReplayTest)
  --check       validate the profile only

Guards (refused, exit 2): options without T3_OPT_LISTEN_ONLY (0x01), or with options that make the radio answer or
act on its own (0x40 register with talkgroups, 0x80 ambient listening, 0x100 kill, 0x400 stun, 0x800 accept bad
CRC); a DMR ID of 0 (the engine refuses to start without one, research/21 section 1); frequencies outside the DM-32UV's
receive bands (136-174, 400-480 MHz); and, for --stage and --codeplug, a profile without "authorisation" (who
authorised the lab system, under which licence or exemption). The default profile is t3gen's synthetic site, whose
frequencies are made up: it is for the host only; a real lab supplies its own authorised profile.

The radio only listens: on the lab image Tier III transmit is not even built (CONFIG_DMR_TRUNK_TX=n). The signal
itself must come from authorised equipment (hardware/TIER3_LAB_PLAN.md); this tool generates no waveform.
"""
import argparse
import json
import sys

T3_OPT = {"listen_only": 0x01, "allcall": 0x02, "emergency_any": 0x04, "monitor": 0x08, "learn_syscode": 0x10,
          "private": 0x20, "reg_tg": 0x40, "als": 0x80, "kill": 0x100, "no_roam": 0x200, "stun": 0x400,
          "accept_bad_crc": 0x800}
ALLOWED_OPTS = 0x01 | 0x02 | 0x04 | 0x08 | 0x20 | 0x200
NET_BITS = {0: 9, 1: 7, 2: 4, 3: 2}
MODEL_NAMES = {0: "tiny", 1: "small", 2: "large", 3: "huge"}
PAR = {"a": 1, "b": 2, "ab": 3}
SEP_HZ = [5000, 6250, 10000, 12500, 15000, 20000, 25000, 30000]
RX_BANDS = [(136_000_000, 174_000_000), (400_000_000, 480_000_000)]

# simulation/t3gen.c's site (its #defines and plan); tests/tools/test_t3_lab.py checks they still agree
DEFAULT = {
    "name": "SYNTH-LAB",
    "authorisation": "",
    "model": 1, "net": 21, "site": 3, "site_par": "ab", "radio_par": "a", "cc": 5,
    "plan": {"base_tx_hz": 455_000_000, "first_lcn": 1, "sep_code": 3, "tx_low": False, "split_hz": 5_000_000},
    "control": [1],
    "payload": [2, 3],
    "talkgroups": [9001001, 9001002, 9001003],
    "own_id": 1,
    "opts": 0x21,
}


class ProfileError(ValueError):
    pass


def syscode(p):
    sb = 12 - NET_BITS[p["model"]]
    ns = ((p["net"] << sb) | (p["site"] & ((1 << sb) - 1))) & 0xFFF
    return ((p["model"] & 3) << 14) | (ns << 2) | (PAR[p.get("site_par", "ab")] & 3)


def lcn_hz(p, lcn):
    """(MS RX Hz, MS TX Hz) of a logical channel on the fixed plan, as upstream's t3_fixed_lookup"""
    pl = p["plan"]
    sep = SEP_HZ[pl["sep_code"]]
    if lcn < pl["first_lcn"] or lcn == 0:
        raise ProfileError("LCN %d is below the plan's first LCN %d" % (lcn, pl["first_lcn"]))
    tx = pl["base_tx_hz"] + (lcn - pl["first_lcn"]) * sep
    rx = tx + pl["split_hz"] if pl["tx_low"] else tx - pl["split_hz"]
    return rx, tx


def validate(p, for_radio=False):
    errs = []
    if p.get("model") not in NET_BITS:
        errs.append("model must be 0-3")
    else:
        if not 0 <= p.get("net", -1) < (1 << NET_BITS[p["model"]]):
            errs.append("net out of range for model %s" % MODEL_NAMES[p["model"]])
        if not 0 <= p.get("site", -1) < (1 << (12 - NET_BITS[p["model"]])):
            errs.append("site out of range for model %s" % MODEL_NAMES[p["model"]])
    if p.get("radio_par") not in ("a", "b"):
        errs.append("radio_par must be a or b")
    if not 0 <= p.get("cc", -1) <= 15:
        errs.append("cc must be 0-15")
    opts = p.get("opts", 0)
    if not opts & T3_OPT["listen_only"]:
        errs.append("opts 0x%x lacks listen_only (0x01): refused" % opts)
    if opts & ~ALLOWED_OPTS:
        bad = [k for k, v in T3_OPT.items() if opts & v and not ALLOWED_OPTS & v]
        errs.append("opts 0x%x includes %s: refused for the lab" % (opts, ", ".join(bad)))
    if not p.get("own_id"):
        errs.append("own_id 0: the engine refuses to start without a DMR ID (research/21 section 1)")
    if not p.get("control"):
        errs.append("at least one control channel")
    if not p.get("talkgroups"):
        errs.append("at least one talkgroup")
    try:
        if p["plan"]["sep_code"] not in range(8):
            errs.append("plan sep_code 0-7")
        else:
            for lcn in p.get("control", []) + p.get("payload", []):
                rx = lcn_hz(p, lcn)[0]
                if not any(lo <= rx <= hi for lo, hi in RX_BANDS):
                    errs.append("LCN %d: MS RX %.4f MHz is outside the DM-32UV's bands" % (lcn, rx / 1e6))
    except (KeyError, ProfileError) as e:
        errs.append("plan: %s" % e)
    if for_radio and not str(p.get("authorisation", "")).strip():
        errs.append('no "authorisation" in the profile: --stage and --codeplug are for an authorised lab system '
                    "only (hardware/TIER3_LAB_PLAN.md)")
    if errs:
        raise ProfileError("; ".join(errs))


def mhz(hz):
    return ("%.6f" % (hz / 1e6)).rstrip("0").rstrip(".")


def stage_command(p, port="COM4", tool="RadioFoundry\\tools\\rfoundry_debug.py"):
    validate(p, for_radio=True)
    cmd = ["py", tool, "--port", port, "t3", "setup", "--model", str(p["model"]), "--net", str(p["net"]),
           "--par", p["radio_par"], "--cc", str(p["cc"])]
    for lcn in p["control"]:
        rx, tx = lcn_hz(p, lcn)
        cmd += ["--ctrl", "%d:%s:%s" % (lcn, mhz(rx), mhz(tx))]
    for lcn in p.get("payload", []):
        rx, tx = lcn_hz(p, lcn)
        cmd += ["--chan", "%d:%s:%s" % (lcn, mhz(rx), mhz(tx))]
    for tg in p["talkgroups"]:
        cmd += ["--tg", str(tg)]
    cmd += ["--own-id", str(p["own_id"]), "--opts", "0x%02x" % p["opts"], "--no-start"]
    return cmd


def codeplug_table(p):
    validate(p, for_radio=True)
    pl = p["plan"]
    rows = [
        ("System name", p["name"]),
        ("Transmit (system header flag bit 1)", "OFF: listen only"),
        ("Needs key (flag bit 0)", "off"),
        ("Own ID", "%d (0 would mean the radio's own DMR ID)" % p["own_id"]),
        ("Network model", "%d (%s)" % (p["model"], MODEL_NAMES[p["model"]])),
        ("NET", str(p["net"])),
        ("Category (PAR)", p["radio_par"].upper()),
        ("Colour code", str(p["cc"])),
        ("Options (codeplug)", "0x%04x (%s; listen only is the header's transmit flag, bit 0x0001 is reserved there)"
         % (p["opts"] & ~0x0801, ", ".join(k for k, v in T3_OPT.items() if p["opts"] & v & ~0x0801) or "none")),
        ("Fixed plan: MS TX of first channel", "%s MHz" % mhz(pl["base_tx_hz"])),
        ("Fixed plan: first LCN", str(pl["first_lcn"])),
        ("Fixed plan: separation code", "%d (%d Hz)" % (pl["sep_code"], SEP_HZ[pl["sep_code"]])),
        ("Fixed plan: MS TX low", "yes" if pl["tx_low"] else "no"),
        ("Fixed plan: duplex split", "%s MHz" % mhz(pl["split_hz"])),
    ]
    for lcn in p["control"]:
        rx, tx = lcn_hz(p, lcn)
        rows.append(("Channel entry (control)", "LCN %d, MS RX %s, MS TX %s, CC system's" % (lcn, mhz(rx), mhz(tx))))
    for lcn in p.get("payload", []):
        rx, tx = lcn_hz(p, lcn)
        rows.append(("Channel entry", "LCN %d, MS RX %s, MS TX %s" % (lcn, mhz(rx), mhz(tx))))
    rows += [
        ("Trunked channel tag", "system %s, tag flag bit 0 (transmit allowed) CLEAR" % p["name"]),
        ("Trunked channel contact", "talkgroup %d (never called: PTT is refused)" % p["talkgroups"][0]),
        ("Trunked channel RX group list", ", ".join(str(t) for t in p["talkgroups"])),
    ]
    out = ["| Field | Value |", "|---|---|"] + ["| %s | %s |" % r for r in rows]
    out.append("")
    out.append("System code 0x%04x (model %s, net %d, site %d)." % (syscode(p), MODEL_NAMES[p["model"]], p["net"],
                                                                     p["site"]))
    return "\n".join(out)


def sim_text(p):
    validate(p)
    same = all(p.get(k) == DEFAULT[k] for k in ("model", "net", "site", "cc", "plan", "control", "talkgroups",
                                                 "own_id"))
    lines = ["System code 0x%04x; TSCC LCN %d at MS RX %s MHz." % (syscode(p), p["control"][0],
                                                                 mhz(lcn_hz(p, p["control"][0])[0]))]
    if same:
        lines += ["This profile is t3gen's site: replay it through the engine on the host with",
                  "  make -C simulation SEED=1 SECONDS=180      (t3gen + upstream t3ReplayTest + the scenario suite)",
                  "  make -C simulation soak                    (24 simulated hours, every impairment)"]
    else:
        lines += ["This profile differs from t3gen's site (simulation/t3gen.c #defines): the host replay covers the "
                  "engine, not these values. Record the lab system's TSCC with an authorised receiver and replay it "
                  "with RFOUNDRY_T3_RECORDINGS=<manifest> make -C simulation replay."]
    return "\n".join(lines)


def load(path):
    if not path:
        return json.loads(json.dumps(DEFAULT))
    with open(path, "rb") as f:
        raw = f.read()
    # Windows PowerShell 5.1's ">" writes UTF-16 with a BOM
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    p = json.loads(text)
    out = json.loads(json.dumps(DEFAULT))
    out.update(p)
    if isinstance(out.get("opts"), str):
        out["opts"] = int(out["opts"], 0)
    return out


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--profile", help="a JSON profile (keys of the default; missing keys take the default)")
    ap.add_argument("--port", default="COM4")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--stage", action="store_true")
    g.add_argument("--codeplug", action="store_true")
    g.add_argument("--sim", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--dump-default", action="store_true")
    a = ap.parse_args(argv)
    try:
        p = load(a.profile)
        if a.dump_default:
            out(json.dumps(DEFAULT, indent=1))
        elif a.stage:
            out("# Stages the system in RAM (debug link T3 ops; no flash write), listen only, NOT started.")
            out("# This command changes the radio's state: run it only at the authorised lab, by the owner's decision.")
            out(" ".join(stage_command(p, a.port)))
        elif a.codeplug:
            out(codeplug_table(p))
        elif a.sim:
            out(sim_text(p))
        else:
            validate(p)
            out("profile OK (host use)%s" % ("" if not str(p.get("authorisation", "")).strip()
                                              else "; authorisation: %s" % p["authorisation"]))
    except (ProfileError, OSError, ValueError) as e:
        out("dm32-t3-lab: REFUSED: %s" % e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
