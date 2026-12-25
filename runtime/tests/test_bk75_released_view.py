"""BK75: a released test that a work order line forces is edited in a commit of its own, whose message carries the
trailer `Released-test-forced-by: <the line>`. One view, built from git, lists the released files a work order's
commits changed: `predict-gate.sh released <id>`, and the same lines at the first close, outside the notes that
enter the `work-order-closed` event. A released file is a file under the binding's test roots (records.testRoots,
else the shipped ones) that a commit naming the work order changes, removes or renames and that no commit naming
the work order added. The view refuses nothing and writes nothing.
Standard library only; every test but the first builds scratch repositories in a temporary folder.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_folders as rf  # noqa: E402

OLD = "def test_v():\n    assert v == 1\n"
NEW = "def test_v():\n    assert v == 2\n"
MORE = OLD + "\n\ndef test_w():\n    assert w == 5\n"
FORCED = "Released-test-forced-by: expected (1)"
NO_ID = "released lines changed, no forced-by line, commit names no work order"


def text(name):
    """A shipped text, its line breaks and indents read as single spaces."""
    return " ".join((rf.RUNTIME.parent / name).read_text(encoding="utf-8").split())


COMMAND = "predict-gate.sh released"
TRAILER = "`Released-test-forced-by: <the line, by number or quoted>`"
FOUR = ("it passed on BASE", "quote the work order line (the need, an expected line by number, or an amendment) "
        "that says the pinned behaviour changes", "quote the assertion that pins the old behaviour",
        "the least edit changes only the pinned value or text")


class TheTexts(unittest.TestCase):
    def test_the_engineer_s_prompt_and_brief_say_when_a_released_test_is_forced(self):
        for name in ("agents/engineer.md", "commands/change.md"):
            t = text(name)
            for words in (*FOUR, TRAILER, "in a commit that holds only that file", "before a sealed measurement",
                          "delete, skip, rename or loosen, and any test in a refactor step"):
                self.assertIn(words, t, name)

    def test_the_sentences_that_forbid_a_test_edit_stand_as_they_were(self):
        self.assertEqual(text("agents/engineer.md").count("Never adjust outputs or tests to pass."), 1)
        for name in ("commands/change.md", "commands/refactor.md"):
            self.assertEqual(text(name).count("Never edit a test or an output to make a gate pass."), 2, name)
        change = text("commands/change.md")
        self.assertIn("Never edit a test or an output to make a gate pass. A forced released test (agents/engineer.md)"
                      " is not a test fix to pass a gate: it is listed and decided (step 6.7).", change)
        self.assertIn("Never edit a test or an output to make a gate pass. A released test (a file under the "
                      "binding's test roots that this work order did not add)", change)

    def test_the_change_command_puts_the_view_before_the_review_and_into_the_pull_request(self):
        t = text("commands/change.md")
        step6, rest = t[t.index("### 6. Engineer"):t.index("### 7. Review")], t[t.index("### 7. Review"):]
        for words in ("7. **Released tests the change edited (PM → owner).**", f"`bakehouse run {COMMAND} {{id}}`",
                      "With no line, dispatch the reviewer at once.", "in one question",
                      "A refused line opens a fix round (step 8) before the review",
                      "`Released-test-forced-by: reverted, the owner's refusal <decision id>`",
                      "Under the running mode's `engineer_tests touched`"):
            self.assertIn(words, step6)
        self.assertIn("as soon as the engineer reports and step 6.7 is done", rest)
        step9 = rest[rest.index("### 9. Gates and pull request"):rest.index("### 10. Close")]
        self.assertEqual(step9.count(f"{COMMAND} {{id}}"), 2)  # the lines at close, and the pull request's text
        brief = rest[rest.index("### Reviewer brief"):]
        for words in (f"Released tests this change edited: [PM: the lines of `bakehouse run {COMMAND} {{id}}`",
                      "the quoted work order line does say this behaviour changes",
                      "the edit changes only the pinned value or text",
                      "the test still fails when the change is undone",
                      "A changed released file with no forced-by line is a finding."):
            self.assertIn(words, brief)

    def test_the_pm_skill_asks_once_per_round_and_opens_no_pull_request_before_the_answer(self):
        t = text("skills/pm/SKILL.md")
        self.assertIn(f"`bakehouse run {COMMAND} <id>`", t)
        self.assertIn("once per round", t)
        self.assertIn("Never open a pull request with a line that has no decision.", t)

    def test_the_two_docs_describe_the_trailer_the_view_the_command_and_the_lines_at_close(self):
        for name in ("docs/PROJECT-TEAM.md", "docs/PREDICT-GATE.md"):
            t = text(name)
            for words in ("`Released-test-forced-by:`", f"{COMMAND} <", "`records.testRoots`", "`tests/` and `test/`",
                          "`no forced-by line`", "`added lines only`", "first close"):
                self.assertIn(words, t, name)
        gate = text("docs/PREDICT-GATE.md")
        for words in ("released file <path>: commit <8 hex>, <what>, <forced by: <the trailer> | no forced-by line>",
                      "`released files: the view could not be built (<why>)`", "on a refused close too",
                      "They are not among the notes that enter the `work-order-closed` event",
                      "`Released-test-forced-by: reverted, the owner's refusal <decision id>`"):
            self.assertIn(words, gate)

    def test_fix_round_1_the_texts_say_where_to_run_the_view_and_what_each_kind_of_line_asks(self):
        change, engineer = text("commands/change.md"), text("agents/engineer.md")
        step6 = change[change.index("7. **Released tests the change edited"):change.index("### 7. Review")]
        for words in ("yourself, in the checkout on the job's branch", "it prints one message and exits 2",
                      "A line that ends `, commit names no work order`", "said as such",
                      "so is a commit that holds more than that one file",
                      "its subject starts with the work-order id",
                      "typed in (a bare `git revert --no-edit` gives neither)",
                      "A line whose trailer starts `reverted, the owner's refusal` is the owner's own decision "
                      "carried out: it is not put to the owner again."):
            self.assertIn(words, step6)
        brief = change[change.index("### Reviewer brief"):]
        for words in ("the commit of a forced-by line holds only that file",
                      "for it check only that the file is back to its content on BASE",
                      "`git diff --name-status --diff-filter=MDR <BASE> <head> -- <the test roots>`: a changed "
                      "released file with no line above is a finding."):
            self.assertIn(words, brief)
        # under predictions off the brief keeps the rule and the subject sentence (F3)
        off = change[change.index("[running mode, predictions off:"):]
        self.assertIn('keep two parts of the block all the same: its sentences from "A released test" to "stays an '
                      'andon.", and its sentence "Every commit subject, a fix round\'s included, starts with the '
                      'work-order id: a commit that names no id belongs to no work order."].', off)
        self.assertEqual(change.count("Every commit subject, a fix round's included, starts with the work-order id"),
                         2)
        for t in (change, engineer):
            self.assertIn("attribution line, with no blank line between them", t)
        for words in ("every commit subject, a fix round's included, starts with the work-order id",
                      "Released-test-forced-by: expected (4), \"close prints the same lines\" Co-Authored-By: "):
            self.assertIn(words, engineer)
        for name in ("docs/PROJECT-TEAM.md", "docs/PREDICT-GATE.md"):
            for words in ("`, commit names no work order`", "exits 2", "before the work order's first commit",
                          "the reviewer's own diff of the test roots"):
                self.assertIn(words, text(name).replace("before that first commit", "before the work order's "
                                                                                    "first commit"), name)

    def test_fix_round_3_the_texts_name_the_merge_line_and_read_added_lines_for_a_loosening(self):
        change = text("commands/change.md")
        step6 = change[change.index("7. **Released tests the change edited"):change.index("### 7. Review")]
        brief = change[change.index("### Reviewer brief"):]
        loose = ("An `added lines only` line is still read for a loosening (a skip, an expected failure, an early "
                 "return, a weaker assertion)")
        for part, more in ((step6, ", which stays an andon."), (brief, ": one is a finding.")):
            self.assertIn(loose + more, part)
            self.assertIn("A line that ends `, merge commit` is", part)
        for name in ("docs/PROJECT-TEAM.md", "docs/PREDICT-GATE.md"):
            for words in ("`, merge commit`", "whose subject names another work order first is not listed",
                          "after the default branch is merged into the job's branch"):
                self.assertIn(words, text(name), name)


class OwnBinding(unittest.TestCase):
    def test_this_repository_s_binding_names_its_test_folder_as_a_test_root(self):
        binding = json.loads((rf.RUNTIME.parent / ".team" / "binding.json").read_text())
        self.assertEqual(binding["records"]["testRoots"], ["runtime/tests/"])


class ReleasedView(rf.Project):
    def setUp(self):
        super().setUp()
        self.commit("released tests", {"tests/test_app.py": OLD, "tests/data/case.txt": "one\ntwo\n",
                                       "tests/test_other.py": OLD, "checks/test_c.py": OLD})

    def head(self):
        return self.git(self.repo, "rev-parse", "HEAD")[:8]

    def view(self, wo="W-1", *extra):
        rc, out = self.gate("released", wo, *extra)
        self.assertEqual(rc, 0, out)
        return out.splitlines()

    def test_no_released_file_changed_prints_nothing(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.assertEqual(self.gate("released", "W-1"), (0, ""))

    def test_a_changed_released_file_with_a_trailer_names_its_forced_by_line(self):
        self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW}, FORCED)
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, released lines "
                                       "changed, forced by: expected (1)"])

    def test_a_trailer_is_read_beside_another_trailer_in_the_last_paragraph(self):
        self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW},
                    'Released-test-forced-by: the need, "the count is 2"\nCo-Authored-By: A <a@example.invalid>')
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, released lines "
                                       'changed, forced by: the need, "the count is 2"'])

    def test_a_changed_released_file_without_a_trailer_says_no_forced_by_line(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n", "tests/test_app.py": NEW})
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, released lines "
                                       "changed, no forced-by line"])

    def test_a_trailer_named_only_in_the_subject_is_no_forced_by_line(self):
        self.commit("W-1: Released-test-forced-by: expected (1)", {"tests/test_app.py": NEW})
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, released lines "
                                       "changed, no forced-by line"])

    def test_a_released_file_with_only_added_lines_owes_no_forced_by_line(self):
        self.commit("W-1: a new case", {"tests/test_app.py": MORE})
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, added lines only"])

    def test_a_fixture_under_the_test_roots_is_a_released_file(self):
        self.commit("W-1: the case file", {"tests/data/case.txt": "one\n2\n"})
        self.assertEqual(self.view(), [f"released file tests/data/case.txt: commit {self.head()}, released lines "
                                       "changed, no forced-by line"])

    def test_a_renamed_released_file_is_listed_with_both_names(self):
        self.git(self.repo, "mv", "tests/test_app.py", "tests/test_application.py")
        self.commit("W-1: a better name")
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, renamed to "
                                       "tests/test_application.py, no forced-by line"])

    def test_a_renamed_released_file_changed_later_is_still_a_released_file(self):
        self.git(self.repo, "mv", "tests/test_app.py", "tests/test_application.py")
        self.commit("W-1: a better name")
        first = self.head()
        self.commit("W-1: and its value", {"tests/test_application.py": NEW}, FORCED)
        self.assertEqual(self.view(), [
            f"released file tests/test_app.py: commit {first}, renamed to tests/test_application.py, "
            "no forced-by line",
            f"released file tests/test_application.py: commit {self.head()}, released lines changed, "
            "forced by: expected (1)"])

    def test_a_removed_released_file_is_listed(self):
        self.git(self.repo, "rm", "-q", "tests/test_app.py")
        self.commit("W-1: the test is gone")
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, removed, "
                                       "no forced-by line"])

    def test_a_removed_released_file_stays_listed_when_the_work_order_adds_it_again(self):
        self.git(self.repo, "rm", "-q", "tests/test_app.py")
        self.commit("W-1: the test is gone")
        first = self.head()
        self.commit("W-1: and back, changed", {"tests/test_app.py": "def test_v():\n    pass\n"})
        self.commit("W-1: and changed again", {"tests/test_app.py": "def test_v():\n    return\n"})
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {first}, removed, "
                                       "no forced-by line"])

    def test_a_new_test_file_is_not_listed_nor_its_later_changes(self):
        self.commit("W-1: a new test", {"tests/test_new.py": OLD})
        self.commit("W-1: the new test, changed", {"tests/test_new.py": NEW})
        self.git(self.repo, "mv", "tests/test_new.py", "tests/test_newer.py")
        self.commit("W-1: the new test, renamed")
        self.commit("W-1: the new test, changed again", {"tests/test_newer.py": OLD})
        self.assertEqual(self.view(), [])

    def test_a_repository_with_no_remote_is_read_as_any_other(self):
        self.assertEqual(self.git(self.repo, "remote"), "")
        self.git(self.repo, "checkout", "-q", "-b", "fix/W-1-job")
        self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW}, FORCED)
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, released lines "
                                       "changed, forced by: expected (1)"])

    def test_a_file_changed_by_a_commit_that_names_another_work_order_is_not_listed(self):
        self.commit("W-2: another job's test", {"tests/test_other.py": NEW})
        self.commit("W-12: a longer id", {"tests/test_other.py": MORE})
        self.commit("W-2: follows W-1", {"tests/data/case.txt": "2\n"})
        self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW}, FORCED)
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, released lines "
                                       "changed, forced by: expected (1)"])
        self.assertEqual(len(self.view("W-2")), 2)

    def test_a_commit_that_names_no_work_order_is_listed_after_the_work_order_s_first_commit(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.commit("fix the failing test", {"tests/test_app.py": NEW})
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, " + NO_ID])
        self.commit("and its trailer", {"tests/test_other.py": MORE, "tests/test_app.py": OLD}, FORCED)
        self.assertEqual(self.view()[1:], [
            f"released file tests/test_app.py: commit {self.head()}, released lines changed, forced by: expected (1), "
            "commit names no work order",
            f"released file tests/test_other.py: commit {self.head()}, added lines only, forced by: expected (1), "
            "commit names no work order"])

    def test_a_file_a_commit_with_no_id_adds_is_not_listed_and_is_not_the_work_order_s_own(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.commit("a new test, no id", {"tests/test_plain.py": OLD})
        self.assertEqual(self.view(), [])
        self.commit("W-1: and its value", {"tests/test_plain.py": NEW})
        self.assertEqual(self.view(), [f"released file tests/test_plain.py: commit {self.head()}, released lines "
                                       "changed, no forced-by line"])

    def test_a_commit_with_no_id_that_changes_the_work_order_s_own_file_is_not_listed(self):
        self.commit("W-1: a new test", {"tests/test_new.py": OLD})
        self.commit("its value, no id", {"tests/test_new.py": NEW})
        self.assertEqual(self.view(), [])

    def test_a_subject_that_names_another_work_order_first_is_not_listed(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.commit("W-2: fix the test of W-1", {"tests/test_app.py": NEW})
        self.assertEqual(self.view(), [])

    def test_a_named_merge_that_brings_in_a_commit_with_no_id_lists_that_commit(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.git(self.repo, "checkout", "-q", "-b", "side")
        self.commit("fix the failing test", {"tests/test_app.py": NEW})
        plain = self.head()
        self.git(self.repo, "checkout", "-q", "main")
        self.commit("W-1: more", {"src/app.py": "v = 3\n"})
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "W-1: merge side", "side")
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {plain}, " + NO_ID])

    def test_a_commit_with_no_id_before_the_work_order_s_first_commit_is_not_listed(self):
        # the named limit: the reviewer's own diff of the test roots covers it
        self.commit("fix a test, before the job", {"tests/test_app.py": NEW})
        self.assertEqual(self.view(), [])
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.assertEqual(self.view(), [])

    def test_a_repository_with_no_commit_is_bad_input(self):
        empty, other = self.t / "empty", self.t / "a-binding.json"
        self.git(self.t, "init", "-q", "-b", "main", str(empty))
        other.write_text(json.dumps(self.binding))
        rc, out = self.gate("released", "W-1", "--repo", str(empty), "--binding", str(other))
        self.assertEqual(rc, 2, out)
        self.assertIn("has no commit: the view reads the work order's commits from git", out)

    def test_a_file_the_work_order_added_and_removed_is_no_longer_its_own(self):
        self.commit("W-1: a new test", {"tests/test_new.py": OLD})
        self.git(self.repo, "rm", "-q", "tests/test_new.py")
        self.commit("W-1: the new test is gone")
        self.git(self.repo, "mv", "tests/test_app.py", "tests/test_new.py")
        self.commit("W-1: a released test takes its name")
        first = self.head()
        self.commit("W-1: and changes", {"tests/test_new.py": NEW})
        self.assertEqual(self.view(), [
            f"released file tests/test_app.py: commit {first}, renamed to tests/test_new.py, no forced-by line",
            f"released file tests/test_new.py: commit {self.head()}, released lines changed, no forced-by line"])

    def test_a_named_ancestor_dated_after_its_named_child_is_still_listed(self):
        # fix round 2 (F10): the work order's first commit is found by ancestry, not by commit date
        def dated(msg, files, when):
            self.write(self.repo, files)
            self.git(self.repo, "add", "-A")
            self.git(self.repo, "commit", "-q", "-m", msg, env=dict(self.env, GIT_AUTHOR_DATE=when,
                                                                    GIT_COMMITTER_DATE=when))
            return self.head()
        a = dated("W-1: A, edits a released test", {"tests/test_app.py": NEW}, "2026-11-10T12:00:10+00:00")
        self.git(self.repo, "checkout", "-q", "-b", "one")
        f = dated("W-1: F, its child, dated before it", {"src/app.py": "v = 2\n", "tests/test_other.py": NEW},
                  "2026-11-10T12:00:05+00:00")
        self.git(self.repo, "checkout", "-q", "-b", "two", "main")
        dated("W-2: X, a second lane", {"src/y.py": "y\n"}, "2026-11-10T12:00:20+00:00")
        self.git(self.repo, "checkout", "-q", "one")
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "W-1: merge two", "two")
        self.assertCountEqual(self.view(), [
            f"released file tests/test_app.py: commit {a}, released lines changed, no forced-by line",
            f"released file tests/test_other.py: commit {f}, released lines changed, no forced-by line"])

    def merge(self, subject, *branches, files=None, rm=()):
        """A merge commit of the branches into the one checked out; files are written, and rm removed, before it
        is committed."""
        self.git(self.repo, "merge", "-q", "--no-commit", "--no-ff", *branches, check=False)
        for path in rm:
            self.git(self.repo, "rm", "-q", path)
        self.write(self.repo, files or {})
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", subject)
        return self.head()

    def lane(self, name, files):
        self.git(self.repo, "checkout", "-q", "-b", name)
        self.commit(f"W-2: the lane {name}", files)
        self.git(self.repo, "checkout", "-q", "main")

    def test_a_conflict_resolved_by_hand_in_a_merge_is_listed(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.lane("lane", {"tests/test_app.py": OLD.replace("== 1", "== 5")})
        self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW}, FORCED)
        forced = self.head()
        m = self.merge("W-1: merge the lane", "lane", files={"tests/test_app.py": OLD.replace("== 1", "== 3")})
        self.assertEqual(self.view(), [
            f"released file tests/test_app.py: commit {forced}, released lines changed, forced by: expected (1)",
            f"released file tests/test_app.py: commit {m}, released lines changed, no forced-by line, merge commit"])

    def test_a_merge_edited_before_its_commit_is_listed_and_a_clean_merge_is_not(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.lane("clean", {"src/y.py": "y\n"})
        self.merge("W-1: merge the clean lane", "clean")
        self.assertEqual(self.view(), [])
        self.lane("lane", {"src/z.py": "z\n"})
        m = self.merge("W-1: merge the lane", "lane", files={"tests/test_app.py": MORE, "tests/test_m.py": OLD})
        # added lines in a merge are not judged harmless, and a file the merge adds is not a released file
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {m}, released lines changed, "
                                       "no forced-by line, merge commit"])

    def test_a_merge_that_names_no_work_order_carries_both_endings_and_another_work_order_s_merge_none(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n", "tests/test_new.py": OLD})
        self.lane("lane", {"src/z.py": "z\n"})
        self.merge("W-2: merge for another job", "lane", files={"tests/test_other.py": NEW})
        self.assertEqual(self.view(), [])
        self.lane("two", {"src/y.py": "y\n"})
        m = self.merge("Merge the lane two", "two", files={"tests/test_app.py": NEW, "tests/test_new.py": NEW},
                       rm=("tests/test_other.py",))
        self.assertEqual(len(self.git(self.repo, "rev-list", "--parents", "-1", "HEAD").split()), 3)
        self.assertEqual(self.view(), [
            f"released file tests/test_app.py: commit {m}, " + NO_ID + ", merge commit",
            f"released file tests/test_other.py: commit {m}, removed, no forced-by line, commit names no work order, "
            "merge commit"])

    def test_a_merge_of_three_parents_is_listed(self):
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        self.lane("one", {"src/y.py": "y\n"})
        self.lane("two", {"src/z.py": "z\n"})
        m = self.merge("W-1: merge two lanes", "one", "two", files={"tests/test_app.py": NEW})
        self.assertEqual(len(self.git(self.repo, "rev-list", "--parents", "-1", "HEAD").split()), 4)
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {m}, released lines changed, "
                                       "no forced-by line, merge commit"])

    def test_one_line_per_commit_and_file_oldest_first(self):
        self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW}, FORCED)
        first = self.head()
        self.commit("W-1: two files", {"tests/test_app.py": OLD, "tests/test_other.py": MORE})
        self.assertEqual(self.view(), [
            f"released file tests/test_app.py: commit {first}, released lines changed, forced by: expected (1)",
            f"released file tests/test_app.py: commit {self.head()}, released lines changed, no forced-by line",
            f"released file tests/test_other.py: commit {self.head()}, added lines only"])

    def test_the_binding_s_test_roots_replace_the_shipped_ones(self):
        self.commit("W-1: both folders", {"tests/test_app.py": NEW, "checks/test_c.py": NEW})
        self.assertEqual(self.view(), [f"released file tests/test_app.py: commit {self.head()}, released lines "
                                       "changed, no forced-by line"])
        self.bind(dict(self.binding, records={"testRoots": ["checks/"]}))
        self.assertEqual(self.view(), [f"released file checks/test_c.py: commit {self.head()}, released lines "
                                       "changed, no forced-by line"])

    def test_the_view_reads_a_repository_and_a_binding_file_it_is_given(self):
        self.commit("W-1: both folders", {"tests/test_app.py": NEW, "checks/test_c.py": NEW})
        other = self.t / "other-binding.json"
        other.write_text(json.dumps(dict(self.binding, records={"testRoots": ["checks/"]})))
        rc, out = self.gate("released", "W-1", "--repo", str(self.repo), "--binding", str(other), cwd=self.t)
        self.assertEqual((rc, out), (0, f"released file checks/test_c.py: commit {self.head()}, released lines "
                                        "changed, no forced-by line\n"))
        # a plain clone has no records pointer, so no team is found in it: the named binding file is enough
        clone = self.t / "clone"
        self.git(self.t, "clone", "-q", str(self.repo), str(clone))
        self.assertEqual(self.gate("released", "W-1", "--repo", str(clone), "--binding", str(other)), (rc, out))
        rc, out = self.gate("released", "W-1", "--repo", str(clone))
        self.assertEqual(rc, 2, out)
        self.assertIn("no records folder", out)

    def test_the_view_writes_nothing(self):
        self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW}, FORCED)
        before = (self.events(), self.git(self.repo, "rev-parse", "HEAD"), self.git(self.records, "rev-parse", "HEAD"))
        self.view()
        rc, out = self.gate("released", "nope")
        self.assertEqual(rc, 2, out)
        self.assertIn("does not match the binding's tracker id form", out)
        self.bind(dict(self.binding, records={"testRoots": "tests/"}))
        rc, out = self.gate("released", "W-1")
        self.assertEqual(rc, 2, out)
        self.assertIn("'records.testRoots'", out)
        self.bind(self.binding)
        self.assertEqual((self.events(), self.git(self.repo, "rev-parse", "HEAD"),
                          self.git(self.records, "rev-parse", "HEAD")), before)
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")
        self.assertEqual(self.git(self.records, "status", "--porcelain"), "")


class TheJobsBranch(rf.Project):
    """Fix round 1: `released` in a checkout whose HEAD does not hold the tip of the item's branch."""
    LINE = "released file tests/test_app.py: commit {}, released lines changed, forced by: expected (1)"

    def setUp(self):
        super().setUp()
        self.commit("released tests, and the item", {"tests/test_app.py": OLD,
                                                     "T.md": "id: W-1\nneed: n\nbranch: fix/W-1-job\n"})
        self.git(self.repo, "checkout", "-q", "-b", "fix/W-1-job")
        self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW}, FORCED)
        self.line = self.LINE.format(self.git(self.repo, "rev-parse", "HEAD")[:8])

    def test_on_the_job_s_branch_the_lines_are_printed(self):
        self.assertEqual(self.gate("released", "W-1"), (0, self.line + "\n"))

    def test_another_branch_checked_out_while_the_job_s_branch_is_unmerged_is_bad_input(self):
        before = self.events()
        self.git(self.repo, "checkout", "-q", "main")
        rc, out = self.gate("released", "W-1")
        self.assertEqual(rc, 2, out)
        self.assertNotIn("released file", out)
        self.assertEqual(len(out.splitlines()), 1, out)
        for words in ("predict-gate: bad input: ", "is on main at ",
                      "does not hold the tip of W-1's branch fix/W-1-job",
                      "Run it in the checkout on fix/W-1-job, or pass --repo <that checkout>"):
            self.assertIn(words, out)
        self.assertEqual(self.events(), before)
        # a detached HEAD at the branch's tip holds it
        self.git(self.repo, "checkout", "-q", "--detach", "fix/W-1-job")
        self.assertEqual(self.gate("released", "W-1"), (0, self.line + "\n"))

    def test_the_job_s_branch_merged_into_head_prints_the_lines(self):
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "merge the job", "fix/W-1-job")
        self.assertEqual(self.gate("released", "W-1"), (0, self.line + "\n"))

    def test_the_job_s_branch_deleted_reads_as_before(self):
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "branch", "-q", "-D", "fix/W-1-job")
        self.assertEqual(self.gate("released", "W-1"), (0, ""))

    def test_an_item_with_no_branch_line_reads_as_before(self):
        self.git(self.repo, "checkout", "-q", "main")
        self.commit("the item, no branch line", {"T.md": "id: W-1\nneed: n\n"})
        self.git(self.repo, "branch", "-q", "-D", "fix/W-1-job")
        self.assertEqual(self.gate("released", "W-1"), (0, ""))


