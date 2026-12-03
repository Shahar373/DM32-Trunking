# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-t3-lab.py and tools/dm32-t3-watch.py, without a radio.

The lab profile: its guards, its frequency and system-code arithmetic against upstream's own definitions, its agreement
with simulation/t3gen.c's site, and its staging command parsed by upstream's real rfoundry_debug.py (unmodified) into
the debug-link calls a radio would get (a recording stand-in for DebugLink; no port is opened). The watcher: events and
transmit alarms on key=value views in upstream's own format (parse_kv), the read-only command it runs."""
import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UP = os.path.join(ROOT, "upstream", "RadioFoundry")
sys.path.insert(0, os.path.join(UP, "tools"))
import rfoundry_debug  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


lab = load("t3lab", "dm32-t3-lab.py")
watch = load("t3watch", "dm32-t3-watch.py")


def authorised(**kw):
    p = lab.load(None)
    p["authorisation"] = "test: synthetic, host only"
    p.update(kw)
    return p


class FakeLink:
    """Records the calls rfoundry_debug.main makes; the t3 view it prints afterwards is empty."""
    calls = []

    def __init__(self, port, *a, **kw):
        FakeLink.calls.append(("open", port))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def view(self, sections=None):
        FakeLink.calls.append(("view", tuple(sections or ())))
        return {}

    def __getattr__(self, name):
        def rec(*a, **kw):
            FakeLink.calls.append((name, a, kw))
        return rec


