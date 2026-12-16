"""BK31 (3): `bakehouse door --task <id>` names, in its text and in its door event's note, the commits built before the
door: commits whose subject's first tracker id is the work order (locator.names_wo), on HEAD and not on the default
branch (locator.base_branch), no merges, that change a file other than the tracker file, authored before the work
order's first door event (author time, which a rebase keeps; every one when it has none). It refuses nothing: the
route and the exit code are as without them. --json keeps its keys (test_door pins them): the note carries the commits. Standard library only; the
scratch project is test_door's.
python3 -m unittest runtime/tests/test_door_built_before.py
"""
import json
import re
import subprocess
import time
import unittest
from datetime import datetime, timezone

import test_door_record
import test_door_run_mode
from test_door import TREE

LINE = re.compile(r"^door: built before the door: .*$", re.M)


class BuiltBefore(test_door_record.DoorRecord):
    def head(self, ref="HEAD", repo=None):
        return self.git(repo or self.repo, "rev-parse", "--short", ref).strip()

    def branch(self, repo=None):
        self.git(repo or self.repo, "checkout", "-q", "-b", "fix/A7")

    def built_line(self, p):
        self.assertEqual(p.returncode, 0, p.stderr)
        m = LINE.search(p.stdout)
        return m.group() if m else None

    def test_a_code_commit_before_the_first_door_is_named_in_the_text_and_the_note(self):
        self.branch()
        self.commit("A7: the change", "src/a.py")
        built = self.head()
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertEqual(self.built_line(p), f"door: built before the door: 1 commit naming A7 on this branch and not "
                                             f"on main: {built} A7: the change")
        (ev,) = self.doors()
        self.assertTrue(ev["note"].endswith(f"; built before the door: {built}"), ev["note"])
        self.assertTrue(ev["note"].startswith(p.stdout.splitlines()[0][len(f"door: {ev['outcome']}: "):]), ev["note"])

    def test_it_refuses_nothing(self):
        quiet = self.run_door("src/a.py")
        self.branch()
        self.commit("A7: the change", "src/b.py")
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout.splitlines()[0], quiet.stdout.splitlines()[0])
        self.assertIsNotNone(self.built_line(p))

    def test_json_keeps_its_keys_and_the_note_carries_the_commits(self):
        self.branch()
        self.commit("A7: the change", "src/a.py")
        out = self.door("--task", "A7", "src/a.py")
        self.assertNotIn("built", " ".join(out))
        (ev,) = self.doors()
        self.assertIn(f"built before the door: {self.head()}", ev["note"])

    def test_commits_that_are_not_a_build_of_this_work_order_before_its_door_are_not_named(self):
        self.commit("A7: merged already", "src/a.py")  # on main
        self.branch()
        self.commit("A8: another work order", "src/a.py")
        self.commit("A8 and A7: the first id is A8's", "src/a.py")
        self.commit("A70: not A7", "src/a.py")
        self.git(self.repo, "checkout", "-q", "-b", "side", "main")
        self.commit("side work", "src/b.py")
        self.git(self.repo, "checkout", "-q", "fix/A7")
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "A7: merge side", "side")
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertIsNone(self.built_line(p), p.stdout)
        (ev,) = self.doors()
        self.assertNotIn("built before the door", ev["note"])

    def test_a_commit_after_the_first_door_event_is_not_named(self):
        self.branch()
        self.run_door("--task", "A7", "src/a.py")
        self.commit("A7: built after the door", "src/a.py", days_ago=-0.01)
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertIsNone(self.built_line(p), p.stdout)
        self.assertEqual([e["note"].count("built before") for e in self.doors()], [0, 0])

    def test_a_commit_that_changes_only_the_tracker_file_is_not_named(self):
        repo = self.project("tracked", {**TREE, "tracker": {"id": "^A[0-9]+$", "file": "docs/T.md"}})
        self.commit("start", "src/a.py", repo=repo, days_ago=30)
        self.branch(repo)
        self.commit("A7: the job lines", "docs/T.md", repo=repo)
        p = subprocess.run([str(test_door_record.BAKEHOUSE), "door", "--task", "A7", "src/a.py"], cwd=repo,
                           capture_output=True, text=True, env=self.env)
        self.assertIsNone(self.built_line(p), p.stdout)
        self.commit("A7: the change", "docs/T.md", "src/a.py", repo=repo, days_ago=-0.01)
        p = subprocess.run([str(test_door_record.BAKEHOUSE), "door", "--task", "A7", "src/a.py"], cwd=repo,
                           capture_output=True, text=True, env=self.env)
        self.assertIsNone(self.built_line(p), p.stdout)  # after the first door event: built after the door
        self.git(repo, "checkout", "-q", "-b", "fix/A9", "main")
        self.commit("A9: the change", "docs/T.md", "src/a.py", repo=repo)
        p = subprocess.run([str(test_door_record.BAKEHOUSE), "door", "--task", "A9", "src/a.py"], cwd=repo,
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(self.built_line(p), f"door: built before the door: 1 commit naming A9 on this branch and not "
                                             f"on main: {self.head(repo=repo)} A9: the change")

    def hand_door(self, days_ago):
        """A door event for A7 in the ops ledger, days_ago old, as `bakehouse door --task` writes one."""
        ts = datetime.fromtimestamp(time.time() - days_ago * 86400, timezone.utc).isoformat(timespec="seconds")
        with (self.records() / "ops" / "events.jsonl").open("a") as f:
            f.write(json.dumps({"ts": ts, "kind": "door", "task": "A7", "purpose": "door", "outcome": "fast"}) + "\n")

    def test_with_as_of_nothing_is_named(self):
        # fix round 1 F2 (M4): --as-of reads the past, so it names nothing
        self.branch()
        self.commit("A7: the change", "src/a.py")
        asof = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        p = self.run_door("--task", "A7", "--as-of", asof, "src/a.py")
        self.assertIsNone(self.built_line(p), p.stdout)

    def test_the_first_door_event_counts_not_the_latest(self):
        # fix round 1 F2 (M5): the commit is after the first door event and before the latest one, so not named
        self.branch()
        self.hand_door(2)
        self.commit("A7: built after the first door", "src/a.py")
        self.hand_door(0.5)
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertIsNone(self.built_line(p), p.stdout)

    def test_the_note_names_at_most_five_commits(self):
        # fix round 1 F2 (M6): the text names all six; the note the newest five, then "and 1 more"
        self.branch()
        hashes = []
        for i in range(6):
            self.commit(f"A7: change {i}", "src/a.py", days_ago=1 - i * 0.01)
            hashes.insert(0, self.head())
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertTrue(self.built_line(p).startswith("door: built before the door: 6 commits naming A7"), p.stdout)
        self.assertTrue(all(h in self.built_line(p) for h in hashes), p.stdout)
        (ev,) = self.doors()
        self.assertTrue(ev["note"].endswith(f"; built before the door: {', '.join(hashes[:5])} and 1 more"), ev["note"])

    def test_the_running_mode_stays_last_after_the_built_commits(self):
        # fix round 1 F2 (M7): "; built before the door: ..." goes before "; running mode ...", inside the cut
        test_door_run_mode.DoorMode.mode(self, "fast")
        self.branch()
        self.commit("A7: the change", "src/a.py")
        self.run_door("--task", "A7", "src/a.py")
        (ev,) = self.doors()
        self.assertTrue(ev["note"].endswith(f"; built before the door: {self.head()}; running mode fast (decision "
                                            f"{test_door_run_mode.DID})"), ev["note"])

    def test_a_commit_rebased_after_the_door_is_still_named(self):
        # fix round 1 F3: author time, not committer time: a rebase after the door does not hide a commit built before it
        self.branch()
        self.commit("A7: the change", "src/a.py")
        self.run_door("--task", "A7", "src/a.py")
        self.git(self.repo, "checkout", "-q", "main")
        self.commit("other work on main", "src/b.py")
        self.git(self.repo, "checkout", "-q", "fix/A7")
        later = f"@{int(time.time() + 0.01 * 86400)} +0000"
        self.git(self.repo, "rebase", "-q", "main", env={**self.env, "GIT_COMMITTER_DATE": later})
        self.assertGreater(int(self.git(self.repo, "log", "-1", "--format=%ct").strip()), time.time())
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertEqual(self.built_line(p), f"door: built before the door: 1 commit naming A7 on this branch and not "
                                             f"on main: {self.head()} A7: the change")

    def test_a_commit_already_on_origin_main_is_not_named_when_local_main_is_behind(self):
        """BK45: the remote's default branch holds the commit (a merged pull request) and the local main lags it;
        the door never fetches, so origin/main is set here by hand, as a fetch leaves it."""
        self.branch()
        self.commit("A7: merged upstream", "src/a.py")
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.commit("A7: the next change", "src/b.py")
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertEqual(self.built_line(p), f"door: built before the door: 1 commit naming A7 on this branch and not "
                                             f"on main: {self.head()} A7: the next change")

    def test_with_every_commit_on_origin_main_nothing_is_named_and_the_route_is_as_before(self):
        quiet = self.run_door("src/a.py")
        self.branch()
        self.commit("A7: merged upstream", "src/a.py")
        self.git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertIsNone(self.built_line(p), p.stdout)
        self.assertEqual(p.stdout.splitlines()[0], quiet.stdout.splitlines()[0])

    def test_on_the_default_branch_nothing_is_named(self):
        self.commit("A7: on main", "src/a.py")
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertIsNone(self.built_line(p), p.stdout)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's modules hold other tests."""
    names = [n for n in BuiltBefore.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(BuiltBefore(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
