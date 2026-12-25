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


if __name__ == "__main__":
    unittest.main()
