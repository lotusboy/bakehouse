"""BK43: a tool started where the first python3 on PATH is older than 3.10 (macOS's /usr/bin/python3 is 3.9) runs under
an installed Python 3.10 or later instead of stopping. runtime/python-check.sh is the one search: python3 on PATH,
then python3.14 down to python3.10 on PATH, then /opt/homebrew/bin/python3 and /usr/local/bin/python3; the first
3.10 or later is the one the wrappers run, and bin/bakehouse started under an older Python runs itself again under
it. When none is found the stop is one line naming each Python tried, exit 127. A hook start (_bakehouse_hook=1)
still checks only that python3 exists and runs python3.
The tests never depend on this machine's Pythons: every Python is a fake in a temp folder, PATH holds only that
folder and a folder of the shell tools the wrappers need, and _bakehouse_python_search (read only by the search)
replaces the candidates after python3 where a test needs the fixed folders replaced. Standard library only."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "runtime"
BIN = ROOT / "bin" / "bakehouse"
CHECK = RUNTIME / "python-check.sh"
WRAPPERS = sorted(p for p in RUNTIME.glob("*.sh") if p != CHECK)
HOOK_STARTED = ("ops-gap.sh", "ops-event.sh")
TOOLS = ("bash", "sh", "dirname", "basename", "env", "cat", "mkdir", "mktemp", "rm", "git", "date", "tr", "sed",
         "grep", "awk", "head", "tail", "wc", "sort", "sleep", "id", "uname", "readlink", "touch", "printf")
# no lockf or flock: heavy-run.sh stops before it takes a lock, after it has run its Python
ARGS = {"heavy-run.sh": ("probe", "true"), "lane-event.sh": ("merge",)}
DEFAULT = ("python3.14 python3.13 python3.12 python3.11 python3.10 /opt/homebrew/bin/python3 "
           "/usr/local/bin/python3")
# bin/bakehouse as an older Python runs it: the real interpreter, told it is 3.9.6.
AS_OLD = ("import importlib.machinery, importlib.util, sys; "
          "l = importlib.machinery.SourceFileLoader('bakehouse_bin', sys.argv[1]); "
          "s = importlib.util.spec_from_loader('bakehouse_bin', l); m = importlib.util.module_from_spec(s); "
          "l.exec_module(m); sys.version_info = (3, 9, 6, 'final', 0); sys.exit(m.main(sys.argv[2:]))")


class Search(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.py = self.tmp / "py"
        self.py.mkdir()
        self.tools = self.tmp / "tools"
        self.tools.mkdir()
        for t in TOOLS:
            found = shutil.which(t)
            if found:
                (self.tools / t).symlink_to(found)
        self.log = self.tmp / "ran.log"

    def fake(self, name, version, folder=None):
        """A Python that reports `version` to the search's -c and, run as a tool, logs its path and args (any other
        -c prints a temp folder, so heavy-run.sh's lock folder is inside the test's)."""
        d = folder or self.py
        d.mkdir(parents=True, exist_ok=True)
        f = d / name
        f.write_text(f'#!/bin/sh\ncase "$2" in *version_info*) echo {version}; exit 0 ;; esac\n'
                     f'echo "$0 $*" >> {self.log}\n[ "$1" = -c ] && echo {self.tmp / "locks"}\nexit 0\n')
        f.chmod(0o755)
        return f

    def env(self, search=None):
        e = {**os.environ, "PATH": f"{self.py}{os.pathsep}{self.tools}", "PYTHONDONTWRITEBYTECODE": "1"}
        e.pop("_bakehouse_python_search", None)
        e.pop("_bakehouse_hook", None)
        if search is not None:
            e["_bakehouse_python_search"] = search
        return e

    def run_wrapper(self, wrapper, *args, search=None, cwd=None):
        return subprocess.run([str(self.tools / "bash"), str(wrapper), *args], capture_output=True, text=True,
                              env=self.env(search), cwd=cwd or self.tmp, timeout=60)

    def ran(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    # expected (1)
    def test_the_search_list_is_the_work_orders(self):
        self.assertIn("for _bakehouse_c in python3 ${_bakehouse_python_search-" + DEFAULT + "}; do", CHECK.read_text())

    def test_an_old_python3_first_runs_the_newest_versioned_python_on_path(self):
        self.fake("python3", "3.9")
        self.fake("python3.10", "3.10")
        new = self.fake("python3.13", "3.13")
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(self.ran(), [f"{new} {RUNTIME / 'mutate.py'} --help"])

    def test_an_old_versioned_python_is_passed_over(self):
        self.fake("python3", "3.9")
        self.fake("python3.14", "3.9")
        new = self.fake("python3.11", "3.11")
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual([r.split()[0] for r in self.ran()], [str(new)])

    def test_the_fixed_folders_come_after_the_names_on_path(self):
        self.fake("python3", "3.9")
        self.fake("python3.12", "3.8")
        fixed = self.fake("python3", "3.12", self.tmp / "homebrew")
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help", search=f"python3.12 {fixed}")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual([r.split()[0] for r in self.ran()], [str(fixed)])

    def test_with_a_current_python3_first_the_wrapper_runs_it_as_today(self):
        first = self.fake("python3", "3.12")
        self.fake("python3.14", "3.14")
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(self.ran(), [f"{first} {RUNTIME / 'mutate.py'} --help"])

    def test_every_wrapper_that_is_not_hook_started_runs_the_python_picked_and_never_the_old_one(self):
        old = self.fake("python3", "3.9")
        new = self.fake("python3.12", "3.12")
        repo = self.tmp / "repo"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        for w in (w for w in WRAPPERS if w.name not in HOOK_STARTED):
            with self.subTest(wrapper=w.name):
                self.log.unlink(missing_ok=True)
                p = self.run_wrapper(w, *ARGS.get(w.name, ("--help",)), cwd=repo)
                self.assertNotIn("needs Python 3.10", p.stderr)
                ran = [r.split()[0] for r in self.ran()]
                self.assertTrue(ran, (p.returncode, p.stdout, p.stderr))
                self.assertEqual(set(ran), {str(new)}, ran)
                self.assertNotIn(str(old), ran)

    # expected (3)
    def test_none_found_stops_with_one_line_naming_each_python_tried(self):
        old = self.fake("python3", "3.9")
        fixed = self.fake("python3", "3.8", self.tmp / "homebrew")
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help", search=f"python3.11 {fixed}")
        self.assertEqual((p.returncode, p.stdout), (127, ""))
        self.assertEqual(p.stderr, f"mutate.sh: {old} is Python 3.9, {fixed} is Python 3.8; this tool needs Python "
                                   "3.10 or later.\n")
        self.assertEqual(self.ran(), [])

    def test_one_python_tried_gives_todays_line(self):
        old = self.fake("python3", "3.9")
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help", search="")
        self.assertEqual((p.returncode, p.stdout), (127, ""))
        self.assertEqual(p.stderr, f"mutate.sh: {old} is Python 3.9; this tool needs Python 3.10 or later.\n")

    def test_one_python_reachable_by_two_names_is_tried_and_named_once(self):
        # review F4: the dedupe (mutant M12 removes it)
        old = self.fake("python3", "3.9")
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help", search=f"python3 {old}")
        self.assertEqual((p.returncode, p.stdout), (127, ""))
        self.assertEqual(p.stderr, f"mutate.sh: {old} is Python 3.9; this tool needs Python 3.10 or later.\n")

    def test_a_python_whose_path_ends_a_tried_ones_path_is_still_tried(self):
        # review F4: the dedupe is an exact match, not a substring one
        short = self.fake("python3", "3.8", self.tmp / "x")
        deep = self.fake("python3", "3.9", self.tmp / "deep" / str(short.parent).lstrip("/"))
        self.assertTrue(str(deep).endswith(str(short)))
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help", search=f"{deep} {short}")
        self.assertEqual((p.returncode, p.stdout), (127, ""))
        self.assertEqual(p.stderr, f"mutate.sh: {deep} is Python 3.9, {short} is Python 3.8; this tool needs Python "
                                   "3.10 or later.\n")

    def test_no_python_at_all_gives_todays_not_found_line(self):
        p = self.run_wrapper(RUNTIME / "mutate.sh", "--help", search="")
        self.assertEqual((p.returncode, p.stdout), (127, ""))
        self.assertEqual(p.stderr, "mutate.sh: python3 not found on PATH — this tool needs it (standard library "
                                   "only).\n")

    # expected (4)
    def test_a_hook_start_checks_only_python3_and_runs_it(self):
        old = self.fake("python3", "3.9")
        self.fake("python3.12", "3.12")
        p = self.run_wrapper(RUNTIME / "predict-gate.sh", "hook")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(self.ran(), [f"{old} {RUNTIME / 'predict-gate.py'} hook"])

    # expected (2)
    def test_bin_bakehouse_under_an_old_python_runs_itself_again_under_the_python_picked(self):
        self.fake("python3", "3.9")
        new = self.fake("python3.12", "3.12")
        p = subprocess.run([sys.executable, "-c", AS_OLD, str(BIN), "door", "--json"], capture_output=True,
                           text=True, env=self.env(), timeout=60)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        self.assertEqual(self.ran(), [f"{new} {BIN} door --json"])

    def test_bin_bakehouse_with_none_found_stops_with_the_searchs_one_line(self):
        old = self.fake("python3", "3.9")
        p = subprocess.run([sys.executable, "-c", AS_OLD, str(BIN), "door"], capture_output=True, text=True,
                           env=self.env(search=""), timeout=60)
        self.assertEqual((p.returncode, p.stdout), (127, ""))
        self.assertEqual(p.stderr, f"bakehouse: {old} is Python 3.9; this tool needs Python 3.10 or later.\n")
        self.assertEqual(self.ran(), [])

    def test_bin_bakehouse_with_no_bash_or_a_picked_python_that_cannot_run_gives_bk10s_line(self):
        # review F2: rerun's OSError branch, BK10's one plain line, exit 127 (mutant M11 returns 1)
        line = (f"bakehouse: {sys.executable} is Python {sys.version.split()[0]}; bakehouse needs Python 3.10 or "
                "later.\n")
        no_bash = {**self.env(), "PATH": str(self.py)}  # no tools folder: bash is not on PATH
        p = subprocess.run([sys.executable, "-c", AS_OLD, str(BIN), "door"], capture_output=True, text=True,
                           env=no_bash, timeout=60)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (127, "", line))
        self.fake("python3", "3.9")
        gone = self.fake("python3.12", "3.12")  # answers the search, then cannot be run: it drops its own exec bit
        gone.write_text(f'#!/bin/sh\n{shutil.which("chmod")} 644 "$0"\necho 3.12\n')
        p = subprocess.run([sys.executable, "-c", AS_OLD, str(BIN), "door"], capture_output=True, text=True,
                           env=self.env(), timeout=60)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (127, "", line))
        self.assertEqual(self.ran(), [])


if __name__ == "__main__":
    unittest.main()
