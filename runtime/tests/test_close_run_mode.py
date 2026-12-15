"""BK39 (3), (4): `predict-gate.py close` under a running mode with predictions off. A record with no prediction closes
without the owner's override; the work-order-closed event records the skip, naming the mode and its decision, and
hashes the record's top-level files, so `close --merged` has something to compare. With no mode set, with predictions
on, or with a mode not in force, every refusal stands as in 0.18.54.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import run_mode  # noqa: E402
import test_run_folders as rf  # noqa: E402
from test_run_mode import DID, ModeProject  # noqa: E402

NO_PRED = "no moves.prediction*.json. A prose prediction is not checked by a machine."


class CloseUnderMode(ModeProject):
    def fast_record(self):
        """W-1's change, and a record with no prediction: a result and a brief."""
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.rcommit("W-1: record", {"result.md": "built\n", "brief.md": "the brief\n"})

    def closed(self):
        return [e for e in self.events() if e["kind"] == "work-order-closed"]

    def test_under_predictions_off_close_passes_and_records_the_skip(self):
        self.set_mode("fast")
        self.fast_record()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertNotIn(NO_PRED, out)
        self.assertIn("Pairs passed: 0", out)
        (ev,) = self.closed()
        self.assertTrue(ev["note"].startswith(f"{run_mode.SKIP} fast (decision {DID})"), ev["note"])
        for n in ("result.md", "brief.md"):
            self.assertRegex(ev["note"], rf"runs/{rf.REC}/{re.escape(n)} sha256:[0-9a-f]{{64}}")
        self.assertFalse([e for e in self.events() if e["kind"] == "gate-refused"])

    def test_merged_passes_that_record_and_refuses_a_changed_file(self):
        self.set_mode("fast")
        self.fast_record()
        self.assertEqual(self.gate("close", "W-1")[0], 0)
        rc, out = self.gate("close", "W-1", "--merged")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("hashes no file", out)
        self.rcommit("W-1: edited after the close", {"result.md": "built, then edited\n"})
        rc, out = self.gate("close", "W-1", "--merged")
        self.assertEqual(rc, 1, out)
        self.assertIn(f"runs/{rf.REC}/result.md: sha256", out)
        ids = re.findall(r"^  - (R-[0-9a-f]{6}):", out, re.M)
        env = dict(self.env, PREDICT_GATE_CLOSE_OVERRIDE="x | covers: " + ",".join(ids))
        self.assertEqual(self.gate("close", "W-1", "--merged", env=env)[0], 1)  # still no override for a hash

    def test_under_predictions_off_a_file_name_with_a_space_is_refused_at_close(self):  # BK39 review F2
        self.set_mode("fast")
        self.fast_record()
        self.rcommit("W-1: notes", {"review notes.md": "notes\n"})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn("review notes.md: a space in a record file's name", out)
        self.assertEqual(self.closed(), [])

    def test_with_no_mode_set_the_refusal_stands(self):
        self.fast_record()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn(NO_PRED, out)
        self.assertNotIn("running mode", out)
        self.assertEqual(self.closed(), [])

    def test_with_predictions_on_the_refusal_stands(self):
        self.set_mode("normal")
        self.fast_record()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn(NO_PRED, out)
        self.assertNotIn("running mode", out)

    def test_a_mode_not_in_force_keeps_the_refusal_and_says_why(self):
        self.modes_dir().mkdir()
        (self.modes_dir() / "current.json").write_text(json.dumps({"mode": "fast", "by": "owner", "decision": DID}))
        self.fast_record()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn(NO_PRED, out)
        self.assertIn(f"running mode not in force: decision {DID} is not in the decision ledger", out)

    def test_under_predictions_off_a_measured_file_with_no_prediction_still_refuses(self):
        self.set_mode("fast")
        self.fast_record()
        self.rcommit("W-1: a stray measurement", {"moves.measured.json": rf.PASS_M})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn("a measured file with no prediction of its round", out)
        self.assertNotIn(NO_PRED, out)

    def test_under_predictions_off_a_record_with_a_prediction_is_judged_as_before(self):
        self.set_mode("fast")
        self.unsealed_flow(rf.FAIL_M)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn("moves.prediction.json: check exit 1", out)
        self.unsealed_flow()
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        (ev,) = self.closed()
        self.assertNotIn(run_mode.SKIP, ev["note"])


if __name__ == "__main__":
    unittest.main()
