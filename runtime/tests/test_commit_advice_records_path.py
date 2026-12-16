"""BK44: the migration's refusal prints a git line for the records files it found uncommitted. Each file was quoted
once (shlex.quote), but the records path after `git -C` was not, so a path holding a space gave a line that failed
when pasted. The path is quoted once too: run exactly as printed, the line commits the file. Standard library only.
python3 -m unittest runtime/tests/test_commit_advice_records_path.py
"""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bakehouse_setup  # noqa: E402

GIT_LINE = re.compile(r"`(git -C [^`]*)`")


class RecordsPathQuoted(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def git(self, rec, *args):
        return subprocess.run(["git", "-C", str(rec), *args], capture_output=True, text=True, check=True).stdout

    def test_a_records_path_holding_a_space_is_quoted_once_and_the_printed_line_commits_the_file(self):
        rec = self.tmp / "my records"
        self.git(self.tmp, "init", "-q", str(rec))
        (rec / "notes.txt").write_text("a\n")
        self.git(rec, "add", "notes.txt")
        self.git(rec, "commit", "-q", "-m", "first")
        (rec / "notes.txt").write_text("a\nb\n")
        lines = GIT_LINE.findall(bakehouse_setup.commit_advice(rec, ["notes.txt"]))
        self.assertEqual(len(lines), 1, lines)
        self.assertEqual(lines[0].count(f"'{rec}'"), 2, lines[0])
        p = subprocess.run(lines[0], shell=True, cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.git(rec, "status", "--porcelain"), "")
        self.assertEqual(self.git(rec, "show", "HEAD:notes.txt"), "a\nb\n")

    def test_a_plain_records_path_prints_as_before(self):
        rec = Path("/Users/Bob/records")
        self.assertIn("`git -C /Users/Bob/records add -- notes.txt && git -C /Users/Bob/records commit -m records "
                      "-- notes.txt`", bakehouse_setup.commit_advice(rec, ["notes.txt"]))


if __name__ == "__main__":
    unittest.main()
