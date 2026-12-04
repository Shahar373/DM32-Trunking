#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""TEST SHIM, never on a lab PC: stands in for tools/dm32-t3-export.py in the Windows CI's synthetic C:\\dm32 tree. It
runs the REAL export (dm32-t3-export-real.py beside it) over a fake debug link answering CPKV GET from
DM32_FAKE_DIR/cpkv.json ({"0x0100": "hex", ...}, synthetic profiles). Any other debug-link request fails. No port."""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


class FakeLink:
    def __init__(self, port):
        with open(os.path.join(os.environ["DM32_FAKE_DIR"], "cpkv.json")) as f:
            self.recs = {int(k, 0): bytes.fromhex(v) for k, v in json.load(f).items()}

    def cpkv_get(self, key):
        if 0x0300 <= key < 0x0400:
            raise AssertionError("TEST: a system key was asked for")
        return self.recs.get(key)

    def close(self):
        pass


if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("dm32_t3_export_real", os.path.join(HERE, "dm32-t3-export-real.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    sys.exit(m.main(link_factory=FakeLink))
