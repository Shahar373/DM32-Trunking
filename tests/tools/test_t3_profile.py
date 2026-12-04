# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-t3-profile.py: the PC side of the on-radio System Manager's profiles (Phase 10). The radio's rules
(t3_profile.c) on synthetic profiles, JSON and CSV round trips, records and read-back, comparison, limits. The records
are checked byte for byte against the radio's own code by tests/sysmgr/check_records.py --roundtrip (needs the
overlay); here they are checked against hand-built layouts."""
import copy
import importlib.util
import json
import os
import struct
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("t3prof", os.path.join(ROOT, "tools", "dm32-t3-profile.py"))
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)
EX = os.path.join(ROOT, "docs", "sysmgr-profiles")


def example(name):
    with open(os.path.join(EX, name)) as f:
        return json.load(f)


def run(*argv):
    lines = []
    rc = tp.main(list(argv), out=lines.append)
    return rc, lines


class Examples(unittest.TestCase):
    def test_states(self):
        for name, rc in (("calculated.json", 0), ("table-only.json", 0), ("table-only.csv", 0), ("multisite.json", 0),
                         ("draft.json", 1), ("invalid.json", 2)):
            with self.subTest(name):
                self.assertEqual(run("validate", os.path.join(EX, name))[0], rc)

    def test_invalid_reasons_are_readable(self):
        rc, lines = run("validate", os.path.join(EX, "invalid.json"))
        text = "\n".join(lines)
        self.assertIn("colour code: 16, must be 0-15", text)
        self.assertIn("LCN 7 already used by channel 1", text)
        self.assertIn("RX 200.00000 MHz outside 136-174 / 400-480 MHz", text)
        self.assertIn("NOT VALID", lines[-1])

    def test_csv_example_matches_json(self):
        a = tp.load(os.path.join(EX, "table-only.json"))
        b = tp.load(os.path.join(EX, "table-only.csv"))
        self.assertEqual(tp.compare(a, b), [])


class Rules(unittest.TestCase):
    def base(self):
        return tp.normalize(example("table-only.json"))

    def errs(self, p):
        return tp.check(p)

    def test_duplicate_lcn_per_site_only(self):
        p = tp.normalize(example("multisite.json"))
        self.assertEqual(tp.check(p), ([], []))      # LCN 1 at both sites: fine while SOUTH is off
        p["sites"][1]["enabled"] = True
        e, d = tp.check(p)
        self.assertEqual(e, [])
        self.assertTrue(any("also channel 1 at another frequency" in x for x in d))
        p["channels"][2]["site"] = "NORTH"
        self.assertTrue(any("already used" in x for x in tp.check(p)[0]))

    def test_all_sites_off_is_a_draft(self):
        p = tp.normalize(example("multisite.json"))
        for s in p["sites"]:
            s["enabled"] = False
        self.assertTrue(any("every site is disabled" in x for x in tp.check(p)[1]))

    def test_control_limit(self):
        p = self.base()
        p["channels"] = [dict(p["channels"][0], lcn=20 + i) for i in range(5)]
        self.assertTrue(any("at most 4" in x for x in tp.check(p)[0]))

    def test_channel_limit(self):
        p = self.base()
        p["channels"] = [dict(p["channels"][2], lcn=20 + i) for i in range(9)]
        self.assertTrue(any("at most 8" in x for x in tp.check(p)[0]))

    def test_site_id_range(self):
        p = tp.normalize(example("multisite.json"))
        p["sites"][0]["id"] = 32     # small: 5 site bits
        self.assertTrue(any("too big for the small model" in x for x in tp.check(p)[0]))

    def test_no_plan_channel_from_plan(self):
        p = self.base()
        p["channels"][0]["from_plan"] = True
        self.assertTrue(any("no calculated plan" in x for x in tp.check(p)[0]))

    def test_tx_unknown_is_fine(self):
        p = self.base()
        for c in p["channels"]:
            c["tx_hz"] = 0
        self.assertEqual(tp.check(p), ([], []))

    def test_rx_unknown_only_a_draft(self):
        p = self.base()
        p["channels"][2]["rx_hz"] = 0
        e, d = tp.check(p)
        self.assertEqual(e, [])
        self.assertTrue(d)

    def test_no_control_is_a_draft(self):
        p = self.base()
        for c in p["channels"]:
            c["control"] = False
        self.assertTrue(any("no control channel" in x for x in tp.check(p)[1]))

    def test_transmit_refused(self):
        d = example("table-only.json")
        d["transmit"] = True
        with self.assertRaises(tp.ProfileError):
            tp.normalize(d)
        d = example("table-only.json")
        d["options"] = ["monitor", "register"]
        self.assertTrue(tp.check(tp.normalize(d))[0])

    def test_unreadable_values(self):
        d = example("table-only.json")
        d["channels"][0]["rx_mhz"] = "abc"
        with self.assertRaises(tp.ProfileError):
            tp.normalize(d)
        d = example("table-only.json")
        d["channels"][0]["role"] = "master"
        with self.assertRaises(tp.ProfileError):
            tp.normalize(d)

    def test_missing_identity_is_unknown_not_a_default(self):
        d = example("table-only.json")
        for k in ("model", "net", "category", "cc"):
            del d[k]
        p = tp.normalize(d)
        self.assertEqual((p["model"], p["net"], p["category"], p["cc"]), (None, None, None, None))
        self.assertEqual(len(tp.check(p)[1]), 4)

    def test_fields(self):
        p = tp.normalize(example("draft.json"))
        st = {f: s for f, s, v in tp.field_status(p)}
        self.assertTrue(st["model"].startswith("unknown"))
        self.assertEqual(st["network"], "known")
        self.assertTrue(st["transmit"].startswith("not applicable"))
        self.assertTrue(st["calculated plan"].startswith("not applicable"))


class Records(unittest.TestCase):
    def test_layout(self):
        p = tp.normalize(example("multisite.json"))
        r = tp.records(p)
        sys_ = r[0x0102]
        self.assertEqual(sys_[0], 1)
        self.assertEqual(sys_[1] & 0x03, 0)                  # never transmit, never needs a key
        self.assertEqual(len(sys_), 51 + 2)                  # one enabled site in the list
        self.assertEqual(struct.unpack_from("<H", sys_, 51)[0], 1)
        ch = r[0x0200]
        self.assertEqual((ch[0], ch[1], ch[2], ch[3]), (2, 0, 0, 0x01))   # NORTH's group 0, control
        self.assertEqual(r[0x0202][2], 1)                    # SOUTH's channel in group 1
        self.assertEqual(r[0x0202][1], 0x80)                 # SOUTH is off: its channel is parked
        self.assertEqual(r[0x0200][1], 0)
        site = r[0x0205]
        self.assertEqual((site[1], site[2], site[3]), (1, 1, 0x10))      # SOUTH: off
        self.assertEqual(site[6:11], b"SOUTH")

    def test_draft_has_no_control_flag(self):
        r = tp.records(tp.normalize(example("draft.json")))
        e = r[0x0200]
        self.assertEqual(e[3] & 0x01, 0)
        self.assertEqual(e[3] & 0x10, 0x10)
        b = r[0x0103]
        self.assertEqual(b[28], 0xFF)                        # model unknown
        self.assertEqual(b[32], 0xFF)                        # colour code unknown

    def test_plan_channels(self):
        p = tp.normalize(example("calculated.json"))
        r = tp.records(p)
        lcn, rx, tx = struct.unpack_from("<HII", r[0x0201], 4)
        self.assertEqual((lcn, rx, tx), (2, 450012500, 455012500))
        self.assertEqual(r[0x0201][3], 0x20)                 # from the plan, traffic

    def test_invalid_refused(self):
        with self.assertRaises(tp.ProfileError):
            tp.records(tp.normalize(example("invalid.json")))

    def test_readback_round_trip(self):
        for name in ("calculated.json", "table-only.json", "multisite.json", "draft.json"):
            with self.subTest(name):
                p = tp.normalize(example(name))
                tp.apply_plan(p)
                back = tp.from_records(tp.records(copy.deepcopy(p)), p["system"])
                self.assertEqual(tp.compare(p, back), [])

    def test_readback_keeps_count_of_other_entries(self):
        p = tp.normalize(example("table-only.json"))
        r = tp.records(p)
        r[0x0210] = bytes([1, 2, 0, 0, 9, 9])               # a plan row
        r[0x0211] = bytes([1, 0, 0xFF, 0, 1])               # too short for a channel
        self.assertEqual(tp.from_records(r, 1)["kept_entries"], 2)

    def test_readback_refuses_transmit(self):
        r = tp.records(tp.normalize(example("table-only.json")))
        b = bytearray(r[0x0101])
        b[1] |= 0x02
        r[0x0101] = bytes(b)
        with self.assertRaises(tp.ProfileError):
            tp.from_records(r, 1)


class PlanEdges(unittest.TestCase):
    """Phase 10.2: the physical radio showed RX 4289.9673 MHz / TX 0.00001 MHz after a "1" became a 10 Hz plan base and
    the plan was taken off. The PC tool mirrors the radio's rules: never a wrapped or negative value, a plan that gives
    no frequency is unresolved, and a record whose plan is gone reads back recoverable"""

    def calc(self, **plan):
        p = tp.normalize(example("calculated.json"))
        p["plan"].update(plan)
        return p

    def test_edges(self):
        cases = [
            (dict(base_tx_hz=10), 1, None),                                        # the radio's bug
            (dict(base_tx_hz=99_999_999), 1, None),
            (dict(base_tx_hz=100_000_000, split_hz=0), 1, (100_000_000, 100_000_000)),
            (dict(base_tx_hz=1_000_000_000, split_hz=0), 1, (1_000_000_000, 1_000_000_000)),
            (dict(base_tx_hz=1_000_000_010, split_hz=0), 1, None),
            (dict(base_tx_hz=455_000_000, split_hz=455_000_000), 1, None),      # RX 0
            (dict(base_tx_hz=455_000_000, split_hz=455_000_001), 1, None),      # negative: never
            (dict(base_tx_hz=1_000_000_000, split_hz=0xFFFFFFFF, tx_low=True), 1, None),   # past 32 bits
            (dict(base_tx_hz=900_000_000, split_hz=0, sep=7, first_lcn=1), 4094, None),   # TX past 1000 MHz
            (dict(base_tx_hz=455_000_000), 4095, None),
            (dict(base_tx_hz=455_000_000), 0, None),
        ]
        for plan, lcn, want in cases:
            with self.subTest(plan=plan, lcn=lcn):
                self.assertEqual(tp.lcn_hz(self.calc(**plan), lcn), want)

    def test_base_slip_refused(self):
        p = self.calc(base_tx_hz=10)
        tp.apply_plan(p)
        self.assertTrue(all(c["rx_hz"] == 0 for c in p["channels"] if c["from_plan"]))   # unresolved, not wrapped
        errs, _ = tp.check(p)
        self.assertTrue(any("base TX 0.00001 MHz not valid" in e for e in errs), errs)
        with self.assertRaises(tp.ProfileError):
            tp.records(p)

    def test_wrapped_values_never_stored(self):
        p = tp.normalize(example("table-only.json"))
        p["channels"][0]["rx_hz"] = 4_289_967_306
        p["channels"][0]["tx_hz"] = 10
        errs, _ = tp.check(p)
        self.assertTrue(any("outside 136-174" in e for e in errs) and any("TX 0.00001 MHz not valid" in e for e in errs))

    def readback(self, base=None, rx=None, tx=None):
        p = tp.normalize(example("calculated.json"))
        tp.apply_plan(p)
        r = tp.records(copy.deepcopy(p))
        sysk = 0x0100 + p["system"]
        rec = bytearray(r[sysk])
        if base is not None:
            struct.pack_into("<I", rec, tp.SYS_HDR + 8, base)
        r[sysk] = bytes(rec)
        e = bytearray(r[0x0201])
        if rx is not None:
            struct.pack_into("<II", e, 6, rx, tx)
        r[0x0201] = bytes(e)
        return p, tp.from_records(r, p["system"])

    def test_plan_removed_reads_back_recoverable(self):
        p, back = self.readback(base=0)
        self.assertIsNone(back["plan"])
        c = back["channels"][1]
        self.assertFalse(c["from_plan"])
        self.assertEqual((c["rx_hz"], c["tx_hz"]), (450_012_500, 455_012_500))   # what the entry held, valid
        self.assertEqual(tp.check(back)[0], [])

    def test_plan_removed_garbage_is_unknown(self):
        p, back = self.readback(base=0, rx=4_289_967_306, tx=10)
        c = back["channels"][1]
        self.assertEqual((c["from_plan"], c["rx_hz"], c["tx_hz"]), (False, 0, 0))
        self.assertEqual(tp.check_store(back), [])                                 # a valid draft

    def test_base_slip_in_a_record(self):
        p, back = self.readback(base=10)
        self.assertFalse(back["channels"][1]["from_plan"])
        self.assertEqual(back["channels"][1]["rx_hz"], 450_012_500)
        self.assertTrue(any("base TX" in e for e in tp.check_store(back)))


def export(*profiles, first=0):
    """records of several profiles, numbered on as a radio's saves would"""
    recs = {}
    for p in profiles:
        r = tp.records(tp.normalize(p), first)
        first += sum(1 for k in r if k >= 0x0200)
        recs.update(r)
    return recs


