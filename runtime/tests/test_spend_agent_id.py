"""0.18.8, from the first project: `spend.sh record --agent engineer` (a role, not an agent id) was refused as
"agent engineer is already recorded", which did not say what --agent takes. The refusal now says it takes the
agent's unique id from its completion notification, not its role.
Uses test_spend_and_save_report's fixture; only the tests defined here run from this file.
"""

import unittest

import test_spend_and_save_report as sr


class AgentId(sr.Spend):
    def test_a_second_record_under_one_name_says_agent_takes_the_agent_id(self):
        self.rec("engineer", 900)
        p = self.rec("engineer", 500, ok=False)
        self.assertNotEqual(p.returncode, 0)
        out = p.stdout + p.stderr
        self.assertIn("agent engineer is already recorded", out)
        self.assertIn("--agent takes the agent's unique id from its completion notification, not its role", out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    names = [n for n in AgentId.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(AgentId(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
