"""BK39 (5): under a running mode with predictions off (runtime/run_mode.py, the owner's answered decision), agent-roles
adds no prediction rule to a change engineer's dispatch and blocks no stop for a missing prediction. With predictions
on, or a mode not in force, both stand as in 0.18.54 (test_team_roles keeps the no-mode cases).
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_team_roles as tr  # noqa: E402

DID = "d20261210-aaaaaa"
MARKER = "[bakehouse:prediction-record]"


class PredictionsOff(tr.TestPredictionStop):
    def mode(self, mode="fast", answered=True):
        """The running mode written as `bakehouse mode set` writes it, and its decision in the ledger."""
        (self.records / "modes").mkdir(parents=True, exist_ok=True)
        (self.records / "modes" / "current.json").write_text(
            json.dumps({"mode": mode, "by": "owner", "decision": DID, "why": "", "ts": "2026-12-10T18:17:33Z"}))
        if answered:
            f = self.records / "decisions" / "ledger.jsonl"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"kind": "ask", "id": DID, "ts": "2026-12-10T18:13:00+00:00",
                                    "options": [f"{mode} mode", "b"], "approves": f"{mode} mode"})
                         + "\n" + json.dumps({"kind": "answer", "id": DID, "ts": "2026-12-10T18:17:00+00:00",
                                              "choice": f"{mode} mode", "agreed": True}) + "\n")

    def sent(self, st="role:change:engineer"):
        out = self.dispatch_brief(st)
        return out["hookSpecificOutput"]["updatedInput"]["prompt"] if out else self.BRIEF

    def stop_events(self):
        lines = self.ledger.read_text().splitlines() if self.ledger.exists() else []
        return [e for e in map(json.loads, lines) if str(e.get("gate", "")).startswith("stop:")]

    def test_fast_adds_no_prediction_rule_to_the_dispatch(self):
        self.mode("fast")
        for st in ("role:change:engineer", "engineer"):
            with self.subTest(dispatch=st):
                prompt = self.sent(st)
                self.assertNotIn(MARKER, prompt)
                self.assertNotIn("moves.prediction", prompt)
                self.assertNotIn("predict-gate.sh seal", prompt)
        self.assertIn(f"predictions off by the running mode fast (decision {DID})", self.log())

    def test_fast_blocks_no_stop_for_a_missing_prediction(self):
        self.mode("fast")
        for prompt in (self.sent(), self.BRIEF):
            with self.subTest(prompt=prompt[-30:]):
                self.assertEqual(self.engineer_stop(prompt, files={"result.md": "built"}), "")
        self.assertEqual(self.stop_events(), [])

    def test_normal_keeps_the_rule_and_the_block(self):
        self.mode("normal")
        prompt = self.sent()
        self.assertEqual(prompt.splitlines()[-1], MARKER)
        self.assertIn('"decision": "block"', self.engineer_stop(prompt, files={"prediction.md": "prose"}))

    def test_a_fast_mode_not_in_force_keeps_the_rule_and_the_block(self):
        self.mode("fast", answered=False)
        prompt = self.sent()
        self.assertEqual(prompt.splitlines()[-1], MARKER)
        self.assertIn('"decision": "block"', self.engineer_stop(prompt, files={"prediction.md": "prose"}))
        self.assertIn("not in the decision ledger", self.log())


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's inherited ones run in test_team_roles."""
    return unittest.TestSuite(PredictionsOff(n) for n in sorted(vars(PredictionsOff)) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