class CloseShowsTheView(rf.Project):
    def flow(self, tests, plain=False):
        """unsealed_flow, with the work order's test commit (if any) beside its code commit; plain: a commit
        with no id in its subject that changes a released file."""
        self.commit("released tests", {"tests/test_app.py": OLD, "tests/test_other.py": OLD})
        self.rcommit("W-1: prediction", {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})
        self.commit("W-1: the change", {"src/app.py": "v = 2\n"})
        lines = []
        if tests:
            self.commit("W-1: the test that pins v", {"tests/test_app.py": NEW}, FORCED)
            lines.append(f"released file tests/test_app.py: commit {self.git(self.repo, 'rev-parse', 'HEAD')[:8]}, "
                         "released lines changed, forced by: expected (1)")
            self.commit("W-1: another", {"tests/test_other.py": NEW})
            lines.append(f"released file tests/test_other.py: commit {self.git(self.repo, 'rev-parse', 'HEAD')[:8]}, "
                         "released lines changed, no forced-by line")
        if plain:
            self.commit("fix the failing test", {"tests/test_app.py": NEW})
            lines.append(f"released file tests/test_app.py: commit {self.git(self.repo, 'rev-parse', 'HEAD')[:8]}, "
                         + NO_ID)
        self.rcommit("W-1: measurement", {"moves.measured.json": rf.PASS_M})
        return lines

    def closed(self):
        return [e for e in self.events() if e["kind"] == "work-order-closed"]

    def test_the_first_close_prints_the_view_s_lines_and_the_closed_event_does_not_hold_them(self):
        lines = self.flow(tests=True)
        rc, view = self.gate("released", "W-1")
        self.assertEqual((rc, view.splitlines()), (0, lines))
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        shown = out.splitlines()
        self.assertEqual([x for x in shown if "released file" in x], lines)
        self.assertLess(shown.index(lines[-1]), shown.index(next(x for x in shown if x.startswith("Result: CLOSED"))))
        self.assertLess(shown.index(next(x for x in shown if x.startswith("Work order W-1: "))), shown.index(lines[0]))
        (event,) = self.closed()
        self.assertEqual([x for x in event["note"].split("; ") if x.startswith("note: ")], [])
        for word in ("released file", "forced", "tests/test_app.py", "tests/test_other.py"):
            self.assertNotIn(word, self.ledger.read_text())

    def test_close_prints_the_line_of_a_commit_that_names_no_work_order_and_its_event_does_not_hold_it(self):
        lines = self.flow(tests=False, plain=True)
        self.assertEqual(len(lines), 1)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertEqual([x for x in out.splitlines() if "released file" in x], lines)
        (event,) = self.closed()
        self.assertEqual([x for x in event["note"].split("; ") if x.startswith("note: ")], [])
        for word in ("released file", "names no work order", "tests/test_app.py"):
            self.assertNotIn(word, self.ledger.read_text())

    def test_close_prints_a_merge_line_and_its_event_does_not_hold_it(self):
        self.flow(tests=False)
        self.git(self.repo, "checkout", "-q", "-b", "lane")
        self.commit("W-2: the lane", {"notes.txt": "n\n"})
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "merge", "-q", "--no-commit", "--no-ff", "lane")
        self.write(self.repo, {"tests/test_app.py": NEW})
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "W-1: merge the lane")
        line = (f"released file tests/test_app.py: commit {self.git(self.repo, 'rev-parse', 'HEAD')[:8]}, released "
                "lines changed, no forced-by line, merge commit")
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertEqual([x for x in out.splitlines() if "released file" in x], [line])
        (event,) = self.closed()
        self.assertEqual([x for x in event["note"].split("; ") if x.startswith("note: ")], [])
        for word in ("released file", "merge commit", "tests/test_app.py"):
            self.assertNotIn(word, self.ledger.read_text())

    def test_a_close_with_no_released_file_changed_prints_no_line(self):
        self.assertEqual(self.flow(tests=False), [])
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("released file", out)
        self.assertEqual(len(self.closed()), 1)

    def test_a_refused_close_prints_the_view_s_lines_and_keeps_its_exit_code(self):
        lines = self.flow(tests=True)
        self.commit("W-1: late code", {"src/app.py": "v = 3\n"})
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 1, out)
        self.assertIn("Result: REFUSED", out)
        self.assertEqual([x for x in out.splitlines() if "released file" in x], lines)
        for e in self.events():
            self.assertNotIn("released file", json.dumps(e))

    def test_close_merged_does_not_print_the_view(self):
        self.flow(tests=True)
        rc, out = self.gate("close", "W-1")
        self.assertEqual(rc, 0, out)
        rc, out = self.gate("close", "W-1", "--merged")
        self.assertNotIn("released file", out)

    def test_a_view_that_cannot_be_built_changes_no_close_result(self):
        self.flow(tests=True)
        self.bind(dict(self.binding, records={"testRoots": "tests/"}))
        self.commit("W-1: a binding the view cannot read")
        rc, out = self.gate("close", "W-1")
        self.assertIn("released files: the view could not be built", out)
        self.assertNotIn("released file tests/", out)
        self.bind(self.binding)
        self.commit("W-1: the binding as it was")
        again, out2 = self.gate("close", "W-1")
        self.assertEqual((rc, [x for x in out.splitlines() if x.startswith("Result: ")]),
                         (again, [x for x in out2.splitlines() if x.startswith("Result: ")]))


if __name__ == "__main__":
    unittest.main()
