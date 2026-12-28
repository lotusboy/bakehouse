"""Tests for BK83, the beat: at each prompt runtime/prompt-beat.py counts the session's loops and prints the project's
plan at the size that is due. The size is decided by one pure function, tested here as a function. Standard library
only; nothing outside a temporary folder is read or written."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HOOK = ROOT / "runtime" / "prompt-beat.py"


def load():
    spec = importlib.util.spec_from_file_location("prompt_beat", HOOK)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


beat = load()


class SizeDue(unittest.TestCase):
    """size_due(loop, gap, numbers): expected (2)."""

    def due(self, loop, gap=None):
        return beat.size_due(loop, gap, beat.NUMBERS)

    def test_the_numbers_are_the_owners(self):
        self.assertEqual(beat.NUMBERS, (5, 20, 3600))

    def test_with_no_gap_the_loops_number_decides_1_to_20_and_40(self):
        loop, fifth, twentieth = (1, "loop"), (2, "fifth"), (3, "twentieth")
        four = [loop] * 4
        self.assertEqual([self.due(n) for n in range(1, 21)],
                         four + [fifth] + four + [fifth] + four + [fifth] + four + [twentieth])
        self.assertEqual(self.due(40), twentieth)

    def test_a_gap_of_an_hour_or_more_gives_size_3_and_a_second_less_does_not(self):
        self.assertEqual(self.due(2, 3599), (1, "loop"))
        self.assertEqual(self.due(2, 3600), (3, "gap"))

    def test_a_gap_comes_before_a_loop_that_divides_by_5_or_by_20(self):
        self.assertEqual(self.due(5, 3600), (3, "gap"))
        self.assertEqual(self.due(20, 3600), (3, "gap"))


if __name__ == "__main__":
    unittest.main()
