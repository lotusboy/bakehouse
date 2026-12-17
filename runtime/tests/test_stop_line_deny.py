"""BK52 fix round 1 (review F1): the agent-roles hook refuses a team dispatch whose prompt carries a brief and no
Stop line the stop-line hook reads (gate dispatch:stop-line), an unreadable line too, judged on the dispatch's own
subagent_type before the role: rewrite. Every other dispatch goes ahead. Standard library only; every test builds a
scratch project (test_team_roles' Fixture).
python3 -m unittest runtime/tests/test_stop_line_deny.py
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_team_roles as ttr  # noqa: E402

BRIEF = "Brief: ~/b.md\n"


class StopLineDeny(ttr.Fixture):
    def send(self, st, prompt, cwd=None):
        """The hook's PreToolUse answer for one Agent dispatch: (its permissionDecision, its reason, the
        subagent_type it goes ahead as)."""
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(cwd or self.repo),
             "tool_input": {"subagent_type": st, "description": "x", "prompt": prompt}}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        h = (json.loads(p.stdout) if p.stdout.strip() else {}).get("hookSpecificOutput") or {}
        return (h.get("permissionDecision"), h.get("permissionDecisionReason") or "",
                (h.get("updatedInput") or {}).get("subagent_type"))

    def test_a_team_dispatch_with_a_brief_and_no_stop_line_is_denied(self):
        # role:code-review is rewritten to general-purpose: the deny judges the dispatch's own type (review M3)
        decision, reason, _ = self.send("role:code-review", BRIEF)
        self.assertEqual(decision, "deny")
        self.assertIn("has no Stop line", reason)
        self.assertIn("`Stop line: 90,000`", reason)
        self.assertIn("a line only in a brief file is not read", reason)

    def test_an_unreadable_stop_line_is_denied_too(self):
        decision, reason, _ = self.send("role:code-review", BRIEF + "Stop line: 1.5k\n")
        self.assertEqual(decision, "deny")
        self.assertIn("cannot read as tokens", reason)

    def test_a_readable_stop_line_goes_ahead(self):
        decision, _, st = self.send("role:code-review", BRIEF + "Stop line: 90,000\n")
        self.assertNotEqual(decision, "deny")
        self.assertEqual(st, "general-purpose")

    def test_other_dispatches_go_ahead(self):
        for st, prompt, cwd in (("general-purpose", BRIEF, None), ("role:code-review", "Look it up.\n", None),
                                ("role:code-review", BRIEF, self.other)):
            with self.subTest(st=st, prompt=prompt, cwd=cwd):
                self.assertNotEqual(self.send(st, prompt, cwd)[0], "deny")


if __name__ == "__main__":
    unittest.main()
