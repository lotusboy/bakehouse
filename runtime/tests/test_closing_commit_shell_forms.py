"""0.18.35: the stop-line hook's one closing commit (0.18.33), judged the way the shell will run it (review of
v0.18.34, 4 Dec). Before: the check split the command with shlex, which expands nothing, so a brace, glob, tilde or
backslash outside quotes passed and the shell then turned it into other words (`git -C {.,-c,core.editor=x} commit`
ran a command; `-m {x,--amend}` amended); a quoted message holding ( ) & < > or a second line was denied; the once
was spent before the commit ran, so a failed commit used it up; any file named predict-gate.sh passed; `git commit`
with no message passed; seal-code's --repo was taken only after the two positionals.
Uses test_stop_line_hook's fixture; only the tests defined here run from this file.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

import test_stop_line_hook as sl

SIBLING = Path(sl.HOOK).resolve().parent / "predict-gate.sh"


class ShellForms(sl.StopLine):
    def setUp(self):
        super().setUp()
        self.machine = self.tmp / "machine"
        self.n = 0

    def run_hook(self, d=None, raw=None):
        env = dict(os.environ, BAKEHOUSE_MACHINE_DIR=str(self.machine))
        p = subprocess.run([sys.executable, str(sl.HOOK)], input=json.dumps(d), capture_output=True, text=True,
                           timeout=20, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def call(self, command, agent=None, cwd=None):
        if agent is None:
            self.n += 1
            agent = f"agent{self.n}"
        self.transcript("Stop line: 1,000\n", sl.usage(0, 0, 32602, 0))
        d = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
             "session_id": "sess", "transcript_path": str(self.main), "agent_id": agent,
             "agent_transcript_path": str(self.sub)}
        if cwd:
            d["cwd"] = str(cwd)
        return self.run_hook(d)

    def git(self, repo, *args, check=True):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
        if check:
            self.assertEqual(p.returncode, 0, p.stderr)
        return p.returncode

    def test_shell_expansion_outside_quotes_is_denied(self):
        for cmd in ("git -C {.,-c,core.editor=touch\\ X} commit -m x", "git commit -m {x,--amend}",
                    "git commit -m {x,-a}", "git commit -m {x,unstaged.txt}", "git commit -m *", "git commit -m x?",
                    "git commit -m [ab]", "git -C ~ commit -m x", "git commit -m x\\ --amend", "git commit -m x #c"):
            with self.subTest(cmd=cmd):
                self.denied(self.call(cmd))

    def test_a_quoted_message_may_hold_brackets_operators_and_lines(self):
        for cmd in ('git commit -m "W-1: fix the parser (round first)"', 'git commit -m "W-1: tests & docs <a>"',
                    'git commit -m "W-1: the fix\n\nCo-Authored-By: x"', "git commit -m 'W-1: costs $5 {a,b} *'",
                    'git commit -m "W-1: a {b,c} * ~"'):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.call(cmd), "")

    def test_what_double_quotes_still_expand_is_denied(self):
        for cmd in ('git commit -m "W-1: $(touch X)"', 'git commit -m "W-1: `touch X`"', 'git commit -m "a\\"b"'):
            with self.subTest(cmd=cmd):
                self.denied(self.call(cmd))

    def test_the_deny_reason_says_what_shape_a_closing_commit_takes(self):
        self.assertIn("outside quotes", self.denied(self.call("git commit -m {x,--amend}")))

    def test_a_failed_commit_does_not_spend_the_once(self):
        repo = self.tmp / "repo"
        self.git(self.tmp, "init", "-q", str(repo))
        (repo / "a").write_text("a\n")
        self.git(repo, "add", "a")
        self.git(repo, "commit", "-q", "-m", "base")
        cmd = 'git commit -m "W-1: the fix"'
        self.assertEqual(self.call(cmd, agent="one", cwd=repo), "")
        self.assertNotEqual(self.git(repo, "commit", "-q", "-m", "W-1: the fix", check=False), 0)  # nothing staged
        self.assertEqual(self.call(cmd, agent="one", cwd=repo), "")  # HEAD did not move: the once is still there
        (repo / "b").write_text("b\n")
        self.git(repo, "add", "b")
        self.git(repo, "commit", "-q", "-m", "W-1: the fix")
        self.denied(self.call(cmd, agent="one", cwd=repo))  # HEAD moved: it was used

    def test_the_once_follows_git_dash_c_to_its_repository(self):
        repo = self.tmp / "other repo"
        self.git(self.tmp, "init", "-q", str(repo))
        (repo / "a").write_text("a\n")
        self.git(repo, "add", "a")
        self.git(repo, "commit", "-q", "-m", "base")
        cmd = f'git -C "{repo}" commit -m "W-1: the fix"'
        self.assertEqual(self.call(cmd, agent="two", cwd=self.tmp), "")
        self.assertEqual(self.call(cmd, agent="two", cwd=self.tmp), "")  # the commit never ran
        (repo / "b").write_text("b\n")
        self.git(repo, "add", "b")
        self.git(repo, "commit", "-q", "-m", "W-1: the fix")
        self.denied(self.call(cmd, agent="two", cwd=self.tmp))

    def test_only_bakehouses_own_predict_gate_is_seal_code(self):
        tail = ' seal-code W-1 first -- -m "W-1: the change"'
        self.denied(self.call("/tmp/x/predict-gate.sh" + tail))
        self.denied(self.call("./predict-gate.sh" + tail))
        self.assertEqual(self.call(f'"{SIBLING}"' + tail), "")
        self.assertEqual(self.call('"${CLAUDE_PLUGIN_ROOT}/runtime/predict-gate.sh"' + tail), "")

    def test_a_commit_needs_a_message(self):
        for cmd in ("git commit", "git commit -q", "git commit --trailer 'a: b'",
                    '"${CLAUDE_PLUGIN_ROOT}/runtime/predict-gate.sh" seal-code W-1 first -- -q'):
            with self.subTest(cmd=cmd):
                self.denied(self.call(cmd))

    def test_seal_code_takes_repo_where_argparse_does(self):
        pg = '"${CLAUDE_PLUGIN_ROOT}/runtime/predict-gate.sh" seal-code '
        for args in ("--repo /d W-1 first", "W-1 --repo /d first", "W-1 first --repo=/d", "--repo=/d W-1 first"):
            with self.subTest(args=args):
                self.assertEqual(self.call(pg + args + ' -- -m "W-1: x"'), "")
        for args in ("W-1 first extra", "W-1", "W-1 first --repo", "W-1 first --other x"):
            with self.subTest(args=args):
                self.denied(self.call(pg + args + ' -- -m "W-1: x"'))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other stop-line tests."""
    names = [n for n in ShellForms.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(ShellForms(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