class Rollback(unittest.TestCase):
    """compat: what the Phase 9 loader would hunt (radio_t3_load, class 0 entries only) against Phase 10"""

    def check(self, recs):
        lines = []
        return tp.compat(recs, lines.append), "\n".join(lines)

    def test_ready_is_safe(self):
        rc, text = self.check(export(example("table-only.json"), example("calculated.json")))
        self.assertEqual(rc, 0, text)
        self.assertIn("RESULT: SAFE:", text)

    def test_parked_is_not_hunted_by_phase9(self):
        recs = export(example("multisite.json"))
        p9 = tp.phase9_channels(recs, 2)
        self.assertTrue(all(c["group"] == 0 for c in p9))    # NORTH's only: SOUTH (off) is parked
        rc, text = self.check(recs)
        self.assertEqual(rc, 1, text)
        self.assertIn("parked", text)
        self.assertNotIn("HAZARD", text)

    def test_unparked_disabled_site_is_a_hazard(self):
        recs = export(example("multisite.json"))
        for k, v in list(recs.items()):
            if k >= 0x0200 and v[1] == 0x80:                 # as a PC tool of Phase 9's time would store it
                recs[k] = v[:1] + b"\x00" + v[2:]
        rc, text = self.check(recs)
        self.assertEqual(rc, 2, text)
        self.assertIn("HAZARD", text)
        self.assertIn("RESULT: HAZARD", text)
        # Phase 10 reads it the same either way: the profile shows the channel under its (disabled) site
        self.assertEqual(tp.compare(tp.from_records(recs, 2), tp.from_records(export(example("multisite.json")), 2)),
                         [])

    def test_draft_never_starts_on_phase9(self):
        recs = export(example("draft.json"))
        self.assertFalse(any(c["control"] for c in tp.phase9_channels(recs, 3)))
        rc, text = self.check(recs)
        self.assertEqual(rc, 1, text)
        self.assertIn("draft", text)
        self.assertIn("never starts", text)

    def test_orphan_parked_dropped(self):
        recs = export(example("multisite.json"))
        recs[0x0220] = bytes([2, 0x80, 6, 0x01]) + struct.pack("<HIIB", 99, 450000000, 455000000, 1)
        p = tp.from_records(recs, 2)
        self.assertNotIn(99, [c["lcn"] for c in p["channels"]])

    def test_unknown_class_and_system_less_entries(self):
        recs = export(example("table-only.json"))
        recs[0x0230] = bytes([1, 0x81, 0, 0, 1, 2])
        recs[0x0231] = bytes([7, 0, 0xFF, 0x01]) + struct.pack("<HIIB", 5, 450000000, 0, 1)
        rc, text = self.check(recs)
        self.assertEqual(rc, 1, text)
        self.assertIn("0x81", text)
        self.assertIn("without a record", text)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "export.json")
            with open(path, "w") as f:
                json.dump({"0x%04X" % k: v.hex() for k, v in export(example("multisite.json")).items()}, f)
            rc, lines = run("compat", path)
            self.assertEqual(rc, 1)
            self.assertTrue(lines[-1].startswith("RESULT: SAFE WITH WARNINGS"))


