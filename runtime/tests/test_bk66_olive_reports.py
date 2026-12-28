"""BK66: three reports from the first project. (73, the owner's ruling A2) the reviewer's stop check holds a run only
to the files it wrote; an earlier round's files are read as context only. Built on the 2026-12-18-BK56 case: round 1's
M3 and M8 read "test-added: a27d42f (...)", a form the check refuses, and a fix-round reviewer that wrote only good
fix-round files was sent back for them. (72, the owner's ruling S1, enforced at dispatch) the binding's alwaysRunTests:
preflight checks it, the engineer brief names it, and the role hook refuses a change engineer's dispatch whose brief
misses a listed file, whenever the running mode in force has engineer_tests touched. Standard library only; scratch
folders in a temporary folder.
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_team_preflight as tp  # noqa: E402
from test_agent_roles_run_mode import DID  # noqa: E402
from test_bk66_pins import D, ROOT, ROW, STEP, PinDispatchWithNoList, first_round  # noqa: E402

ROUND1 = {f"{STEP}/contract.md": "c", f"{D}/findings.md": "F1 F2",
          f"{D}/mutations.json": [ROW, dict(ROW, id="M3", verdict="survived",
                                            disposition="test-added: a27d42f (re-run as R1 at ea93e5e: killed)")]}
FIX1 = {f"{STEP}/contract-fix1.md": "c", f"{D}/findings-fix1.md": "G1",
        f"{D}/mutations-fix1.json": [dict(ROW, id="R1")]}


class EarlierRoundIsContext(unittest.TestCase):
    def test_a_fix_round_that_wrote_good_files_stops_clean_beside_a_bad_round_1(self):
        self.assertEqual(first_round(FIX1, old=ROUND1), [])

    def test_a_fix_round_is_still_held_to_its_own_files(self):
        bad = {**FIX1, f"{D}/mutations-fix1.json": [dict(ROW, id="R1", verdict="survived")]}
        self.assertEqual(first_round(bad, old=ROUND1),
                         [f"{D}: mutations-fix1.json: R1 survived and has no disposition"])
        self.assertEqual(first_round({k: v for k, v in FIX1.items() if "mutations" not in k}, old=ROUND1),
                         [f"{D}: no file matches mutations-fix1.json"])

    def test_an_earlier_file_this_run_rewrites_is_checked_whole(self):
        old = {k: v for k, v in ROUND1.items() if not k.endswith("mutations.json")}
        out = first_round({**FIX1, f"{D}/mutations.json": ROUND1[f"{D}/mutations.json"]}, old=old)
        self.assertEqual(len(out), 2)  # BK67 R3b: the send-back for the edited earlier file comes first
        self.assertIn(f"{D}: mutations.json is an earlier round's file, and this run changed it", out[0])
        self.assertIn(f"{D}: mutations.json: M3's disposition is neither", out[1])


LIST = ["tests/test_guard.py", "tests/test_a.py"]


class AlwaysRunTestsAtDispatch(PinDispatchWithNoList):
    """72: under engineer_tests touched, a change engineer's dispatch whose prompt and brief file do not name every
    file the binding's alwaysRunTests lists is refused (dispatch:always-run-tests), naming the missing ones."""

    def deny_reason(self, st="role:change:engineer", prompt=None):
        out = self.dispatch_brief(st, prompt)
        hso = out.get("hookSpecificOutput") or {}
        return hso.get("permissionDecisionReason") if hso.get("permissionDecision") == "deny" else None

    def naming(self, *files):
        return self.BRIEF + "".join(f"\nAlways run, beside the tests you touch: {f}" for f in files)

    def gates(self):
        return [e.get("gate") for e in self.dispatch_events()]

    def test_fast_refuses_a_brief_that_misses_a_listed_file(self):
        self.bind(alwaysRunTests=LIST)
        self.mode("fast")
        for st in ("role:change:engineer", "engineer"):
            with self.subTest(dispatch=st):
                self.assertEqual(self.deny_reason(st, self.naming("tests/test_a.py")), (
                    f"bakehouse agent-roles: the running mode fast (decision {DID}) has engineer_tests touched, and "
                    "this change engineer's dispatch does not name tests/test_guard.py, which the binding's "
                    "alwaysRunTests lists: the engineer runs each listed file beside the tests it touches. Name every "
                    "listed file on one line of the prompt or its brief file that starts `Always run` (change.md's "
                    "engineer brief, its always-run line), each path written as the binding writes it, and dispatch "
                    "again. No line of the prompt starts `Brief:` with a full path, so the prompt alone was checked: a "
                    "brief file is read from such a line (`Brief: <path>`, the path starting `~` or `/`), and a path "
                    "inside a sentence is not read."))
        self.assertIn("does not name tests/test_guard.py, tests/test_a.py, which", self.deny_reason())
        self.assertEqual(self.gates(), ["dispatch:always-run-tests"] * 3)

    def test_no_refusal_when_the_prompt_or_its_brief_file_names_every_file(self):
        self.bind(alwaysRunTests=LIST)
        self.mode("fast")
        self.assertIsNotNone(self.deny_reason())
        self.assertIsNone(self.deny_reason(prompt=self.naming(*LIST)))
        brief = self.repo.parent / "brief.md"
        brief.write_text("Always run: tests/test_guard.py and tests/test_a.py.\n")
        self.assertIsNone(self.deny_reason(prompt=f"{self.BRIEF}\nBrief: {brief}"))
        self.assertIsNotNone(self.deny_reason(prompt=f"{self.BRIEF}\nBrief: {brief}x"))

    def test_review_f1_a_mention_off_the_always_run_line_or_in_a_longer_path_is_refused(self):
        """BK66 review F1: the file counts only on an always-run line, and only as a whole path."""
        self.bind(alwaysRunTests=LIST)
        self.mode("fast")
        line = "\nAlways run, beside the tests you touch: "
        for extra in ("\nDo not run tests/test_guard.py" + line + "tests/test_a.py",
                      line + "tests/test_guard.py.bak, tests/test_a.py",
                      line + "tests/test_guard.py_old, tests/test_a.py",
                      line + "src/tests/test_guard.pyc, tests/test_a.py",
                      line + "src/tests/test_guard.py, tests/test_a.py"):
            with self.subTest(brief=extra):
                reason = self.deny_reason(prompt=self.BRIEF + extra)
                self.assertIn("does not name tests/test_guard.py, which", reason)
                # BK66 blind review (fix round 2): the refusal names the one form the check reads
                self.assertIn("on one line of the prompt or its brief file that starts `Always run`", reason)
                self.assertIn("each path written as the binding writes it", reason)
        for extra in ("\n- **Always run**, beside the tests you touch: `tests/test_guard.py`, `tests/test_a.py`.",
                      line + "tests/test_guard.py and tests/test_a.py."):
            with self.subTest(brief=extra):
                self.assertIsNone(self.deny_reason(prompt=self.BRIEF + extra))

    def test_review_f2_a_brief_file_that_cannot_be_read_is_named(self):
        """BK66 review F2: the refusal says the brief file could not be read, when it could not."""
        self.bind(alwaysRunTests=LIST)
        self.mode("fast")
        brief = self.repo.parent / "brief.md"
        brief.write_text("Always run: tests/test_a.py\n")
        readable = self.deny_reason(prompt=f"{self.BRIEF}\nBrief: {brief}")
        self.assertIn("does not name tests/test_guard.py, which", readable)
        self.assertNotIn("could not be read", readable)
        gone = self.deny_reason(prompt=f"{self.BRIEF}\nBrief: {brief}x")
        self.assertIn("does not name tests/test_guard.py, tests/test_a.py, which", gone)
        self.assertIn("could not be read (no such file, not a regular file, or not readable), so only the prompt "
                      "was checked: check the path on its Brief: line.", gone)
        self.assertIn("brief.mdx could not be read", gone)

    def test_no_refusal_with_no_list(self):
        self.mode("fast")
        self.bind(alwaysRunTests=LIST)
        self.assertIsNotNone(self.deny_reason())
        for over in ({}, {"alwaysRunTests": []}):
            with self.subTest(binding=over):
                self.bind(**over)
                self.assertIsNone(self.deny_reason())
        self.assertEqual(self.gates(), ["dispatch:always-run-tests"])

    def test_no_refusal_under_a_mode_whose_engineer_tests_is_not_touched(self):
        self.bind(alwaysRunTests=LIST)
        self.mode("fast")
        self.assertIsNotNone(self.deny_reason())
        for level in ("modules", "whole"):
            with self.subTest(engineer_tests=level):
                (self.bpath.parent / "run-modes.json").write_text(
                    json.dumps({"modes": {"fast": {"levels": {"engineer_tests": level}}}}))
                self.assertIsNone(self.deny_reason())
        self.assertEqual(self.gates(), ["dispatch:always-run-tests"])

    def test_the_refusal_under_a_profile_with_predictions_on_and_engineer_tests_touched(self):
        self.bind(alwaysRunTests=LIST)
        (self.bpath.parent / "run-modes.json").write_text(
            json.dumps({"modes": {"fast": {"levels": {"predictions": "sealed"}}}}))
        self.mode("fast")
        self.assertIn(f"the running mode fast (decision {DID}) has engineer_tests touched", self.deny_reason())
        self.assertIsNone(self.deny_reason(prompt=self.naming(*LIST)))


