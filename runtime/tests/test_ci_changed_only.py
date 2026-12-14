"""BK37: a pull request or a push to main whose changed files are only docs/TRACKER.md, CHANGELOG.md and
.claude-plugin/plugin.json runs no test suite. tools/ci-changed-only.sh decides: it prints "suite=skip" only when the
read of the changed files succeeded, found at least one, and every path is exactly one of the three; anything else
prints "suite=run". It exits 0 either way. The script is run as written, in scratch repositories. Standard library
only."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULE = ROOT / "tools" / "ci-changed-only.sh"


class TheRule(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.git("init", "-q")
        self.change({"README.md": "a project\n"}, "the first commit")

    def tearDown(self):
        subprocess.run(["rm", "-rf", str(self.tmp)], check=True)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.work, check=True, capture_output=True, text=True).stdout.strip()

    def change(self, files, message="a change", remove=()):
        for name, text in files.items():
            p = self.work / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        for name in remove:
            (self.work / name).unlink()
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def decide(self, *args):
        r = subprocess.run(["bash", str(RULE), *args], cwd=self.work, capture_output=True, text=True,
                           env=dict(os.environ, LC_ALL="C"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def assert_skips(self):
        r = self.decide()
        self.assertEqual(r.stdout, "suite=skip\n", r.stderr)
        self.assertIn("changes only release files", r.stderr)

    def assert_runs(self, why):
        r = self.decide()
        self.assertEqual(r.stdout, "suite=run\n", r.stderr)
        self.assertIn(why, r.stderr)

    def test_only_the_tracker_skips_the_suite(self):
        self.change({"docs/TRACKER.md": "## T1: a thing\n"})
        self.assert_skips()

    def test_only_the_three_release_files_skip_the_suite(self):
        self.change({"docs/TRACKER.md": "## T1\n", "CHANGELOG.md": "## [1.0.0] — x\n",
                     ".claude-plugin/plugin.json": '{"version": "1.0.0"}\n'})
        self.assert_skips()

    def test_one_other_file_runs_the_suite(self):
        self.change({"docs/TRACKER.md": "## T1\n", "runtime/a.py": "x = 1\n"})
        self.assert_runs("changes runtime/a.py: the suite runs")

    def test_the_example_projects_tracker_runs_the_suite(self):
        # a path, never a file name: the example project's tracker is read by test_example_project.py
        self.change({"examples/notes-app/docs/TRACKER.md": "## N1\n"})
        self.assert_runs("changes examples/notes-app/docs/TRACKER.md: the suite runs")

    def test_a_file_of_the_same_name_elsewhere_runs_the_suite(self):
        self.change({"TRACKER.md": "x\n"})
        self.assert_runs("changes TRACKER.md")
        self.change({"docs/CHANGELOG.md": "x\n"})
        self.assert_runs("changes docs/CHANGELOG.md")
        self.change({"plugin.json": "{}\n"})
        self.assert_runs("changes plugin.json")

    def test_an_empty_list_runs_the_suite(self):
        self.change({}, "an empty commit")
        self.assert_runs("changes no file against its first parent: the suite runs")

    def test_a_failed_read_runs_the_suite(self):
        # the first commit has no first parent, as a checkout that did not fetch HEAD^1
        self.git("reset", "-q", "--hard", self.git("rev-list", "--max-parents=0", "HEAD"))
        self.assert_runs("could not read the files HEAD changes against its first parent: the suite runs")

    def test_outside_a_repository_the_suite_runs(self):
        subprocess.run(["rm", "-rf", str(self.work / ".git")], check=True)
        self.assert_runs("could not read the files")

    def test_a_deleted_file_runs_the_suite(self):
        self.change({"docs/TRACKER.md": "x\n"}, remove=["README.md"])
        self.assert_runs("changes README.md")

    def test_a_file_renamed_to_a_release_file_runs_the_suite(self):
        # without --no-renames, git lists only the new name and the file it came from would not count as changed
        self.change({"runtime/a.py": "a long enough line to be found as a rename\n" * 5})
        self.git("mv", "runtime/a.py", "CHANGELOG.md")
        self.git("-c", "diff.renames=true", "commit", "-q", "-m", "a rename")
        self.assert_runs("changes runtime/a.py")

    def test_a_named_commit_is_read_against_its_first_parent(self):
        # the release script's finish runs the rule on each commit it walks back over
        self.change({"runtime/a.py": "x\n"})
        code = self.git("rev-parse", "HEAD")
        self.change({"docs/TRACKER.md": "x\n"})
        self.assertEqual(self.decide(code).stdout, "suite=run\n")
        self.assertEqual(self.decide("HEAD").stdout, "suite=skip\n")
        self.assertEqual(self.decide().stdout, "suite=skip\n")

    def test_a_merge_commit_is_read_against_its_first_parent(self):
        # on a pull request HEAD is GitHub's merge commit and HEAD^1 the base tip
        base = self.git("rev-parse", "--abbrev-ref", "HEAD")
        self.git("checkout", "-q", "-b", "topic")
        self.change({"docs/TRACKER.md": "x\n"})
        self.git("checkout", "-q", base)
        self.change({"runtime/b.py": "on the base\n"})
        self.git("merge", "-q", "--no-ff", "-m", "merge", "topic")
        self.assert_skips()


if __name__ == "__main__":
    unittest.main()
