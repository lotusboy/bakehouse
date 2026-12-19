"""Work order BK60: a run-record role (the reviewer) dispatched in a bound repository with no line labelled as a
record folder is refused at dispatch, naming the line to add, with the gate id dispatch:record-folder; before, it went
ahead, and its stop fell back to the session's own checkout (the wrong repository for a review run in a lane clone).
Unchanged: a reviewer with a one-line full-path line; a reviewer with no binding; a plain agent type; a change
engineer with no line. Uses test_gate_events' scratch project and hook helpers; only the tests defined here run from
this file.
"""

import json
import subprocess
import unittest

import test_gate_events as ge

MISSING = "the brief has no line labelled as a record folder"
FORM = "(`Record folder: ~/<path>/`)"


class Helpers:
    hook = ge.TestRefusalsWriteOneEvent.hook
    home = ge.TestRefusalsWriteOneEvent.home
    pre = ge.TestRefusalsWriteOneEvent.pre

    def answer(self, st, prompt, cwd=None):
        p = self.hook(self.pre(st, prompt, cwd=cwd))
        out = json.loads(p.stdout) if p.stdout.strip() else {}
        h = out.get("hookSpecificOutput") or {}
        return h.get("permissionDecision") or "none", h.get("permissionDecisionReason", "")


class TreeMode(Helpers, ge.Scratch):
    def test_a_reviewer_with_no_line_is_refused_naming_the_line(self):
        got, why = self.answer("role:reviewer", "Review W1.\nStop line: 90,000\n")
        self.assertEqual(got, "deny", why)
        self.assertIn(MISSING, why)
        self.assertIn(FORM, why)
        self.assertIn("a bound repository's reviews folder", why)
        self.assertEqual([e["gate"] for e in self.refusals()], ["dispatch:record-folder"])

    def test_a_reviewer_with_a_one_line_full_path_goes_ahead(self):
        got, why = self.answer("role:reviewer",
                               f"Review W1.\nRecord folder: {self.work}/runs/2026-01-03-W1-x/\nStop line: 90,000\n")
        self.assertNotEqual(got, "deny", why)
        self.assertEqual(self.refusals(), [])

    def test_a_reviewer_with_no_binding_goes_ahead(self):
        elsewhere = self.root / "elsewhere"
        subprocess.run(["git", "init", "-q", str(elsewhere)], check=True)
        got, why = self.answer("role:reviewer", "Review W1.\nStop line: 90,000\n", cwd=elsewhere)
        self.assertNotEqual(got, "deny", why)
        self.assertEqual(self.refusals(), [])

    def test_a_plain_agent_type_and_a_change_engineer_are_unchanged(self):
        for st, prompt in (("general-purpose", "Look at W1.\n"),
                           ("role:change:engineer", "Work order T7: x\nStop line: 90,000\n")):
            with self.subTest(st=st):
                got, why = self.answer(st, prompt)
                self.assertNotIn(MISSING, why)
        self.assertNotIn("dispatch:record-folder", [e["gate"] for e in self.refusals()])


class RecordsMode(Helpers, ge.Scratch):
    def setUp(self):
        super().setUp()
        self.binding.pop("reviews")  # records mode: run folders are runs/ in the records worktree
        (self.work / ".team" / "binding.json").write_text(json.dumps(self.binding))

    def test_the_refusal_names_the_records_runs_folder(self):
        got, why = self.answer("role:reviewer", "Review W1.\nStop line: 90,000\n")
        self.assertEqual(got, "deny", why)
        self.assertIn(MISSING, why)
        self.assertIn("the records runs/ folder", why)



class NotOwned(Helpers, ge.Scratch):
    """BK60 fix round 2 (review F2): the refusal reads the stop's own rule (record_demanded): a binding the owner does
    not own demands a record only when it names a reviews folder."""

    def bind(self, **fields):
        self.binding.pop("reviews")
        self.binding.update(owned=False, **fields)
        (self.work / ".team" / "binding.json").write_text(json.dumps(self.binding))

    def test_no_reviews_folder_demands_no_record_so_no_refusal(self):
        self.bind()
        got, why = self.answer("role:reviewer", "Review W1.\nStop line: 90,000\n")
        self.assertNotEqual(got, "deny", why)
        self.assertEqual(self.refusals(), [])

    def test_a_reviews_folder_demands_one_so_the_refusal_holds(self):
        self.bind(reviews="runs/")
        got, why = self.answer("role:reviewer", "Review W1.\nStop line: 90,000\n")
        self.assertEqual(got, "deny", why)
        self.assertIn(MISSING, why)



class PlaceNotUsable(Helpers, ge.Scratch):
    """BK60 fix round 3 (the owner's blind review F1): an owned binding whose run folders do not resolve (an unsafe
    `reviews`, a bad `runs`) has no record checked at stop, so a reviewer with no line goes ahead, as before BK60."""

    def test_an_unsafe_reviews_or_a_bad_runs_is_not_refused_for_the_line(self):
        for field, value in (("reviews", "../outside/"), ("runs", "bogus")):
            with self.subTest(field=field):
                b = dict(self.binding, **{field: value})
                (self.work / ".team" / "binding.json").write_text(json.dumps(b))
                got, why = self.answer("role:reviewer", "Review W1.\nStop line: 90,000\n")
                self.assertNotIn(MISSING, why)
                self.assertNotIn("dispatch:record-folder", [e["gate"] for e in self.refusals()])


if __name__ == "__main__":
    unittest.main()