class AlwaysRunTestsAtPreflight(tp.Fixture):
    """72: preflight checks alwaysRunTests is a list of repository-relative paths (check 2), each a file in the
    checkout (check 3), as it checks mutation.tests."""

    def fails(self, value):
        self.owned(alwaysRunTests=value)
        code, out = self.pre("startup")
        return code, [x for x in out.splitlines() if x.startswith("FAIL ")]

    def test_a_list_of_files_that_exist_passes(self):
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_guard.py").write_text("t")
        self.assertEqual(self.fails(["tests/test_guard.py"]), (0, []))
        self.assertEqual(self.fails([]), (0, []))
        self.assertEqual(self.fails("tests/test_guard.py")[0], 1)

    def test_a_value_that_is_not_a_list_of_repository_relative_paths_fails_check_2(self):
        want = ("FAIL check 2: field 'alwaysRunTests' = {} is not a list of repository-relative test file paths "
                "(the tests a change engineer always runs under engineer_tests touched)")
        for value in ("tests/test_guard.py", {"a": "b"}, [1], [""], ["/abs/test_a.py"], ["~/test_a.py"],
                      ["../test_a.py"], ["tests/../../test_a.py"]):
            with self.subTest(value=value):
                code, fails = self.fails(value)
                self.assertEqual(code, 1)
                self.assertIn(want.format(json.dumps(value)), fails)

    def test_a_listed_file_that_does_not_exist_fails_check_3(self):
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_guard.py").write_text("t")
        code, fails = self.fails(["tests/test_guard.py", "tests/no_such_test.py", "tests"])
        self.assertEqual(code, 1)
        at = self.repo.resolve()
        self.assertEqual(fails, [
            f"FAIL check 3: path field 'alwaysRunTests' = 'tests/no_such_test.py' is not a file in {at}",
            f"FAIL check 3: path field 'alwaysRunTests' = 'tests' is not a file in {at}"])


