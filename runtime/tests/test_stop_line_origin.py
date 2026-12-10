"""BK25 (BK4's field, architect Q4): the parent's message is known by origin.kind "coordinator", a harness field that
is not documented. When the hook stops an agent, a later user line whose string text names a stop line under an
origin kind other than coordinator, peer or task-notification, or with no origin or kind, is named in one clause of
the deny reason, so a renamed field is seen, not ignored. Such a line still never sets the line. Standard library
only; borrows test_stop_line_message's transcript helpers."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_stop_line_message as tsm  # noqa: E402

CLAUSE = ("A later message naming a stop line came with origin kind '{}', which this hook does not read as your "
          "parent's, so it did not change the line above: say so in your report.")


class UnknownOrigin(tsm.unittest.TestCase):
    setUp, transcript, d, run_hook = (tsm.LaterMessage.setUp, tsm.LaterMessage.transcript, tsm.LaterMessage.d,
                                      tsm.LaterMessage.run_hook)

    def test_a_stop_line_under_an_unknown_kind_is_named_in_one_clause(self):
        self.transcript("Stop line: 100,000\n", tsm.parent("Stop line: 500,000\n", kind="supervisor"),
                        tsm.usage(150_000))
        reason = self.run_hook() or ""
        self.assertIn("stop line of 100,000", reason)
        self.assertEqual(reason.count(CLAUSE.format("supervisor")), 1, reason)
        self.assertEqual(reason.count("origin kind"), 1)

    def test_a_stop_line_with_no_origin_or_no_kind_is_named_as_none(self):
        no_kind = tsm.parent("Stop line: 500,000\n", kind="x")
        no_kind["origin"] = {"from": "somewhere"}
        for other in (tsm.parent("Stop line: 500,000\n", None), no_kind):
            with self.subTest(origin=other.get("origin")):
                self.transcript("Stop line: 100,000\n", other, tsm.usage(150_000))
                self.assertIn(CLAUSE.format("none"), self.run_hook() or "")

    def test_the_known_kinds_and_a_tool_result_add_no_clause(self):
        for other in (tsm.parent("Stop line: 120,000\n"), tsm.parent("Stop line: 500,000\n", kind="peer"),
                      tsm.parent("Stop line: 500,000\n", kind="task-notification"),
                      tsm.tool_result("The brief says:\nStop line: 500,000\n")):
            with self.subTest(other=other):
                self.transcript("Stop line: 100,000\n", other, tsm.usage(150_000))
                reason = self.run_hook() or ""
                self.assertIn("at or past the stop line", reason)
                self.assertNotIn("origin kind", reason)

    def test_an_unknown_kind_message_with_no_stop_line_adds_no_clause(self):
        self.transcript("Stop line: 100,000\n", tsm.parent("Carry on.\n", kind="supervisor"), tsm.usage(150_000))
        self.assertNotIn("origin kind", self.run_hook() or "")

    def test_the_latest_unknown_kind_is_the_one_named(self):
        self.transcript("Stop line: 100,000\n", tsm.parent("Stop line: 300,000\n", kind="first"),
                        tsm.parent("Stop line: 400,000\n", kind="second"), tsm.usage(150_000))
        reason = self.run_hook() or ""
        self.assertIn(CLAUSE.format("second"), reason)
        self.assertNotIn("'first'", reason)

    def test_an_agent_under_its_line_hears_nothing(self):
        self.transcript("Stop line: 200,000\n", tsm.parent("Stop line: 100,000\n", kind="supervisor"),
                        tsm.usage(150_000))
        self.assertIsNone(self.run_hook())


if __name__ == "__main__":
    unittest.main()
