#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Watch the DMR Tier III engine of a DM-32UV running RadioFoundry, read-only.

Polls upstream's debug link (`rfoundry_debug.py --port P view --section t3 --section t3_roam --section t3_ra
--section core --json`) and turns the snapshots into events: state transitions (off/hunt/camped/follow),
registration state, channel grants and followed calls, returns to the TSCC, hunts, errors (CRC, unmapped channels,
foreign systems, unavailable system, refusals) and every transmit indicator. Upstream emits no event stream for the
engine (research/21 section 3), so polling the view is the only way; a grant shorter than the poll period shows only
as a counter step.

Read-only by construction: the only debug-link command this tool ever runs is `view` (upstream debuglink.md: a read).
It never stages, starts or stops the engine.

TX alarm (exit code 4, `ALARM` lines): any of t3.tx_built=1, t3.sent > 0, t3.ra_tries > 0, t3.last_tx_age_ms not -1,
a change of t3.last_tx, core.last_tx_ms not 0. On the lab image (CONFIG_DMR_TRUNK_TX=n) each must stay at its
initial value; an alarm means: radio off, stop the experiment (hardware/TIER3_LAB_PLAN.md).

  dm32-t3-watch.py --port COM4 --debug-tool C:\\dm32\\RadioFoundry\\tools\\rfoundry_debug.py --out DIR [--every 1]
                   [--seconds 600]
  dm32-t3-watch.py --replay snapshots.jsonl --out DIR       offline: one JSON object (a view) per line
  dm32-t3-watch.py --self-test

Writes DIR/t3-events.csv (time,ms,kind,detail), DIR/t3-snapshots.jsonl (each raw view) and prints a summary.
Exit: 0 no alarm, 4 TX alarm, 2 usage / the debug link failed at the first poll.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import time

SECTIONS = ["t3", "t3_roam", "t3_ra", "core"]
READ_ONLY_COMMAND = "view"

# counters whose increase is an event of that kind (key, kind, text)
STEPS = [
    ("t3.grants", "grant", "channel grant(s) heard"),
    ("t3.followed", "follow", "call(s) followed onto a payload channel"),
    ("t3.returns", "return", "return(s) to the TSCC"),
    ("t3.hunts", "hunt", "hunt(s) for a TSCC"),
    ("t3.learned", "learned", "channel(s) learned from C_SYS_Parms / Chan_Freq"),
    ("t3.crc_bad", "error", "CSBK(s) with a bad CRC"),
    ("t3.unmapped", "error", "grant(s) to a channel the radio cannot map"),
    ("t3.foreign", "error", "PDU(s) of a foreign system"),
    ("t3.send_fail", "error", "send failure(s)"),
    ("t3.refused", "refused", "PTT refusal(s)"),
    ("t3.fallbacks", "error", "fallback(s) to the conventional channel"),
    ("t3.weak_leaves", "roam", "weak-TSCC leave(s)"),
    ("t3.vote_moves", "roam", "Vote Now move(s)"),
]
# fields whose change is an event (key, kind)
CHANGES = [
    ("t3.state", "state"),
    ("t3.reg", "reg"),
    ("t3.on", "engine"),
    ("t3.syscode", "syscode"),
    ("t3.tscc_lcn", "tscc"),
    ("t3.unavail", "error"),
    ("t3.other", "foreign-system"),
    ("t3.why", "refused"),
]


def num(v, default=0):
    if v is None:
        return default
    try:
        return int(str(v), 0)
    except ValueError:
        try:
            return int(float(v))
        except ValueError:
            return default


def tx_alarms(prev, cur):
    """The transmit indicators in cur that must never be seen on the lab image. prev: the first snapshot, or None."""
    out = []
    if num(cur.get("t3.tx_built")) != 0:
        out.append("t3.tx_built=%s: the image has Tier III transmit built in" % cur.get("t3.tx_built"))
    if num(cur.get("t3.sent")) > 0:
        out.append("t3.sent=%s: the engine sent CSBKs" % cur.get("t3.sent"))
    if num(cur.get("t3.ra_tries")) > 0:
        out.append("t3.ra_tries=%s: random-access attempts" % cur.get("t3.ra_tries"))
    if "t3.last_tx_age_ms" in cur and num(cur.get("t3.last_tx_age_ms"), -1) != -1:
        out.append("t3.last_tx_age_ms=%s: a CSBK was sent" % cur.get("t3.last_tx_age_ms"))
    if prev is not None and "t3.last_tx" in cur and cur.get("t3.last_tx") != prev.get("t3.last_tx"):
        out.append("t3.last_tx changed: %s -> %s" % (prev.get("t3.last_tx"), cur.get("t3.last_tx")))
    if num(cur.get("last_tx_ms")) != 0:
        out.append("core last_tx_ms=%s: the radio core keyed the transmitter" % cur.get("last_tx_ms"))
    return out


def diff(prev, cur):
    """Events between two snapshots: [(kind, detail)]"""
    ev = []
    for key, kind in CHANGES:
        if key in cur and prev.get(key) != cur.get(key):
            ev.append((kind, "%s %s -> %s" % (key, prev.get(key), cur.get(key))))
    for key, kind, text in STEPS:
        if key in cur:
            d = num(cur.get(key)) - num(prev.get(key))
            if d > 0:
                ev.append((kind, "+%d %s (%s=%s)" % (d, text, key, cur.get(key))))
            elif d < 0:
                ev.append(("reset", "%s went back %s -> %s (counters reset or reboot)" % (key, prev.get(key),
                                                                                          cur.get(key))))
    call = (cur.get("t3.call_dst"), cur.get("t3.call_src"))
    if call != (prev.get("t3.call_dst"), prev.get("t3.call_src")) and num(call[0]) != 0:
        ev.append(("call", "dst %s src %s group %s ours %s" % (call[0], call[1], cur.get("t3.call_group"),
                                                              cur.get("t3.call_ours"))))
    return ev


class Watch:
    def __init__(self, out_dir, echo=print):
        self.prev = None
        self.first = None
        self.alarms = 0
        self.counts = {}
        self.n = 0
        self.echo = echo
        os.makedirs(out_dir, exist_ok=True)
        self.csvf = open(os.path.join(out_dir, "t3-events.csv"), "w", newline="", encoding="ascii",
                         errors="replace")
        self.csv = csv.writer(self.csvf)
        self.csv.writerow(["time", "ms", "kind", "detail"])
        self.snap = open(os.path.join(out_dir, "t3-snapshots.jsonl"), "w", encoding="ascii", errors="replace")

    def event(self, when, ms, kind, detail):
        self.counts[kind] = self.counts.get(kind, 0) + 1
        self.csv.writerow([when, ms, kind, detail])
        self.echo("%s %-8s %s" % (when, kind.upper() if kind == "alarm" else kind, detail))

    def feed(self, cur, when=None):
        when = when or time.strftime("%Y-%m-%dT%H:%M:%S")
        self.snap.write(json.dumps(cur, sort_keys=True) + "\n")
        self.n += 1
        ms = cur.get("ms", "")
        if cur.get("t3.built") in (None, "0", 0):
            if self.prev is None:
                self.event(when, ms, "error", "t3.built missing or 0: this image has no Tier III engine")
        if self.prev is None:
            self.first = cur
            self.event(when, ms, "start", "state %s reg %s on %s syscode %s tscc %s rx_hz %s cc %s own_id %s" % tuple(
                cur.get(k) for k in ("t3.state", "t3.reg", "t3.on", "t3.syscode", "t3.tscc_lcn", "t3.rx_hz",
                                     "t3.cc", "t3.own_id")))
        else:
            for kind, detail in diff(self.prev, cur):
                self.event(when, ms, kind, detail)
        for a in tx_alarms(self.first if self.prev is not None else None, cur):
            self.alarms += 1
            self.event(when, ms, "alarm", a)
        self.prev = cur

    def close(self):
        self.csvf.close()
        self.snap.close()

    def summary(self):
        last = self.prev or {}
        lines = ["snapshots %d; events: %s" % (self.n, ", ".join("%s %d" % kv for kv in sorted(self.counts.items()))
                                               or "none"),
                 "last: state %s reg %s grants %s followed %s returns %s hunts %s crc_bad %s unmapped %s sent %s"
                 % tuple(last.get(k) for k in ("t3.state", "t3.reg", "t3.grants", "t3.followed", "t3.returns",
                                               "t3.hunts", "t3.crc_bad", "t3.unmapped", "t3.sent"))]
        lines.append("RESULT: %s" % ("TX ALARM (%d): radio off, stop the experiment" % self.alarms if self.alarms
                                     else "no transmit indicator seen (firmware-reported, not an RF measurement)"))
        return lines


def view_command(debug_tool, port):
    cmd = [sys.executable, debug_tool, "--port", port, READ_ONLY_COMMAND]
    for s in SECTIONS:
        cmd += ["--section", s]
    cmd.append("--json")
    assert cmd[cmd.index("--port") + 2] == READ_ONLY_COMMAND
    return cmd


def poll(cmd, timeout=20):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or "exit %d" % r.returncode)
    return json.loads(r.stdout)


def self_test():
    import tempfile
    base = {"t3.built": "1", "t3.tx_built": "0", "t3.on": "1", "t3.state": "hunt", "t3.reg": "listen",
            "t3.grants": "0", "t3.followed": "0", "t3.sent": "0", "t3.ra_tries": "0", "t3.last_tx_age_ms": "-1",
            "t3.last_tx": "0" * 24, "last_tx_ms": "0", "t3.crc_bad": "0", "t3.call_dst": "0"}
    seq = [dict(base), dict(base, **{"t3.state": "camped"}),
           dict(base, **{"t3.state": "follow", "t3.grants": "1", "t3.followed": "1", "t3.call_dst": "9001001",
                         "t3.call_src": "5"}),
           dict(base, **{"t3.state": "camped", "t3.grants": "1", "t3.followed": "1", "t3.returns": "1"})]
    with tempfile.TemporaryDirectory() as d:
        w = Watch(d, echo=lambda s: None)
        for s in seq:
            w.feed(s)
        w.close()
        ok = w.alarms == 0 and w.counts.get("state") == 3 and w.counts.get("grant") == 1
        w2 = Watch(d, echo=lambda s: None)
        w2.feed(dict(base))
        w2.feed(dict(base, **{"t3.sent": "1", "t3.last_tx_age_ms": "12"}))
        w2.close()
        ok = ok and w2.alarms == 2
    print("self-test:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv=None, echo=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port")
    ap.add_argument("--debug-tool", default=os.path.join("RadioFoundry", "tools", "rfoundry_debug.py"))
    ap.add_argument("--every", type=float, default=1.0, help="poll period in seconds (default 1)")
    ap.add_argument("--seconds", type=float, default=0, help="stop after this long (0: until Ctrl+C)")
    ap.add_argument("--replay", help="a JSONL file of snapshots instead of a radio")
    ap.add_argument("--out", default=".")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.replay and not a.port:
        ap.error("--port or --replay")
    w = Watch(a.out, echo=echo)
    try:
        if a.replay:
            with open(a.replay, encoding="ascii", errors="replace") as f:
                for i, line in enumerate(f):
                    if line.strip():
                        w.feed(json.loads(line), when="#%d" % i)
        else:
            cmd = view_command(a.debug_tool, a.port)
            echo("polling: " + " ".join(cmd[1:]))
            t_end = time.time() + a.seconds if a.seconds else None
            first = True
            while t_end is None or time.time() < t_end:
                try:
                    w.feed(poll(cmd))
                except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
                    if first:
                        echo("dm32-t3-watch: the debug link did not answer: %s" % e)
                        return 2
                    w.event(time.strftime("%Y-%m-%dT%H:%M:%S"), "", "link", "poll failed: %s" % e)
                first = False
                time.sleep(a.every)
    except KeyboardInterrupt:
        pass
    finally:
        w.close()
    for line in w.summary():
        echo(line)
    return 4 if w.alarms else 0


if __name__ == "__main__":
    sys.exit(main())