class Commands(unittest.TestCase):
    def test_convert_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("calculated.json", "multisite.json", "draft.json"):
                with self.subTest(name):
                    c, j = os.path.join(d, "p.csv"), os.path.join(d, "p.json")
                    self.assertIn(run("convert", os.path.join(EX, name), c)[0], (0, 1))
                    self.assertIn(run("convert", c, j)[0], (0, 1))
                    self.assertEqual(run("compare", os.path.join(EX, name), j)[0], 0)

    def test_convert_refuses_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "x.csv")
            self.assertEqual(run("convert", os.path.join(EX, "invalid.json"), out)[0], 2)
            self.assertFalse(os.path.exists(out))

    def test_records_then_readback_compare(self):
        with tempfile.TemporaryDirectory() as d:
            rc, lines = run("records", os.path.join(EX, "multisite.json"))
            self.assertEqual(rc, 0)
            path = os.path.join(d, "back.json")
            with open(path, "w") as f:
                f.write("\n".join(lines))
            self.assertEqual(run("compare", os.path.join(EX, "multisite.json"), path)[0], 0)
            rc, lines = run("compare", os.path.join(EX, "table-only.json"), path)
            self.assertEqual(rc, 1)
            self.assertTrue(any(l.startswith("name:") for l in lines))

    def test_readback_secret_keys_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            r = tp.records(tp.normalize(example("table-only.json")))
            j = {"0x%04X" % k: v.hex() for k, v in r.items()}
            j["0x0301"] = "00" * 16
            path = os.path.join(d, "back.json")
            with open(path, "w") as f:
                json.dump(j, f)
            rc, lines = run("readback", path)
            self.assertEqual(rc, 0)
            self.assertNotIn("0x0301", "\n".join(lines))

    def test_fields_and_limits(self):
        rc, lines = run("fields", os.path.join(EX, "draft.json"))
        self.assertEqual(rc, 0)
        self.assertTrue(any(l.startswith("model") and "unknown" in l for l in lines))
        rc, lines = run("limits")
        self.assertEqual(rc, 0)
        self.assertTrue(any("channels per profile" in l and "8" in l for l in lines))

    def test_csv_bad_type(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bad.csv")
            with open(path, "w") as f:
                f.write(",".join(tp.CSV_COLS) + "\nbogus,,,,,,,,,,,\n")
            rc, lines = run("validate", path)
            self.assertEqual(rc, 2)
            self.assertIn("type 'bogus'", lines[-1])


if __name__ == "__main__":
    unittest.main()
