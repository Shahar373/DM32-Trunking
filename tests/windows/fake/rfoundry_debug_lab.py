#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""TEST SHIM, never on a lab PC: stands in for upstream's tools/rfoundry_debug.py for tools/dm32-lab.py collect
(tests/tools/test_dm32_lab.py, tests/windows/Invoke-PsKitTests.ps1). It answers only "view --section S --json" with
invented counters, scaled by DM32_FAKE_LAB_N, and on purpose also serves keys the collector must drop (an invented
system code, own ID, call target, frequency, the last CSBK hex and a residual value). DM32_FAKE_LAB_TX=1 adds a
transmit indicator. Each call's arguments go to DM32_FAKE_LAB_LOG when set. No serial port is opened."""
import json
import os
import sys


def sections(n, tx):
    return {
        "core": {"state": "rx", "last_tx_ms": "0", "rssi_dbm": "-70", "channel_name": "LAB"},
        "t3": {"t3.built": "1", "t3.tx_built": "0", "t3.on": "1", "t3.state": "camped" if n else "hunt",
               "t3.csbk": str(100 * n), "t3.crc_bad": "0", "t3.sent": "1" if tx else "0", "t3.ra_tries": "0",
               "t3.last_tx_age_ms": "-1", "t3.last_tx": "0" * 24, "t3.syscode": "0x8c05", "t3.own_id": "9990001",
               "t3.call_dst": "123", "t3.rx_hz": "451000000"},
        "t3_mgr": {"t3m.built": "1", "t3m.sent": "0", "t3m.starts": "1"},
        "t3_rx_diag": {"t3rx.bursts": str(300 * n), "t3rx.crc_ok": str(300 * n), "t3rx.crc_bad": "0",
                       "t3rx.chip_ok": str(300 * n), "t3rx.chip_bad": "0", "t3rx.chip_ok_crc_bad": "0",
                       "t3rx.chip_bad_crc_ok": "0", "t3rx.good_op": "0x19", "t3rx.last_res": "0x1234"},
        "tasks": {"tasks.heap_free": "9000", "tasks.min_free": "120", "tasks.min_task": "idle"},
    }


def main(argv):
    if os.environ.get("DM32_FAKE_LAB_LOG"):
        with open(os.environ["DM32_FAKE_LAB_LOG"], "a") as f:
            f.write(" ".join(argv) + "\n")
    if len(argv) != 6 or argv[0] != "--port" or argv[2:4] != ["view", "--section"] or argv[5] != "--json":
        print("rfoundry_debug (lab test shim): only --port COMx view --section S --json", file=sys.stderr)
        return 2
    data = sections(int(os.environ.get("DM32_FAKE_LAB_N", "0")), os.environ.get("DM32_FAKE_LAB_TX") == "1")
    if argv[4] not in data:
        print("rfoundry_debug (lab test shim): no section %s" % argv[4], file=sys.stderr)
        return 1
    print(json.dumps(data[argv[4]]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
