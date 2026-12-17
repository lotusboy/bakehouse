"""0.18.3 fix1: the code root of a sidecar team or a symlinked .team folder (F1); a gate file nothing needed does not
block the reviewer, and one that stopped rows' checks is named with their count (F2, F3); a prediction refusal from a
session folder outside the repo lands in the project's ledger (F4)."""
import json
import os
import shutil
import subprocess
import unittest

import test_gate_events as tge
import test_stop_gate_list as tsg

NOT_A_GATE = tsg.NOT_A_GATE


class TestCodeRootOfABindingOutsideTheRepo(tge.Scratch):
    """F1: the real locator; the binding file is not at <repo>/.team/binding.json in the repository's own folder."""
    hook, home, pre, sent, stop, verdict = (tsg.TestRecordsModeStopGateList.hook, tsg.TestRecordsModeStopGateList.home,
                                            tsg.TestRecordsModeStopGateList.pre, tsg.TestRecordsModeStopGateList.sent,
                                            tsg.TestRecordsModeStopGateList.stop,
                                            tsg.TestRecordsModeStopGateList.verdict)
    review = tsg.TestRecordsModeStopGateList.review

    def setUp(self):
        super().setUp()
        self.binding.pop("reviews")
        self.binding["gates"] = {"unit": "gates.json#gates"}
        (self.work / "gates.json").write_text(json.dumps({"gates": [{"id": "unit"}]}))
        shutil.rmtree(self.work / ".team")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "gates at the root; no .team")
        self.plain = self.root / "plain"
        self.plain.mkdir()

    def check(self):
        v, out = self.review(self.plain, "unit")
        self.assertNotEqual(v, "block", out)
        v, out = self.review(self.plain, "nosuch")
        self.assertEqual(v, "block", out)
        self.assertIn('m1\'s gate \\"nosuch\\" ' + NOT_A_GATE, out)

    def test_a_sidecar_teams_stop_outside_the_repo_reads_the_gate_list_in_the_repo(self):
        side = self.root / "sidecar"
        side.mkdir()
        (side / "binding.json").write_text(json.dumps(self.binding))
        self.git("config", "bakehouse.sidecar", str(side))
        self.check()

    def test_a_symlinked_team_folders_stop_outside_the_repo_reads_the_gate_list_in_the_repo(self):
        elsewhere = self.root / "team-elsewhere"
        elsewhere.mkdir()
        (elsewhere / "binding.json").write_text(json.dumps(self.binding))
        os.symlink(elsewhere, self.work / ".team")
        self.check()


class TestAnUnreadGateFile(tsg.TestRecordsModeStopGateList):
    """F2, F3 (with the root lookup failing, as in test_stop_gate_list)."""

    def setUp(self):
        super().setUp()
        self.binding["gates"] = {"unit": ".team/gates.json#gates", "more": ".team/missing.json#gates"}
        (self.work / ".team" / "binding.json").write_text(json.dumps(self.binding))
        self.git("add", ".team")
        self.git("commit", "-q", "-m", "a gate file that is not there")

    def test_a_gate_file_nothing_needed_does_not_block_the_reviewer(self):
        for name, cwd in [("work", self.work), ("records", self.records)]:
            with self.subTest(cwd=name):
                v, out = self.review(cwd, "unit")
                self.assertNotEqual(v, "block", out)

    def test_a_row_whose_gate_is_in_no_list_read_names_the_file_and_the_count_not_the_row(self):
        for name, cwd in [("work", self.work), ("records", self.records)]:
            with self.subTest(cwd=name):
                v, out = self.review(cwd, "nosuch")
                self.assertEqual(v, "block", out)
                self.assertIn(f"the gate list could not be read: .team/missing.json (a `gates` pointer of the binding) "
                              f"cannot be read in {self.work}, so the gates of 1 row were not checked", out)
                self.assertNotIn(NOT_A_GATE, out)

    test_the_same_stop_from_the_repo_is_unchanged = None
    test_a_stop_outside_the_repo_with_no_root_answer_accepts_a_valid_gate_and_sends_back_a_bad_one = None
    test_a_gate_file_missing_from_the_code_root_is_named_and_no_row_is_blamed_for_it = None


class TestPredictionRefusalFromOutsideTheRepo(tsg.TestRecordsModeStopGateList):
    """F4: with the root lookup failing, an engineer's stop from a plain folder writes its refusal to the project's
    ledger (prediction_stop's code root comes from the record's binding, not the cwd's)."""

    def test_a_stop_with_no_prediction_from_a_plain_folder_writes_stop_prediction_to_the_projects_ledger(self):
        rec = self.records / "runs" / "2026-01-02-T7-step1-review"
        sent = self.sent("role:change:engineer", f"Work order T7: x\nRecord folder: {rec}/\nStop line: 90,000\n")
        rec.mkdir(parents=True)
        self.assertEqual(self.verdict(self.hook(self.stop("engineer", sent, "e", cwd=str(self.plain)))), "block")
        self.assertEqual([(e["gate"], e["task"]) for e in self.refusals()], [("stop:prediction", "T7")])

    test_the_same_stop_from_the_repo_is_unchanged = None
    test_a_stop_outside_the_repo_with_no_root_answer_accepts_a_valid_gate_and_sends_back_a_bad_one = None
    test_a_gate_file_missing_from_the_code_root_is_named_and_no_row_is_blamed_for_it = None


if __name__ == "__main__":
    unittest.main()
