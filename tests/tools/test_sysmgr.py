# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-sysmgr.py: the offline System Manager. A plan of several systems is checked as a whole, encoded with the
records tool's (upstream-identical) encoders, and compared with a read-back; nothing that is not listen-only passes."""
import importlib.util
import json
import os
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PLAN = os.path.join(ROOT, "tests", "tools", "fixtures", "sysmgr-plan.json")
spec = importlib.util.spec_from_file_location("sm", os.path.join(ROOT, "tools", "dm32-sysmgr.py"))
sm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sm)


def run(*argv):
    out = []
    return sm.main(list(argv), out=out.append), out


def with_plan(change):
    with open(PLAN) as f:
        p = json.load(f)
    change(p)
    d = tempfile.mkdtemp()
    path = os.path.join(d, "plan.json")
    with open(path, "w") as f:
        json.dump(p, f)
    return path


class SysMgr(unittest.TestCase):
    def test_fixture_ok(self):
        rc, out = run("check", PLAN)
        self.assertEqual(rc, 0, out)
        self.assertIn("listen-only yes", out[-1])
        self.assertFalse([l for l in out if l.startswith("WARN")], out)
        rc, out = run("summary", PLAN)
        self.assertEqual(rc, 0)
        self.assertEqual(len(out), 4)

    def test_records_layout(self):
        plan = sm.load_plan(PLAN)
        recs = sm.records(plan)
        # system 0 = the lab tool's own records for the same profile
        one = sm.rec.profile_records(plan["systems"][0], 0, 1, "T3 SYNTH-A")
        for k, v in one.items():
            self.assertEqual(recs[k], v, hex(k))
        # system 1's entries follow system 0's three, numbered across the plan
        self.assertEqual(sm.rec.decode(0x0203, recs[0x0203])["system"], 1)
        self.assertTrue(sm.rec.decode(0x0203, recs[0x0203])["control"])
        self.assertEqual(sorted(k for k in recs if 0x0200 <= k < 0x0300), list(range(0x0200, 0x0207)))
        self.assertEqual(sm.rec.decode(0x0401, recs[0x0401])["system"], 1)
        self.assertEqual(sm.rec.audit(recs), [])

    def test_refusals(self):
        cases = [
            (lambda p: p["systems"][1].update(system=0), "system number 0 also used"),
            (lambda p: p["systems"][1].update(name="SYNTH-A"), "name also used"),
            (lambda p: p["systems"][1].update(opts=0x20), "lacks listen_only"),
            (lambda p: p["systems"][1].update(opts="0x421"), "refused for the lab"),
            (lambda p: p["systems"][1].update(own_id=0), "own_id 0"),
            (lambda p: p["systems"][1].update(talkgroups=list(range(1, 34))), "the engine holds 32"),
            (lambda p: p["systems"][1].update(payload=[10]), "both control and payload"),
            (lambda p: p["systems"].extend({"system": i, "name": "S%d" % i, "site": i} for i in range(2, 9)),
             "at most 8"),
            (lambda p: p["channels"].append({"number": 3, "system": 5}), "not in the plan"),
            (lambda p: p["channels"].append({"number": 1, "system": 0}), "listed twice"),
            (lambda p: p["channels"].append({"number": 3, "system": 0, "transmit": True}), "transmit requested"),
            (lambda p: p["systems"][1].update(plan={"base_tx_hz": 900_000_000, "first_lcn": 1, "sep_code": 3, "tx_low": False, "split_hz": 0}), "outside the DM-32UV"),
            (lambda p: p.update(systems=[]), "no systems"),
        ]
        for change, why in cases:
            rc, out = run("check", with_plan(change))
            self.assertEqual(rc, 2, (why, out))
            self.assertIn(why, "\n".join(out))
        rc, out = run("check", os.path.join(ROOT, "nope.json"))
        self.assertEqual(rc, 2)

    def test_warnings(self):
        rc, out = run("check", with_plan(lambda p: p["systems"][1].update(net=21, site=3, cc=5)))
        self.assertEqual(rc, 0)
        self.assertIn("cannot tell them apart", "\n".join(out))
        rc, out = run("check", with_plan(lambda p: p["channels"].pop()))
        self.assertIn("no trunked channel uses it", "\n".join(out))
        rc, out = run("check", with_plan(lambda p: p["systems"][1].update(talkgroups=[0xFFFFF0])))
        self.assertIn("reserved range", "\n".join(out))

    def test_diff(self):
        rc, out = run("records", PLAN)
        self.assertEqual(rc, 0)
        dump = json.loads("\n".join(out))
        d = tempfile.mkdtemp()
        same = os.path.join(d, "same.json")
        with open(same, "w") as f:
            json.dump(dump, f)
        rc, out = run("diff", PLAN, "--readback", same)
        self.assertEqual(rc, 0, out)
        self.assertIn("identical", out[-1])
        plan = sm.load_plan(PLAN)
        recs = sm.records(plan)
        back = {"0x%04X" % k: v.hex() for k, v in recs.items()}
        # the radio's system 1 with another colour code and its transmit flag set; a tag missing; a secret ignored
        p1 = dict(plan["systems"][1], cc=3)
        back["0x0101"] = sm.rec.system_record(p1, tx=True).hex()
        del back["0x0400"]
        back["0x0301"] = "00" * 16
        other = os.path.join(d, "other.json")
        with open(other, "w") as f:
            json.dump(back, f)
        rc, out = run("diff", PLAN, "--readback", other)
        text = "\n".join(out)
        self.assertEqual(rc, 1)
        self.assertIn("0x0101 differs", text)
        self.assertIn("cc: plan 7, read back 3", text)
        self.assertIn("transmit: plan False, read back True", text)
        self.assertIn("0x0400 missing from the read-back", text)
        self.assertNotIn("0x0301", text)
        self.assertIn("READ-BACK NOT LISTEN-ONLY", text)
        rc, out = run("diff", PLAN)
        self.assertEqual(rc, 2)

    def test_no_radio_access(self):
        with open(os.path.join(ROOT, "tools", "dm32-sysmgr.py")) as f:
            src = f.read()
        for word in ("serial", "rfoundry_debug", "cpkv_set", "open(path, \"w", "subprocess"):
            self.assertNotIn(word, src)


if __name__ == "__main__":
    unittest.main()
