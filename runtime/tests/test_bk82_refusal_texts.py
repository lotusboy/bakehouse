"""BK82: two refusals say what to change. (1) the always-run refusal names the `Brief:` line when the prompt has none; (2) the mutation runner's timed-out control names the binding keys that hold its limit.
Standard library only; scratch folders in a temporary folder.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_mutate as tm  # noqa: E402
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


LIMIT = " (the limit: the binding's `mutation.timeout`, or `timeout` on this file's entry in `mutation.tests`)"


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
        self.assertIn(") fails (exit 1): ", out)
        self.assertNotIn("the limit", out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' inherited ones run in their own files."""
    return unittest.TestSuite(cls(n) for cls in (AlwaysRunRefusalNamesTheBriefLine, TimedOutControlNamesTheLimit)
                              for n in sorted(vars(cls)) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
