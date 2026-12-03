# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""simulation/requirements.tsv: every interoperability requirement of research/13 and research/26 is listed once; every
listen-only requirement either names scenarios that exist in simulation/scenarios.txt or says why it has none; every
scenario covers at least one requirement; no row claims a status (on-air status lives in research/26 only)."""
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def rows():
    with open(os.path.join(ROOT, "simulation", "requirements.tsv"), encoding="utf-8") as f:
        lines = [l.rstrip("\n") for l in f if l.strip() and not l.startswith("#")]
    head = lines[0].split("\t")
    return [dict(zip(head, l.split("\t"))) for l in lines[1:]]


def scenarios():
    with open(os.path.join(ROOT, "simulation", "scenarios.txt"), encoding="utf-8") as f:
        return [l.split("|")[0].strip() for l in f if l.strip() and not l.startswith("#")]


def doc_ids(name):
    with open(os.path.join(ROOT, "research", name), encoding="utf-8") as f:
        return set(re.findall(r"^\| (CMX-[RTA]\d\d) \|", f.read(), re.M))


class InteropTrace(unittest.TestCase):
    def test_shape(self):
        rs = rows()
        ids = [r["id"] for r in rs]
        self.assertEqual(len(ids), len(set(ids)))
        for r in rs:
            self.assertEqual(len(r), 4, r)
            self.assertIn(r["kind"], ("listen", "tx", "prereq"), r)
            self.assertNotRegex(r["gap"], r"\bVERIFIED\b|\bPASS\b", r["id"])

    def test_every_documented_requirement_is_traced(self):
        documented = doc_ids("13_CAPACITY_MAX_INTEROP_REQUIREMENTS.md") | doc_ids("26_CAPACITY_MAX_MODES_AND_INTEROP.md")
        self.assertGreater(len(documented), 25)
        self.assertEqual(documented, {r["id"] for r in rows()})

    def test_listen_requirements_have_scenarios_or_a_reason(self):
        names = set(scenarios())
        for r in rows():
            if r["scenarios"] == "-":
                self.assertNotEqual(r["gap"], "-", r["id"])
                continue
            self.assertEqual(r["kind"], "listen", r["id"])
            for s in r["scenarios"].split(","):
                self.assertIn(s, names, (r["id"], s))

    def test_every_scenario_covers_a_requirement(self):
        used = {s for r in rows() if r["scenarios"] != "-" for s in r["scenarios"].split(",")}
        self.assertEqual(set(scenarios()) - used, set())


if __name__ == "__main__":
    unittest.main()
