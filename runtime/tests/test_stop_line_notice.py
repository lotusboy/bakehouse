"""BK27 (the audit's F10, amendment 1): an agent could not see its stop line coming, so it stopped before its last
check (BK26's architect). When an agent's spend is at or above 80% of its stop line and below it, the stop-line hook
gives it one line of text through PreToolUse hookSpecificOutput.additionalContext, with no permissionDecision key, so
the call goes on as it would have. Once per stop line given: one mark per agent, line and count of
the parent's messages that set a line, stop-line-notice/<agent id>-<line>-<count> in the machine folder, never
rewritten, so two calls at once give one notice (the first review's F1) and a raised or lowered line, even back to
a value noticed before, gives a new notice (the blind review's F1). A mark that cannot be written gives no
notice. The report tools get none. The denial at the line says the parent can continue the agent.
Uses test_stop_line_hook's fixture and test_stop_line_message's parent(); only the tests defined here run from this
file. Standard library only."""

import json
import os
import subprocess
import sys
import unittest

import test_stop_line_hook as sl
import test_stop_line_message as tsm

NOTICE = ("bakehouse stop-line: this agent has used {used:,} of its stop line of {limit:,} tokens; {left:,} are left. "
          "Finish the check in hand, write your record, and send your report before the line; at the line every tool "
          "call except the report, and one closing commit of work already staged, is denied.")
CONTINUE = ("Your parent can continue you with a higher stop line: name in your report what is left undone and what "
            "you would do next.")


class Notice(sl.StopLine):
    def setUp(self):
        super().setUp()
        self.machine = self.tmp / "machine"

    def call(self, used, *later, tool="Bash", agent="abc123", line="100,000"):
        return self.calls(used, *later, tool=tool, agent=agent, line=line)[0]

    def calls(self, used, *later, tool="Bash", agent="abc123", line="100,000", at_once=1):
        """`at_once` hook processes started together for one agent, as Claude Code runs parallel tool calls."""
        self.transcript(f"Stop line: {line}\n", *later, sl.usage(0, 0, used, 0))
        d = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"command": "ls"},
             "session_id": "sess", "transcript_path": str(self.main), "agent_id": agent,
             "agent_transcript_path": str(self.sub), "cwd": str(self.tmp)}
        env = dict(os.environ, BAKEHOUSE_MACHINE_DIR=str(self.machine))
        given = self.tmp / "hook-input.json"
        given.write_text(json.dumps(d))
        ps = []
        for _ in range(at_once):  # each reads its input from a file, so all run together, none waits for a pipe
            with open(given) as stdin:
                ps.append(subprocess.Popen([sys.executable, str(sl.HOOK)], stdin=stdin, stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE, text=True, env=env))
        outs = []
        for p in ps:
            out, err = p.communicate(timeout=20)
            self.assertEqual((p.returncode, err), (0, ""))
            outs.append(out.strip())
        return outs

    def notice(self, out):
        self.assertTrue(out, "expected a notice, got no output")
        o = json.loads(out)
        self.assertEqual(list(o), ["hookSpecificOutput"])
        h = o["hookSpecificOutput"]
        self.assertEqual(sorted(h), ["additionalContext", "hookEventName"])  # no permissionDecision: the call goes on
        self.assertEqual(h["hookEventName"], "PreToolUse")
        return h["additionalContext"]

    def test_at_80_to_99_percent_the_notice_carries_the_figures_and_no_permission_decision(self):
        for used in (80_000, 85_000, 99_999):
            with self.subTest(used=used):
                self.assertEqual(self.notice(self.call(used, agent=f"a{used}")),
                                 NOTICE.format(used=used, limit=100_000, left=100_000 - used))

    def test_a_second_call_is_silent(self):
        self.notice(self.call(85_000))
        self.assertEqual(self.call(90_000), "")

    def test_two_calls_at_once_give_one_notice(self):
        for n in range(30):  # the old rewritten mark gave two notices in about half of the trials of two calls
            with self.subTest(trial=n):
                outs = self.calls(85_000, agent=f"par{n}", at_once=6)
                self.assertEqual(len([o for o in outs if o]), 1, outs)

    def test_a_lowered_line_gives_a_new_notice(self):
        self.notice(self.call(85_000))
        lowered = tsm.parent("Stop line: 90,000\n")
        self.assertIn("of its stop line of 90,000 tokens; 4,000 are left", self.notice(self.call(86_000, lowered)))
        self.assertEqual(self.call(87_000, lowered), "")

    def test_a_line_lowered_back_to_a_noticed_value_gives_a_new_notice(self):
        self.notice(self.call(85_000))
        raised = tsm.parent("Stop line: 110,000\n")
        self.assertIn("20,000 are left", self.notice(self.call(90_000, raised)))
        back = tsm.parent("Stop line: 100,000\n")
        self.assertIn("of its stop line of 100,000 tokens; 8,000 are left", self.notice(self.call(92_000, raised, back)))
        self.assertEqual(self.call(93_000, raised, back), "")

    def test_below_80_percent_is_silent_and_spends_no_notice(self):
        self.assertEqual(self.call(79_999), "")
        self.assertEqual(list((self.machine / "stop-line-notice").glob("abc123*")), [])
        self.notice(self.call(80_000))

    def test_a_raised_line_gives_a_new_notice(self):
        self.notice(self.call(85_000))
        raised = tsm.parent("Stop line: 200,000\n")
        self.assertIn("of its stop line of 200,000 tokens; 30,000 are left", self.notice(self.call(170_000, raised)))
        self.assertEqual(self.call(180_000, raised), "")

    def test_the_report_tools_get_none(self):
        for tool in ("SubagentHandback", "SendMessage"):
            with self.subTest(tool=tool):
                self.assertEqual(self.call(85_000, tool=tool), "")
        self.notice(self.call(85_000))  # the report tools spent no notice

    def test_the_denial_holds_the_continue_words(self):
        reason = self.denied(self.call(100_000))
        self.assertIn(CONTINUE, reason)
        self.assertNotIn("origin kind", reason)  # test_stop_line_origin counts that clause once

    def test_an_unwritable_mark_gives_no_notice_and_no_error(self):
        self.machine.write_text("a file where the machine folder should be")
        self.assertEqual(self.call(85_000), "")


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's modules hold the other stop-line tests."""
    names = [n for n in Notice.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(Notice(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
