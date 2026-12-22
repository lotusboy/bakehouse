"""BK67: no review round edits an earlier round's file; a later round settles an earlier survivor with a row in its
own mutations file that carries `"settles": "<earlier mutations file>#<row id>"`, and every check reads it there.
(1) the settles field and its refusals; (2) check_folder reads every round's file for settlement, the stop check reads
earlier rounds as context; BK56, the seen case. Standard library only; every test builds scratch folders.
"""

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_bk66_pins as p66  # noqa: E402
import test_bk67_pins as p67  # noqa: E402

rc, folder = p67.rc, p67.folder
ROW, SURVIVED = p67.ROW, p67.SURVIVED
D = p66.D
OPEN_M2 = dict(SURVIVED, disposition="open: F5")
ROUND1 = {"findings.md": "F5\n", "mutations.json": [ROW, OPEN_M2], "findings-fix1.md": "N1\n"}


def fix1(**over):
    """mutations-fix1.json holding one re-run row R1 of round 1's M2, with `over` on it."""
    return {**ROUND1, "mutations-fix1.json": [{**dict(ROW, id="R1", mutation="M2 re-run"), **over}]}


class Settles(unittest.TestCase):
    """(1) and (2): the register's reading (open_ok False, every round checked)."""

    def test_a_killed_settles_row_settles_the_old_open_row(self):
        self.assertEqual(folder(fix1(settles="mutations.json#M2")), [])

    def test_an_accepted_or_test_added_settles_row_settles_it(self):
        for d in ("accepted: the edge is unreachable; reach 0", "test-added tests/test_a.py::test_a"):
            with self.subTest(d=d):
                self.assertEqual(folder(fix1(settles="mutations.json#M2", verdict="survived", disposition=d)), [])

    def test_an_open_settles_row_carries_the_flag(self):
        got = folder(fix1(settles="mutations.json#M2", verdict="survived", disposition="open: N1"))
        self.assertEqual(len(got), 1, got)
        self.assertTrue(got[0].startswith(f"mutations-fix1.json: R1 {rc.OPEN_SURVIVOR} (N1)"), got)

    def test_the_open_flag_names_the_settles_row_to_write(self):
        self.assertEqual(folder(fix1(verdict="survived", disposition="open: N1")), [
            'mutations-fix1.json: R1 survived and is open (N1): a later round settles it with a row in its own '
            'mutations file that carries "settles": "mutations-fix1.json#R1" (killed, `test-added` or `accepted:`); '
            "no round rewrites this row",
            'mutations.json: M2 survived and is open (F5): a later round settles it with a row in its own '
            'mutations file that carries "settles": "mutations.json#M2" (killed, `test-added` or `accepted:`); '
            "no round rewrites this row"])

    def test_with_no_settles_row_the_old_row_stays_flagged(self):
        got = folder(fix1())
        self.assertEqual(len(got), 1, got)
        self.assertTrue(got[0].startswith(f"mutations.json: M2 {rc.OPEN_SURVIVOR} (F5)"), got)

    def test_a_bad_settles_is_refused_and_settles_nothing(self):
        cases = [
            ("mutations-fix1.json#R1", "names no earlier round's mutations file in this folder "
                                       '("settles": "<earlier mutations file>#<row id>")'),
            ("mutations-fix2.json#M2", "names no earlier round's mutations file in this folder "
                                       '("settles": "<earlier mutations file>#<row id>")'),
            ("M2", "names no earlier round's mutations file in this folder "
                   '("settles": "<earlier mutations file>#<row id>")'),
            ("mutations.json#M9", 'names no row "M9" in mutations.json'),
            ("mutations.json#M1", "names M1 in mutations.json, which did not survive: only a survivor is settled"),
        ]
        for v, want in cases:
            with self.subTest(v=v):
                got = folder(fix1(settles=v))
                self.assertIn(f"mutations-fix1.json: R1's settles {json.dumps(v)} {want}", got)
                self.assertTrue(any(g.startswith(f"mutations.json: M2 {rc.OPEN_SURVIVOR}") for g in got), got)

    def test_a_first_round_settles_nothing(self):
        files = {"findings.md": "F5\n", "mutations.json": [ROW, dict(ROW, id="M3", settles="mutations.json#M1")]}
        self.assertEqual(folder(files), ["mutations.json: M3's settles \"mutations.json#M1\" names no earlier "
                                         "round's mutations file in this folder (\"settles\": \"<earlier mutations "
                                         "file>#<row id>\")"])

    def test_a_survivor_two_rounds_settle_is_refused_on_both_rows(self):
        files = {**fix1(settles="mutations.json#M2"), "findings-fix2.md": "N2\n",
                 "mutations-fix2.json": [dict(ROW, id="S1", settles="mutations.json#M2")]}
        why = ("names M2 in mutations.json, which mutations-fix1.json#R1 and mutations-fix2.json#S1 each settle: a "
               "survivor is settled by one row")
        got = folder(files)
        self.assertIn(f'mutations-fix1.json: R1\'s settles "mutations.json#M2" {why}', got)
        self.assertIn(f'mutations-fix2.json: S1\'s settles "mutations.json#M2" {why}', got)
        self.assertTrue(any(g.startswith(f"mutations.json: M2 {rc.OPEN_SURVIVOR}") for g in got), got)

    def test_a_settles_row_test_added_is_judged_against_the_settled_rows_findings(self):
        # the fix round's test was written before the re-check: after findings.md, not after findings-fix1.md
        def changed(findings, n):
            return lambda p: findings == "findings.md"
        added = "test-added tests/test_a.py::test_a"
        got = folder(fix1(settles="mutations.json#M2", verdict="survived", disposition=added), changed=changed)
        self.assertEqual(got, [])
        got = folder(fix1(verdict="survived", disposition=added), changed=changed)
        self.assertTrue(any("which no commit changed after its findings file was first committed" in g for g in got))

    def test_reconcile_allows_the_extra_field(self):
        row = dict(ROW, id="R1", batch="b1", disposition=None)
        log = json.dumps({"batch": "b1", "row": row}) + "\n"
        text = json.dumps([dict(row, settles="mutations.json#M2")])
        self.assertEqual(rc.reconcile(text, log, "mutations-fix1.json", "mutations-fix1.log.jsonl"), [])


