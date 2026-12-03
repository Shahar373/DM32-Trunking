# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-t3-records.py against upstream's own record encoders (rfoundry_debug.DebugLink.t3_system_record,
t3_chan_record, t3_tag_record, name_check, unmodified): the same bytes from the same values; decode round trips; the
listen-only audit."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UP = os.path.join(ROOT, "upstream", "RadioFoundry")
sys.path.insert(0, os.path.join(UP, "tools"))
import rfoundry_debug as rd  # noqa: E402

spec = importlib.util.spec_from_file_location("t3rec", os.path.join(ROOT, "tools", "dm32-t3-records.py"))
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
DL = rd.DebugLink


class Records(unittest.TestCase):
    def setUp(self):
        self.p = r.load_lab().load(None)

    def test_constants(self):
        self.assertEqual((r.CPKV_SYSTEM, r.CPKV_SYS_CHAN, r.CPKV_SYS_KEY, r.CPKV_CH_TAG),
                         (rd.CPKV_SYSTEM, rd.CPKV_SYS_CHAN, rd.CPKV_SYS_KEY, rd.CPKV_CH_TAG))
        self.assertEqual((r.SYS_NEEDS_KEY, r.SYS_TX, r.TAG_TX, r.TAG_BASE_OWN, r.TAG_FALLBACK, r.TAG_NO_FALLBACK),
                         (rd.SYS_NEEDS_KEY, rd.SYS_TX, rd.TAG_TX, rd.TAG_BASE_OWN, rd.TAG_FALLBACK, rd.T3_TAG_NO_FALLBACK))
        for n in ("SYNTH-LAB", "", "A" * 20, "Trunk 1"):
            self.assertEqual(r.name_check(n), DL.name_check(n))

    def test_system_equals_upstream(self):
        p, pl = self.p, self.p["plan"]
        for tx in (False, True):
            mine = r.system_record(p, tx=tx)
            theirs = DL.t3_system_record(p["name"], p["model"], p["net"], p["radio_par"], p["cc"], p["opts"] & ~0x0801,
                                         own_id=p["own_id"], plan=(pl["base_tx_hz"], pl["first_lcn"], pl["sep_code"],
                                                                   pl["split_hz"]), plan_flags=0, tx=tx)
            self.assertEqual(mine, theirs)
        q = dict(p, sites=[3, 7], plan=dict(pl, tx_low=True), radio_par="b")
        self.assertEqual(r.system_record(q), DL.t3_system_record(
            q["name"], q["model"], q["net"], "b", q["cc"], q["opts"] & ~0x0801, own_id=q["own_id"],
            plan=(pl["base_tx_hz"], pl["first_lcn"], pl["sep_code"], pl["split_hz"]), plan_flags=1, sites=[3, 7],
            tx=False))

    def test_chan_and_tag_equal_upstream(self):
        self.assertEqual(r.chan_record(0, 1, 450_000_000, 455_000_000, ctrl=True),
                         DL.t3_chan_record(0, 1, 450_000_000, 455_000_000, ctrl=True))
        self.assertEqual(r.chan_record(2, 9, 1, 2, cc=4), DL.t3_chan_record(2, 9, 1, 2, cc=4))
        for tx in (False, True):
            self.assertEqual(r.tag_record(0, "TRUNK", tx=tx), DL.t3_tag_record(0, "TRUNK", tx=tx))

    def test_decode_round_trip(self):
        d = r.decode_system(r.system_record(dict(self.p, sites=[1, 2, 3])))
        self.assertEqual((d["model"], d["net"], d["cc"], d["own_id"], d["name"], d["sites"]),
                         (1, 21, 5, 1, "SYNTH-LAB", [1, 2, 3]))
        self.assertFalse(d["transmit"])
        self.assertEqual(d["options"], 0x20)                  # listen only lives in the header, not the options
        self.assertEqual(d["plan"]["base_tx_hz"], 455_000_000)
        c = r.decode_chan(r.chan_record(0, 2, 450_012_500, 455_012_500))
        self.assertEqual((c["lcn"], c["rx_hz"], c["control"], c["cc"]), (2, 450_012_500, False, "system's"))
        self.assertIn("skipped", r.decode_chan(b"\0" * 5))
        self.assertFalse(r.decode_system(r.system_record(self.p)[:30])["usable_block"])

    def test_profile_records_listen_only(self):
        recs = r.profile_records(self.p, system=0, channel=4)
        self.assertEqual(sorted(recs), [0x0100, 0x0200, 0x0201, 0x0202, 0x0403])
        self.assertEqual(r.audit(recs), [])
        self.assertTrue(r.decode(0x0200, recs[0x0200])["control"])

    def test_audit_catches(self):
        recs = r.profile_records(self.p)
        bad = dict(recs)
        bad[0x0100] = r.system_record(self.p, tx=True)
        self.assertTrue(any("system's transmit flag" in w for w in r.audit(bad)))
        bad = dict(recs)
        bad[0x0400] = r.tag_record(0, "SYNTH-LAB", tx=True)
        self.assertTrue(any("channel's transmit flag" in w for w in r.audit(bad)))
        bad = dict(recs)
        bad[0x0100] = r.system_record(dict(self.p, own_id=0))
        self.assertTrue(any("own ID 0" in w for w in r.audit(bad)))
        bad[0x0100] = r.system_record(dict(self.p, opts=0x61))
        self.assertTrue(any("0x0040" in w for w in r.audit(bad)))

    def test_cli(self):
        out = []
        self.assertEqual(r.main(["--channel", "2"], out=out.append), 0)
        j = json.loads(out[-1])
        self.assertTrue(j["listen_only"])
        self.assertEqual(j["records"][-1]["key"], "0x0401")
        out = []
        self.assertEqual(r.main(["--decode", "0x0100", j["records"][0]["hex"]], out=out.append), 0)
        self.assertEqual(json.loads(out[-1])["name"], "SYNTH-LAB")
        self.assertEqual(r.main(["--system", "9"], out=out.append), 2)
        with contextlib.redirect_stdout(io.StringIO()):
            pass


if __name__ == "__main__":
    unittest.main()
