"""0.18.10: `bakehouse record commit` refuses a `Prediction-approved:` line that git would not read as a trailer.

Each -m is its own paragraph, and git reads trailers from the last paragraph only. So
`-m <subject> -m "Prediction-approved: <id>" -m "Co-Authored-By: ..."` commits a message whose approval close can
never see (first project, A1682). The record commit now refuses it, commits nothing, and says to put both lines in
one last -m. Standard library only; every test builds scratch repositories in a temporary folder.
python3 -m unittest runtime/tests/test_record_trailer.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_folders as rf  # noqa: E402

ID = "d20261110-aaaaaa"
CO = "Co-Authored-By: Someone <someone@example.com>"


class RecordTrailer(rf.Project):
    def setUp(self):
        super().setUp()
        self.write(self.rec(), {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M})
        self.head = self.git(self.records, "rev-parse", "HEAD")

    def refused(self, *msgs):
        args = [x for m in msgs for x in ("-m", m)]
        rc, out = self.bakehouse("record", "commit", str(self.rec()), *args)
        self.assertEqual(rc, 2, out)
        self.assertIn(f"prediction-approved: {ID}", out.lower())
        self.assertIn("one last -m", out)
        self.assertEqual(self.git(self.records, "rev-parse", "HEAD"), self.head)
        self.assertEqual(self.git(self.records, "diff", "--cached", "--name-only"), "")

    def trailers(self):
        return self.git(self.records, "log", "-1", "--format=%(trailers:key=Prediction-approved,valueonly)")

    def test_a_trailer_followed_by_a_co_author_paragraph_is_refused(self):
        self.refused("W-1: prediction", f"Prediction-approved: {ID}", CO)

    def test_a_trailer_in_the_subject_is_refused(self):
        self.refused(f"Prediction-approved: {ID}")

    def test_a_lower_case_key_is_read_as_git_reads_it(self):
        self.refused("W-1: prediction", f"prediction-approved: {ID}", CO)
        rc, out = self.bakehouse("record", "commit", str(self.rec()), "-m", "W-1: prediction",
                                 "-m", f"prediction-approved: {ID}\n{CO}")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.trailers(), ID)

    def test_the_trailer_and_co_author_in_one_last_m_commit(self):
        rc, out = self.bakehouse("record", "commit", str(self.rec()), "-m", "W-1: prediction",
                                 "-m", f"Prediction-approved: {ID}\n{CO}")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.trailers(), ID)

    def test_the_word_in_prose_is_not_a_trailer_and_commits(self):
        rc, out = self.bakehouse("record", "commit", str(self.rec()), "-m", "W-1: prediction",
                                 "-m", "No Prediction-approved: line is needed here.", "-m", CO)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.trailers(), "")


if __name__ == "__main__":
    unittest.main()
