"""The agent-roles hook says when this session runs an older bakehouse than the one installed (0.18.23; item 10).

A session keeps the hooks it started with. A project that installed 0.18.20 mid-session kept running 0.18.14's
hooks, so the stop-line hook never ran and four agents passed their lines, and nothing said so. Now, at an agent
dispatch, the hook compares its own version with the install for this project, and when it is older it tells the
user once per session to restart. It never refuses or changes a dispatch for this, and says nothing when the
installs file cannot be read."""
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team_roles import Fixture  # noqa: E402


class TestStaleHooks(Fixture):
    def setUp(self):
        super().setUp()
        self.running("0.18.14")
        self.project_dir = self.repo
        self.installs([{"scope": "project", "projectPath": str(self.repo), "version": "0.18.20",
                        "installPath": str(self.home / "cache" / "t" / "bakehouse" / "0.18.20")}])

    def running(self, version):
        root = self.home / "cache" / "t" / "bakehouse" / version
        (root / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "bakehouse", "version": version}))
        self.plugin_root = root

    def installs(self, entries):
        (self.home / ".claude" / "plugins" / "installed_plugins.json").write_text(
            json.dumps({"version": 2, "plugins": {"bakehouse@t": entries}}))

    def run_hook(self, session="s1", st="general-purpose"):
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(self.repo), "session_id": session,
             "tool_input": {"subagent_type": st, "description": "x", "prompt": "Look it up.\n"}}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        self.assertEqual(p.stderr, "")
        return json.loads(p.stdout) if p.stdout.strip() else {}

    def test_an_older_running_version_is_told_once_per_session(self):
        out = self.run_hook()
        msg = out.get("systemMessage", "")
        self.assertIn("bakehouse 0.18.14 is running in this session; 0.18.20 is installed for this project", msg)
        self.assertIn("restart the session", msg)
        self.assertNotEqual((out.get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")
        self.assertNotIn("0.18.14", json.dumps(self.run_hook()))
        self.assertIn("0.18.14", self.run_hook(session="s2").get("systemMessage", ""))

    def test_the_same_or_a_newer_running_version_says_nothing(self):
        for v in ("0.18.20", "0.18.21"):
            with self.subTest(running=v):
                self.running(v)
                self.assertNotIn("is installed for this project", json.dumps(self.run_hook(session=v)))

    def test_the_install_for_this_project_decides(self):
        self.installs([{"scope": "project", "projectPath": str(self.other), "version": "0.18.30", "installPath": "x"},
                       {"scope": "local", "projectPath": str(self.repo), "version": "0.18.14", "installPath": "y"},
                       {"scope": "user", "version": "0.18.40", "installPath": "z"}])
        self.assertNotIn("is installed for this project", json.dumps(self.run_hook()))

    def test_nothing_is_said_when_it_cannot_be_known(self):
        cases = {"installs file not JSON": lambda: (self.home / ".claude" / "plugins" / "installed_plugins.json")
                 .write_text("{"),
                 "install has no version": lambda: self.installs([{"scope": "project", "projectPath": str(self.repo),
                                                                   "installPath": "x"}]),
                 "no plugin root": lambda: setattr(self, "plugin_root", None)}
        for name, make in cases.items():
            with self.subTest(name):
                make()
                self.assertNotIn("is installed for this project", json.dumps(self.run_hook(session=name)))

    def test_the_check_runs_no_git_and_reads_the_cwd_without_a_project_dir(self):
        # the suite's first run of 0.18.23 found the check asking git for the project's top folder: with a hung
        # git, every dispatch waited for it, past the hook's run budget. It now reads $CLAUDE_PROJECT_DIR, else
        # the cwd as given, and runs no git.
        self.project_dir = None
        self.slow_git("exec sleep 30")
        t0 = time.monotonic()
        out = self.run_hook(session="no-git")
        self.assertLess(time.monotonic() - t0, 5)
        self.assertIn("0.18.20 is installed for this project", out.get("systemMessage", ""))


def load_tests(loader, tests, pattern):
    # only this file's class: Fixture's own module holds the harness's tests
    return loader.loadTestsFromTestCase(TestStaleHooks)
