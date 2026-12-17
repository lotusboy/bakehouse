"""BK52: stop-line.py writes one mark per agent, line and count under the machine folder's stop-line-notice/ and one
per agent under stop-line-commit/, and nothing deleted them. At an agent's final SubagentStop the agent-roles hook
sweeps marks in both folders older than 7 days; an agent's fresh marks stay, sent back or stopped (review F2: a parent
may resume it). Standard library only; every test builds a scratch project
(test_team_roles' Fixture).
python3 -m unittest runtime/tests/test_stop_line_marks.py
"""

import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_team_roles as ttr  # noqa: E402

DAY = 86_400


class StopLineMarks(ttr.Fixture):
    def marks(self, agent, age_days=0):
        """The marks stop-line.py writes for `agent`: two notices (a line and a raised one) and the closing commit."""
        made = [self.machine / "stop-line-notice" / f"{agent}-90000-0", self.machine / "stop-line-notice" /
                f"{agent}-120000-1", self.machine / "stop-line-commit" / agent]
        for f in made:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("")
            if age_days:
                t = time.time() - age_days * DAY
                os.utime(f, (t, t))
        return made

    def test_a_final_stop_keeps_the_agents_fresh_marks(self):
        mine = self.marks("a1")  # a parent may resume it: its once-only notice and closing commit hold (review F2)
        self.assertEqual(self.stop(cwd=str(self.other), agent_id="a1"), "")  # nothing to check: a final stop
        self.assertEqual([f for f in mine if f.exists()], mine)

    def test_a_sent_back_agent_keeps_its_marks(self):
        mine = self.marks("a1")
        self.assertIn('"decision": "block"', self.stop(agent_id="a1"))  # a reviewer with no run record is sent back
        self.assertEqual([f for f in mine if f.exists()], mine)

    def test_a_mark_older_than_7_days_is_swept(self):
        old, recent = self.marks("b2", age_days=8), self.marks("c3", age_days=6)
        self.stop(cwd=str(self.other), agent_id="a1")
        self.assertEqual([f for f in old if f.exists()], [])
        self.assertEqual([f for f in recent if f.exists()], recent)

    def test_a_fresh_mark_of_another_agent_is_kept(self):
        self.marks("a1")
        other = self.marks("a1x") + self.marks("a1-1")  # names that start with the stopping agent's
        self.stop(cwd=str(self.other), agent_id="a1")
        self.assertEqual([f for f in other if f.exists()], other)


if __name__ == "__main__":
    unittest.main()
