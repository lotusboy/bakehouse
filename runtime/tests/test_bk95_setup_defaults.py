"""Tests for BK95: `bakehouse setup` gives a project that has none a plan, a schedule and boards, and leaves a project's
own files alone. Standard library only; nothing outside a temporary folder is read or written."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_setup as ts  # noqa: E402

SET = ["boards/README.md", "boards/frame.md", "boards/queue.md", "boards/upkeep.md", "boards/waiting.md", "plan.md",
       "schedule.md"]


class Defaults(ts.Base):
    def setUp(self):
        super().setUp()
        self.rec = self.records(self.repo)

    def run_setup(self, *args, rc=0):
        got, out = self.setup_in(self.repo, *args, pre_commit=False)
        self.assertEqual(got, rc, out)
        return out

    def committed(self):
        return [x for x in self.git(self.rec, "ls-tree", "-r", "--name-only", "HEAD").stdout.split() if x != ".gitignore"]

    def unborn(self):
        """The records worktree on its branch with no commit yet, as a setup stopped before the first commit leaves it."""
        self.git(self.repo, "worktree", "add", "-q", "--orphan", "-b", "bakehouse-records", str(self.rec))

    def older(self):
        """The records of an earlier setup, with none of the set."""
        self.unborn()
        self.git(self.rec, "commit", "-q", "--allow-empty", "-m", "first")
        self.git(self.repo, "config", "bakehouse.records", str(self.rec))

    def state(self):
        """The commit and each file of the records, with its bytes."""
        return self.git(self.rec, "rev-parse", "HEAD").stdout, {
            p.relative_to(self.rec).as_posix(): p.read_bytes() for p in self.rec.rglob("*") if p.is_file()}

    def assert_one_line(self, out, start):
        """Setup's output says one line on the plan, the schedule and the boards, and it starts so."""
        said = [x for x in out.splitlines() if "schedule" in x]
        self.assertEqual(len(said), 1, out)
        self.assertTrue(said[0].startswith(f"bakehouse setup: {start}"), said)

    def origin(self):
        bare = self.tmp / "origin.git"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(bare))
        self.git(self.repo, "remote", "add", "origin", str(bare))
        self.git(self.repo, "push", "-q", "origin", "main")
        return bare

    def add_row(self, board, row):
        with open(self.rec / "boards" / f"{board}.md", "a", encoding="utf-8") as f:
            f.write(row + "\n")

    def prompt(self, repo=None):
        repo = repo or self.repo
        p = subprocess.run([sys.executable, str(ts.RUNTIME / "prompt-beat.py")], capture_output=True, text=True,
                           env={**self.env, "CLAUDE_PROJECT_DIR": str(repo)},
                           input=json.dumps({"session_id": "s-1", "cwd": str(repo)}))
        self.assertEqual(p.stderr, "")
        return p.stdout

    def test_a_new_project_gets_the_set_in_the_first_commit_and_twenty_prompts_print_no_fault(self):
        self.assert_one_line(self.run_setup(), "wrote a plan, a schedule and boards")
        self.assertEqual(self.committed(), SET)
        self.assertEqual(self.git(self.rec, "log", "--format=%s").stdout,
                         "bakehouse records: the branch's first commit\n")
        self.assertEqual(self.git(self.rec, "status", "--porcelain").stdout, "")
        out = self.prompt()
        for words in ("Claude asks you what it is for", "Waiting for your answer", "Queue (", "Upkeep:"):
            self.assertIn(words, out)
        for _ in range(19):
            out += self.prompt()
        self.assertNotIn("problem", out)
        self.assertIn("plan (every 10 loops):", out)

    def test_rows_print_at_each_prompt_under_titles_true_with_rows_and_without(self):
        self.run_setup()
        titles = ["Waiting for your answer (empty when nothing waits)", "Queue (empty when nothing is queued)"]
        for title in titles:
            self.assertIn(f"\n{title}\n", self.prompt())
        self.add_row("waiting", "| 2 May | Rye or wheat? | the order |")
        self.add_row("queue", "| \u2b1c | order flour | your answer |")
        for _ in range(3):
            out = self.prompt()
            for words in (*titles, "Rye or wheat?", "order flour"):
                self.assertIn(words, out)
            self.assertNotIn("problem", out)

    def test_a_plan_filled_in_as_the_upkeep_row_says_leaves_only_the_measure_not_named(self):
        self.run_setup()
        row = next(x for x in (self.rec / "boards" / "upkeep.md").read_text("utf-8").splitlines() if "aim: not named" in x)
        for words in ("`aim:`", "`said:`", "`asked in chat`", "`decision:`", "`measure:`", "`measured:`", "`serves:`"):
            self.assertIn(words, row)
        plan = self.rec / "plan.md"
        text = plan.read_text("utf-8").replace("aim:\n", "aim: bread by six\n").replace("said:\n", "said: 2026-05-02\n")
        plan.write_text(text.replace("decision:\n", "decision: asked in chat\n"), "utf-8")
        out = self.prompt().split("waiting (")[0]
        self.assertIn("aim: bread by six (the owner's words, 2026-05-02, asked in chat)", out)
        self.assertEqual(out.replace("measure: not named", "").count("not named"), 0, out)

    def test_records_with_a_commit_stay_byte_for_byte_with_the_remote_reachable_and_not(self):
        self.older()
        bare = self.origin()
        self.git(self.rec, "push", "-q", "-u", "origin", "bakehouse-records")
        self.run_setup()  # the writer id and the hooks
        before = self.state()
        self.assertEqual([x for x in before[1] if x != ".git"], [])
        said = self.run_setup()
        bare.rename(self.tmp / "away.git")
        self.assertEqual(self.run_setup(), said)
        self.assertEqual(self.state(), before)
        self.assert_one_line(said, f"no plan, schedule or boards in {self.rec}: setup gives them to a new project alone")
        (self.rec / "schedule.md").write_text("")
        self.assert_one_line(self.run_setup(), f"schedule.md already in {self.rec}: setup leaves what is there as it is")
        self.assertEqual((self.rec / "schedule.md").read_text(), "")

    def test_a_main_clone_moved_alone_is_told_of_its_files_too(self):
        self.run_setup()
        moved = self.repo.rename(self.tmp / "moved")
        rc, out = self.setup_in(moved, pre_commit=False)
        self.assertEqual(rc, 0, out)
        self.assert_one_line(out, "plan.md, schedule.md, boards already in")

    def test_a_second_run_and_a_file_taken_away_change_nothing(self):
        self.run_setup()
        before = self.state()
        self.assert_one_line(self.run_setup(), f"plan.md, schedule.md, boards already in {self.rec}")
        self.assertEqual(self.state(), before)
        self.git(self.rec, "rm", "-q", "plan.md")
        self.commit(self.rec, "-q", "-m", "no plan")
        before = self.state()
        self.run_setup()
        self.assertEqual(self.state(), before)

    def test_what_lies_there_before_the_first_commit_stops_the_whole_set(self):
        set_plan = (ts.ROOT / "templates" / "setup" / "plan.md").read_text("utf-8")
        cases = {"plan.md": "", "schedule.md": "mine\n", "boards": None, "boards/README.md": "mine\n",
                 "boards/.gitkeep": "", "boards/mine.md": "mine\n"}
        for name, text in cases.items():
            with self.subTest(name=name):
                self.unborn()
                own = self.rec / name
                own.parent.mkdir(exist_ok=True)
                own.mkdir() if text is None else own.write_text(text)
                if name in ("schedule.md", "boards/.gitkeep"):  # a file of the set beside it changes nothing
                    (self.rec / "plan.md").write_text(set_plan, "utf-8")
                before = sorted(p.as_posix() for p in self.rec.rglob("*"))
                self.assertIn(f"{name.split('/')[0]} already in", self.run_setup())
                self.assertEqual(self.committed(), [])
                self.assertEqual(sorted({p.as_posix() for p in self.rec.rglob("*")} - {f"{self.rec}/.gitignore"}), before)
                self.assertTrue(text is None or own.read_text() == text)
                self.git(self.repo, "worktree", "remove", "--force", str(self.rec))
                self.git(self.repo, "branch", "-q", "-D", "bakehouse-records")
                self.git(self.repo, "config", "--unset", "bakehouse.records")

    def test_a_commit_git_refuses_goes_on_at_the_next_setup_on_another_day(self):
        hook = self.hook(self.repo, "commit-msg")
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho no >&2\nexit 1\n")
        hook.chmod(0o755)
        out = self.run_setup(rc=1)
        self.assertIn("could not make the branch's first commit", out)
        self.assertNotIn("wrote a plan", out)
        hook.unlink()
        queue = self.rec / "boards" / "queue.md"
        queue.write_text(re.sub("changed: .*", "changed: 2026-01-01", queue.read_text("utf-8")), "utf-8")
        (self.rec / "boards" / "waiting.md").unlink()  # as a setup stopped halfway leaves it
        self.assertIn("wrote a plan", self.run_setup())
        self.assertEqual(self.committed(), SET)
        self.assertEqual(self.git(self.rec, "status", "--porcelain").stdout, "")

    def test_a_file_git_ignores_everywhere_does_not_stop_the_first_commit(self):
        (self.tmp / "ignore").write_text("plan.md\n")
        self.git(self.tmp, "config", "--global", "core.excludesFile", str(self.tmp / "ignore"))
        self.run_setup()
        self.assertEqual(self.committed(), SET)

    def test_a_second_machine_gets_the_files_with_the_branch(self):
        self.origin()
        self.run_setup()
        self.git(self.rec, "push", "-q", "-u", "origin", "bakehouse-records")
        (self.tmp / "b").mkdir()
        two = self.tmp / "b" / "proj"
        self.git(self.tmp, "clone", "-q", str(self.tmp / "origin.git"), str(two))
        rc, out = self.setup_in(two, pre_commit=False)
        self.assertEqual(rc, 0, out)
        self.assert_one_line(out, "plan.md, schedule.md, boards already in")
        heads = [self.git(r, "rev-parse", "HEAD").stdout for r in (self.rec, self.records(two))]
        self.assertEqual(heads[0], heads[1])
        # a question written, committed by path and synced as the upkeep row says is in the other machine's prompt
        row = (self.rec / "boards" / "upkeep.md").read_text("utf-8").splitlines()[-1]
        self.assertLess(row.index("commit it with git, by path"), row.index("run `bakehouse sync`"))
        self.add_row("waiting", "| 2 May | Rye or wheat? | the order |")
        self.commit(self.rec, "-q", "-m", "a question", "--", "boards/waiting.md")
        self.assertNotIn("Rye or wheat?", self.prompt(two))
        for repo in (self.repo, two):
            subprocess.run([str(ts.BAKEHOUSE), "sync"], cwd=repo, env=self.env, check=True, capture_output=True)
        self.assertIn("Rye or wheat?", self.prompt(two))

    def test_a_lane_clones_setup_writes_nothing(self):
        self.older()
        lane = self.tmp / "lane"
        self.git(self.tmp, "clone", "-q", str(self.repo), str(lane))
        for args in (("--pointer", str(self.repo)), ()):
            rc, out = self.setup_in(lane, *args, pre_commit=False)
            self.assertEqual((rc, self.committed()), (0, []), out)
            self.assertNotIn("schedule", out)


if __name__ == "__main__":
    unittest.main()
