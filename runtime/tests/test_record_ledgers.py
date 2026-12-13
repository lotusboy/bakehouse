"""BK29: `bakehouse record ledgers -m <message> [-m ...]`, the PM's records commit after `bakehouse record commit`.

It finds the records worktree through the locator and commits, by name, only a fixed list: the lane, decisions, spend
and ratify ledgers' files (in records format 2 every writer file too), modes/, TOOLS.md and registers/drivers.json.
Every other changed path (the ops ledger, a run folder, a file another session staged) is named and left. The cases
moved here from the PM skill's shell block's tests (test_role_prompts test_p2_2, test_unhobbling_prompts
RecordsBlockRuns, test_writer_files pm_commit), with the owner's approval (d20261213-3a3227). Standard library only;
every test builds scratch repositories in a temporary folder (test_run_folders' Project).
python3 -m unittest runtime/tests/test_record_ledgers.py
"""

import json
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_folders as rf  # noqa: E402
import bakehouse_setup  # noqa: E402 - test_run_folders puts runtime/ on the path

locator = rf.locator
REC = rf.REC
LISTED_1 = ["TOOLS.md", "decisions/ledger.jsonl", "modes/current.json", "ops/lanes.jsonl",
            "ratifications/ledger.jsonl", "registers/drivers.json", "spend/ledger.jsonl"]


class Base(rf.Project):
    """test_run_folders' scratch project, its records worktree holding a first commit and the helpers."""

    def setUp(self):
        super().setUp()
        self.write(self.records, {"ops/events.jsonl": "{}\n", "ops/lanes.jsonl": "{}\n", "modes/old.json": "{}\n",
                                  f"runs/{REC}/x.md": "x\n", ".gitignore": bakehouse_setup.GITIGNORE})
        self._commit(self.records, "start", {})
        self.head = self.git(self.records, "rev-parse", "HEAD")

    def ledgers(self, *msgs, cwd=None):
        return self.bakehouse("record", "ledgers", *[x for m in msgs or ("W-1: records",) for x in ("-m", m)],
                              cwd=cwd)

    def committed(self):
        return sorted(self.git(self.records, "-c", "core.quotepath=false", "show", "--format=", "--name-only",
                               "--no-renames", "HEAD").splitlines())

    def status(self):
        p = subprocess.run(["git", "-C", str(self.records), "-c", "core.quotepath=false", "status", "--porcelain",
                            "--untracked-files=all"], capture_output=True, text=True, env=self.env, check=True)
        return sorted(p.stdout.splitlines())

    def log(self):
        return self.git(self.records, "log", "--format=%s").splitlines()


