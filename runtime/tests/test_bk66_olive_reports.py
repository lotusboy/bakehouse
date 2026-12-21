"""BK66: three reports from the first project. (73, the owner's ruling A2) the reviewer's stop check holds a run only
to the files it wrote; an earlier round's files are read as context only. Built on the 2026-12-18-BK56 case: round 1's
M3 and M8 read "test-added: a27d42f (...)", a form the check refuses, and a fix-round reviewer that wrote only good
fix-round files was sent back for them. Standard library only; scratch folders in a temporary folder.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bk66_pins import D, ROW, STEP, first_round  # noqa: E402

ROUND1 = {f"{STEP}/contract.md": "c", f"{D}/findings.md": "F1 F2",
          f"{D}/mutations.json": [ROW, dict(ROW, id="M3", verdict="survived",
                                            disposition="test-added: a27d42f (re-run as R1 at ea93e5e: killed)")]}
FIX1 = {f"{STEP}/contract-fix1.md": "c", f"{D}/findings-fix1.md": "G1",
        f"{D}/mutations-fix1.json": [dict(ROW, id="R1")]}


class EarlierRoundIsContext(unittest.TestCase):
    def test_a_fix_round_that_wrote_good_files_stops_clean_beside_a_bad_round_1(self):
        self.assertEqual(first_round(FIX1, old=ROUND1), [])

    def test_a_fix_round_is_still_held_to_its_own_files(self):
        bad = {**FIX1, f"{D}/mutations-fix1.json": [dict(ROW, id="R1", verdict="survived")]}
        self.assertEqual(first_round(bad, old=ROUND1),
                         [f"{D}: mutations-fix1.json: R1 survived and has no disposition"])
        self.assertEqual(first_round({k: v for k, v in FIX1.items() if "mutations" not in k}, old=ROUND1),
                         [f"{D}: no file matches mutations-fix1.json"])

    def test_an_earlier_file_this_run_rewrites_is_checked_whole(self):
        old = {k: v for k, v in ROUND1.items() if not k.endswith("mutations.json")}
        out = first_round({**FIX1, f"{D}/mutations.json": ROUND1[f"{D}/mutations.json"]}, old=old)
        self.assertEqual(len(out), 1)
        self.assertIn(f"{D}: mutations.json: M3's disposition is neither", out[0])


if __name__ == "__main__":
    unittest.main()
