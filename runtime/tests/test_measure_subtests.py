"""BK25 (review F7, architect Q2): tools/measure-tests.py measures a test that fails only inside a subTest as one
failing key, with its text kept in failures.<stem>.txt. unittest prints a subTest's result on an indented second line
and no result line of the test's own after a failing subTest, so such a key takes the worst of its subTests' results
(error, then fail, then skip); a report heading with ` (i=1)` or ` [message]` after the test id is read; each block
of a key is kept, not the last one only. Borrows test_measure_failure_text's scratch copy of the tool. Standard library
only."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_measure_failure_text as tmf  # noqa: E402

FORMS = '''import unittest


class S(unittest.TestCase):
    def test_a_fail_in_a_subtest(self):
        for i in range(3):
            with self.subTest(i=i):
                self.assertNotEqual(i, 1, "planted a")

    def test_b_several_parameters(self):
        with self.subTest(i=1, name="x y"):
            self.fail("planted b")

    def test_c_a_message(self):
        with self.subTest("a message"):
            self.fail("planted c")

    def test_d_error_in_a_subtest(self):
        with self.subTest(i=1):
            raise KeyError("planted d")

    def test_e_skipped_subtest(self):
        with self.subTest(i=1):
            self.skipTest("planted e")

    def test_f_two_failing_subtests(self):
        for i in (1, 2):
            with self.subTest(i=i):
                self.fail(f"planted f{i}")

    def test_g_body_fails_after_a_subtest(self):
        with self.subTest(i=1):
            self.fail("planted g sub")
        self.fail("planted g body")

    def test_h_error_beats_fail(self):
        with self.subTest(i=1):
            self.fail("planted h fail")
        with self.subTest(i=2):
            raise ValueError("planted h error")

    def test_i_passing_subtests(self):
        for i in range(2):
            with self.subTest(i=i):
                pass

    def test_j_docstring_and_subtest(self):
        """A docstring line."""
        with self.subTest(i=1):
            self.fail("planted j")
'''


class SubTests(unittest.TestCase):
    setUp, measure = tmf.FailureText.setUp, tmf.FailureText.measure

    def blocks(self):
        """{key: its text} from the failure file."""
        parts = re.split(r"^== (\S+): \w+\n", self.side.read_text(), flags=re.M)
        return dict(zip(parts[1::2], parts[2::2]))

    def test_each_subtest_form_gets_its_key(self):
        got = self.measure(FORMS)
        k = "test_planted.S."
        self.assertEqual(got, {k + "test_a_fail_in_a_subtest": "fail", k + "test_b_several_parameters": "fail",
                               k + "test_c_a_message": "fail", k + "test_d_error_in_a_subtest": "error",
                               k + "test_e_skipped_subtest": "skip", k + "test_f_two_failing_subtests": "fail",
                               k + "test_g_body_fails_after_a_subtest": "fail", k + "test_h_error_beats_fail": "error",
                               k + "test_i_passing_subtests": "pass", k + "test_j_docstring_and_subtest": "fail"})

    def test_each_failing_keys_text_is_kept(self):
        self.measure(FORMS)
        b = self.blocks()
        for test, planted in (("a_fail_in_a_subtest", "planted a"), ("b_several_parameters", "planted b"),
                              ("c_a_message", "planted c"), ("d_error_in_a_subtest", "planted d"),
                              ("j_docstring_and_subtest", "planted j")):
            with self.subTest(test=test):
                self.assertIn(planted, b[f"test_planted.S.test_{test}"])
        self.assertNotIn("test_planted.S.test_e_skipped_subtest", b)
        self.assertNotIn("test_planted.S.test_i_passing_subtests", b)

    def test_every_block_of_a_key_is_kept_not_the_last_only(self):
        self.measure(FORMS)
        b = self.blocks()
        for key, planted in (("f_two_failing_subtests", ("planted f1", "planted f2")),
                             ("g_body_fails_after_a_subtest", ("planted g sub", "planted g body")),
                             ("h_error_beats_fail", ("planted h fail", "planted h error"))):
            with self.subTest(key=key):
                for text in planted:
                    self.assertIn(text, b[f"test_planted.S.test_{key}"])
        self.assertNotIn("Ran 10 tests", self.side.read_text())


if __name__ == "__main__":
    unittest.main()
