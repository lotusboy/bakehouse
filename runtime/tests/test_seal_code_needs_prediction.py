"""0.18.25: seal-code refuses a round with no live sealed prediction of that round, before its git commit.
Before, `seal-code <work-order> build` committed and sealed round `build` while the prediction, baseline and measured
files were round `first`, so close later found no round-`first` code seal (a first-project report, 4 Dec).
The refusal names the rounds that have a sealed prediction, and nothing is committed: the staged code stays staged.
Uses test_seal's fixture; only the tests defined here run from this file.
"""

import unittest

import test_seal as ts


class SealCodeNeedsPrediction(ts.SealTest):
    def staged(self):
        self.code_roots()
        self.write({"src/a.py": "a = 1\n"})
        self.git("add", "src/a.py")
        return self.git("rev-parse", "HEAD")

    def assertRefusedUncommitted(self, p, before):
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("nothing is committed", p.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertIn("src/a.py", self.git("diff", "--cached", "--name-only").splitlines())
        self.assertFalse([e for e in self.events() if e.get("fileKind") == "code"])

    def test_no_sealed_prediction_at_all_is_refused(self):
        before = self.staged()
        p = self.seal_code("-q", "-m", "W-1: the change")
        self.assertRefusedUncommitted(p, before)
        self.assertIn("no sealed prediction of W-1 round first", p.stderr)
        self.assertIn("no round of W-1 has a sealed prediction yet", p.stderr)

    def test_a_round_other_than_the_predictions_is_refused_naming_the_round_that_has_one(self):
        before = self.staged()
        self.assertEqual(self.seal("first", "moves.prediction.json").returncode, 0)
        p = self.seal_code("-q", "-m", "W-1: the change", rnd="build")
        self.assertRefusedUncommitted(p, before)
        self.assertIn("no sealed prediction of W-1 round build", p.stderr)
        self.assertIn("rounds with one: first", p.stderr)

    def test_the_predictions_round_is_sealed(self):
        self.staged()
        self.assertEqual(self.seal("first", "moves.prediction.json").returncode, 0)
        p = self.seal_code("-q", "-m", "W-1: the change")
        self.assertEqual(p.returncode, 0, p.stderr)
        ev = self.events()[-1]
        self.assertEqual((ev["kind"], ev["fileKind"], ev["round"]), ("sealed", "code", "first"))

    def test_a_retired_prediction_does_not_count(self):
        before = self.staged()
        self.assertEqual(self.seal("first", "moves.prediction.json").returncode, 0)
        (self.repo / ts.REC / "history").mkdir(exist_ok=True)
        self.git("mv", f"{ts.REC}/moves.prediction.json", f"{ts.REC}/history/moves.prediction.json")
        self.decide("d20261101-ccccc1", approves="retire", choice="retire", options=("keep", "retire"))
        p = self.gate("retire", "W-1", "first", self.f("history/moves.prediction.json"),
                      "--decision", "d20261101-ccccc1")
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.seal_code("-q", "-m", "W-1: the change")
        self.assertRefusedUncommitted(p, before)
        self.assertIn("no round of W-1 has a sealed prediction yet", p.stderr)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other seal tests."""
    names = [n for n in SealCodeNeedsPrediction.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(SealCodeNeedsPrediction(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
