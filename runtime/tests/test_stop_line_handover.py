"""0.18.34: an agent stopped with a job still running hands it over in its report (the first project, 3 Dec note 3
and 4 Dec note 13: four agents stopped at their line with a 30 to 70 minute measurement or mutant job running, and
the PM finished each by hand). The stop-line deny reason, the engineer's prompt and the reviewer's prompt each ask
the report to list every job still running: its pid or output file, and the commands to run when it ends.
Uses test_stop_line_hook's fixture; only the tests defined here run from this file.
"""

import unittest
from pathlib import Path

import test_stop_line_hook as sl

ASK = "the commands to run when it ends"
AGENTS = Path(__file__).resolve().parents[2] / "agents"


class Handover(sl.StopLine):
    def test_the_deny_reason_asks_for_the_handover(self):
        self.transcript("Stop line: 1,000\n", sl.usage(0, 0, 32602, 0))
        reason = self.denied(self.run_hook())
        self.assertIn("still running", reason)
        self.assertIn(ASK, reason)

    def test_the_engineer_and_reviewer_prompts_ask_for_it(self):
        for name in ("engineer.md", "reviewer.md"):
            with self.subTest(agent=name):
                text = " ".join((AGENTS / name).read_text().split())
                self.assertIn("still running", text)
                self.assertIn(ASK, text)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other stop-line tests."""
    names = [n for n in Handover.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(Handover(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
