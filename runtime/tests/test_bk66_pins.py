"""BK66 step 1: today's behaviour each BK66 change must keep, pinned before any code edit (at 8b0a02c).
(73) the reviewer stop check's verdict, words included, for a first round's folder, good and bad files;
(72) the fast engineer brief line with no always-run list, and a change engineer's dispatch with no list (or a mode
whose engineer_tests is not touched): no refusal; (74) the parts of the four messages and forms each edit keeps.
Standard library only; every test builds scratch folders in a temporary folder.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
RUNTIME = TESTS.parent
ROOT = RUNTIME.parent
sys.path.insert(0, str(TESTS))
import test_agent_roles_run_mode as rm  # noqa: E402
import test_mutate as tm  # noqa: E402
import test_spend_and_save_report as ts  # noqa: E402

_spec = importlib.util.spec_from_file_location("agent_roles_bk66_pins", RUNTIME / "agent-roles.py")
ar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ar)

ROW = {"id": "M1", "mutation": "guard removed", "site": "src/a.py:3", "gate": "tests/test_a.py", "verdict": "killed"}
STEP = "records/2026-01-03-T7-step1-review"
D = f"{STEP}/review"


def first_round(files, old=None):
    """record_problems for a reviewer that wrote `files` in this run (and found `old`, written an hour before)."""
    with tempfile.TemporaryDirectory() as t:
        repo = Path(t).resolve()
        (repo / "tests").mkdir()
        (repo / "tests" / "test_a.py").write_text("t")
        for k, v in (old or {}).items():
            f = repo / k
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(v if isinstance(v, str) else json.dumps(v))
            os.utime(f, (time.time() - 3600, time.time() - 3600))
        started = time.time()
        for k, v in files.items():
            f = repo / k
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(v if isinstance(v, str) else json.dumps(v))
        return ar.record_problems("reviewer", repo, STEP, started, {"owned": True, "reviews": "records/"})


class PinFirstRoundStopCheck(unittest.TestCase):
    """73: a first round wrote every file in its folder, so its verdict and words stay as today."""

    BASE = {f"{STEP}/contract.md": "c", f"{D}/findings.md": "F1"}

    def test_good_files_stop_clean(self):
        self.assertEqual(first_round({**self.BASE, f"{D}/mutations.json": [ROW]}), [])
        self.assertEqual(first_round({**self.BASE, f"{D}/mutations.json": []}), [])

    def test_bad_files_are_named_in_todays_words(self):
        cases = [
            ({}, f"{D}: no file matches mutations.json"),
            ({f"{D}/mutations.json": [dict(ROW, id="M2", verdict="survived")]},
             f"{D}: mutations.json: M2 survived and has no disposition"),
            ({f"{D}/mutations.json": [dict(ROW, verdict="survived", disposition="open: F9")]},
             f'{D}: mutations.json: M1\'s disposition names finding "F9", which the findings file beside it does '
             "not name"),
            ({f"{D}/mutations.json": [dict(ROW, disposition="test-added: a27d42f (re-run as R1)")]},
             f"{D}: mutations.json: M1 is killed and carries a disposition: a disposition is for a survivor"),
        ]
        for extra, want in cases:
            with self.subTest(want=want[-50:]):
                self.assertEqual(first_round({**self.BASE, **extra}), [want])

    def test_a_findings_file_written_now_beside_old_rows_is_checked_whole(self):
        old = {f"{D}/mutations.json": [dict(ROW, id="M2", verdict="survived")]}
        self.assertEqual(first_round(self.BASE, old=old), [
            f"{D}: mutations.json: M2 survived and has no disposition",
            f"{D}: mutations.json was not written during this run (owed by findings.md)"])


TODAY = ("Predictions are off by the running mode <mode> (decision <id>): write no prediction and seal nothing; "
         "run the tests you touch; close records the skip.")


def fast_line():
    """change.md's fast line, its always-run insertion (a `[binding.alwaysRunTests ...]` part, BK66) taken out."""
    text = (ROOT / "commands" / "change.md").read_text(encoding="utf-8")
    m = re.search(r'put this line in place of the rest of this\s+Gate block: "(.*)" Otherwise drop this line', text,
                  re.DOTALL)
    line = " ".join(m.group(1).split())
    return re.sub(r"\s*\[binding\.alwaysRunTests[^\]]*\]", "", line)


class PinFastBriefLine(unittest.TestCase):
    def test_the_fast_line_without_a_list_is_todays_words(self):
        self.assertEqual(fast_line(), TODAY)


