"""0.18.8, from the first project: seal-code refused a commit of tests only ("nothing under the code roots is
staged"), and the engineer sealed two comment lines first to get past it. A commit that changes nothing under the
code roots needs no seal: it is a plain git commit, before or after the round's sealed code commit, and close
accepts it. seal-code's refusal now says so.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_folders as rf  # noqa: E402


class TestsOnlyCommit(rf.Project):
    def flow(self, tests_before=False, tests_after=False):
        """sealed_flow, with a plain commit of tests only before and/or after the sealed code commit."""
        self.write(self.rec(), {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})
        self.commit_named("W-1: prediction", ("moves.prediction.json", "moves.baseline.json"))
        for n in ("moves.prediction.json", "moves.baseline.json"):
            rc, out = self.seal("first", n)
            self.assertEqual(rc, 0, out)
        base = self.git(self.repo, "rev-parse", "HEAD")
        if tests_before:
            self.commit("W-1: tests first", {"tests/test_app.py": "def test_v(): pass\n"})
        rc, out = self.seal_code("W-1: the change", {"src/app.py": "v = 2\n"})
        self.assertEqual(rc, 0, out)
        if tests_after:
            self.commit("W-1: tests after", {"tests/test_more.py": "def test_w(): pass\n"})
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.write(self.rec(), {"moves.measured.json": rf.PASS_M,
                                "measure-report.json": {"base": {"sha": base}, "head": {"sha": head}}})
        rc, out = self.seal("first", "moves.measured.json")
        self.assertEqual(rc, 0, out)
        self.commit_named("W-1: measurement", ("moves.measured.json", "measure-report.json"))

    def test_seal_code_refuses_tests_only_and_says_to_commit_them_plainly(self):
        before = self.git(self.repo, "rev-parse", "HEAD")
        rc, out = self.seal_code("W-1: tests", {"tests/test_app.py": "def test_v(): pass\n"})
        self.assertEqual(rc, 2, out)
        self.assertIn("nothing under the code roots", out)
        self.assertIn("plain git commit", out)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), before)

    def test_tests_committed_plainly_before_the_sealed_code_close(self):
        self.flow(tests_before=True)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)

    def test_tests_committed_plainly_after_the_sealed_code_close(self):
        self.flow(tests_after=True)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
