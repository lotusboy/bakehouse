"""0.18.26: a wave closed before its spend record lands. Closing a wave with no records says so, and a record saved
on a closed wave says the wave is closed and that the row still counts in its total (a first-project report: a wave
closed at "spent 0 of 150,000" before its agent's record of 152,480 was saved). Both are notes: nothing is refused,
and status already counts a late record in its wave.
Uses test_spend_and_save_report's fixture; only the tests defined here run from this file.
"""

import json
import unittest

import test_spend_and_save_report as sr

EMPTY = "note: wave w1 has no spend records yet"
LATE = "note: wave w1 closed at "


class LateRecord(sr.Spend):
    def setUp(self):
        super().setUp()
        self.run_("wave", "open", "w1", "--ceiling", "1000")

    def test_closing_a_wave_with_no_records_says_so_and_still_closes(self):
        p = self.run_("wave", "close", "w1")
        self.assertIn("spent 0 of 1,000", p.stdout)
        self.assertIn(EMPTY, p.stdout)
        self.assertIn("record it with --wave w1", p.stdout)
        self.assertNotEqual(self.run_("wave", "close", "w1", ok=False).returncode, 0)  # closed, as before

    def test_closing_a_wave_with_a_record_adds_no_note(self):
        self.rec("e1", 100)
        p = self.run_("wave", "close", "w1")
        self.assertIn("spent 100 of 1,000", p.stdout)
        self.assertNotIn(EMPTY, p.stdout)

    def test_a_record_on_a_closed_wave_says_it_counts_and_status_counts_it(self):
        self.run_("wave", "close", "w1")
        p = self.rec("e1", 1500, "--wave", "w1")
        self.assertIn(LATE, p.stdout)
        self.assertIn("this row counts in its total, now 1,500 of 1,000", p.stdout)
        w = json.loads(self.run_("status", "--all", "--json").stdout)["waves"][0]
        self.assertEqual((w["wave"], w["spent"], w["open"]), ("w1", 1500, False))

    def test_a_record_on_an_open_wave_adds_no_note(self):
        p = self.rec("e1", 100, "--wave", "w1")
        self.assertNotIn(LATE, p.stdout)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    names = [n for n in LateRecord.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(LateRecord(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