class PinDispatchWithNoList(rm.PredictionsOff):
    """72: a change engineer's dispatch is not refused with no list, or under a mode whose engineer_tests is not
    touched."""

    def refused(self, st="role:change:engineer", prompt=None):
        out = self.dispatch_brief(st, prompt)
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"

    def dispatch_events(self):
        lines = self.ledger.read_text().splitlines() if self.ledger.exists() else []
        return [e for e in map(json.loads, lines) if str(e.get("gate", "")).startswith("dispatch:")]

    def bind(self, **over):
        self.bpath.write_text(json.dumps({"owned": True, "reviews": "records/",
                                          "tracker": {"file": "T.md", "id": "^T[0-9]+$"}, **over}))

    def test_fast_with_no_list_is_not_refused(self):
        self.mode("fast")
        for st in ("role:change:engineer", "engineer"):
            with self.subTest(dispatch=st):
                self.assertFalse(self.refused(st))
        self.assertEqual(self.dispatch_events(), [])

    def test_a_list_under_a_mode_whose_engineer_tests_is_not_touched_is_not_refused(self):
        self.bind(alwaysRunTests=["tests/test_guard.py"])
        for mode in ("normal", "full"):
            with self.subTest(mode=mode):
                self.mode(mode)
                self.assertFalse(self.refused())
        self.assertEqual(self.dispatch_events(), [])

    def test_a_list_with_no_mode_in_force_is_not_refused(self):
        self.bind(alwaysRunTests=["tests/test_guard.py"])
        self.assertFalse(self.refused())
        self.mode("fast", answered=False)
        self.assertFalse(self.refused())
        self.assertEqual(self.dispatch_events(), [])

    def test_a_reviewer_or_refactor_dispatch_with_a_list_is_not_refused(self):
        self.bind(alwaysRunTests=["tests/test_guard.py"])
        self.mode("fast")
        for st in ("role:change:reviewer", "role:refactor:engineer"):
            with self.subTest(dispatch=st):
                self.assertFalse(self.refused(st))


class PinMutateRecordFolder(tm.Fixture):
    """74 (1): a --record folder that cannot be written keeps today's words."""

    def test_a_read_only_record_folder_keeps_its_message(self):
        self.rec.mkdir()
        os.chmod(self.rec, 0o555)
        try:
            code, out = self.run_(self.mutants({"id": "R1", "file": "lib.py", "find": "a + b", "replace": "a - b"}))
        finally:
            os.chmod(self.rec, 0o755)
        self.assertNotEqual(code, 0)
        self.assertIn(f"{self.rec.resolve()}/mutations.json cannot be written ({self.rec.resolve()} is not a "
                      "writable folder, or the file is read-only)", out)


class PinTheForms(unittest.TestCase):
    def test_the_reviewer_brief_keeps_the_mutate_form(self):
        text = " ".join((ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8").split())
        self.assertIn("`${CLAUDE_PLUGIN_ROOT}/runtime/mutate.sh --mutants <list> --record <your run directory> "
                      "--round <your round>`", text)

    def test_the_agent_run_form_keeps_its_other_fields(self):
        text = (ROOT / "commands" / "change.md").read_text(encoding="utf-8")
        self.assertIn("6. Record each run (owned repos only), with `{id}` as the task:", text)
        self.assertRegex(text, r'`bakehouse run ops-event\.sh agent-run \S+ "engineer: <id>" <model> - - <tokens> '
                               r"<seconds> <outcome>`")


class PinSpendKind(ts.Spend):
    """74 (4): argparse's words for an unknown --kind stay; a kind that is no role name gets nothing after them."""

    def error_line(self, kind):
        p = self.rec("k1", 5, "--kind", kind, ok=False)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertFalse(self.spent.exists())
        return [x for x in p.stderr.splitlines() if "error:" in x][0]

    def test_an_unknown_kind_keeps_argparses_words(self):
        line = self.error_line("intern")
        self.assertIn("spend.sh record: error: argument --kind: invalid choice: 'intern' (choose from ", line)
        self.assertTrue(line.endswith("'reviewer', 'tester')"), line)
        self.assertIn("'engineer'", line)

    def test_a_role_name_keeps_argparses_words_first(self):
        line = self.error_line("change:engineer")
        self.assertIn("spend.sh record: error: argument --kind: invalid choice: 'change:engineer' (choose from 'a",
                      line)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' inherited ones run in their own files."""
    out = unittest.TestSuite()
    for cls in (PinFirstRoundStopCheck, PinFastBriefLine, PinDispatchWithNoList, PinMutateRecordFolder, PinTheForms,
                PinSpendKind):
        out.addTests(cls(n) for n in sorted(vars(cls)) if n.startswith("test_"))
    return out


if __name__ == "__main__":
    unittest.main()
