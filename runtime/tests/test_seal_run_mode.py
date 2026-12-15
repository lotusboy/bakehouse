"""BK40: under a running mode in force with predictions off, `predict-gate.py seal` and `seal-code` refuse, naming the
mode and its decision; each writes one gate-refused event (predict-gate:seal-mode-off) and nothing else (no sealed
event, no commit). With predictions on, or a mode not in force, both
behave as in 0.18.55.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_run_folders as rf  # noqa: E402
from test_run_mode import DID, ModeProject  # noqa: E402

OFF = f"predictions are off by the running mode fast (decision {DID})"


class SealUnderMode(ModeProject):
    def prediction(self):
        self.rcommit("W-1: prediction", {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})

    def sealed(self):
        return [e for e in self.events() if e.get("kind") == "sealed"]

    def only_the_refusal_since(self, before):
        new = self.events()[len(before):]
        self.assertEqual([(e.get("kind"), e.get("gate")) for e in new], [("gate-refused", "predict-gate:seal-mode-off")])

    def test_under_predictions_off_seal_refuses_and_writes_nothing(self):
        self.set_mode("fast")
        self.prediction()
        before = self.events()
        rc, out = self.seal("first", "moves.prediction.json")
        self.assertEqual(rc, 1, out)
        self.assertIn(OFF, out)
        self.only_the_refusal_since(before)

    def test_under_predictions_off_seal_code_refuses_and_commits_nothing(self):
        self.set_mode("fast")
        head = self.git(self.repo, "rev-parse", "HEAD")
        before = self.events()
        rc, out = self.seal_code("W-1: the change", {"src/app.py": "v = 2\n"})
        self.assertEqual(rc, 1, out)
        self.assertIn(OFF, out)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        for way in ("bakehouse mode set", "predict-gate.sh retire"):  # review F3: the ways out of a sealed work order
            self.assertIn(way, out)
        self.only_the_refusal_since(before)

    def test_with_predictions_on_seal_and_seal_code_work_as_before(self):
        self.set_mode("normal")
        self.sealed_flow()
        self.assertEqual(len(self.sealed()), 4)

    def test_a_mode_not_in_force_lowers_nothing(self):
        self.modes_dir().mkdir()
        (self.modes_dir() / "current.json").write_text(json.dumps({"mode": "fast", "by": "owner", "decision": DID}))
        self.sealed_flow()
        self.assertEqual(len(self.sealed()), 4)


if __name__ == "__main__":
    unittest.main()
