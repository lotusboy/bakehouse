"""Tests for BK80, step (e): a session start prints the project's plan (bakehouse_plan.session_text) as the last thing
it prints, for the role `pm`, at every source. With no path `<records>/plan.md` its output is byte for byte that of
main at 1bd96b7. Every environment is built here, without CLAUDE_PLUGIN_ROOT and CLAUDE_PROJECT_DIR from the shell.
Standard library only; nothing outside a temporary folder is read or written."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_plan as tp  # noqa: E402
import test_run_folders as rf  # noqa: E402
from test_run_mode import ModeProject  # noqa: E402

BASE = "1bd96b7"  # main at 0.18.76, before the work order
FABLE = {"model": "claude-fable-5-2", "effort": {"level": "xhigh"}}
SOURCES = ({"source": "startup"}, {"source": "clear"}, {"source": "resume"}, {"source": "compact"}, {},
           {"source": "compact", **FABLE})


class Start(ModeProject):
    def setUp(self):
        super().setUp()
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.machine = Path(self.scratch.name).resolve() / "machine"
        self.machine.mkdir()
        self.set_mode("fast")
        self.file = self.records / "plan.md"

    def start(self, d, runtime=rf.RUNTIME, repo=None, **more):
        """(stdout, stderr) of a session start whose input is d, run from a runtime folder; more: its environment."""
        env = {k: v for k, v in self.env.items() if k not in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR")}
        env.update(BAKEHOUSE_MACHINE_DIR=str(self.machine), CLAUDE_PROJECT_DIR=str(repo or self.repo), **more)
        p = subprocess.run([sys.executable, str(Path(runtime) / "session-start.py")], input=json.dumps(d),
                           capture_output=True, text=True, encoding="utf-8", env=env, cwd=self.repo)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout, p.stderr

    def role(self, name):
        (self.machine / "role").write_text(name + "\n")

    def copy(self, name, plan):
        """A copy of runtime/ whose bakehouse_plan.py is the text `plan`."""
        to = Path(self.scratch.name).resolve() / name
        shutil.copytree(rf.RUNTIME, to, ignore=shutil.ignore_patterns("tests", "__pycache__"))
        (to / "bakehouse_plan.py").write_text(plan)
        return to

    def test_for_the_role_pm_the_plan_is_the_last_thing_printed_at_every_source_after_every_line_of_today(self):
        for d in SOURCES:
            with self.subTest(d=d):
                self.file.unlink(missing_ok=True)
                plain = self.start(d)
                self.file.write_text(tp.GOOD, encoding="utf-8")
                self.assertEqual(self.start(d), (
                    plain[0] + f"The plan ({self.file}; `bakehouse plan` prints it):\n{tp.SIZE_3}\n", plain[1]))
                self.assertGreaterEqual(len(plain[0].splitlines()), 2)

    def test_for_the_role_none_a_plan_file_changes_nothing(self):
        self.role("none")
        plain = self.start({"source": "compact"})
        self.file.write_text(tp.GOOD, encoding="utf-8")
        self.assertEqual(self.start({"source": "compact"}), plain)
        self.assertNotIn("The plan", plain[0])

    def test_a_plan_that_cannot_be_read_never_stops_a_session_start(self):
        plain = self.start({"source": "startup"})
        self.file.mkdir()  # a path that is not a regular file: said in the plan's lines, after every line of today
        out, err = self.start({"source": "startup"})
        self.assertEqual((out[:len(plain[0])], err), plain)
        self.assertEqual(out[len(plain[0]):].splitlines()[-1],
                         f"problem: {self.file} is not a regular file, so it is not opened")
        self.file.rmdir()
        self.file.write_text(tp.GOOD, encoding="utf-8")
        broken = self.copy("broken", "raise ValueError('a module that does not load')\n")
        self.assertEqual(self.start({"source": "startup"}, runtime=broken), plain)

    def test_with_no_plan_file_the_output_is_the_same_with_and_without_the_plan_module(self):
        """Needs no history: the block is the work order's only change to the session start, and with no plan file
        it prints what a session start prints when the module cannot be imported at all."""
        without = self.copy("without", "raise ImportError('a stand-in: no plan module')\n")
        for role in ("pm", "none"):
            self.role(role)
            for d in SOURCES:
                with self.subTest(role=role, d=d):
                    self.assertEqual(self.start(d), self.start(d, runtime=without))

    def test_an_output_that_cannot_hold_the_branch_characters_gets_one_plain_line_in_their_place(self):
        plain = self.start({"source": "compact"}, PYTHONIOENCODING="ascii")
        self.file.write_text(tp.GOOD, encoding="utf-8")
        self.assertEqual(self.start({"source": "compact"}, PYTHONIOENCODING="ascii"), (
            plain[0] + "bakehouse plan: the plan could not be printed in this output's encoding (ascii): `bakehouse "
            "plan` prints it\n", plain[1]))

    def test_with_no_plan_file_the_output_is_byte_for_byte_that_of_the_base(self):
        repo = rf.RUNTIME.parent
        if subprocess.run(["git", "-C", str(repo), "cat-file", "-e", f"{BASE}^{{commit}}"],
                          capture_output=True).returncode:
            self.skipTest(f"{BASE} is not in this clone (a shallow clone, or a release archive)")
        base = Path(self.scratch.name).resolve() / "base"
        base.mkdir()
        tar = subprocess.run(["git", "-C", str(repo), "archive", BASE, "runtime", ":!runtime/tests"],
                             capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(base)], input=tar, check=True)
        self.assertFalse((base / "runtime" / "bakehouse_plan.py").exists())
        plain = Path(self.scratch.name).resolve() / "plain"
        subprocess.run(["git", "init", "-q", str(plain)], check=True, env=self.env)
        for role in ("pm", "none"):
            self.role(role)
            for d in SOURCES:
                with self.subTest(role=role, d=d):
                    self.assertEqual(self.start(d), self.start(d, runtime=base / "runtime"))
        self.role("pm")
        self.assertEqual(self.start({"source": "compact"}, repo=plain),
                         self.start({"source": "compact"}, runtime=base / "runtime", repo=plain))  # no team
        self.git(self.repo, "config", "--unset", "bakehouse.records")  # setup needed
        self.assertEqual(self.start({"source": "compact"}), self.start({"source": "compact"}, runtime=base / "runtime"))


if __name__ == "__main__":
    unittest.main()
