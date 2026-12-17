"""0.18.11, from the first project's A1528: close finds a work order's record folder only by the binding's
reviewName with {n} as 1 (predict-gate.py record_folders), but the engineer's stop check reads the brief's
`Record folder:` line. A change engineer's brief that named 2026-11-28-A1528-wo2-review passed dispatch and stop;
close then found no folder, and its override close hashed no file. A change engineer's dispatch whose
`Record folder:` does not match reviewName for its `Work order <id>:` is now refused (gate dispatch:record-name),
naming the folder close looks for. Uses test_gate_events' scratch project and hook helpers; only the tests
defined here run from this file.
"""

import unittest

import test_gate_events as ge

GATE = "dispatch:record-name"


class Checks:
    def engineer(self, folder, wo="T7"):
        return self.hook(self.pre("role:change:engineer", f"Work order {wo}: x\nRecord folder: {folder}/\nStop line: 90,000\n"))

    def gates(self):
        return [e["gate"] for e in self.refusals()]

    def test_a_folder_close_cannot_find_is_refused_naming_the_one_it_looks_for(self):
        for name in ("2026-11-28-T7-wo2-review", "2026-11-28-T7-step2-review", "2026-11-28-T8-step1-review",
                     "T7-step1-review", "2026-11-28-T7-step1-review-b"):
            with self.subTest(name=name):
                p = self.engineer(self.runs / name)
                self.assertEqual(self.verdict(p), "deny", p.stdout + p.stderr)
                self.assertIn(name, p.stdout)
                self.assertIn(f"{self.under}/*-T7-step1-review", p.stdout)
                self.assertEqual(self.gates()[-1], GATE)

    def test_the_reviewname_folder_passes(self):
        p = self.engineer(self.runs / "2026-11-28-T7-step1-review")
        self.assertNotEqual(self.verdict(p), "deny", p.stdout + p.stderr)
        self.assertNotIn(GATE, self.gates())

    def test_a_reviewer_brief_is_not_checked(self):
        p = self.hook(self.pre("role:reviewer", f"Review T7.\nRecord folder: {self.runs / '2026-11-28-T7-wo2-review'}/\nStop line: 90,000\n"))
        self.assertNotIn(GATE, self.gates())


class TreeMode(Checks, ge.TestRefusalsWriteOneEvent):
    def setUp(self):
        super().setUp()
        self.runs, self.under = self.work / "runs", "runs"


class RecordsMode(Checks, ge.TestRecordsModeStopEvents):
    def setUp(self):
        super().setUp()
        self.runs, self.under = self.records / "runs", "runs"


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' modules hold the other hook tests."""
    names = sorted(n for n in Checks.__dict__ if n.startswith("test_"))
    return unittest.TestSuite([TreeMode(n) for n in names] + [RecordsMode(n) for n in names])


if __name__ == "__main__":
    unittest.main()
