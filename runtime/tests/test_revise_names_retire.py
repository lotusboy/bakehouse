"""0.18.28: revise of a baseline or measured file still refuses, and its line now names the route that replaces a
sealed file of that kind: move it to history/, retire it there with a decision, then seal the new file. Before,
the line said only that revise follows a prediction, and a first-project PM found the route alone (3 Dec note 2).
Uses test_seal's fixture; only the tests defined here run from this file.
"""

import unittest

import test_seal as ts


class ReviseNamesRetire(ts.SealTest):
    def test_a_baseline_or_measured_revise_names_retire_then_seal(self):
        for name, kind in (("moves.baseline.json", "baseline"), ("moves.measured.json", "measured")):
            with self.subTest(kind=kind):
                if not (self.repo / ts.REC / name).exists():
                    self.write({f"{ts.REC}/{name}": {"out:v": 1}})
                p = self.gate("revise", "W-1", "first", self.f(name), "--decision", "d20261204-aaaaa1")
                self.assertEqual(p.returncode, 2, p.stderr)
                self.assertNotIn("Traceback", p.stderr)
                self.assertIn(f"{ts.REC}/{name} is a {kind} file: revise follows a prediction", p.stderr)
                hist = f"{ts.REC}/history/{name}"
                self.assertIn(f"move it to {hist}", p.stderr)
                self.assertIn(f"predict-gate.sh retire W-1 first {hist} --decision <id>", p.stderr)
                self.assertIn(f"predict-gate.sh seal W-1 first {ts.REC}/{name}", p.stderr)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other seal tests."""
    names = [n for n in ReviseNamesRetire.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(ReviseNamesRetire(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
