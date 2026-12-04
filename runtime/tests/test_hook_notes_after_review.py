"""0.18.35, from the review of v0.18.34 (4 Dec): two hook notes that said the wrong thing.
1. A dispatch the agent-roles hook denies was still given the 0.18.27 stop-room note, which ends "The dispatch goes
   ahead." A denied dispatch gets no such note; an allowed one keeps it.
2. Since 0.18.24 a binding whose signal.codeRoots and records.codeRoots disagree makes locator.code_roots raise, and
   session-start's mainFollows notice swallowed it: the notice of missing engine commits vanished with no word.
   Session start now says why it cannot count them.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team_roles import Fixture  # noqa: E402
import test_main_follows as mf  # noqa: E402

RUNTIME = Path(__file__).resolve().parent.parent


class DeniedDispatchNote(Fixture):
    def run_hook(self, subagent_type, prompt):
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(self.repo), "session_id": "s1",
             "tool_input": {"subagent_type": subagent_type, "description": "x", "prompt": prompt}}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        return json.loads(p.stdout) if p.stdout.strip() else {}

    def test_a_denied_dispatch_is_not_told_it_goes_ahead(self):
        out = self.run_hook("role:no-such-role", "Stop line: 50,000\n")
        self.assertEqual((out.get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")
        self.assertNotIn("goes ahead", out.get("systemMessage", ""))

    def test_an_allowed_dispatch_keeps_the_note(self):
        out = self.run_hook("general-purpose", "Stop line: 50,000\n")
        self.assertIn("The dispatch goes ahead.", out.get("systemMessage", ""))


class DisagreeingRootsNotice(mf.MainFollows):
    binding = dict(mf.BINDING, records={"codeRoots": ["lib/"]})

    def test_session_start_says_why_it_cannot_count_engine_commits(self):
        self.on_main("engine change", {"src/engine.py": "e = 1\n"})
        rc, out = self.run_tool(["python3", str(RUNTIME / "session-start.py")],
                                env=dict(self.env, CLAUDE_PROJECT_DIR=str(self.repo)))
        self.assertEqual(rc, 0, out)
        self.assertIn("cannot count main's engine commits", out)
        self.assertIn("name different folders", out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' modules hold their own."""
    suite = unittest.TestSuite()
    for cls in (DeniedDispatchNote, DisagreeingRootsNotice):
        suite.addTests(cls(n) for n in sorted(cls.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
