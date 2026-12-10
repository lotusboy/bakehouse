"""BK20: tools/measure-tests.py keeps each failing test's text. Beside the measured file it writes
failures.<measured name>.txt, with each fail or error key's failure text (unittest's traceback, trimmed); a run with
none writes none; the measured file keeps its form, a flat sorted {key: verdict} JSON. Each test runs a scratch copy of
the tool (tools/ and an empty runtime/tests/ with one planted test file), as the tool runs a file from its own tree.
Standard library only."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLANTED = (
    "import unittest\n\n\nclass P(unittest.TestCase):\n"
    "    def test_a_fails(self):\n        self.assertEqual(1, 2, 'planted failure')\n\n"
    "    def test_b_errors(self):\n        raise KeyError('planted error')\n\n"
    "    def test_c_passes(self):\n        pass\n"
)
PASSING = "import unittest\n\n\nclass P(unittest.TestCase):\n    def test_c_passes(self):\n        pass\n"


class FailureText(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "tools").mkdir()
        for f in ("measure-tests.py", "run-tests.sh"):
            shutil.copy2(ROOT / "tools" / f, self.tmp / "tools" / f)
        (self.tmp / "runtime" / "tests").mkdir(parents=True)
        self.out = self.tmp / "rec" / "moves.measured.json"
        self.out.parent.mkdir()
        self.side = self.out.parent / "failures.moves.measured.txt"

    def measure(self, body):
        (self.tmp / "runtime" / "tests" / "test_planted.py").write_text(body)
        p = subprocess.run([sys.executable, str(self.tmp / "tools" / "measure-tests.py"), str(self.out),
                            "runtime/tests/test_planted.py"], cwd=self.tmp, capture_output=True, text=True,
                           timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(self.out.read_text())

    def test_a_failing_test_writes_its_failure_text_beside_the_measured_file(self):
        got = self.measure(PLANTED)
        self.assertEqual(got["test_planted.P.test_a_fails"], "fail")
        self.assertEqual(got["test_planted.P.test_b_errors"], "error")
        text = self.side.read_text()
        self.assertEqual(re.findall(r"^== (\S+): (\w+)$", text, re.M),
                         [("test_planted.P.test_a_fails", "fail"), ("test_planted.P.test_b_errors", "error")])
        self.assertIn("AssertionError: 1 != 2 : planted failure", text)
        self.assertIn("KeyError: 'planted error'", text)
        self.assertNotIn("test_c_passes", text)
        self.assertNotIn("Ran 3 tests", text)

    def test_a_failing_test_with_a_docstring_keeps_its_traceback(self):
        # review F1: unittest prints the docstring line between the heading and the separator
        got = self.measure("import unittest\n\n\nclass D(unittest.TestCase):\n    def test_d(self):\n"
                           "        \"\"\"A test with a docstring.\"\"\"\n        self.assertEqual(1, 2, 'planted')\n")
        self.assertEqual(got["test_planted.D.test_d"], "fail")
        self.assertIn("AssertionError: 1 != 2 : planted", self.side.read_text())

    def test_a_run_that_dies_before_its_report_keeps_the_runs_own_text(self):
        # review F13: no report block, so the run's own stderr is kept for its load key
        got = self.measure("import os\nimport sys\n\nsys.stderr.write('planted crash\\n')\nsys.stderr.flush()\nos._exit(3)\n")
        self.assertEqual(got, {"test_planted.load": "error"})
        self.assertIn("planted crash", self.side.read_text())

    def test_a_run_with_no_failure_writes_no_failure_file(self):
        self.measure(PLANTED)
        self.assertTrue(self.side.exists())
        self.assertEqual(self.measure(PASSING), {"test_planted.P.test_c_passes": "pass"})
        self.assertFalse(self.side.exists())
        self.assertEqual(sorted(x.name for x in self.out.parent.iterdir()), ["moves.measured.json"])

    def test_the_measured_file_is_unchanged_in_form(self):
        got = self.measure(PLANTED)
        want = {"test_planted.P.test_a_fails": "fail", "test_planted.P.test_b_errors": "error",
                "test_planted.P.test_c_passes": "pass"}
        self.assertEqual(self.out.read_text(), json.dumps(dict(sorted(want.items())), indent=1) + "\n")
        self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
