"""BK25 (mutation routes, amendment 2 (a), architect Q1 option 2): before the control run, mutate.py plan() prints,
per mutated file, one line naming the test files added on the branch (from the merge-base with the base branch,
locator.base_branch: mainFollows, else main, else master) that the file's own route does not name. A line, not a
refusal. A test file is an added file in a folder that some route's tests are in. BK24 left 4 new test files out of
their code files' routes; the case below has the same shape (a test file named by one route, missing from another).
Standard library only; every test builds a scratch git repository."""

import argparse
import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("mutate_routes", RUNTIME / "mutate.py")
mutate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mutate)
sys.path.insert(0, str(RUNTIME))
import locator  # noqa: E402 (after the runtime folder is on the path)

BLOCK = {"command": ["python3", "-m", "unittest"],
         "tests": [{"files": "src/a.py", "tests": ["tests/test_a.py", "tests/test_new.py"]},
                   {"files": "src/b.py", "tests": ["tests/test_b.py"]}]}


class Routes(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.git("init", "-q", "-b", "main")
        self.write("src/a.py", "A = 1\n")
        self.write("src/b.py", "B = 1\n")
        self.write("tests/test_a.py", "import unittest\n")
        self.write("tests/test_b.py", "import unittest\n")
        self.commit("base")
        self.git("checkout", "-q", "-b", "fix/X1-thing")
        self.write("tests/test_new.py", "import unittest\n")  # in a.py's route, not b.py's
        self.write("tests/test_b2.py", "import unittest\n")  # in no route
        self.write("tests/fixtures/data.json", "{}\n")  # not in a test folder: a fixture
        self.write("docs/note.md", "x\n")
        self.commit("branch work")
        self.sha = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True,
                              check=True).stdout.strip()

    def write(self, rel, text):
        (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / rel).write_text(text)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", msg)

    def lines(self, files=("src/a.py", "src/b.py"), binding=None, sha=None):
        return mutate.unrouted(self.repo, sha or self.sha, binding or {"mutation": BLOCK}, BLOCK, list(files))

    def test_each_mutated_file_gets_one_line_naming_the_new_test_files_its_route_lacks(self):
        self.assertEqual(self.lines(), [
            "mutate: the route for src/a.py does not name 1 test file(s) added on this branch since main: "
            "tests/test_b2.py; add each that tests src/a.py to the binding's mutation.tests",
            "mutate: the route for src/b.py does not name 2 test file(s) added on this branch since main: "
            "tests/test_b2.py, tests/test_new.py; add each that tests src/b.py to the binding's mutation.tests"])

    def test_a_file_mutated_twice_gets_one_line(self):
        self.assertEqual(len(self.lines(files=("src/b.py", "src/b.py"))), 1)

    def test_a_route_that_names_every_new_test_file_gets_no_line(self):
        block = {**BLOCK, "tests": [{"files": "src/*", "tests": ["tests/test_new.py", "tests/test_b2.py"]}]}
        self.assertEqual(mutate.unrouted(self.repo, self.sha, {}, block, ["src/a.py"]), [])

    def test_a_route_that_names_the_test_folder_covers_its_files(self):
        block = {**BLOCK, "tests": [{"files": "src/*", "tests": ["tests/"]}]}
        self.assertEqual(mutate.unrouted(self.repo, self.sha, {}, block, ["src/a.py"]), [])

    def test_a_commit_on_the_base_branch_gets_no_line(self):
        self.assertEqual(self.lines(sha=self.git("rev-parse", "main")), [])

    def test_the_branch_main_follows_names_is_the_base(self):
        self.git("branch", "trunk", "HEAD~0")  # trunk at the branch's head: nothing is new since it
        self.assertEqual(self.lines(binding={"mainFollows": {"branch": "trunk"}}), [])
        self.git("branch", "-f", "trunk", "main")
        self.assertIn("since trunk:", self.lines(binding={"mainFollows": {"branch": "trunk"}})[0])

    def test_no_base_branch_is_said_in_one_line(self):
        self.git("branch", "-m", "main", "old")
        (line,) = self.lines()
        self.assertTrue(line.startswith("mutate: no base branch (mainFollows, main or master) shares history with "),
                        line)

    def test_a_repository_with_master_only_takes_master_as_its_base(self):
        """Review F5: the master fallback of locator.base_branch, the one rule the door and this line share."""
        self.git("branch", "-m", "main", "master")
        self.assertEqual(locator.base_branch(self.repo, None), "master")
        self.assertIn("since master:", self.lines()[0])
        self.assertEqual(locator.base_branch(self.repo, "trunk"), "master")  # a mainFollows branch that is not there

    def test_a_test_file_only_changed_on_the_branch_is_not_listed(self):
        """Review F4 (R10): only test files added on the branch are listed; one that was already there is not new."""
        self.write("tests/test_a.py", "import unittest  # changed on the branch\n")
        self.commit("change an older test")
        for line in self.lines(sha=self.git("rev-parse", "HEAD")):
            self.assertNotIn("tests/test_a.py", line)

    def test_plan_prints_the_line_before_any_run(self):
        mutants = self.repo.parent / f"{self.repo.name}-mutants.json"
        self.addCleanup(mutants.unlink, True)
        mutants.write_text(json.dumps([{"id": "M1", "file": "src/b.py", "find": "B = 1", "replace": "B = 2",
                                        "note": "b"}]))
        binding = self.repo / ".team" / "binding.json"
        binding.parent.mkdir()
        binding.write_text(json.dumps({"mutation": BLOCK}))
        record = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, record, True)
        a = argparse.Namespace(repo=str(self.repo), binding=str(binding), work=None, round="first",
                               record=str(record), by="reviewer", commit="HEAD", mutants=str(mutants))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            p = mutate.plan(a)
        self.assertEqual(len(p["todo"]), 1)
        self.assertEqual(out.getvalue().splitlines(), [
            "mutate: the route for src/b.py does not name 2 test file(s) added on this branch since main: "
            "tests/test_b2.py, tests/test_new.py; add each that tests src/b.py to the binding's mutation.tests"])


if __name__ == "__main__":
    unittest.main()