class SettlesCounts(unittest.TestCase):
    """Fix round 1 (review F1, F2, F3): a settles row counts only from a file check_folder checks (its findings file
    beside it) and only when the row raises no refusal of its own; a row id holding "#" can be settled."""

    OPEN_M2_FLAG = f"mutations.json: M2 {rc.OPEN_SURVIVOR} (F5)"

    def assertM2Open(self, got):
        self.assertTrue(any(g.startswith(self.OPEN_M2_FLAG) for g in got), got)

    def test_f1_an_unpaired_mutations_file_settles_nothing(self):
        # probe B: mutations-fix1.json with no findings-fix1.md beside it is never checked, so it settles nothing
        files = {"findings.md": "F5\n", "mutations.json": [ROW, OPEN_M2],
                 "mutations-fix1.json": [{"id": "X", "settles": "mutations.json#M2"}]}
        self.assertM2Open(folder(files))

    def test_f2_a_settles_row_with_a_bad_verdict_settles_nothing(self):
        # probe C
        got = folder(fix1(verdict="maybe", settles="mutations.json#M2"))
        self.assertIn('mutations-fix1.json: R1\'s verdict "maybe" is not killed or survived', got)
        self.assertM2Open(got)

    def test_f2_a_settles_row_with_no_gate_settles_nothing(self):
        # probe D
        row = {"id": "R1", "mutation": "m", "site": "s", "verdict": "killed", "settles": "mutations.json#M2"}
        got = folder({**ROUND1, "mutations-fix1.json": [row]})
        self.assertIn("mutations-fix1.json: R1 has no gate", got)
        self.assertM2Open(got)

    def test_f2_a_settles_row_whose_id_repeats_settles_nothing(self):
        # probe E: the first R1 passes alone, but its id is refused on the second row, so neither row counts
        files = {"findings.md": "F5\n", "mutations.json": [ROW, OPEN_M2, dict(OPEN_M2, id="M3")],
                 "findings-fix1.md": "N1\n",
                 "mutations-fix1.json": [dict(ROW, id="R1", settles="mutations.json#M2"),
                                         dict(ROW, id="R1", settles="mutations.json#M3")]}
        got = folder(files)
        self.assertIn("mutations-fix1.json: R1 repeats an id", got)
        self.assertM2Open(got)
        self.assertTrue(any(g.startswith(f"mutations.json: M3 {rc.OPEN_SURVIVOR} (F5)") for g in got), got)

    def test_f3_a_row_id_holding_a_hash_can_be_settled(self):
        # probe F: the settles value splits at its first "#"; file names hold none
        files = {"findings.md": "F5\n", "mutations.json": [ROW, dict(OPEN_M2, id="M#2")],
                 "findings-fix1.md": "N1\n", "mutations-fix1.json": [dict(ROW, id="R1", settles="mutations.json#M#2")]}
        self.assertEqual(folder(files), [])

