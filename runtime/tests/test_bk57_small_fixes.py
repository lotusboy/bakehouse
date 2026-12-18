"""BK57: mutate.sh's control says why it failed and warns when the run will pass an agent's tool call (C1, C2); a git
failure in test_gate_events.Scratch shows git's own error (D1). Standard library only."""

import contextlib
import io
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_mutate as tm  # noqa: E402
from test_gate_events import Scratch  # noqa: E402

mutate = tm.mutate


class TestControl(tm.Fixture):
    def argv(self):
        return ["--mutants", str(self.mutants(tm.KILL, tm.LIVE)), "--repo", str(self.repo), "--binding",
                str(self.binding), "--record", str(self.rec), "--round", "first", "--work", str(self.work)]

    def test_c2_a_failed_control_names_its_exit_code(self):
        self.write({"lib.py": tm.LIB.replace("a + b", "a + b + 1")})
        self.commit("broken")
        code, out = self.run_(self.mutants(tm.LIVE))
        self.assertEqual(code, 2, out)
        self.assertIn("the control (unmutated", out)
        self.assertIn(") fails (exit 1): ", out)
        self.assertIn("no .git and no uncommitted files", out)

    def test_c2_a_control_that_timed_out_says_so(self):
        self.write({"tests/test_lib.py": "import time\nimport unittest\n\nimport lib\n\n\n"
                                         "class T(unittest.TestCase):\n    def test_a(self):\n        time.sleep(5)\n"})
        self.commit("slow")
        self.bind(timeout=1)
        code, out = self.run_(self.mutants(tm.LIVE))
        self.assertEqual(code, 2, out)
        self.assertIn(") timed out: ", out)
        self.assertIn("timed out after 1 s", out)
        self.assertNotIn(") fails", out)

    def test_c1_a_run_past_600_s_warns_once_and_goes_on(self):
        clock = iter(range(0, 10**6, 400))  # each control reads 400 s: 1 probe + 2 mutants = 1200 s
        fake = types.SimpleNamespace(monotonic=lambda: next(clock))
        err, out = io.StringIO(), io.StringIO()
        with mock.patch.object(mutate, "time", fake), contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = mutate.main(self.argv())
        self.assertEqual(code, 0, err.getvalue() + out.getvalue())
        warns = [x for x in err.getvalue().splitlines() if x.startswith("mutate: warning:")]
        self.assertEqual(len(warns), 1, err.getvalue())
        w = warns[0]
        self.assertIn("1 probe(s) and 2 mutant(s)", w)
        self.assertIn("about 1200 s", w)
        self.assertIn("tests/test_lib.py", w)  # the route's command
        self.assertIn("run mutate.sh in the background", w)
        self.assertIn("`command` (for example a parallel runner) and its `timeout`", w)
        self.assertEqual(sorted(r["verdict"] for r in self.rows()), ["killed", "survived"])

    def test_c1_a_run_within_600_s_prints_nothing_new(self):
        code, out = self.run_(self.mutants(tm.KILL, tm.LIVE))
        self.assertEqual(code, 0, out)
        self.assertNotIn("warning", out)
        self.assertIsNone(mutate.slow_warning({("t",): 200.0}, [{"file": "a.py", "argv": ["t"]}] * 2))
        self.assertIsNotNone(mutate.slow_warning({("t",): 201.0}, [{"file": "a.py", "argv": ["t"]}] * 2))


class TestScratchGit(Scratch):
    def test_d1_a_failing_git_command_raises_with_gits_stderr(self):
        with self.assertRaises(RuntimeError) as cm:
            self.git("rev-parse", "--verify", "no-such-branch")
        msg = str(cm.exception)
        self.assertIn("git rev-parse --verify no-such-branch exited 128", msg)
        self.assertIn("fatal: Needed a single revision", msg)


if __name__ == "__main__":
    unittest.main()
