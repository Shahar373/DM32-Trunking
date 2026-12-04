# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dm32-t3-export.py on a fake debug link holding synthetic records (the docs/sysmgr-profiles examples): only
CPKV GET is used, secret keys are never asked, the file is what dm32-t3-profile.py reads, an existing export is never
overwritten, a link error writes nothing. No radio."""
import importlib.util
import json
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ex = load("t3export", "dm32-t3-export.py")
tp = load("t3prof2", "dm32-t3-profile.py")


class FakeLink:
    """Answers CPKV GET from a dict; records every call; any other DebugLink method fails the test"""

    def __init__(self, recs, fail_at=None):
        self.recs, self.asked, self.fail_at, self.closed = recs, [], fail_at, False

    def cpkv_get(self, key):
        self.asked.append(key)
        if key == self.fail_at:
            raise IOError("link lost")
        return self.recs.get(key)

    def close(self):
        self.closed = True

    def __getattr__(self, name):
        raise AssertionError("the export called DebugLink.%s" % name)


def synthetic():
    recs = {}
    first = 0
    for name in ("table-only.json", "multisite.json", "draft.json"):
        with open(os.path.join(ROOT, "docs", "sysmgr-profiles", name)) as f:
            r = tp.records(tp.normalize(json.load(f)), first)
        first += sum(1 for k in r if k >= 0x0200)
        recs.update(r)
    recs[0x0301] = b"\x11" * 16                 # a system key: must never be read
    return recs


class Export(unittest.TestCase):
    def run_export(self, link, out):
        lines = []
        rc = ex.main(["--upstream", "x", "--port", "COM9", "--out", out], link_factory=lambda port: link,
                     out=lines.append)
        return rc, lines

    def test_export_reads_only_and_round_trips(self):
        recs = synthetic()
        link = FakeLink(recs)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "p", "before.json")
            rc, lines = self.run_export(link, out)
            self.assertEqual(rc, 0, lines)
            self.assertTrue(link.closed)
            self.assertFalse(any(0x0300 <= k < 0x0400 for k in link.asked))
            self.assertEqual(set(link.asked), set(range(0x0100, 0x0108)) | set(range(0x0200, 0x02FF)))
            back = tp.read_records(out)
            want = {k: v for k, v in recs.items() if k < 0x0300}
            self.assertEqual(back, want)
            for n in (1, 2, 3):
                self.assertEqual(tp.compare(tp.from_records(back, n), tp.from_records(want, n)), [])
            res = []
            self.assertEqual(tp.compat(back, res.append), 1)
            # never overwritten
            rc, lines = self.run_export(FakeLink(recs), out)
            self.assertEqual(rc, 2)
            self.assertIn("never overwritten", lines[-1])

    def test_link_error_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "x.json")
            rc, lines = self.run_export(FakeLink(synthetic(), fail_at=0x0203), out)
            self.assertEqual(rc, 2)
            self.assertFalse(os.path.exists(out))

    def test_only_get(self):
        ro = ex.ReadOnlyLink(FakeLink({}))
        for name in ("cpkv_set", "cpkv_remove", "request"):
            with self.assertRaises(AttributeError):
                getattr(ro, name)
        with self.assertRaises(ValueError):
            ro.get(0x0301)

    def test_refuses_other_extension(self):
        rc, lines = self.run_export(FakeLink({}), "x.bin")
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
