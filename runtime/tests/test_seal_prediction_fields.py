"""0.18.6: seal and revise run the prediction field check that `check` runs, so a prediction `check` would refuse is
refused before any code is written, not after its measurement (a second project's report: a prediction with an
extra field sealed, and its round stopped at the measured check).
Uses test_seal's setup; only the tests defined here run from this file.
"""

import json
import unittest

import test_seal as ts


class PredictionFieldsAtSeal(ts.SealTest):
    def sealed(self):
        return [e for e in self.events() if e.get("kind") in ("sealed", "revised")]

    def test_a_prediction_with_an_unknown_field_is_not_sealed(self):
        self.write({f"{ts.REC}/moves.prediction.json": dict(ts.PRED, outsideMeasure=["x"])})
        p = self.seal("first", "moves.prediction.json")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("unknown field(s) ['outsideMeasure']", p.stderr)
        self.assertIn("fix the prediction and seal it again", p.stderr)
        self.assertEqual(self.sealed(), [])

    def test_a_move_check_refuses_too(self):
        self.write({f"{ts.REC}/moves.prediction.json": {"moves": [{"what": "out:v", "to": 2, "delta": 1}]}})
        p = self.seal("first", "moves.prediction.json")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("gives ['to', 'delta']; give one of to/delta/range", p.stderr)
        self.assertEqual(self.sealed(), [])

    def test_a_prediction_that_is_not_one_object_or_not_json_is_not_sealed(self):
        for text, said in (("[1, 2]", "must be one object"), ("{not json", "is not valid JSON")):
            with self.subTest(text=text):
                self.write({f"{ts.REC}/moves.prediction.json": text})
                p = self.seal("first", "moves.prediction.json")
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn(said, p.stderr)
        (self.repo / ts.REC / "moves.prediction.json").write_bytes(b'{"moves": [], "about": "\xff"}')
        p = self.seal("first", "moves.prediction.json")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("is not UTF-8 text", p.stderr)
        self.assertEqual(self.sealed(), [])

    def test_a_revise_to_a_bad_prediction_is_refused_and_the_good_seal_stands(self):
        self.assertEqual(self.seal("first", "moves.prediction.json").returncode, 0)
        self.write({f"{ts.REC}/moves.prediction.json": {"moves": [{"what": "out:v", "range": [2, 3]}],
                                                        "outsideMeasure": True}})
        self.decide("d20261101-bbbbb1", approves="revise", choice="revise", options=("keep", "revise"))
        p = self.revise("d20261101-bbbbb1")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("unknown field(s) ['outsideMeasure']", p.stderr)
        self.assertIn("fix the prediction and revise it again", p.stderr)
        self.assertEqual([e["kind"] for e in self.sealed()], ["sealed"])

    def test_a_good_prediction_still_seals_and_a_baseline_is_not_read_as_one(self):
        self.write({f"{ts.REC}/moves.baseline.json": {"outsideMeasure": 1, "out:v": 1}})
        self.assertEqual(self.seal("first", "moves.prediction.json").returncode, 0)
        self.assertEqual(self.seal("first", "moves.baseline.json").returncode, 0)
        self.assertEqual([e["fileKind"] for e in self.sealed()], ["prediction", "baseline"])

    def test_the_refusal_is_an_input_refusal_event(self):
        self.write({f"{ts.REC}/moves.prediction.json": json.dumps(dict(ts.PRED, extra=1))})
        self.assertEqual(self.seal("first", "moves.prediction.json").returncode, 2)
        gates = [e.get("gate") for e in self.events() if e.get("kind") == "gate-refused"]
        self.assertIn("predict-gate:input", gates)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the setup's class would bring every test_seal test again."""
    names = [n for n in PredictionFieldsAtSeal.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(PredictionFieldsAtSeal(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
