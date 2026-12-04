"""0.18.27: at an agent dispatch, the agent-roles hook tells the user when the prompt's stop line leaves less than
30,000 tokens above an agent's start load (about 32,600: its instructions and tools, measured 2026-12-03), so a line
under 62,600 is noted. A second project's reviewer had a 50,000 line, about 17,000 of its own, and stopped before
writing its records. The note never refuses or changes the dispatch; a prompt with no stop line, or a line with
room, gets none."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team_roles import Fixture  # noqa: E402

SAID = "leaves about"


class TestStopLineRoom(Fixture):
    def run_hook(self, prompt, tool="Agent", session="s1"):
        d = {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(self.repo), "session_id": session,
             "tool_input": {"subagent_type": "general-purpose", "description": "x", "prompt": prompt}}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        self.assertEqual(p.stderr, "")
        return json.loads(p.stdout) if p.stdout.strip() else {}

    def test_a_line_with_little_room_is_noted_every_time_and_never_refused(self):
        for _ in range(2):
            out = self.run_hook("Review the change.\nStop line: 50,000\n")
            msg = out.get("systemMessage", "")
            self.assertIn("the dispatch prompt's stop line, 50,000, leaves about 17,400 tokens above an agent's "
                          "start load (about 32,600: its instructions and tools)", msg)
            self.assertIn("62,600", msg)
            self.assertNotEqual((out.get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")

    def test_a_line_at_or_below_the_start_load_is_noted_as_leaving_none(self):
        msg = self.run_hook("Stop line: 30k\n").get("systemMessage", "")
        self.assertIn("the dispatch prompt's stop line, 30,000, leaves no tokens above an agent's start load", msg)

    def test_a_line_with_room_or_no_line_adds_nothing(self):
        for prompt in ("Stop line: 62,600\n", "Stop line: 90k\n", "Look it up.\n", "stop line: 40,000 in prose\n"):
            with self.subTest(prompt=prompt):
                self.assertNotIn(SAID, json.dumps(self.run_hook(prompt)))

    def test_only_an_agent_dispatch_is_read(self):
        self.assertNotIn(SAID, json.dumps(self.run_hook("Stop line: 40,000\n", tool="Bash")))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other hook tests."""
    names = [n for n in TestStopLineRoom.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(TestStopLineRoom(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
