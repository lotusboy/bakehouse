"""Work order BK19 (in BK23): the stop hook checks a records-mode record's gate paths in the code checkout; when
that checkout is not on the work order's branch (its item's `branch:` line, locator.work_order_branch), it reads them
at the branch tip through git, so a test file present only on an unmerged work order's branch is not "not a path in
the repository". A path present nowhere is still flagged; a checkout on the branch reads its own working tree, as
before. Standard library only."""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_gate_events as tge  # noqa: E402

NOT_A_GATE = "is neither a gate id from the binding's gate list"
ONLY_ON_BRANCH = "tests/test_only_on_branch.py"


class StopHookBranchPaths(tge.Scratch):
    hook = tge.TestRefusalsWriteOneEvent.hook
    home = tge.TestRefusalsWriteOneEvent.home
    pre = tge.TestRefusalsWriteOneEvent.pre
    sent = tge.TestRefusalsWriteOneEvent.sent
    stop = tge.TestRefusalsWriteOneEvent.stop
    verdict = tge.TestRefusalsWriteOneEvent.verdict

    def setUp(self):
        super().setUp()
        self.binding.pop("reviews")  # records mode: run folders are runs/ in the records worktree
        self.binding["gates"] = {"unit": ".team/gates.json#gates"}
        (self.work / ".team" / "binding.json").write_text(json.dumps(self.binding))
        (self.work / ".team" / "gates.json").write_text(json.dumps({"gates": [{"id": "unit"}]}))
        (self.work / "docs").mkdir()
        (self.work / "docs" / "TRACKER.md").write_text("## T1: a fix\n\nid: T1\nbranch: fix/T1-x\n")
        self.git("add", ".team", "docs")
        self.git("commit", "-q", "-m", "bind")
        self.branch = self.root / "wt"
        self.git("worktree", "add", "-q", "-b", "fix/T1-x", str(self.branch))
        (self.branch / "tests").mkdir()
        (self.branch / ONLY_ON_BRANCH).write_text("import unittest\n")
        self.git("add", "tests", repo=self.branch)
        self.git("commit", "-q", "-m", "T1: a new test", repo=self.branch)

    def review(self, cwd, gate):
        rv = self.records / "runs" / "2026-12-08-T1-step1-review"
        shutil.rmtree(rv, ignore_errors=True)
        sent = self.sent("role:reviewer", f"Review T1.\nRecord folder: {rv}/\nStop line: 90,000\n")
        (rv / "review").mkdir(parents=True)
        (rv / "review" / "findings.md").write_text("F1\n")
        (rv / "review" / "mutations.json").write_text(json.dumps(
            [{"id": "m1", "mutation": "x", "site": "a.py:1", "gate": gate, "verdict": "killed"}]))
        (rv / "contract.md").write_text("c\n")
        p = self.hook(self.stop("reviewer", sent, "r", cwd=str(cwd)))
        return self.verdict(p), p.stdout

    def test_a_gate_path_present_only_on_the_items_branch_is_not_flagged(self):
        v, out = self.review(self.work, ONLY_ON_BRANCH)
        self.assertNotIn(NOT_A_GATE, out)
        self.assertNotEqual(v, "block", out)

    def test_a_gate_path_present_nowhere_is_still_flagged(self):
        v, out = self.review(self.work, "tests/test_nowhere.py")
        self.assertEqual(v, "block", out)
        self.assertIn(NOT_A_GATE, out)

    def test_a_checkout_on_the_items_branch_reads_its_own_tree_as_today(self):
        """On the branch the working tree is read: a file on its disk, not committed, counts; one only at the
        branch tip and gone from the disk does not."""
        (self.branch / "tests" / "test_on_disk.py").write_text("import unittest\n")
        v, out = self.review(self.branch, "tests/test_on_disk.py")
        self.assertNotIn(NOT_A_GATE, out)
        (self.branch / ONLY_ON_BRANCH).unlink()
        v, out = self.review(self.branch, ONLY_ON_BRANCH)
        self.assertEqual(v, "block", out)
        self.assertIn(NOT_A_GATE, out)


if __name__ == "__main__":
    unittest.main()
