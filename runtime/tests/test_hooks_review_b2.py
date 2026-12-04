"""0.18.36, from the hooks-layer review of v0.18.35 (4 Dec):
1. seal-code commits in the working folder's repository; --repo only picks the project. 0.18.35 watched --repo's
   HEAD for the closing commit's once, so with --repo the once was never used. The once now watches the working
   folder's repository for seal-code.
2. `Stop line: 1.5k`, `120.000` or `90 000` read as 1, 120 or 90; `**Stop line:** 90,000` read as none, with no
   word. Only a clean number (90,000, 90000, 90k) is read, and a dispatch whose Stop line cannot be read is told so.
3. `${CLAUDE_PLUGIN_ROOT}` was replaced before quotes were judged, so a single-quoted one, or the literal text
   PLUGIN_ROOT/runtime/predict-gate.sh, counted as bakehouse's predict-gate. Now only the one the shell expands.
4. In a repository with no commit yet, a failed closing commit spent the once. Now it does not.
5. SubagentStop sent an agent at or past its stop line back to write files the stop-line hook then denies. Now it
   is let stop and the user is told what is missing.
"""
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_stop_line_hook as sl  # noqa: E402
from test_team_roles import Fixture  # noqa: E402

spec = importlib.util.spec_from_file_location("stop_line_mod", sl.HOOK)
stop_line_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stop_line_mod)
PG = '"${CLAUDE_PLUGIN_ROOT}/runtime/predict-gate.sh"'


class ClosingCommitOnce(sl.StopLine):
    def setUp(self):
        super().setUp()
        self.machine = self.tmp / "machine"

    def run_hook(self, d=None, raw=None):
        env = dict(os.environ, BAKEHOUSE_MACHINE_DIR=str(self.machine))
        p = subprocess.run([sys.executable, str(sl.HOOK)], input=json.dumps(d), capture_output=True, text=True,
                           timeout=20, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def call(self, command, agent, cwd):
        self.transcript("Stop line: 1,000\n", sl.usage(0, 0, 32602, 0))
        d = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
             "session_id": "sess", "transcript_path": str(self.main), "agent_id": agent,
             "agent_transcript_path": str(self.sub), "cwd": str(cwd)}
        return self.run_hook(d)

    def git(self, repo, *args, check=True):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
        if check:
            self.assertEqual(p.returncode, 0, p.stderr)
        return p.returncode

    def repo(self, name, born=True):
        r = self.tmp / name
        self.git(self.tmp, "init", "-q", str(r))
        if born:
            (r / "a").write_text("a\n")
            self.git(r, "add", "a")
            self.git(r, "commit", "-q", "-m", "base")
        return r

    def commit_in(self, r, name):
        (r / name).write_text("x\n")
        self.git(r, "add", name)
        self.git(r, "commit", "-q", "-m", "W-1: the change")

    def test_seal_code_with_repo_watches_the_working_folders_repository(self):
        work, other = self.repo("work"), self.repo("other")
        cmd = f'{PG} seal-code W-1 first --repo "{other}" -- -m "W-1: the change"'
        self.assertEqual(self.call(cmd, "one", work), "")
        self.commit_in(work, "b")  # where seal-code commits
        self.denied(self.call(cmd, "one", work))

    def test_a_failed_commit_in_a_repository_with_no_commit_keeps_the_once(self):
        r = self.repo("unborn", born=False)
        cmd = 'git commit -m "W-1: the first commit"'
        self.assertEqual(self.call(cmd, "two", r), "")
        self.assertNotEqual(self.git(r, "commit", "-q", "-m", "x", check=False), 0)  # nothing staged
        self.assertEqual(self.call(cmd, "two", r), "")
        self.commit_in(r, "b")
        self.denied(self.call(cmd, "two", r))

    def test_only_the_plugin_root_the_shell_expands_is_bakehouses(self):
        r = self.repo("work")
        tail = ' seal-code W-1 first -- -m "W-1: x"'
        self.denied(self.call("'${CLAUDE_PLUGIN_ROOT}/runtime/predict-gate.sh'" + tail, "three", r))
        self.denied(self.call("PLUGIN_ROOT/runtime/predict-gate.sh" + tail, "four", r))
        self.assertEqual(self.call(PG + tail, "five", r), "")
        self.assertEqual(self.call("${CLAUDE_PLUGIN_ROOT}/runtime/predict-gate.sh" + tail, "six", r), "")


class StopLineReading(unittest.TestCase):
    def test_only_a_clean_number_is_read(self):
        for text, want in (("Stop line: 100,000 tokens", 100000), ("Stop line: 90k", 90000),
                           ("Stop line: 90k tokens", 90000), ("Stop line: 90000\n", 90000),
                           ("Stop line: 30K\nmore", 30000), ("Stop line: 62,600", 62600),
                           ("Stop line: 1.5k tokens", None), ("Stop line: 120.000 tokens", None),
                           ("Stop line: 90 000 tokens", None), ("**Stop line:** 90,000", None),
                           ("Stop line: ~90k", None), ("stop line: 40,000 in prose", None)):
            with self.subTest(text=text):
                self.assertEqual(stop_line_mod.stop_line(text), want)


class DispatchNote(Fixture):
    def run_hook(self, prompt):
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(self.repo), "session_id": "s1",
             "tool_input": {"subagent_type": "general-purpose", "description": "x", "prompt": prompt}}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        return json.loads(p.stdout) if p.stdout.strip() else {}

    def test_a_stop_line_that_cannot_be_read_is_told(self):
        for prompt in ("Stop line: 1.5k\n", "**Stop line:** 90,000\n", "Stop line: 90 000 tokens\n"):
            with self.subTest(prompt=prompt):
                out = self.run_hook(prompt)
                self.assertIn("cannot read as tokens", out.get("systemMessage", ""))
                self.assertNotEqual((out.get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")

    def test_a_readable_line_or_prose_gets_no_such_note(self):
        for prompt in ("Stop line: 90k\n", "Look it up.\n", "stop line: 40,000 in prose\n"):
            with self.subTest(prompt=prompt):
                self.assertNotIn("cannot read as tokens", json.dumps(self.run_hook(prompt)))


class StopPastTheLine(Fixture):
    def stop(self, used):
        self.bpath.write_text(json.dumps({"owned": True, "reviews": "records/"}))
        t = self.repo / "t.jsonl"
        t.write_text(json.dumps({"message": {"content": "Review it.\nStop line: 1,000\n"}}) + "\n"
                     + json.dumps({"message": {"usage": {"input_tokens": used}}}) + "\n")
        d = {"hook_event_name": "SubagentStop", "agent_type": "reviewer", "agent_id": "r1",
             "agent_transcript_path": str(t), "cwd": str(self.repo)}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        return json.loads(p.stdout) if p.stdout.strip() else {}

    def test_an_agent_past_its_stop_line_is_let_stop_and_the_user_told(self):
        out = self.stop(5000)
        self.assertNotIn("decision", out)
        self.assertIn("stop line", out.get("systemMessage", ""))
        self.assertIn("records/<YYYY-MM-DD>", out.get("systemMessage", ""))

    def test_an_agent_under_its_stop_line_is_still_sent_back(self):
        self.assertEqual(self.stop(10).get("decision"), "block")


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' modules hold their own."""
    suite = unittest.TestSuite()
    for cls in (ClosingCommitOnce, StopLineReading, DispatchNote, StopPastTheLine):
        suite.addTests(cls(n) for n in sorted(cls.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
