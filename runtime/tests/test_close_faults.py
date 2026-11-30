"""0.18.4: two faults of `predict-gate.py close`, in records mode.
1. Rule 9 (evidence of another work order) no longer refuses a no-move round whose measured file is its own
   baseline, byte for byte, when that equals the last measurement of the work order before it; nor its
   prediction, when an earlier no-move work order's prediction has the same bytes.
2. An overridden close hashes the files of each round it read, marked overridden, so `--merged` can confirm it.
Standard library only; every test builds scratch repositories in a temporary folder.
python3 -m unittest test_close_faults.py
"""

import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_run_folders as rf  # noqa: E402

NO_MOVES = {"noMoves": True, "mustNotMove": ["out:v", "out:w"]}


class Faults(rf.Project):
    def folder(self, wo):
        return f"runs/2026-11-10-{wo}-step1-review"

    def wcommit(self, wo, msg, files):
        """A commit in the records worktree; files are paths in the work order's run folder."""
        self._commit(self.records, msg, {f"{self.folder(wo)}/{n}": d for n, d in files.items()})

    def unsealed(self, wo, pred, base, meas, code=None):
        self.wcommit(wo, f"{wo}: prediction", {"moves.prediction.json": pred, "moves.baseline.json": base})
        if code:
            self.commit(f"{wo}: the change", code)
        self.wcommit(wo, f"{wo}: measurement", {"moves.measured.json": meas})

    def override(self, out):
        ids = re.findall(r"^  - (R-[0-9a-f]{6}):", out, re.M)
        self.assertTrue(ids, out)
        return dict(self.env, PREDICT_GATE_CLOSE_OVERRIDE="the owner accepts it | covers: " + ",".join(ids))

    def merged(self):
        return self.gate("close", "W-1", "--merged")


class NoMoveRound(Faults):
    def test_a_no_move_round_measuring_the_previous_work_orders_bytes_closes(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        rc, out = self.gate("close", "W-8")
        self.assertEqual(rc, 0, out)
        self.unsealed("W-9", NO_MOVES, rf.PASS_M, rf.PASS_M)
        rc, out = self.gate("close", "W-9")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("evidence of another work order", out)

    def test_a_second_no_move_work_order_with_the_same_prediction_bytes_closes(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        self.assertEqual(self.gate("close", "W-8")[0], 0)
        self.unsealed("W-9", NO_MOVES, rf.PASS_M, rf.PASS_M)
        self.assertEqual(self.gate("close", "W-9")[0], 0)
        self.unsealed("W-10", NO_MOVES, rf.PASS_M, rf.PASS_M)
        rc, out = self.gate("close", "W-10")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("evidence of another work order", out)

    def test_a_no_move_round_whose_measurement_is_not_its_own_baseline_is_still_refused(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        self.assertEqual(self.gate("close", "W-8")[0], 0)
        # the same values as W-8's measurement, in other bytes: the check passes, rule 9 still applies
        self.unsealed("W-9", NO_MOVES, {"out:w": 5, "out:v": 2}, rf.PASS_M)
        rc, out = self.gate("close", "W-9")
        self.assertEqual(rc, 1, out)
        self.assertIn("evidence of another work order", out)
        self.assertIn("moves.measured.json (sha256 already recorded by the close of W-8)", out)

    def test_a_moving_round_with_another_work_orders_prediction_is_still_refused(self):
        self.unsealed("W-8", rf.GOOD_P, rf.BASE_M, rf.PASS_M, {"src/app.py": "v = 2\n"})
        self.assertEqual(self.gate("close", "W-8")[0], 0)
        self.unsealed("W-9", rf.GOOD_P, rf.BASE_M, {"out:w": 5, "out:v": 2}, {"src/app.py": "v = 3\n"})
        rc, out = self.gate("close", "W-9")
        self.assertEqual(rc, 1, out)
        self.assertIn("moves.prediction.json (sha256 already recorded by the close of W-8)", out)


class OverriddenClose(Faults):
    def test_an_overridden_close_is_confirmed_by_merged(self):
        self.unsealed_flow(rf.FAIL_M)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        rc, out = self.gate("close", "W-1", env=self.override(out))
        self.assertEqual(rc, 0, out)
        self.assertIn("Pairs passed: 0", out)
        closed = [e for e in self.events() if e["kind"] == "work-order-closed"][-1]
        self.assertIn(f"overridden runs/{rf.REC}/moves.prediction.json sha256:", closed["note"])
        rc, out = self.merged()
        self.assertEqual(rc, 0, out)

    def test_merged_after_an_overridden_close_names_a_changed_file(self):
        self.unsealed_flow(rf.FAIL_M)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(self.gate("close", "W-1", env=self.override(out))[0], 0)
        self.rcommit("W-1: edit", {"moves.baseline.json": {"out:v": 1, "out:w": 6}})
        rc, out = self.merged()
        self.assertEqual(rc, 1, out)
        self.assertIn(f"runs/{rf.REC}/moves.baseline.json: sha256", out)


if __name__ == "__main__":
    unittest.main()