class AlwaysRunTestsInTheBrief(unittest.TestCase):
    """72: the engineer brief template names the list on its own line, whenever engineer_tests is touched (predictions
    on or off), and never under modules or whole."""

    def brief(self):
        text = (ROOT / "commands" / "change.md").read_text(encoding="utf-8")
        return " ".join(text[text.index("### Engineer brief"):text.index("### Reviewer brief")].split())

    def test_the_list_line_shows_under_touched_and_not_under_whole(self):
        b = self.brief()
        m = re.search(r"\[running mode: when `bakehouse mode show` says engineer_tests (\w+)[^\]]*\[binding\."
                      r"alwaysRunTests[^\]]*\][^\]]*\]", b)
        self.assertIsNotNone(m, "no always-run line in the engineer brief")
        self.assertEqual(m.group(1), "touched")
        self.assertIn("with predictions on or off", m.group(0))
        self.assertIn("Otherwise drop this line", m.group(0))
        self.assertNotRegex(m.group(0), r"\b(modules|whole)\b")
        # its own line, outside the predictions-off line, so a profile with predictions on still shows it
        off = b.index("[running mode: when `bakehouse mode show` says predictions off")
        self.assertLess(m.end(), b.index("Gate (predicted moves):"))
        self.assertNotIn("alwaysRunTests", b[off:b.index("Otherwise drop this line and keep the block", off)])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' inherited ones run in their own files."""
    out = unittest.TestSuite()
    for cls in (EarlierRoundIsContext, AlwaysRunTestsAtDispatch, AlwaysRunTestsAtPreflight, AlwaysRunTestsInTheBrief):
        out.addTests(cls(n) for n in sorted(vars(cls)) if n.startswith("test_"))
    return out


if __name__ == "__main__":
    unittest.main()
