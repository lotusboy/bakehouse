"""Work order BK18 (in BK23): `predict-gate.sh seal` and `seal-code` refuse a code checkout that is not on the work
order's branch (its item's `branch:` line, locator.work_order_branch) and whose HEAD is not that branch's tip, with
one line naming both and the gate predict-gate:seal-off-branch; seal-code refuses before it runs git commit. On the
branch, or detached at its tip, a seal works as before; an item with no `branch:` line keeps the behaviour before
BK18. Standard library only."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gate_events import GIT  # noqa: E402

GATE = Path(__file__).resolve().parent.parent / "predict-gate.sh"


class SealOnBranch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("PREDICT_GATE", "OPS_", "SPEND_", "DECISION_", "BAKEHOUSE_",
                                         "CLAUDE_PROJECT_DIR"))}
        self.env.update(GIT, BAKEHOUSE_MACHINE_DIR=str(t / "machine"))
        self.main, self.wt, self.rec = t / "repo", t / "wt", t / "repo.team-records"
        self.git(t, "init", "-q", "-b", "main", str(self.main))
        (self.main / ".team").mkdir()
        (self.main / "src").mkdir()
        (self.main / ".team" / "binding.json").write_text(json.dumps(
            {"owned": True, "runs": "records", "tracker": {"file": "T.md", "id": "^W-[0-9]+$"},
             "records": {"codeRoots": ["src/"]}}))
        (self.main / "src" / "a").write_text("a\n")
        (self.main / "T.md").write_text("id: W-1\nbranch: fix/W-1-x\n")
        self.git(self.main, "add", "-A")
        self.git(self.main, "commit", "-qm", "base")
        self.git(self.main, "worktree", "add", "-q", "-b", "fix/W-1-x", str(self.wt))
        (self.wt / "src" / "a").write_text("b\n")
        self.git(self.wt, "commit", "-qam", "W-1: fix1 code")
        (self.main / "src" / "c").write_text("c\n")
        self.git(self.main, "add", "-A")
        self.git(self.main, "commit", "-qm", "main moves on")
        self.git(self.main, "worktree", "add", "-q", "--orphan", "-b", "bakehouse-records", str(self.rec))
        self.git(self.main, "config", "bakehouse.records", str(self.rec))
        folder = self.rec / "runs" / "2026-12-08-W-1-step1-review"
        folder.mkdir(parents=True)
        (self.rec / "ops").mkdir()
        self.pred = folder / "moves.prediction.json"
        self.pred.write_text(json.dumps({"moves": [{"what": "out:v", "from": 1, "to": 2}], "mustNotMove": ["out:w"]}))
        self.git(self.rec, "add", "-A")
        self.git(self.rec, "commit", "-qm", "rec")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, where, *args):
        return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, check=True,
                              env=dict(os.environ, **GIT)).stdout.strip()

    def gate(self, cwd, *args):
        return subprocess.run([str(GATE), *args], cwd=cwd, capture_output=True, text=True, env=self.env)

    def events(self, kind):
        ops = self.rec / "ops" / "events.jsonl"
        rows = [json.loads(x) for x in ops.read_text().splitlines()] if ops.exists() else []
        return [e for e in rows if e.get("kind") == kind]

    def head(self, where):
        return self.git(where, "rev-parse", "HEAD")

    def assert_refused(self, p):
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(f"is on main at {self.head(self.main)[:8]}, not on W-1's branch fix/W-1-x or at its tip",
                      p.stderr)
        self.assertEqual([e["gate"] for e in self.events("gate-refused")], ["predict-gate:seal-off-branch"])
        self.assertEqual(self.events("sealed"), [])

    def test_a_seal_off_the_items_branch_is_refused_with_its_gate_id_and_writes_no_seal(self):
        self.assert_refused(self.gate(self.main, "seal", "W-1", "first", str(self.pred)))

    def test_seal_code_off_the_items_branch_is_refused_before_git_commit(self):
        self.assertEqual(self.gate(self.wt, "seal", "W-1", "first", str(self.pred)).returncode, 0)
        sealed, before = self.events("sealed"), self.head(self.main)
        (self.main / "src" / "z").write_text("z\n")
        self.git(self.main, "add", "src/z")
        p = self.gate(self.main, "seal-code", "W-1", "first", "--", "-qm", "W-1: code")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("not on W-1's branch fix/W-1-x", p.stderr)
        self.assertEqual(self.head(self.main), before, "nothing is committed")
        self.assertEqual(self.events("sealed"), sealed, "no code seal")
        self.assertEqual([e["gate"] for e in self.events("gate-refused")], ["predict-gate:seal-off-branch"])

    def test_a_seal_on_the_items_branch_works_as_today(self):
        p = self.gate(self.wt, "seal", "W-1", "first", str(self.pred))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.sealed_at(self.wt)

    def sealed_at(self, where):
        commits = [e["commit"] for e in self.events("sealed")]
        self.assertEqual(len(commits), 1)
        self.assertTrue(self.head(where).startswith(commits[0]), (commits, self.head(where)))

    def test_an_item_with_no_branch_line_keeps_todays_behaviour(self):
        for where in (self.main, self.wt):  # no copy of the tracker names a branch: not the working tree, no branch tip
            (where / "T.md").write_text("id: W-1\nneed: a fix\n")
            self.git(where, "commit", "-qam", "no branch line")
        p = self.gate(self.main, "seal", "W-1", "first", str(self.pred))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.sealed_at(self.main)

    def test_a_branch_line_only_on_the_branch_is_found_from_the_main_checkout(self):
        # review F3: main's copy of the tracker names no branch, so the reader falls back to the branch tips
        (self.main / "T.md").write_text("id: W-1\nneed: a fix\n")
        self.git(self.main, "commit", "-qam", "main's copy names no branch")
        self.assert_refused(self.gate(self.main, "seal", "W-1", "first", str(self.pred)))

    def test_a_seal_at_the_branch_tip_from_a_detached_checkout_works(self):
        self.git(self.wt, "checkout", "-q", "--detach")
        p = self.gate(self.wt, "seal", "W-1", "first", str(self.pred))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.sealed_at(self.wt)

    def seal_code_refused_at_the_tip(self, found):
        # the owner's blind review F2: at the branch tip but not on the branch, git commit would move another branch
        self.assertEqual(self.gate(self.wt, "seal", "W-1", "first", str(self.pred)).returncode, 0)
        tip = self.git(self.wt, "rev-parse", "fix/W-1-x")
        (self.wt / "src" / "z").write_text("z\n")
        self.git(self.wt, "add", "src/z")
        p = self.gate(self.wt, "seal-code", "W-1", "first", "--", "-qm", "W-1: code")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(f"is on {found} at {tip[:8]}, not on W-1's branch fix/W-1-x: seal-code commits onto the branch "
                      "checked out", p.stderr)
        self.assertEqual((self.head(self.wt), self.git(self.wt, "rev-parse", "fix/W-1-x")), (tip, tip))
        self.assertEqual([e["gate"] for e in self.events("gate-refused")], ["predict-gate:seal-off-branch"])

    def test_seal_code_on_another_branch_at_the_tip_is_refused(self):
        self.git(self.wt, "checkout", "-q", "-b", "other")
        self.seal_code_refused_at_the_tip("other")

    def test_seal_code_from_a_detached_checkout_at_the_tip_is_refused(self):
        self.git(self.wt, "checkout", "-q", "--detach")
        self.seal_code_refused_at_the_tip("a detached HEAD")


if __name__ == "__main__":
    unittest.main()