class Profile(unittest.TestCase):
    def test_default_is_t3gens_site(self):
        src = open(os.path.join(ROOT, "simulation", "t3gen.c")).read()
        d = dict(re.findall(r"#define\s+(\w+)\s+(\w+)", src))
        p = lab.DEFAULT
        self.assertEqual(int(d["TSCC_LCN"].rstrip("u")), p["control"][0])
        self.assertEqual(int(d["CC"].rstrip("u")), p["cc"])
        self.assertEqual(d["MODEL"], "T3_MODEL_SMALL")
        self.assertEqual(p["model"], 1)
        self.assertEqual(int(d["NET"].rstrip("u")), p["net"])
        self.assertEqual(int(d["SITE"].rstrip("u")), p["site"])
        self.assertEqual(int(d["OWN_ID"].rstrip("u")), p["own_id"])
        plan = re.search(r"plan = \{ (\d+)u, (\d+), (\d+), (false|true), (\d+)u \}", src).groups()
        self.assertEqual((int(plan[0]), int(plan[1]), int(plan[2]), plan[3] == "true", int(plan[4])),
                         tuple(p["plan"][k] for k in ("base_tx_hz", "first_lcn", "sep_code", "tx_low", "split_hz")))
        tgs = re.search(r"tgs\[\] = \{ ([^}]*)\}", src).group(1)
        self.assertEqual([int(x.strip().rstrip("u")) for x in tgs.split(",") if x.strip()], p["talkgroups"])

    def test_syscode_and_plan(self):
        p = lab.load(None)
        # model 1 (7 net bits, 5 site bits), net 21, site 3, PAR AB: as t3_syscode_join
        self.assertEqual(lab.syscode(p), (1 << 14) | (((21 << 5) | 3) << 2) | 3)
        self.assertEqual(lab.lcn_hz(p, 1), (450_000_000, 455_000_000))      # t3gen: "MS Rx 450.000"
        self.assertEqual(lab.lcn_hz(p, 3), (450_025_000, 455_025_000))
        p["plan"]["tx_low"] = True
        self.assertEqual(lab.lcn_hz(p, 1), (460_000_000, 455_000_000))

    def test_upstream_constants(self):
        h = open(os.path.join(UP, "core", "dmr", "trunk", "t3_ms.h")).read()
        for name, v in lab.T3_OPT.items():
            self.assertRegex(h, r"#define T3_OPT_%s\s+0x%04X\b" % (name.upper(), v))
        c = open(os.path.join(UP, "core", "dmr", "trunk", "t3_plan.c")).read()
        self.assertIn("{ %s }" % ", ".join(str(x) for x in lab.SEP_HZ), c)
        s = open(os.path.join(UP, "core", "dmr", "trunk", "t3_sys.c")).read()
        self.assertIn("net_bits[4] = { %s }" % ", ".join(str(lab.NET_BITS[i]) for i in range(4)), s)
        self.assertEqual(rfoundry_debug.T3_PAR, {"a": 1, "b": 2})

    def test_guards(self):
        for kw, why in [({"opts": 0x20}, "listen_only"), ({"opts": 0x61}, "reg_tg"), ({"opts": 0x81}, "als"),
                        ({"opts": 0x821}, "accept_bad_crc"), ({"own_id": 0}, "DMR ID"),
                        ({"plan": dict(lab.DEFAULT["plan"], base_tx_hz=300_000_000, split_hz=0)}, "outside"),
                        ({"net": 200}, "net out of range"), ({"cc": 16}, "cc")]:
            with self.assertRaisesRegex(lab.ProfileError, why):
                lab.validate(authorised(**kw), for_radio=True)
        with self.assertRaisesRegex(lab.ProfileError, "authorisation"):
            lab.stage_command(lab.load(None))
        with self.assertRaisesRegex(lab.ProfileError, "authorisation"):
            lab.codeplug_table(lab.load(None))
        lab.validate(lab.load(None))        # host use needs no authorisation

    def test_cli_refusal_exit(self):
        out = []
        self.assertEqual(lab.main(["--stage"], out=out.append), 2)
        self.assertIn("REFUSED", out[-1])
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "p.json")
            json.dump({"authorisation": "x", "opts": "0x20"}, open(f, "w"))
            self.assertEqual(lab.main(["--profile", f, "--check"], out=out.append), 2)
            json.dump({"authorisation": "lab licence 1", "opts": "0x21"}, open(f, "w"))
            out.clear()
            self.assertEqual(lab.main(["--profile", f, "--stage"], out=out.append), 0)
            self.assertIn("--no-start", out[-1])
            self.assertEqual(lab.main(["--profile", f, "--codeplug"], out=out.append), 0)
            self.assertIn("OFF: listen only", "\n".join(out))
            with open(f, "wb") as fh:            # as PowerShell 5.1's ">" writes it
                fh.write(json.dumps({"authorisation": "lab licence 1"}).encode("utf-16"))
            self.assertEqual(lab.main(["--profile", f, "--check"], out=out.append), 0)
            self.assertEqual(lab.main(["--sim"], out=out.append), 0)
            self.assertIn("t3gen's site", out[-1])

    def test_stage_through_upstream_parser(self):
        """The printed command, given to upstream's real main(): the calls a radio would get, in order."""
        cmd = lab.stage_command(authorised(), port="COM9")
        self.assertEqual(cmd[:2], ["py", "RadioFoundry\\tools\\rfoundry_debug.py"])
        FakeLink.calls = []
        saved = rfoundry_debug.DebugLink
        rfoundry_debug.DebugLink = FakeLink
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = rfoundry_debug.main(cmd[2:])
        finally:
            rfoundry_debug.DebugLink = saved
        self.assertIn(rc, (None, 0))
        names = [c[0] for c in FakeLink.calls]
        self.assertEqual(names[:3], ["open", "t3_reset", "t3_system"])
        self.assertNotIn("t3", names, "--no-start: the engine is not started")
        sys_call = FakeLink.calls[2]
        own_id, model, net, par, opts, cc = sys_call[1][:6]
        self.assertEqual((own_id, model, net, par, cc), (1, 1, 21, "a", 5))
        self.assertTrue(opts & 0x01, "listen only reaches the radio")
        ctrl = [c[1] for c in FakeLink.calls if c[0] == "t3_ctrl"]
        chan = [c[1] for c in FakeLink.calls if c[0] == "t3_chan"]
        self.assertEqual(ctrl, [(1, 450_000_000, 455_000_000, 0xFF)])
        self.assertEqual(chan, [(2, 450_012_500, 455_012_500, 0xFF), (3, 450_025_000, 455_025_000, 0xFF)])
        tgs = [c[1] for c in FakeLink.calls if c[0] == "t3_tg"]
        self.assertEqual([t[0] for t in tgs], lab.DEFAULT["talkgroups"])
        self.assertEqual(FakeLink.calls[-1][0], "view")       # then it prints the t3 sections


def kv(text):
    return rfoundry_debug.parse_kv(text)


BASE = """t3.built=1
t3.tx_built=0
t3.on=1
t3.state=hunt
t3.reg=listen
t3.syscode=0x4a8f
t3.tscc_lcn=1
t3.grants=0
t3.followed=0
t3.returns=0
t3.hunts=1
t3.crc_bad=0
t3.unmapped=0
t3.sent=0
t3.ra_tries=0
t3.last_tx_age_ms=-1
t3.last_tx=000000000000000000000000
t3.call_dst=0
t3.call_src=0
last_tx_ms=0
"""


