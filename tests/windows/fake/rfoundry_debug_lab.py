#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""TEST SHIM, never on a lab PC: stands in for upstream's tools/rfoundry_debug.py for tools/dm32-lab.py collect
(tests/tools/test_dm32_lab.py, tests/windows/Invoke-PsKitTests.ps1). It answers only "view --section S --json" and
the full walk "view --json" with invented counters, scaled by DM32_FAKE_LAB_N, and on purpose also serves keys the
collector must drop (an invented system code, own ID, call target, frequency, the last CSBK hex and a residual
value). DM32_FAKE_LAB_TX=1 adds a transmit indicator. DM32_FAKE_LAB_FW: "p103" an image with neither t3_mgr,
t3_rx_diag nor dmr_rx (the installed Phase 10.3), "p1010" one without dmr_rx and t3m.diag, "p1011" profile C (t3m.diag=6 and freq_diag), "p1012" profile B with t3m.diag=7 (t3rx.pdu_* and the unusable kinds), "noguard" a lab_no_rf=0
image. DM32_FAKE_LAB_TOOL=upstream: a debug tool that names none of the overlay's sections (argparse's refusal);
the walk still works. DM32_FAKE_LAB_RESET=1 serves the modem counters cleared. Each call's arguments go to
DM32_FAKE_LAB_LOG when set. No serial port is opened."""
import json
import os
import sys


def sections(n, tx):
    return {
        "core": {"view": "6", "state": "rx", "can_tx": "1", "lab_no_rf": "1", "last_tx_ms": "0", "rssi_dbm": "-70",
                 "channel_name": "LAB"},
        "t3": {"t3.built": "1", "t3.tx_built": "0", "t3.on": "1", "t3.state": "camped" if n else "hunt",
               "t3.csbk": str(100 * n), "t3.crc_bad": "0", "t3.sent": "1" if tx else "0", "t3.ra_tries": "0",
               "t3.last_tx_age_ms": "-1", "t3.last_tx": "0" * 24, "t3.syscode": "0x8c05", "t3.own_id": "9990001",
               "t3.call_dst": "123", "t3.rx_hz": "451000000"},
        "t3_mgr": {"t3m.built": "1", "t3m.diag": "5", "t3m.sent": "0", "t3m.starts": "1"},
        "t3_rx_diag": {"t3rx.bursts": str(300 * n), "t3rx.crc_ok": str(300 * n), "t3rx.crc_bad": "0",
                       "t3rx.chip_ok": str(300 * n), "t3rx.chip_bad": "0", "t3rx.chip_ok_crc_bad": "0",
                       "t3rx.chip_bad_crc_ok": "0", "t3rx.good_op": "0x19", "t3rx.last_res": "0x1234"},
        "dmr_rx": {"dmrrx.built": "1", "dmrrx.have": "1", "dmrrx.in_sync": "1" if n else "0",
                   "dmrrx.ticks": str(3000 * n), "dmrrx.bursts": str(310 * n), "dmrrx.acquired": str(n),
                   "dmrrx.lost": "0", "dmrrx.stale": "0", "dmrrx.csbk": str(300 * n), "dmrrx.crc_bad": "0",
                   "dmrrx.err_crc16": "0", "dmrrx.err_golay": str(2 * n), "dmrrx.last_cc": "1",
                   "dmrrx.rssi_dbm": "-60", "dmrrx.noise": "20"},
        "tasks": {"tasks.heap_free": "9000", "tasks.min_free": "120", "tasks.min_task": "idle"},
    }


def firmware(n, tx):
    data = sections(n, tx)
    fw = os.environ.get("DM32_FAKE_LAB_FW", "")
    if fw in ("p103", "p1010"):
        data.pop("dmr_rx")
        data["core"].pop("lab_no_rf")
        data["t3_mgr"].pop("t3m.diag")
    if fw == "p103":
        data.pop("t3_mgr")
        data.pop("t3_rx_diag")
    if fw == "p1011":
        data["t3_mgr"]["t3m.diag"] = "6"
        data["freq_diag"] = {"freqdiag.built": "1", "freqdiag.ver": "1", "freqdiag.have": "1", "freqdiag.state": "rx",
                             "freqdiag.raw_flags": "15", "freqdiag.phase_raw": "0x04c000df",
                             "freqdiag.phase_reread_raw": "0x04c000df", "freqdiag.phase_max": "1216",
                             "freqdiag.phase_min": "223", "freqdiag.phase_center": "720", "freqdiag.phase_clip": "max",
                             "freqdiag.valid": "0", "freqdiag.reason": "clipped", "freqdiag.afc_reg": "0x4682",
                             "freqdiag.afc_status_raw": "0x0202", "freqdiag.samples": str(4 * n),
                             "freqdiag.invalid_samples": str(4 * n), "freqdiag.rate_limited": "0",
                             "freqdiag.user_trim_ppb": "0"}
    if fw == "p1012":
        data["t3_mgr"]["t3m.diag"] = "7"
        data["t3_rx_diag"].update({"t3rx.pdu_mbc_hdr": "0", "t3rx.pdu_unknown": str(n), "t3rx.pdu_rejected": "0",
                                   "t3rx.pdu_mbc_done": "0", "t3rx.pdu_mbc_orphan": "0"})
        data["dmr_rx"].update({"dmrrx.unusable": str(3 * n), "dmrrx.usbd": str(n), "dmrrx.dt_reserved": "0",
                               "dmrrx.rc": str(2 * n)})
    if fw == "noguard":
        data["core"]["lab_no_rf"] = "0"
    if os.environ.get("DM32_FAKE_LAB_RESET") == "1" and "dmr_rx" in data:
        for k in ("dmrrx.ticks", "dmrrx.bursts", "dmrrx.csbk"):
            data["dmr_rx"][k] = "0"
    return data


def main(argv):
    if os.environ.get("DM32_FAKE_LAB_LOG"):
        with open(os.environ["DM32_FAKE_LAB_LOG"], "a") as f:
            f.write(" ".join(argv) + "\n")
    data = firmware(int(os.environ.get("DM32_FAKE_LAB_N", "0")), os.environ.get("DM32_FAKE_LAB_TX") == "1")
    if len(argv) == 4 and argv[0] == "--port" and argv[2:] == ["view", "--json"]:
        walk = {}
        for v in data.values():
            walk.update(v)
        print(json.dumps(walk))
        return 0
    if len(argv) != 6 or argv[0] != "--port" or argv[2:4] != ["view", "--section"] or argv[5] != "--json":
        print("rfoundry_debug (lab test shim): only --port COMx view [--section S] --json", file=sys.stderr)
        return 2
    if os.environ.get("DM32_FAKE_LAB_TOOL") == "upstream" and argv[4] in ("t3_mgr", "t3_rx_diag", "dmr_rx", "freq_diag"):
        print("rfoundry_debug.py view: error: argument --section: invalid choice: '%s'" % argv[4], file=sys.stderr)
        return 2
    if argv[4] not in data:
        print("rfoundry_debug (lab test shim): no section %s" % argv[4], file=sys.stderr)
        return 1
    print(json.dumps(data[argv[4]]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
