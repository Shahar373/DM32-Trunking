# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tests/sysmgr/check_records.py: the on-radio System Manager's records against tools/dm32-t3-records.py. The rows are
made here from the offline encoder (the radio's own rows come from tests/sysmgr/run.sh, which needs the overlay), so
this checks the checker: a matching row passes, a changed octet, a transmit flag or a wrong control frequency fails."""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("check_records", os.path.join(ROOT, "tests", "sysmgr", "check_records.py"))
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)
REC = cr.load_records()


def row(**over):
    r = {"system": 2, "name": "LAB B", "own_id": 0, "model": 1, "net": 21, "radio_par": "a", "cc": 5, "opts": 0x28,
         "base_tx_hz": 455000000, "first_lcn": 1, "sep_code": 3, "tx_low": False, "split_hz": 5000000, "ctrl_lcn": 3,
         "rx_hz": 450025000, "tx_hz": 455025000, "round_trip": True, "tx": False}
    r.update(over)
    r.setdefault("sys", REC.system_record(cr.profile(r)).hex())
    r.setdefault("entry", REC.chan_record(r["system"], r["ctrl_lcn"], r["rx_hz"], r["tx_hz"], ctrl=True).hex())
    return r


class CheckRecords(unittest.TestCase):
    def run_check(self, r):
        lines = []
        return cr.check([r], REC, out=lines.append), lines

    def test_match(self):
        self.assertEqual(self.run_check(row())[0], 0)

    def test_changed_octet(self):
        r = row()
        b = bytearray.fromhex(r["sys"])
        b[30] ^= 1
        r["sys"] = b.hex()
        bad, lines = self.run_check(r)
        self.assertEqual(bad, 1)
        self.assertIn("system record", lines[0])

    def test_transmit_flag(self):
        r = row()
        b = bytearray.fromhex(r["sys"])
        b[1] |= 0x02
        r["sys"] = b.hex()
        bad, lines = self.run_check(r)
        self.assertEqual(bad, 1)
        self.assertIn("transmit or needs-key", lines[0])

    def test_decoded_tx(self):
        self.assertEqual(self.run_check(row(tx=True))[0], 1)

    def test_wrong_control_frequency(self):
        bad, lines = self.run_check(row(rx_hz=450000000, tx_hz=455000000))
        self.assertEqual(bad, 1)
        self.assertIn("control channel", lines[0])


if __name__ == "__main__":
    unittest.main()
