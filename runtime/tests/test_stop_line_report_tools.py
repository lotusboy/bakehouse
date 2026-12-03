"""0.18.17, from 0.18.16's live check (2026-12-03 09:02, two agents with `Stop line: 1,000`): the stop-line hook
denied `echo two` as it should, then also denied SubagentHandback, the tool a background agent sends its report
with, 3 and 4 times. The report never reached the PM. Past the stop line, the tools that deliver a report
(SubagentHandback, SendMessage) are let through, and the deny reason names them.
Uses test_stop_line_hook's fixture; only the tests defined here run from this file.
"""

import json
import unittest

import test_stop_line_hook as sl


class ReportTools(sl.StopLine):
    def call(self, tool):
        self.transcript("Stop line: 1,000\n", sl.usage(0, 0, 32602, 0))
        d = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"message": "report"},
             "session_id": "sess", "transcript_path": str(self.main), "agent_id": "abc123"}
        return self.run_hook(d)

    def test_subagent_handback_is_let_through_past_the_stop_line(self):
        self.assertEqual(self.call("SubagentHandback"), "")

    def test_send_message_is_let_through_past_the_stop_line(self):
        self.assertEqual(self.call("SendMessage"), "")

    def test_other_tools_are_still_denied_and_the_reason_names_the_report_tool(self):
        reason = self.denied(self.call("Bash"))
        self.assertIn("32,602", reason)
        self.assertIn("SubagentHandback", reason)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other stop-line tests."""
    names = [n for n in ReportTools.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(ReportTools(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