class StopCheckContext(unittest.TestCase):
    """(2) under the stop check's this-run reading (BK66): earlier rounds are context, never flagged."""

    OLD = {f"{p66.STEP}/contract.md": "c", f"{D}/findings.md": "F5", f"{D}/mutations.json": [ROW, OPEN_M2]}

    def run_fix1(self, **over):
        return p66.first_round({f"{D}/findings-fix1.md": "N1",
                                f"{D}/mutations-fix1.json": [{**dict(ROW, id="R1"), **over}]}, old=self.OLD)

    def test_a_good_settles_row_stops_clean(self):
        self.assertEqual(self.run_fix1(settles="mutations.json#M2"), [])

    def test_a_bad_settles_row_is_sent_back_and_the_earlier_file_is_not_flagged(self):
        self.assertEqual(self.run_fix1(settles="mutations.json#M1"), [
            f'{D}: mutations-fix1.json: R1\'s settles "mutations.json#M1" names M1 in mutations.json, which did not '
            "survive: only a survivor is settled"])


class SettledRowsOtherChecks(unittest.TestCase):
    """Fix round 2 (the owner's blind review F1): a survivor that a valid settles row settles is not held to its own
    disposition's form, so a malformed round-1 row is settled without an edit; the open-id rule still applies."""

    def settled(self, **m2):
        m2 = {k: v for k, v in {**SURVIVED, **m2}.items() if v is not None}
        files = {**ROUND1, "mutations.json": [ROW, m2]}
        return folder({**files, "mutations-fix1.json": [dict(ROW, id="R1", settles="mutations.json#M2")]})

    def test_f1_a_settled_row_with_no_disposition_reads_clean(self):
        self.assertEqual(self.settled(disposition=None), [])

    def test_f1_a_settled_row_in_a_wrong_form_reads_clean(self):
        self.assertEqual(self.settled(disposition="test-added: a27d42f (re-run as R1: killed)"), [])

    def test_f1_a_settled_accepted_row_with_no_reach_reads_clean(self):
        self.assertEqual(self.settled(disposition="accepted: fine"), [])

    def test_the_open_id_rule_still_holds_for_a_settled_row(self):
        got = self.settled(disposition="open: F9")
        self.assertEqual(len(got), 1, got)
        self.assertIn("M2's disposition names finding \"F9\"", got[0])

    def test_an_unsettled_malformed_row_keeps_its_flag(self):
        files = {**ROUND1, "mutations.json": [ROW, dict(SURVIVED, disposition="accepted: fine")]}
        got = folder({**files, "mutations-fix1.json": [dict(ROW, id="R1")]})
        self.assertTrue(any("does not state its reach" in g for g in got), got)


class StopCheckEarlierFile(unittest.TestCase):
    """(3), R3b: a run that wrote a fix round's findings file and changed an earlier round's file is sent back."""

    OLD = StopCheckContext.OLD
    NEW = {f"{D}/findings-fix1.md": "N1", f"{D}/mutations-fix1.json": [dict(ROW, id="R1")]}

    def want(self, n):
        return (f"{D}: {n} is an earlier round's file, and this run changed it: no round edits an earlier round's "
                'file; put it back as it was, and settle its survivor with a row in mutations-fix1.json that carries '
                '"settles": "mutations.json#<row id>"')

    def test_a_rewritten_earlier_mutations_file_is_sent_back(self):
        rewritten = {f"{D}/mutations.json": [ROW, dict(SURVIVED, disposition="accepted: settled later; reach 0")]}
        self.assertEqual(p66.first_round({**self.NEW, **rewritten}, old=self.OLD), [self.want("mutations.json")])

    def test_a_rewritten_earlier_findings_file_is_sent_back(self):
        got = p66.first_round({**self.NEW, f"{D}/findings.md": "F5 settled"}, old=self.OLD)
        self.assertEqual(got, [self.want("findings.md"),  # and today's refusal, as before BK67
                               f"{D}: mutations.json was not written during this run (owed by findings.md)"])

    def test_a_first_round_that_wrote_both_files_is_not(self):
        self.assertEqual(p66.first_round({f"{p66.STEP}/contract.md": "c", f"{D}/findings.md": "F1",
                                          f"{D}/mutations.json": [ROW]}), [])


# BK56, the seen case: round 1's M3 and M8 as round 1 wrote them, and the fix round's killed re-runs R1 and R2
# (records runs/2026-12-18-BK56-step1-review, mutations.json before bb2ceb9 and mutations-fix1.json; their `batch`
# fields dropped, so no batch log is needed here)
BK56_M3 = {"id": "M3", "mutation": "key comparison dropped: any binding-level pick makes the first dict entry own",
           "site": "runtime/agent-roles.py:764", "gate": "tests/test_a.py", "verdict": "survived",
           "disposition": "open: F5"}