class Ledgers(Base):
    """The records worktree in records format 1 (no FORMAT file): each ledger is its legacy file."""

    def test_the_list_is_committed_by_name_and_every_other_change_is_named_and_left(self):
        self.write(self.records, {f: "{}\n{}\n" for f in LISTED_1})
        self.write(self.records, {"ops/events.jsonl": "{}\n{}\n", f"runs/{REC}/x.md": "y\n", "notes.md": "n\n",
                                  "registers/records.json": "{}\n"})
        rc, out = self.ledgers("W-1: records", "Co-Authored-By: Bob <bob@example.com>")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), LISTED_1)
        self.assertEqual(self.git(self.records, "log", "-1", "--format=%B").strip(),
                         "W-1: records\n\nCo-Authored-By: Bob <bob@example.com>")
        self.assertEqual(self.status(), [" M ops/events.jsonl", f" M runs/{REC}/x.md", "?? notes.md",
                                         "?? registers/records.json"])
        left = [x for x in out.splitlines() if "left uncommitted" in x]
        self.assertEqual(len(left), 1, out)
        for path in ("ops/events.jsonl", f"runs/{REC}/x.md", "notes.md", "registers/records.json"):
            self.assertIn(path, left[0])

    def test_the_lane_ledger_is_committed(self):
        self.write(self.records, {"ops/lanes.jsonl": "{}\n{}\n"})
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["ops/lanes.jsonl"])
        self.assertEqual(self.status(), [])

    def test_a_deletion_and_a_rename_of_listed_files_count(self):
        self.git(self.records, "mv", "modes/old.json", "modes/new.json")
        (self.records / "ops" / "lanes.jsonl").unlink()
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["modes/new.json", "modes/old.json", "ops/lanes.jsonl"])
        self.assertEqual(self.git(self.records, "ls-tree", "-r", "--name-only", "HEAD", "--", "modes", "ops"),
                         "modes/new.json\nops/events.jsonl")
        self.assertEqual(self.status(), [])

    def test_a_listed_file_staged_then_deleted_does_not_fail_the_run(self):
        # fix round 1 F1 (d20261213-5a3430): an AD path is cleared by the add and has nothing to commit
        self.write(self.records, {"decisions/ledger.jsonl": "{}\n", "spend/ledger.jsonl": "{}\n"})
        self.git(self.records, "add", "--", "decisions/ledger.jsonl")
        (self.records / "decisions" / "ledger.jsonl").unlink()
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["spend/ledger.jsonl"])
        self.assertEqual(self.status(), [])

    def test_only_a_listed_file_staged_then_deleted_is_nothing_to_commit(self):
        self.write(self.records, {"decisions/ledger.jsonl": "{}\n"})
        self.git(self.records, "add", "--", "decisions/ledger.jsonl")
        (self.records / "decisions" / "ledger.jsonl").unlink()
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertIn("nothing to commit", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)
        self.assertEqual(self.status(), [])

    def test_the_driver_register_is_the_one_the_binding_names(self):
        # fix round 1 F2 (d20261213-5a3430): driver-signal.py writes the binding's drivers.register, beside
        # registers/drivers.json; that file is the one on the list
        binding = self.repo / ".team" / "binding.json"
        b = json.loads(binding.read_text())
        b["drivers"] = {"register": "signals.json"}
        binding.write_text(json.dumps(b))
        self.write(self.records, {"registers/signals.json": "{}\n", "registers/drivers.json": "{}\n"})
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["registers/signals.json"])
        self.assertEqual(self.status(), ["?? registers/drivers.json"])

    def test_a_name_like_a_pattern_is_read_as_a_name(self):
        self.write(self.records, {"ops/events.jsonl": "{}\n{}\n", "o*": "{}\n", "modes/o*": "{}\n",
                                  "modes/a b.json": "{}\n", "modes/café.json": "{}\n"})
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["modes/a b.json", "modes/café.json", "modes/o*"])
        self.assertEqual(self.status(), [" M ops/events.jsonl", "?? o*"])

    def test_a_refused_commit_exits_1_shows_gits_message_and_leaves_nothing_staged(self):
        hook = Path(self.git(self.records, "rev-parse", "--path-format=absolute", "--git-path", "hooks")) / "pre-commit"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'the project hook says no' >&2\nexit 1\n")
        hook.chmod(0o755)
        self.write(self.records, {"decisions/ledger.jsonl": "{}\n", "modes/new.json": "{}\n"})
        rc, out = self.ledgers()
        self.assertEqual(rc, 1, out)
        self.assertIn("the project hook says no", out)
        self.assertIn("nothing committed", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)
        self.assertEqual(self.git(self.records, "diff", "--cached", "--name-only"), "")
        self.assertEqual(self.status(), ["?? decisions/ledger.jsonl", "?? modes/new.json"])

    def test_nothing_to_commit_is_one_line_and_no_commit_even_with_the_ops_ledger_staged(self):
        self.write(self.records, {"ops/events.jsonl": "{}\n{}\n"})
        self.git(self.records, "add", "--", "ops/events.jsonl")
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(out.strip().splitlines()), 1, out)
        self.assertIn("nothing to commit", out)
        self.assertIn("ops/events.jsonl", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)
        self.assertEqual(self.status(), ["M  ops/events.jsonl"])

    def test_a_clean_records_worktree_is_nothing_to_commit(self):
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.strip(), "bakehouse record: nothing to commit: no file on the list changed")
        self.assertEqual(self.log()[0], "start")

    def test_another_sessions_run_folder_and_staged_file_are_left_alone(self):
        self.write(self.records, {"runs/other/half.md": "half\n", "runs/other/staged.md": "s\n", "notes.md": "n\n",
                                  "spend/ledger.jsonl": "{}\n"})
        self.git(self.records, "add", "--", "runs/other/staged.md", "notes.md")
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["spend/ledger.jsonl"])
        self.assertEqual(self.status(), ["?? runs/other/half.md", "A  notes.md", "A  runs/other/staged.md"])

    def test_it_runs_from_inside_the_records_worktree(self):
        self.write(self.records, {"TOOLS.md": "lessons\n"})
        rc, out = self.ledgers(cwd=self.records / "runs")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["TOOLS.md"])

    def test_it_retries_while_the_index_lock_is_held(self):
        self.write(self.records, {"decisions/ledger.jsonl": "{}\n"})
        lock = Path(self.git(self.records, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
        lock.write_text("")
        threading.Timer(0.5, lock.unlink).start()
        started = time.monotonic()
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertGreater(time.monotonic() - started, 0.4)
        self.assertEqual(self.committed(), ["decisions/ledger.jsonl"])

    def test_a_lock_that_stays_exits_1_and_names_it(self):
        self.write(self.records, {"decisions/ledger.jsonl": "{}\n"})
        lock = Path(self.git(self.records, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
        lock.write_text("")
        rc, out = self.ledgers()
        lock.unlink()
        self.assertEqual(rc, 1, out)
        self.assertIn("index.lock", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)

    def test_no_project_exits_2(self):
        (self.t / "plain").mkdir()
        rc, out = self.ledgers(cwd=self.t / "plain")
        self.assertEqual(rc, 2, out)
        self.assertIn("no project with a team", out)
        self.git(self.repo, "init", "-q", str(self.t / "noteam"))
        rc, out = self.ledgers(cwd=self.t / "noteam")
        self.assertEqual(rc, 2, out)
        self.assertIn("no project with a team", out)

    def test_no_records_worktree_exits_2(self):
        self.write(self.records, {"decisions/ledger.jsonl": "{}\n"})
        self.git(self.repo, "config", "--unset", "bakehouse.records")
        rc, out = self.ledgers()
        self.assertEqual(rc, 2, out)
        self.assertIn("no records folder", out)
        (self.t / "not-a-repo").mkdir()
        self.git(self.repo, "config", "bakehouse.records", str(self.t / "not-a-repo"))
        rc, out = self.ledgers()
        self.assertEqual(rc, 2, out)
        self.assertIn("is missing or is not a records checkout", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)

    def test_bad_usage_exits_2(self):
        for argv in ((), ("-m",), ("x",), ("-m", "x", "y"), ("-a", "-m", "x")):
            with self.subTest(argv=argv):
                rc, out = self.bakehouse("record", "ledgers", *argv)
                self.assertEqual(rc, 2, out)
                self.assertIn("bakehouse record ledgers -m <message>", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)


class FormatTwo(Base):
    """Records format 2: each ledger is its legacy file (frozen), then one file per writer."""

    def setUp(self):
        super().setUp()
        frozen = {rel: locator.file_sha(self.records / rel) for rel in sorted(locator.LEDGERS.values())}
        self.write(self.records, {locator.FORMAT_FILE: json.dumps({"format": 2, "bakehouse": "0.8.0", "frozen": frozen}),
                                  ".gitignore": bakehouse_setup.GITIGNORE + "registers/records.json\n"})
        self._commit(self.records, "records format 2", {})
        self.git(self.records, "config", locator.WRITER_KEY, "alpha")
        self.head = self.git(self.records, "rev-parse", "HEAD")

    def test_every_writer_file_is_committed_and_the_ops_writer_files_are_left(self):
        files = ["decisions/ledger/beta.jsonl", "ops/lanes/alpha.jsonl", "ratifications/ledger/alpha.jsonl",
                 "spend/ledger/alpha.jsonl"]
        self.write(self.records, {f: "{}\n" for f in files})
        self.write(self.records, {"ops/events/alpha.jsonl": "{}\n", "ops/lanes/not a writer.jsonl": "{}\n",
                                  "registers/drivers.json": "{}\n"})
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), sorted(files + ["registers/drivers.json"]))
        self.assertEqual(self.status(), ['?? "ops/lanes/not a writer.jsonl"', "?? ops/events/alpha.jsonl"])

    def test_a_deleted_writer_file_counts(self):
        self.write(self.records, {"ops/lanes/alpha.jsonl": "{}\n"})
        self._commit(self.records, "a lane file", {})
        (self.records / "ops" / "lanes" / "alpha.jsonl").unlink()
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["ops/lanes/alpha.jsonl"])
        self.assertEqual(self.status(), [])

    def test_it_waits_for_the_writer_lock(self):
        # fix round 1 F3 and F5 (d20261213-5a3430): while another tool holds this writer's ops ledger lock, the run neither
        # reads nor commits; it commits once the lock is free
        import records_sync
        self.write(self.records, {"spend/ledger/alpha.jsonl": "{}\n"})
        with records_sync.writer_lock(self.records):
            run = subprocess.Popen(["python3", str(rf.BAKEHOUSE), "record", "ledgers", "-m", "W-1: records"],
                                   cwd=self.repo, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True)
            time.sleep(1.5)
            waiting = run.poll() is None
            self.assertEqual(self.log()[0], "records format 2")
            # F5: written after the run started and before the lock is free: read under the lock, it is committed
            self.write(self.records, {"decisions/ledger/alpha.jsonl": "{}\n"})
        out = run.communicate(timeout=60)[0]
        self.assertTrue(waiting, out)
        self.assertEqual(run.returncode, 0, out)
        self.assertEqual(self.committed(), ["decisions/ledger/alpha.jsonl", "spend/ledger/alpha.jsonl"])

    def test_a_commit_is_synced_to_the_upstream(self):
        origin = self.t / "origin.git"
        self.git(self.t, "init", "-q", "--bare", str(origin))
        self.git(self.records, "remote", "add", "origin", str(origin))
        self.git(self.records, "push", "-q", "-u", "origin", locator.RECORDS_BRANCH)
        self.write(self.records, {"spend/ledger/alpha.jsonl": "{}\n"})
        rc, out = self.ledgers()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.committed(), ["spend/ledger/alpha.jsonl"])
        self.assertEqual(self.git(origin, "rev-parse", locator.RECORDS_BRANCH),
                         self.git(self.records, "rev-parse", "HEAD"))


if __name__ == "__main__":
    unittest.main()
