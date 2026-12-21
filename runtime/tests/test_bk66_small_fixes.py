"""BK66 (74): four small rough edges the first project's PM reported on 2026-12-21.
(1) mutate.sh --record that names a file is refused with words saying it takes the record folder; (2) the reviewer
brief says how to pick find strings; (3) change.md's agent-run form puts {id} in ops-event.sh's task slot; (4) a
--kind that is a role name gets a hint naming its spend kind, after argparse's own words.
Standard library only; every test builds scratch folders in a temporary folder.
"""

import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent.parent
sys.path.insert(0, str(TESTS))
import test_mutate as tm  # noqa: E402
import test_spend_and_save_report as ts  # noqa: E402


class RecordIsAFile(tm.Fixture):
    def test_a_record_that_is_a_file_is_refused_naming_the_folder_rule(self):
        self.rec.mkdir()
        f = self.rec / "mutations.json"
        f.write_text("[]\n", encoding="utf-8")
        self.rec = f
        code, out = self.run_(self.mutants({"id": "R1", "file": "lib.py", "find": "a + b", "replace": "a - b"}))
        self.assertNotEqual(code, 0)
        self.assertIn("--record takes the record folder, not a file:", out)
        self.assertNotIn("is not a writable folder", out)


class TheForms(unittest.TestCase):
    def test_the_reviewer_brief_says_how_to_pick_find_strings(self):
        text = " ".join((ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8").split())
        self.assertIn("Pick each `find` so it occurs once in its file, on a line this round will not change", text)

    def test_the_agent_run_form_carries_the_work_order(self):
        text = (ROOT / "commands" / "change.md").read_text(encoding="utf-8")
        self.assertIn('`bakehouse run ops-event.sh agent-run {id} "engineer: <id>" <model> - - <tokens> <seconds> '
                      "<outcome>`", text)
        self.assertNotIn('agent-run - "engineer: <id>"', text)


class RoleNameKind(ts.Spend):
    def error_line(self, kind):
        p = self.rec("k1", 5, "--kind", kind, ok=False)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertFalse(self.spent.exists())
        return [x for x in p.stderr.splitlines() if "error:" in x][0]

    def test_a_role_name_gets_its_spend_kind_after_argparses_words(self):
        line = self.error_line("change:engineer")
        self.assertIn("invalid choice: 'change:engineer' (choose from ", line)
        self.assertTrue(line.endswith("; 'change:engineer' is a role name: its spend kind is 'engineer'"), line)

    def test_a_kind_that_is_no_role_name_gets_no_hint(self):
        self.assertNotIn("role name", self.error_line("intern"))
        self.assertNotIn("role name", self.error_line("change:intern"))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' inherited ones run in their own files."""
    suite = unittest.TestSuite()
    for case in (RecordIsAFile, TheForms, RoleNameKind):
        names = [n for n in loader.getTestCaseNames(case) if n in case.__dict__]
        suite.addTests(case(n) for n in names)
    return suite


if __name__ == "__main__":
    unittest.main()
