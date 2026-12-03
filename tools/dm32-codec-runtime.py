#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""The verdict of hardware/windows-kit/Test-Dm32CodecRuntime.ps1, offline and fail-closed (research/23 section 6).

Input: the read-only debug-link outputs the script captured, as it logs them ("> py ... rfoundry_debug.py --port COMn
<command>" then each output line indented), or a raw capture in the same shape. Every required field must be present
and in range: a missing reading is a FAIL, never a PASS.

  dm32-codec-runtime.py --log LOG --expect none            the lab image without codec: version codec=absent
  dm32-codec-runtime.py --log LOG --expect codec           with the codec: codec= the manifest's codec-id (dm32-049)

Field meanings are upstream's (docs/spec/debuglink.md 3.1; core/debuglink/*.c; boards/dm32/diag_dm32.c;
platform/hrc7000/dmr_glue.c hrc_dmr_stats_line):
  version codec=   <board>-<tag> a valid codec slot carved from that stock build; absent: the board has a vocoder and
                   the slot check failed (erased, other build, damaged); present: valid but unnamed; none: built
                   without DMR. So the lab image without codec reports absent, and with the NRF-049 codec dm32-049.
  diag             "radio rssi .. tx <N>ms" (the radio's transmit timer); "tx<N> rf<N> pa<N> s<N>" (DMR bursts sent,
                   RF TX interrupts); "un.. rj.. ok<N>" (TX done); "fd wr .. uo <N> ue <N>" (UART overruns, flagged
                   characters); "codec 049|none" (the board's slot tag); "ptt ign <N>".
Exit 0 all PASS, 1 any FAIL, 2 unusable input.
"""
import argparse
import os
import re
import sys

NO_CODEC = "absent"
REJECT_AS_CODEC = {"absent", "none", "present", ""}
BOARD_NAMES = {"DM-32UV", "DM-32", "dm32"}

# The debug-link commands the script runs, in order (the second diag only with --ptt-presses)
COMMANDS = ("version", "diag", "view", "crash")


def read_manifest_codec_id(path):
    with open(path, encoding="ascii") as f:
        for line in f:
            k, _, v = line.partition(":")
            if k.strip() == "codec-id":
                return v.split()[0] if v.split() else ""
    raise ValueError("%s has no codec-id line" % path)


def parse_capture(text):
    """[(command words, [output lines])] from a kit log or a raw capture."""
    blocks, cur = [], None
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.lstrip("﻿")
        m = re.match(r"^> py (.*)$", line)
        if m:
            words = m.group(1).split()
            # the words after --port COMn
            try:
                i = words.index("--port")
                cmd = words[i + 2:]
            except ValueError:
                cmd = words[1:]
            cur = (cmd, [])
            blocks.append(cur)
        elif cur is not None and line.startswith("  "):
            cur[1].append(line.strip())
        elif cur is not None and line.strip() == "":
            continue
        else:
            cur = None                  # a verdict line or other text ends the block
    return blocks


def kv(lines):
    out = {}
    for line in lines:
        for m in re.finditer(r"(?<![\w.])([A-Za-z_][\w.]*)=(\S+)", line):
            out[m.group(1)] = m.group(2)
    return out


def num(v):
    if v is None:
        return None
    try:
        return int(v, 0)
    except (TypeError, ValueError):
        return None


def diag_fields(lines):
    d = {}
    for line in lines:
        m = re.match(r"^radio rssi .* tx (\d+)ms\b", line)
        if m:
            d["tx_ms"] = int(m.group(1))
        m = re.match(r"^tx(\d+) rf(\d+)(?: pa(\d+))?", line)       # lines are cut at about 20 characters
        if m:
            d["dmr_tx"], d["dmr_rf"] = int(m.group(1)), int(m.group(2))
        m = re.match(r"^un\d+ rj\d+ ok(\d+)\b", line)
        if m:
            d["dmr_tx_done"] = int(m.group(1))
        m = re.match(r"^fd wr \d+ uo (\d+) ue (\d+)\b", line)
        if m:
            d["uo"], d["ue"] = int(m.group(1)), int(m.group(2))
        m = re.match(r"^codec (\d+|none)$", line)
        if m:
            d["slot_tag"] = m.group(1)
        m = re.match(r"^ptt ign (\d+)$", line)
        if m:
            d["ptt_ign"] = int(m.group(1))
    return d


class Verdict:
    def __init__(self, out):
        self.out, self.fails, self.row = out, 0, {}

    def check(self, ok, what):
        if not ok:
            self.fails += 1
        self.out("[%s] %s" % ("PASS" if ok else "FAIL", what))

    def need(self, value, what):
        """A required reading: missing is a FAIL; returns whether it is there."""
        if value is None:
            self.check(False, "%s: MISSING (a required reading; fail closed)" % what)
            return False
        return True


def evaluate(blocks, expect, codec_id, ptt_presses=0, min_stack=64, min_audio=512, min_heap=2048, max_gap=1000,
             out=print):
    v = Verdict(out)
    by = {}
    diags = []
    views = {}
    for cmd, lines in blocks:
        if not cmd:
            continue
        if cmd[0] == "diag":
            diags.append(lines)
        elif cmd[0] == "view":
            views.update(kv(lines))
        else:
            by.setdefault(cmd[0], lines)

    # version: the board and its codec check
    ver = kv(by["version"]) if "version" in by else {}
    board = ver.get("board")
    if v.need(board if "version" in by else None, "version board="):
        v.check(board in BOARD_NAMES, "version board=%s (a DM-32UV image)" % board)
    codec = ver.get("codec")
    v.row["codec"] = codec
    if v.need(codec, "version codec="):
        if expect == "none":
            why = {"none": "built without DMR: not the lab image", "present": "a codec is in the slot"}.get(codec,
                                                                                                         "a codec id")
            v.check(codec == NO_CODEC, "version codec=%s (no codec expected: absent%s)"
                    % (codec, "" if codec == NO_CODEC else "; %s" % why))
        else:
            v.check(codec not in REJECT_AS_CODEC and codec == codec_id,
                    "version codec=%s (the codec expected: %s)" % (codec, codec_id))

    # the DMR view: the same board check, and the call counters
    built = views.get("dmr.built")
    if v.need(built, "view dmr.built"):
        v.check(built == "1", "dmr.built=%s (DMR in the image)" % built)
    dc = views.get("dmr.codec")
    v.row["dmr_codec"] = dc
    if v.need(dc, "view dmr.codec"):
        want = "1" if expect == "codec" else "0"
        v.check(dc == want, "dmr.codec=%s (expected %s, the same check as codec=)" % (dc, want))
    for key in ("call.tx_calls", "call.tx_alias_lcs", "call.tx_gps_lcs", "voice.tx_frames"):
        x = num(views.get(key))
        v.row[key] = x
        if v.need(x, "view " + key):
            v.check(x == 0, "%s=%d (sent nothing)" % (key, x))
    for key in ("call.rx_calls", "call.rx_lost_frames", "voice.rx_frames", "voice.rx_concealed", "voice.rx_lost"):
        v.row[key] = num(views.get(key))
    rx_calls = num(views.get("call.rx_calls"))
    if v.need(rx_calls, "view call.rx_calls") and expect == "codec":
        v.check(rx_calls > 0, "call.rx_calls=%d: a conventional DMR call was received during the run (audio test)"
                % rx_calls)
        frames = num(views.get("voice.rx_frames"))
        if v.need(frames, "view voice.rx_frames"):
            v.check(frames > 0, "voice.rx_frames=%d: voice frames reached the codec" % frames)
    out("[INFO] received calls %s, voice frames %s, concealed %s, lost %s, call lost frames %s"
        % tuple(views.get(k) for k in ("call.rx_calls", "voice.rx_frames", "voice.rx_concealed", "voice.rx_lost",
                                       "call.rx_lost_frames")))

    # diag: every transmit indicator the DM-32 reports, UART errors, the board's own slot tag
    d = diag_fields(diags[0]) if diags else {}
    if not diags:
        v.check(False, "diag: MISSING (no diag output; fail closed)")
    for key, what in (("tx_ms", "diag radio tx <N>ms (transmit timer)"), ("dmr_tx", "diag tx<N> (DMR bursts sent)"),
                      ("dmr_rf", "diag rf<N> (RF TX interrupts)"), ("dmr_tx_done", "diag ok<N> (DMR TX done)"),
                      ("uo", "diag uo (UART overruns)")):
        v.row[key] = d.get(key)
        if diags and v.need(d.get(key), what):
            v.check(d[key] == 0, "%s = %d" % (what, d[key]))
    v.row["ue"] = d.get("ue")
    if diags and v.need(d.get("ue"), "diag ue (UART flagged characters)"):
        out("[INFO] diag ue %d (PTT presses and cable plugging count here: the PTT key shares UART0's receive line)"
            % d["ue"])
    tag = d.get("slot_tag")
    if diags and v.need(tag, "diag codec <tag> (the board's slot check)"):
        want_tag = "none" if expect == "none" else codec_id.rsplit("-", 1)[-1]
        v.check(tag == want_tag, "diag codec %s (expected %s)" % (tag, want_tag))
    if "ptt_ign" in d:
        out("[INFO] diag ptt ign %d (key scans with the PTT pin low taken for host serial data)" % d["ptt_ign"])

    # tasks, heap, watchdog, crash
    for key, lim, what in (("tasks.min_free", min_stack, "least free stack of any task"),
                           ("tasks.free.audio", min_audio, "audio task free stack (the codec runs on it)"),
                           ("tasks.heap_min_free", min_heap, "RTOS heap least free")):
        x = num(views.get(key))
        v.row[key] = x
        if v.need(x, "view " + key):
            v.check(x >= lim, "%s %d B >= %d (%s)" % (key, x, lim, what if key != "tasks.min_free"
                                                     else views.get("tasks.min_task", "?")))
    x = num(views.get("tasks.untracked"))
    v.row["tasks.untracked"] = x
    if v.need(x, "view tasks.untracked"):
        v.check(x == 0, "tasks.untracked=%d" % x)
    x = num(views.get("watchdog.max_gap_ms"))
    v.row["watchdog.max_gap_ms"] = x
    if v.need(x, "view watchdog.max_gap_ms"):
        v.check(x <= max_gap, "watchdog max idle gap %d ms <= %d" % (x, max_gap))
    x = num(views.get("crash.valid"))
    v.row["crash.valid"] = x
    if v.need(x, "view crash.valid"):
        v.check(x == 0, "crash.valid=%d (no crash record)" % x)

    # Tier III: built listen-only, never sent
    for key, want in (("t3.built", 1), ("t3.tx_built", 0), ("t3.sent", 0), ("t3.ra_tries", 0),
                      ("t3.last_tx_age_ms", -1)):
        x = num(views.get(key))
        v.row[key] = x
        if v.need(x, "view " + key):
            v.check(x == want, "%s=%d (expected %d)" % (key, x, want))

    # the PTT check of ue: a second diag after the presses
    if ptt_presses:
        if len(diags) < 2:
            v.check(False, "diag after the PTT presses: MISSING (fail closed)")
        else:
            d2 = diag_fields(diags[1])
            for key, what in (("tx_ms", "after PTT: diag radio tx <N>ms"), ("dmr_tx", "after PTT: diag tx<N>"),
                              ("dmr_rf", "after PTT: diag rf<N>")):
                if v.need(d2.get(key), what):
                    v.check(d2[key] == 0, "%s = %d" % (what, d2[key]))
            if v.need(d2.get("ue"), "after PTT: diag ue") and d.get("ue") is not None:
                delta = d2["ue"] - d["ue"]
                v.row["ue_after_ptt"] = d2["ue"]
                v.check(1 <= delta <= 2 * ptt_presses,
                        "ue %d -> %d (+%d) over %d PTT presses: %s" % (d["ue"], d2["ue"], delta, ptt_presses,
                                                                     "explained by the presses (1 to 2 per press)"
                                                                     if 1 <= delta <= 2 * ptt_presses else
                                                                     "NOT explained by the presses"))
    return v


CSV_KEYS = ("codec", "dmr_codec", "tx_ms", "dmr_tx", "dmr_rf", "dmr_tx_done", "uo", "ue", "ue_after_ptt",
            "tasks.min_free", "tasks.free.audio", "tasks.heap_min_free", "tasks.untracked", "watchdog.max_gap_ms",
            "crash.valid", "call.rx_calls", "voice.rx_frames", "voice.rx_concealed", "voice.rx_lost",
            "call.rx_lost_frames", "call.tx_calls", "t3.tx_built", "t3.sent")


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--log", required=True, help="the script's log, or a raw capture in the same shape")
    ap.add_argument("--expect", required=True, choices=("none", "codec"))
    ap.add_argument("--codec-id", help="default: codec-id of hardware/install-kit/CODEC_MANIFEST.txt")
    ap.add_argument("--manifest", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hardware",
                                                         "install-kit", "CODEC_MANIFEST.txt"))
    ap.add_argument("--ptt-presses", type=int, default=0)
    ap.add_argument("--min-stack-free", type=int, default=64)
    ap.add_argument("--min-audio-free", type=int, default=512)
    ap.add_argument("--min-heap-free", type=int, default=2048)
    ap.add_argument("--max-gap-ms", type=int, default=1000)
    ap.add_argument("--csv", help="write the readings as a CSV header and row")
    a = ap.parse_args(argv)
    try:
        codec_id = a.codec_id or read_manifest_codec_id(a.manifest)
        with open(a.log, encoding="utf-8-sig", errors="replace") as f:
            blocks = parse_capture(f.read())
    except (OSError, ValueError) as e:
        out("dm32-codec-runtime: UNUSABLE INPUT: %s" % e)
        out("RESULT: FAIL (no verdict)")
        return 2
    if not re.match(r"^[a-z0-9]+-\d{3,}$", codec_id):
        out("dm32-codec-runtime: UNUSABLE INPUT: codec id %r is not <board>-<tag>" % codec_id)
        out("RESULT: FAIL (no verdict)")
        return 2
    v = evaluate(blocks, a.expect, codec_id, a.ptt_presses, a.min_stack_free, a.min_audio_free, a.min_heap_free,
                 a.max_gap_ms, out=out)
    if a.csv:
        with open(a.csv, "w", encoding="ascii", newline="\r\n") as f:
            f.write("expect," + ",".join(CSV_KEYS) + "\n")
            f.write(a.expect + "," + ",".join("" if v.row.get(k) is None else str(v.row[k]) for k in CSV_KEYS) + "\n")
    out("")
    if v.fails == 0:
        out("RESULT: all checks PASS (-Expect %s, codec=%s; firmware-reported)" % (a.expect, v.row.get("codec")))
        return 0
    out("RESULT: %d check(s) FAILED (-Expect %s)" % (v.fails, a.expect))
    return 1


if __name__ == "__main__":
    sys.exit(main())
