#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Reads only: export the Tier III System Manager profiles from a radio, before an update or a rollback
(docs/sysmgr-profile-migration.md).

Over upstream's debug link (tools/rfoundry_debug.py, DebugLink.cpkv_get, a CPKV GET request) it reads the system
records 0x0100-0x0107 and the system entries 0x0200-0x02FE of the codeplug settings area, and writes them as a JSON
read-back ({"0x0100": "hex", ...}) that tools/dm32-t3-profile.py readback / compat / compare read. It never reads a
system's key (0x0300-0x03FF), and it sends no request but CPKV GET: no set, no remove, no other command. The radio
must run a RadioFoundry image with the debug link (the lab, Phase 9 or Phase 10 System Manager image).

  dm32-t3-export.py --upstream C:\\dm32\\RadioFoundry --port COM4 --out C:\\dm32\\profiles\\before-p10.json
  exit 0 written, 2 refused or failed (nothing written)
"""
import argparse
import datetime
import hashlib
import json
import os
import sys

SYSTEMS = range(0x0100, 0x0108)
ENTRIES = range(0x0200, 0x02FF)
SECRET = range(0x0300, 0x0400)
FORMAT = "dm32-t3-export/1"


class ReadOnlyLink:
    """Only CPKV GET reaches the radio: any other DebugLink method is refused here, whatever a caller tries"""

    def __init__(self, link):
        self._link = link

    def get(self, key):
        if key in SECRET or not (key in SYSTEMS or key in ENTRIES):
            raise ValueError("key 0x%04X is not exported" % key)
        return self._link.cpkv_get(key)

    def __getattr__(self, name):
        raise AttributeError("refused: %s (this tool only reads with CPKV GET)" % name)


def export(link, out=print):
    """{key: bytes} of every system record and system entry present"""
    ro = ReadOnlyLink(link)
    recs = {}
    for k in list(SYSTEMS) + list(ENTRIES):
        v = ro.get(k)
        if v is not None:
            recs[k] = bytes(v)
    out("read %d system record(s) and %d system entries" % (sum(1 for k in recs if k in SYSTEMS),
                                                      sum(1 for k in recs if k in ENTRIES)))
    return recs


def to_json(recs, port):
    body = {"0x%04X" % k: v.hex() for k, v in sorted(recs.items())}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return {"format": FORMAT, "exported": datetime.datetime.now().isoformat(timespec="seconds"), "port": port,
            "records-sha256": digest, "records": [{"key": k, "hex": v} for k, v in body.items()]}


def main(argv=None, link_factory=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--upstream", required=True, help="the RadioFoundry checkout (its tools/rfoundry_debug.py)")
    ap.add_argument("--port", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if not a.out.lower().endswith(".json"):
        out("REFUSED: the export is a .json file")
        return 2
    if os.path.exists(a.out):
        out("REFUSED: %s exists; an export is never overwritten" % a.out)
        return 2
    if link_factory is None:
        sys.path.insert(0, os.path.join(a.upstream, "tools"))
        import rfoundry_debug  # noqa: E402

        def link_factory(port):
            return rfoundry_debug.DebugLink(port)
    try:
        link = link_factory(a.port)
        try:
            recs = export(link, out)
        finally:
            close = getattr(link, "close", None)
            if close:
                close()
    except Exception as e:  # a port, link or radio error: nothing written
        out("FAILED: %s" % e)
        return 2
    d = to_json(recs, a.port)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "x", newline="\n") as f:
        json.dump(d, f, indent=1)
        f.write("\n")
    out("records-sha256: %s" % d["records-sha256"])
    out("RESULT: exported %d record(s) to %s (read only)" % (len(recs), a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
