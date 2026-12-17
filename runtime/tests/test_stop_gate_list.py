"""0.18.3: a records-mode reviewer stop reads the binding's gate list in the code checkout that holds the binding it
read, whatever the stop's session folder; and a gate list it cannot read is named, not blamed on the rows."""
import json
import shutil
import subprocess
import unittest

import test_gate_events as tge

NOT_A_GATE = "is neither a gate id from the binding's gate list"


class TestRecordsModeStopGateList(tge.Scratch):
    hook = tge.TestRefusalsWriteOneEvent.hook
    home = tge.TestRefusalsWriteOneEvent.home
    pre = tge.TestRefusalsWriteOneEvent.pre
    sent = tge.TestRefusalsWriteOneEvent.sent
    stop = tge.TestRefusalsWriteOneEvent.stop
    verdict = tge.TestRefusalsWriteOneEvent.verdict

    def setUp(self):
        super().setUp()
        self.binding.pop("reviews")  # records mode: run folders are runs/ in the records worktree
        self.binding["gates"] = {"unit": ".team/gates.json#gates"}
        (self.work / ".team" / "binding.json").write_text(json.dumps(self.binding))
        (self.work / ".team" / "gates.json").write_text(json.dumps({"gates": [{"id": "unit"}]}))
        self.git("add", ".team")
        self.git("commit", "-q", "-m", "bind")
        # the locator's `root` answer fails (as a timeout or a not-found would); every other field answers
        p = self.rt / "team_roles.py"
        p.write_text(p.read_text() + "\n\n_real_locate = locate\n\n\ndef locate(field, *a, **k):\n"
                     "    return (None, 'test: no root answer') if field == 'root' else _real_locate(field, *a, **k)\n")
        self.other = self.root / "other-repo"
        subprocess.run(["git", "init", "-q", str(self.other)], check=True)
        self.plain = self.root / "plain"
        self.plain.mkdir()

    def review(self, cwd, gate):
        rv = self.records / "runs" / "rv"
        shutil.rmtree(rv, ignore_errors=True)
        sent = self.sent("role:reviewer", f"Review W1.\nRecord folder: {rv}/\nStop line: 90,000\n")
        (rv / "review").mkdir(parents=True)
        (rv / "review" / "findings.md").write_text("F1\n")
        (rv / "review" / "mutations.json").write_text(json.dumps(
            [{"id": "m1", "mutation": "x", "site": "a.py:1", "gate": gate, "verdict": "killed"}]))
        (rv / "contract.md").write_text("c\n")
        p = self.hook(self.stop("reviewer", sent, "r", cwd=str(cwd)))
        return self.verdict(p), p.stdout

    def test_a_stop_outside_the_repo_with_no_root_answer_accepts_a_valid_gate_and_sends_back_a_bad_one(self):
        for name, cwd in [("records", self.records), ("plain", self.plain), ("other-repo", self.other)]:
            with self.subTest(cwd=name):
                v, out = self.review(cwd, "unit")
                self.assertNotEqual(v, "block", out)
                v, out = self.review(cwd, "nosuch")
                self.assertEqual(v, "block", out)
                self.assertIn('m1\'s gate \\"nosuch\\" ' + NOT_A_GATE, out)

    def test_the_same_stop_from_the_repo_is_unchanged(self):
        v, out = self.review(self.work, "unit")
        self.assertNotEqual(v, "block", out)
        v, out = self.review(self.work, "nosuch")
        self.assertEqual(v, "block", out)
        self.assertIn(NOT_A_GATE, out)

    def test_a_gate_file_missing_from_the_code_root_is_named_and_no_row_is_blamed_for_it(self):
        self.binding["gates"] = {"unit": ".team/gates.json#gates", "more": ".team/missing.json#gates"}
        (self.work / ".team" / "binding.json").write_text(json.dumps(self.binding))
        self.git("add", ".team")
        self.git("commit", "-q", "-m", "a gate file that is not there")
        for name, cwd in [("work", self.work), ("records", self.records)]:
            with self.subTest(cwd=name):
                # fix1 F2: was gate "unit", blocked with the file named; now a row whose gate is in no list read
                # (a gate file nothing needed no longer blocks: test_stop_gate_list_fix1)
                v, out = self.review(cwd, "nosuch")
                self.assertEqual(v, "block", out)
                self.assertIn(f"the gate list could not be read: .team/missing.json (a `gates` pointer of the "
                              f"binding) cannot be read in {self.work}", out)
                self.assertNotIn(NOT_A_GATE, out)


if __name__ == "__main__":
    unittest.main()
