"""0.18.33: past the stop line, the stop-line hook lets through one closing commit of work already staged, once per
agent (the first project, 3 Dec note 4: two agents stopped between staging and committing, and the PM rescued
their work by hand). Only a plain `git commit` with no -a, --all, pathspec, --amend or shell operators, or a
`predict-gate.sh seal-code` call, is let through; a second one, or anything else, is denied as before.
Uses test_stop_line_hook's fixture; only the tests defined here run from this file.
"""

import json
import os
import subprocess
import sys
import unittest

import test_stop_line_hook as sl


class ClosingCommit(sl.StopLine):
    def setUp(self):
        super().setUp()
        self.machine = self.tmp / "machine"

    def run_hook(self, d=None, raw=None):
        env = dict(os.environ, BAKEHOUSE_MACHINE_DIR=str(self.machine))
        p = subprocess.run([sys.executable, str(sl.HOOK)], input=json.dumps(d), capture_output=True, text=True,
                           timeout=20, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def call(self, command, agent="abc123", past=True):
        self.transcript("Stop line: 1,000\n", sl.usage(0, 0, 32602 if past else 10, 0))
        d = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
             "session_id": "sess", "transcript_path": str(self.main), "agent_id": agent,
             "agent_transcript_path": str(self.sub)}
        return self.run_hook(d)

    def test_one_plain_commit_of_staged_work_is_let_through_then_no_more(self):
        self.assertEqual(self.call('git commit -q -m "W-1: the fix"'), "")
        reason = self.denied(self.call('git commit -m "W-1: more"'))
        self.assertIn("closing commit", reason)

    def test_seal_code_is_a_closing_commit(self):
        cmd = '"${CLAUDE_PLUGIN_ROOT}/runtime/predict-gate.sh" seal-code W-1 first -- -q -m "W-1: the change"'
        self.assertEqual(self.call(cmd), "")

    def test_git_c_and_a_trailer_are_allowed(self):
        self.assertEqual(self.call('git -C /tmp/x commit -m "W-1: fix" --trailer "Prediction-approved: d1"'), "")

    def test_anything_else_is_denied(self):
        for cmd in ("git commit -a -m x", "git commit --all -m x", "git commit -am x", "git commit -m x src/a.py",
                    "git commit --amend -m x", "git add -A && git commit -m x", "git commit -m x; rm -rf y",
                    "git commit -m $(cat f)", "git commit -m x | tee", "git push", "ls", "git commit -F msg.txt",
                    "git commit -m x --no-verify", 'git commit -m "unclosed'):
            with self.subTest(cmd=cmd):
                self.denied(self.call(cmd, agent=f"a{abs(hash(cmd))}"))

    def test_before_the_line_nothing_changes_and_no_marker_is_spent(self):
        self.assertEqual(self.call("git commit -m x", past=False), "")
        self.assertEqual(self.call("git commit -m x"), "")  # the one closing commit is still there

    def test_each_agent_has_its_own(self):
        self.assertEqual(self.call("git commit -m x", agent="one"), "")
        self.assertEqual(self.call("git commit -m x", agent="two"), "")

    def test_the_deny_reason_names_the_closing_commit(self):
        self.assertIn("one closing commit", self.denied(self.call("ls")))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other stop-line tests."""
    names = [n for n in ClosingCommit.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(ClosingCommit(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
