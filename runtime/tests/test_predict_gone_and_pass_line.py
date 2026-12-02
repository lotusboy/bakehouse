"""0.18.15 (first project's STATUS reply to message 10, notes a and b): a move may say its key is gone
("gone": true), and check's PASS line names the predicted moves that did not happen and that close
needs a reason for each. Standard library only: python3 -m unittest discover -s runtime/tests"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).resolve().parent.parent / "predict-gate.sh"
BASE = {"premium:a": 1000, "premium:b": 2000, "rules:fired": 120, "gaps:capture": 370}


class GoneAndPassLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, prediction, measured, baseline=BASE):
        (self.d / "moves.prediction.json").write_text(json.dumps(prediction))
        (self.d / "moves.baseline.json").write_text(json.dumps(baseline))
        (self.d / "moves.measured.json").write_text(json.dumps(measured))
        return subprocess.run([str(GATE), "check", "--prediction", str(self.d / "moves.prediction.json"),
                               "--measured", str(self.d / "moves.measured.json")],
                              capture_output=True, text=True)

    def without(self, *keys):
        return {k: v for k, v in BASE.items() if k not in keys}

    def test_a_gone_key_that_vanished_is_a_hit(self):
        p = self.check({"moves": [{"what": "rules:fired", "gone": True}]}, self.without("rules:fired"))
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("1. Predicted, and it happened: 1.", p.stdout)
        self.assertIn("rules:fired: 120 -> (absent). Predicted: -> (absent).", p.stdout)

    def test_a_gone_glob_judges_every_key_it_matches(self):
        p = self.check({"moves": [{"what": "premium:*", "gone": True}]}, self.without("premium:a", "premium:b"))
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("1. Predicted, and it happened: 2.", p.stdout)

    def test_a_gone_key_still_there_with_a_new_value_refuses(self):
        p = self.check({"moves": [{"what": "rules:fired", "gone": True}]}, {**BASE, "rules:fired": 121})
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("rules:fired: 120 -> 121. Predicted: -> (absent). Not met: it reached 121.", p.stdout)

    def test_a_gone_key_that_did_not_move_is_section_2(self):
        p = self.check({"moves": [{"what": "rules:fired", "gone": True}]}, BASE)
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("rules:fired: 120 -> 120. Predicted: -> (absent). Not met: it did not move.", p.stdout)

    def test_gone_must_be_true_and_alone(self):
        for move in ({"what": "rules:fired", "gone": False}, {"what": "rules:fired", "gone": "yes"},
                     {"what": "rules:fired", "gone": 1}, {"what": "rules:fired", "gone": True, "to": 1},
                     {"what": "rules:fired", "gone": True, "from": 120}):
            with self.subTest(move=move):
                p = self.check({"moves": [move]}, self.without("rules:fired"))
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)

    def test_the_baseline_fed_back_passes_but_the_pass_line_names_what_close_needs(self):
        p = self.check({"moves": [{"what": "rules:fired", "delta": 2}, {"what": "gaps:capture", "to": 371}]}, BASE)
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("Result: PASS. 2 predicted move(s) did not happen (section 2): close refuses until each "
                      "has a one-line reason in the round's moves.missed<R>.json.", p.stdout)
        self.assertNotIn("Every move was predicted", p.stdout)

    def test_control_the_pass_line_with_nothing_missed_is_unchanged(self):
        p = self.check({"moves": [{"what": "rules:fired", "to": 121}]}, {**BASE, "rules:fired": 121})
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("Result: PASS. Every move was predicted, and nothing in mustNotMove moved.", p.stdout)


if __name__ == "__main__":
    unittest.main()