def snap(**kw):
    d = kv(BASE)
    d.update({("t3." + k if k != "last_tx_ms" else k): str(v) for k, v in kw.items()})
    return d


class Watcher(unittest.TestCase):
    def run_seq(self, seq):
        with tempfile.TemporaryDirectory() as d:
            w = watch.Watch(d, echo=lambda s: None)
            for s in seq:
                w.feed(s)
            w.close()
            with open(os.path.join(d, "t3-events.csv")) as f:
                rows = list(f)
            with open(os.path.join(d, "t3-snapshots.jsonl")) as f:
                snaps = f.read().splitlines()
        return w, rows, snaps

    def test_camp_follow_return(self):
        seq = [snap(), snap(state="camped"),
               snap(state="follow", grants=1, followed=1, call_dst=9001002, call_src=77),
               snap(state="camped", grants=1, followed=1, returns=1),
               snap(state="camped", grants=3, followed=1, returns=1, crc_bad=2, unmapped=1)]
        w, rows, snaps = self.run_seq(seq)
        self.assertEqual(w.alarms, 0)
        self.assertEqual(w.counts["state"], 3)
        self.assertEqual(w.counts["grant"], 2)
        self.assertEqual(w.counts["follow"], 1)
        self.assertEqual(w.counts["return"], 1)
        self.assertEqual(w.counts["call"], 1)
        self.assertEqual(w.counts["error"], 2)       # crc_bad, unmapped
        self.assertEqual(len(snaps), 5)
        self.assertTrue(rows[0].startswith("time,ms,kind,detail"))
        self.assertIn("no transmit indicator", w.summary()[-1])

    def test_tx_alarms(self):
        for kw in [{"sent": 1}, {"ra_tries": 2}, {"last_tx_age_ms": 40}, {"tx_built": 1}, {"last_tx_ms": 123456},
                   {"last_tx": "1f" * 12}]:
            w, rows, _ = self.run_seq([snap(), snap(**kw)])
            self.assertGreaterEqual(w.alarms, 1, kw)
            self.assertIn("TX ALARM", w.summary()[-1])
        w, _, _ = self.run_seq([snap(tx_built=1)])
        self.assertEqual(w.alarms, 1)

    def test_no_engine_and_reset(self):
        w, rows, _ = self.run_seq([kv("t3.built=0\n")])
        self.assertIn("no Tier III engine", "".join(rows))
        w, rows, _ = self.run_seq([snap(grants=5), snap(grants=0)])
        self.assertEqual(w.counts.get("reset"), 1)

    def test_replay_cli_and_exit(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "s.jsonl")
            with open(f, "w") as fh:
                for s in (snap(), snap(state="camped"), snap(state="camped", sent=1)):
                    fh.write(json.dumps(s) + "\n")
            out = []
            self.assertEqual(watch.main(["--replay", f, "--out", d], echo=out.append), 4)
            self.assertIn("TX ALARM", out[-1])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(watch.self_test(), 0)

    def test_read_only_command(self):
        cmd = watch.view_command("rfoundry_debug.py", "COM4")
        i = cmd.index("--port")
        self.assertEqual(cmd[i + 2], "view")
        for s in watch.SECTIONS:                # the sections exist upstream
            self.assertIn(s, rfoundry_debug.VIEW_SECTIONS)
        # the kit's read-only list has view (hardware/windows-kit/Dm32Kit.ps1)
        kit = open(os.path.join(ROOT, "hardware", "windows-kit", "Dm32Kit.ps1")).read()
        self.assertRegex(kit, r"\$Dm32DebugReadCommands = @\([^)]*'view'")

    def test_keys_exist_upstream(self):
        """Every key the watcher reads is one upstream's t3 or core view emits."""
        src = open(os.path.join(UP, "core", "debuglink", "debuglink_t3.c")).read() + \
            open(os.path.join(UP, "core", "debuglink", "debuglink_view.c")).read()
        keys = {k for k, _, _ in watch.STEPS} | {k for k, _ in watch.CHANGES} | \
            {"t3.sent", "t3.ra_tries", "t3.last_tx_age_ms", "t3.last_tx", "t3.tx_built", "t3.call_dst", "t3.call_src",
             "t3.call_group", "t3.call_ours", "last_tx_ms"}
        for k in sorted(keys):
            self.assertIn(k + "=", src, k)


if __name__ == "__main__":
    unittest.main()
