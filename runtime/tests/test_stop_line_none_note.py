"""BK53: a team dispatch whose prompt has no Stop line and names no brief (so the dispatch:stop-line deny lets it
through) goes ahead with one note saying it runs with no limit, naming the form `Stop line: 90,000`. A general-purpose
dispatch, a fork, a dispatch from an unbound repository, and a prompt with a readable line get no such note.
Standard library only; every test builds a scratch project (test_team_roles' Fixture).
python3 -m unittest runtime/tests/test_stop_line_none_note.py
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_team_roles as ttr  # noqa: E402

INLINE = "Review PR 34 on branch fix/x. Read docs/TRACKER.md, BK52.\n"  # the blind review's prompt (N1)
NO_LIMIT = "runs with no limit"


class NoStopLineNote(ttr.Fixture):
    def send(self, st, prompt, cwd=None):
        """The hook's PreToolUse answer for one Agent dispatch: (its permissionDecision, what the user is told)."""
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(cwd or self.repo),
             "tool_input": {"subagent_type": st, "description": "x", "prompt": prompt}}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        out = json.loads(p.stdout) if p.stdout.strip() else {}
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision"), out.get("systemMessage") or ""

    def test_a_team_dispatch_with_no_stop_line_and_no_brief_gets_one_note(self):
        for st in ("role:code-review", "reviewer"):  # a role: dispatch; an agent the shipped table lists
            with self.subTest(st=st):
                decision, said = self.send(st, INLINE)
                self.assertNotEqual(decision, "deny")
                self.assertEqual(said.count(NO_LIMIT), 1, said)
                self.assertIn("`Stop line: 90,000`", said)
                self.assertIn("The dispatch goes ahead with no limit.", said)

    def test_no_note_for_other_dispatches(self):
        for st, prompt, cwd in (("general-purpose", INLINE, None), ("fork", INLINE, None),
                                ("role:code-review", INLINE, self.other),
                                ("role:code-review", INLINE + "Stop line: 90,000\n", None)):
            with self.subTest(st=st, cwd=cwd, prompt=prompt):
                decision, said = self.send(st, prompt, cwd)
                self.assertNotEqual(decision, "deny")
                self.assertNotIn(NO_LIMIT, said)

    def test_a_denied_dispatch_gets_no_note(self):  # the deny's scope and reason stand; a denial says no goes ahead
        decision, said = self.send("role:code-review", "Brief: ~/b.md\n" + INLINE)
        self.assertEqual(decision, "deny")
        self.assertNotIn(NO_LIMIT, said)


if __name__ == "__main__":
    unittest.main()
