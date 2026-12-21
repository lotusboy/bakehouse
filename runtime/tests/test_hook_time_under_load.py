"""The agent-roles hook gives a slow project locator time to answer (0.18.22; backlog item 9).

Under load (load averages of 11 to 24), the locator took longer than its 2 s limit, and the hook refused the
dispatch: six refusals in one project on 3 December, each costing 15 to 60 minutes. The 2 s limit and the
hook's 6 s run budget were bakehouse's own, set for a harness that was thought to stop a hook at 10 s; Claude
Code gives a command hook 600 s by default, and a plugin's hooks.json may set its own `timeout`. Now one locator
call has 10 s, the run has 30 s, and hooks.json gives each agent-roles hook 60 s, so the hook always answers
before the harness would cancel it."""
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team_roles import DecisionFixture  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent
RUNTIME = ROOT / "runtime"


def constant(name, file):
    for line in (RUNTIME / file).read_text().splitlines():
        if line.startswith(f"{name} = "):
            return float(line.split("=", 1)[1].split("#", 1)[0])
    raise AssertionError(f"{name} not in {file}")


class TestTheBudgets(unittest.TestCase):
    def test_the_locator_and_run_limits(self):
        self.assertEqual(constant("RESOLVE_TIMEOUT", "team_roles.py"), 10)
        self.assertEqual(constant("RUN_BUDGET_S", "agent-roles.py"), 30)

    def test_hooks_json_gives_each_agent_roles_hook_more_than_its_run(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]
        found = [h for event in hooks.values() for group in event for h in group["hooks"]
                 if "agent-roles.py" in h["command"]]
        self.assertEqual(len(found), 3)
        for h in found:
            with self.subTest(command=h["command"]):
                self.assertEqual(h.get("timeout"), 60)
                self.assertGreater(h["timeout"], constant("RUN_BUDGET_S", "agent-roles.py"))


class TestASlowLocatorAnswers(DecisionFixture):
    def test_a_locator_taking_3_seconds_is_not_refused(self):
        # before 0.18.22 this was refused: "did not answer within 2.0 s"
        self.slow_git("sleep 3")
        t0 = time.monotonic()
        got, text = self.decide("role:architect", "Review T7.\n", self.repo)
        self.assertEqual(got, "ok", text)
        self.assertGreaterEqual(time.monotonic() - t0, 3)

    def test_a_reviewer_with_a_record_folder_line_gets_its_verdict_under_a_slow_git(self):
        # BK64 (61): a slow git no longer refuses this reviewer; it gets the verdict a fast git gives, inside the run.
        # Each --show-toplevel takes 2.5 s here: at 3 s the run ended about 3.5 s before its deadline, too close for
        # a loaded machine (review F2). At 2.5 s main 20c811d passes too, so this is a smoke test; the pin that fails
        # on main is the call count, test_bk64_dispatch_hook.TestTheCallsBeforeTheVerdict (12 calls on main, 7 now).
        prompt = f"Review T7.\nWork order T7: x\nStop line: 90,000\nRecord folder: {self.rf}/\n"
        fast = self.decide("role:change:reviewer", prompt, self.repo)
        self.assertEqual(fast[0], "ok", fast[1])
        self.slow_git("sleep 2.5")
        self.assertEqual(self.decide("role:change:reviewer", prompt, self.repo), fast)


def load_tests(loader, tests, pattern):
    # only this file's classes: DecisionFixture's own module holds the harness's tests
    suite = unittest.TestSuite()
    for cls in (TestTheBudgets, TestASlowLocatorAnswers):
        suite.addTests(loader.loadTestsFromTestCase(cls))
    return suite
