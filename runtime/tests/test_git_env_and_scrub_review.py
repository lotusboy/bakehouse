"""0.18.38, from the review of v0.18.34 (4 Dec), locating a project:
1. Inside a git hook, git exports GIT_DIR (and GIT_INDEX_FILE and more) for the repository the hook runs in.
   locator's and setup's git helpers passed them on to `git -C <another repository>`, so a linked worktree's hook
   read the lane's branch as the records worktree's and refused with a false "not on the branch
   bakehouse-records". The helpers now drop git's repository variables, so -C names the repository.
2. scrub: a root path then a closing full stop became "..", which reads as the parent folder; it is now "./.".
   /users/<name>/ (lower case, the same folder on macOS) was neither scrubbed nor counted; now it is.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RUNTIME))
import locator  # noqa: E402

spec = importlib.util.spec_from_file_location("bakehouse_setup", RUNTIME / "bakehouse_setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class HookEnvironment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.a, self.b = t / "a", t / "b"
        for repo, branch in ((self.a, "alpha"), (self.b, "beta")):
            subprocess.run(["git", "init", "-q", "-b", branch, str(repo)], check=True, env=self.env)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "base"], check=True,
                           env=self.env)
        self.saved = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)
        self.tmp.cleanup()

    def in_hook_of_b(self):
        os.environ["GIT_DIR"] = str(self.b / ".git")
        os.environ["GIT_INDEX_FILE"] = str(self.b / ".git" / "index")

    def test_locator_git_answers_for_the_repository_it_names(self):
        self.in_hook_of_b()
        self.assertEqual(locator._git(self.a, "symbolic-ref", "--short", "HEAD"), "alpha")

    def test_setup_git_answers_for_the_repository_it_names(self):
        self.in_hook_of_b()
        self.assertEqual(setup.git(self.a, "symbolic-ref", "--short", "HEAD").stdout.strip(), "alpha")

    def test_without_git_variables_nothing_changes(self):
        self.assertEqual(locator._git(self.a, "symbolic-ref", "--short", "HEAD"), "alpha")
        self.assertEqual(locator._git(self.b, "symbolic-ref", "--short", "HEAD"), "beta")


class Scrub(unittest.TestCase):
    def setUp(self):
        self.saved = os.environ.get("HOME")
        os.environ["HOME"] = "/Users/Bob"

    def tearDown(self):
        os.environ["HOME"] = self.saved

    def test_a_root_then_a_full_stop_is_not_the_parent_folder(self):
        self.assertEqual(locator.scrub("see /Users/Bob/work/p.", ["/Users/Bob/work/p"]), "see ./.")
        self.assertEqual(locator.scrub("/Users/Bob/work/p", ["/Users/Bob/work/p"]), ".")
        self.assertEqual(locator.scrub("/Users/Bob/work/p/a.py.", ["/Users/Bob/work/p"]), "a.py.")

    def test_a_lower_case_users_folder_is_scrubbed_and_counted(self):
        text = "/users/Bob/work/a.py"
        self.assertTrue(locator._home_hit(text))
        self.assertEqual(locator.scrub(text), "~/work/a.py")


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    for cls in (HookEnvironment, Scrub):
        suite.addTests(cls(n) for n in sorted(cls.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
