"""0.18.18, the backlog's Next up item 1 (0.18.1 re-check leftovers F13, F14): a home path glued to a long option
(`--flag-x/Users/b/a`) or written with extra leading slashes (`//Users/b/a`) was neither scrubbed nor counted by
`bakehouse status`. Now both are, as a short option's already was (`-I/Users/b/inc` -> `-I~/inc`). A path after a
plain word (`a-b/Users/b/a`, `x//Users/b/a`) is still left alone: it may be a relative path, and scrub never
rewrites one.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import locator  # noqa: E402


class GluedHomePaths(unittest.TestCase):
    def test_a_home_path_glued_to_a_long_option_is_scrubbed(self):
        self.assertEqual(locator.scrub("--flag-x/Users/b/a"), "--flag-x~/a")
        self.assertEqual(locator.scrub("run --out-dir/home/sam/x now"), "run --out-dir~/x now")

    def test_a_home_path_with_extra_leading_slashes_is_scrubbed(self):
        self.assertEqual(locator.scrub("//Users/b/a"), "~/a")
        self.assertEqual(locator.scrub("see ///home/sam/x"), "see ~/x")

    def test_a_path_after_a_plain_word_or_a_url_host_is_left_alone(self):
        for v in ("a-b/Users/b/a", "word/Users/b/a", "x//Users/b/a", "https://example.invalid//Users/b/a"):
            self.assertEqual(locator.scrub(v), v, v)

    def test_a_short_option_is_scrubbed_as_before(self):
        self.assertEqual(locator.scrub("cc -I/Users/b/inc"), "cc -I~/inc")

    def test_the_status_count_sees_both_forms(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "l.jsonl"
            f.write_text("a-b/Users/b/a\n--flag-x/Users/b/a\n//Users/b/a\nok\n")
            self.assertEqual(locator.home_path_lines(f), (2, 2))


if __name__ == "__main__":
    unittest.main()
