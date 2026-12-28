"""BK82: two refusals say what to change. (1) the always-run refusal names the `Brief:` line when the prompt has none; (2) the mutation runner's timed-out control names the binding keys that hold its limit.
Standard library only; scratch folders in a temporary folder.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_mutate as tm  # noqa: E402
from test_agent_roles_run_mode import DID  # noqa: E402
from test_bk66_pins import PinDispatchWithNoList  # noqa: E402

NO_BRIEF_LINE = (" No line of the prompt starts `Brief:` with a full path, so the prompt alone was checked: a brief "
                 "file is read from such a line (`Brief: <path>`, the path starting `~` or `/`), and a path inside a "
                 "sentence is not read.")


class AlwaysRunRefusalNamesTheBriefLine(PinDispatchWithNoList):
    def reason(self, extra=""):
        self.bind(alwaysRunTests=["tests/test_guard.py"])
        self.mode("fast")
        out = self.dispatch_brief("role:change:engineer", self.BRIEF + extra)
        hso = out["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "deny")
        return hso["permissionDecisionReason"]

    def test_no_brief_line_ends_with_the_new_sentence(self):
        brief = self.repo.parent / "brief.md"
        brief.write_text("Always run: tests/test_guard.py\n")
        reason = self.reason(f"\nRead the brief at {brief} first.")
        self.assertTrue(reason.endswith("and dispatch again." + NO_BRIEF_LINE), reason)

    def test_a_brief_file_that_was_read_adds_no_sentence(self):
        brief = self.repo.parent / "brief.md"
        brief.write_text("Nothing to run.\n")
        reason = self.reason(f"\nBrief: {brief}")
        self.assertTrue(reason.endswith("and dispatch again."), reason)

    def test_a_brief_file_that_cannot_be_read_keeps_only_the_f2_sentence(self):
        reason = self.reason(f"\nBrief: {self.repo.parent / 'gone.md'}")
        self.assertTrue(reason.endswith("check the path on its Brief: line."), reason)
        self.assertNotIn("No line of the prompt", reason)

    def test_a_prompt_that_is_not_text_is_refused_with_the_reason_as_before(self):
        self.bind(alwaysRunTests=["tests/test_guard.py"])
        self.mode("fast")
        for name, extra in (("null", {"prompt": None}), ("no prompt key", {})):
            with self.subTest(prompt=name):
                d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(self.repo),
                     "tool_input": {"subagent_type": "role:change:engineer", "description": "x", **extra}}
                p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                                   env=self.env())
                self.assertTrue(p.stdout.strip(), p.stderr)
                hso = json.loads(p.stdout)["hookSpecificOutput"]
                self.assertEqual(hso["permissionDecision"], "deny")
                self.assertEqual(hso["permissionDecisionReason"], (
                    f"bakehouse agent-roles: the running mode fast (decision {DID}) has engineer_tests touched, and "
                    "this change engineer's dispatch does not name tests/test_guard.py, which the binding's "
                    "alwaysRunTests lists: the engineer runs each listed file beside the tests it touches. Name every "
                    "listed file on one line of the prompt or its brief file that starts `Always run` (change.md's "
                    "engineer brief, its always-run line), each path written as the binding writes it, and dispatch "
                    "again."))


LIMIT = " (the limit: the binding's `mutation.timeout`, or `timeout` on the entry of `mutation.tests` that lists these tests)"


class TimedOutControlNamesTheLimit(tm.Fixture):
    def test_a_control_that_timed_out_names_both_binding_keys(self):
        self.write({"tests/test_lib.py": "import time\nimport unittest\n\nimport lib\n\n\n"
                                         "class T(unittest.TestCase):\n    def test_a(self):\n        time.sleep(5)\n"})
        self.commit("slow")
        self.bind(timeout=1)
        code, out = self.run_(self.mutants(tm.LIVE))
        self.assertEqual(code, 2, out)
        self.assertIn("timed out after 1 s" + LIMIT + " (the copy is", out)

    def test_a_control_that_failed_names_no_limit(self):
        self.write({"lib.py": tm.LIB.replace("a + b", "a + b + 1")})
        self.commit("broken")
        code, out = self.run_(self.mutants(tm.LIVE))
        self.assertEqual(code, 2, out)
        line = next(x for x in out.splitlines() if ") fails (exit 1): " in x)
        self.assertEqual(line[line.index("fails (exit 1): "):], (
            f"fails (exit 1): {sys.executable} -m unittest tests/test_lib.py: FAILED (failures=1) (the copy is a "
            "`git archive` of the commit, with no .git and no uncommitted files, so a test that needs either fails "
            "here)"))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' inherited ones run in their own files."""
    return unittest.TestSuite(cls(n) for cls in (AlwaysRunRefusalNamesTheBriefLine, TimedOutControlNamesTheLimit)
                              for n in sorted(vars(cls)) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
