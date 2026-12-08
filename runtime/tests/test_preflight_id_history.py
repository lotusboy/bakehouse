"""Work order BK3 (in BK23): preflight for `change <id>` refuses a work-order id that commit subjects named before
the id's tracker item first appeared (check 8), naming those commits; an id named only by commits from its item on,
or by none, passes. `bakehouse setup` notes a tracker id form that already matches commit subjects, with a count,
and says nothing when none match. Standard library only."""
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_team_preflight as tp  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bakehouse_setup  # noqa: E402


class IdHistory(tp.Fixture):
    def setUp(self):
        super().setUp()
        self.owned(records={"codeRoots": ["src/"]})
        (self.repo / "src").mkdir()

    def commit(self, subject, item=None):
        g = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        if item:
            (self.repo / "docs" / "TRACKER.md").write_text(item)
        else:
            with (self.repo / "src" / "a.py").open("a") as f:
                f.write("x\n")
        subprocess.run(g + ["add", "-A"], check=True)
        subprocess.run(g + ["commit", "-qm", subject], check=True)
        return subprocess.run(g + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()

    def test_an_id_named_by_a_commit_older_than_its_item_fails_and_names_the_commit(self):
        old = self.commit("fix the T2 test class")
        self.commit("T2: work order", item="## T2: a real work order\n\nid: T2\n")
        rc, out = self.pre("change", "T2")
        self.assertEqual(rc, 1, out)
        self.assertIn(f"FAIL check 8: 1 commit subject(s) older than T2's tracker item name T2: {old} fix the T2 test "
                      "class.", out)

    def test_an_id_named_only_by_commits_after_its_item_passes(self):
        self.commit("T22 is another id")
        self.commit("T2: work order", item="## T2: a real work order\n\nid: T2\n")
        self.commit("T2: the code")
        rc, out = self.pre("change", "T2")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("check 8", out)

    def test_an_id_an_older_commit_names_only_after_another_id_passes(self):
        # the owner's blind review F1: "B1: ... what moved to BK8" is B1's commit, not BK8's
        self.commit("T1: what moved to T2")
        self.commit("T2: work order", item="## T2: a real work order\n\nid: T2\n")
        rc, out = self.pre("change", "T2")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("check 8", out)

    def test_an_id_no_commit_names_passes(self):
        self.commit("a first change")
        self.commit("the tracker", item="## T3: a real work order\n\nid: T3\n")
        rc, out = self.pre("change", "T3")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("check 8", out)

    def project(self):
        return SimpleNamespace(binding=self.binding, root=self.repo)

    def test_setup_notes_an_id_form_that_matches_commit_subjects_with_a_count(self):
        self.commit("fix the T2 test class")
        newest = self.commit("T7 and T8 in one subject")
        note = bakehouse_setup.id_form_note(self.project())
        self.assertTrue(note.startswith(f"note: the tracker id form ^T[0-9]+$ already matches 2 commit subject(s) "
                                        f"(the newest: {newest} T7 and T8 in one subject)."), note)

    def test_setup_says_nothing_when_no_subject_matches(self):
        self.commit("a first change")
        self.commit("TT2 and xT2 are not ids")
        self.assertIsNone(bakehouse_setup.id_form_note(self.project()))


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other preflight tests."""
    return unittest.TestSuite(IdHistory(n) for n in sorted(IdHistory.__dict__) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
