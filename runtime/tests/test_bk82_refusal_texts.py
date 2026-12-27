"""BK82: two refusals say what to change. (1) the always-run refusal names the `Brief:` line when the prompt has none.
Standard library only; scratch folders in a temporary folder.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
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


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' inherited ones run in their own files."""
    return unittest.TestSuite(AlwaysRunRefusalNamesTheBriefLine(n)
                              for n in sorted(vars(AlwaysRunRefusalNamesTheBriefLine)) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
