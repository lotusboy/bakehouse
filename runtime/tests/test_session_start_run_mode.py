"""BK39 (8): session start prints the running mode in one line (run_mode.line); nothing about it with no mode set.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import subprocess
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_run_folders as rf  # noqa: E402
from test_run_mode import DID, ModeProject  # noqa: E402


class SessionStartMode(ModeProject):
    def start(self):
        p = subprocess.run(["python3", str(rf.RUNTIME / "session-start.py")], input="{}", capture_output=True,
                           text=True, env=dict(self.env, CLAUDE_PROJECT_DIR=str(self.repo)), cwd=self.repo)
        self.assertEqual(p.returncode, 0, p.stderr)
        return [x for x in p.stdout.splitlines() if "Running mode" in x]

    def test_one_line_with_the_mode_its_decision_and_dials(self):
        self.assertEqual(self.start(), [])
        self.set_mode("fast")
        (line,) = self.start()
        self.assertTrue(line.startswith(f"bakehouse: Running mode: fast (set by owner, decision {DID}"), line)
        self.assertIn("predictions off", line)


if __name__ == "__main__":
    unittest.main()