BK56_M8 = {"id": "M8", "mutation": "key order reversed: bare role before job-qualified",
           "site": "runtime/agent-roles.py:761-762", "gate": "tests/test_a.py", "verdict": "survived",
           "disposition": "open: F5"}
BK56_R1 = {"id": "R1", "mutation": "M3 re-run: key comparison dropped from binding_entry's picked test",
           "site": "runtime/agent-roles.py:771", "gate": "tests/test_a.py", "verdict": "killed", "disposition": None}
BK56_R2 = {"id": "R2", "mutation": "M8 re-run: binding_entry tries the bare key before the job-qualified key",
           "site": "runtime/agent-roles.py:769-770", "gate": "tests/test_a.py", "verdict": "killed",
           "disposition": None}


class BK56(unittest.TestCase):
    def files(self, r1, r2):
        return {"findings.md": "F5\n", "mutations.json": [BK56_M3, BK56_M8], "findings-fix1.md": "N1\n",
                "mutations-fix1.json": [r1, r2]}

    def test_written_write_once_it_reads_clean(self):
        self.assertEqual(folder(self.files(dict(BK56_R1, settles="mutations.json#M3"),
                                           dict(BK56_R2, settles="mutations.json#M8"))), [])

    def test_without_settles_rows_round_1_stays_open(self):
        got = folder(self.files(BK56_R1, BK56_R2))
        self.assertEqual([g.split(":")[0] + ":" + g.split(":")[1] for g in got],
                         ["mutations.json: M3 survived and is open (F5)",
                          "mutations.json: M8 survived and is open (F5)"])


import test_records_check as trc  # noqa: E402

DAY = "2026-12-22T12:00:00"  # record-contracts.json rounds.writeOnceFrom


class RegisterGitCheck(trc.Fixture):
    """(4), R3: the register flags an earlier round's file a commit edited after a later round's findings was added."""

    def check(self, edit):
        step = "2026-12-22-T1-step1-review"
        d = f"reviews/{step}"
        self.commit("T1: the change", {"src/a.py": "x\n"}, date=DAY)
        self.commit("record", {f"{d}/{n}": t for n, t in trc.TRIO.items()}, date=DAY)
        self.commit("r1", {f"{d}/findings.md": "F1\n", f"{d}/mutations.json": json.dumps([trc.KILLED])}, date=DAY)
        self.commit("r2", {f"{d}/findings-fix1.md": "N1\n", f"{d}/mutations-fix1.json": json.dumps([trc.KILLED])},
                    date=DAY)
        edit(d)
        code, out = self.run_check(as_of="2026-12-23")
        self.assertEqual(code, 0, out)
        return [w for f in self.reg()["flags"] for w in f["what"] if "an earlier round's file" in w]

    def test_an_edit_after_a_later_findings_file_is_flagged(self):
        got = self.check(lambda d: self.commit("edit", {f"{d}/mutations.json": json.dumps([trc.KILLED, trc.KILLED])},
                                             date=DAY))
        self.assertEqual(len(got), 1, got)
        self.assertIn('mutations.json is an earlier round\'s file, and commit ', got[0])
        self.assertIn('a row in mutations-fix1.json that carries "settles": "mutations.json#<row id>"', got[0])

    def test_a_git_mv_into_history_is_not_flagged(self):
        def mv(d):
            (self.repo / d / "history").mkdir()
            self.git("mv", f"{d}/mutations.json", f"{d}/history/mutations.json")
            self.git("commit", "-qm", "mv", date=DAY)
        self.assertEqual(self.check(mv), [])

    def test_an_edit_before_the_cutoff_is_not_flagged(self):
        day = "2026-12-21T12:00:00"
        global DAY
        old, DAY = DAY, day
        try:
            self.assertEqual(self.check(lambda d: self.commit("edit", {f"{d}/mutations.json": "[]"}, date=day)), [])
        finally:
            DAY = old

    def test_in_local_mode_the_git_check_adds_no_flag_and_no_note(self):
        edit = {"mutations.json": json.dumps([trc.KILLED, trc.KILLED])}
        self.assertEqual(len(self.check(lambda d: self.commit("edit", {f"{d}/{n}": t for n, t in edit.items()},
                                                              date=DAY))), 1)  # tree mode flags the edit
        self.bind(runs="local")  # the same folder read from disk: no git history is judged
        code, out = self.run_check(as_of="2026-12-23")
        self.assertEqual(code, 0, out)
        reg = self.reg()
        self.assertEqual([w for f in reg["flags"] for w in f["what"] if "an earlier round's file" in w], [])
        self.assertEqual([w for w in reg["computed"]["warnings"] if "earlier round" in w or "settles" in w], [])


if __name__ == "__main__":
    unittest.main()
