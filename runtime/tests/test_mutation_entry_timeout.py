"""Backlog 20: a mutation run whose test route is the whole suite finishes instead of timing out its control. A
`mutation.tests` entry may carry its own `timeout` (whole seconds above 0), which replaces the block's for its files'
control, probe and mutants; docs/PROJECT-TEAM.md tells a whole-suite entry to use the suite's parallel runner as its
`command`. Standard library only; each test builds a scratch repository (test_mutate.Fixture)."""

import argparse
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_mutate as tm  # noqa: E402

mutate = tm.mutate
DOCS = Path(__file__).resolve().parents[2] / "docs" / "PROJECT-TEAM.md"
OK = {"command": ["python3", "-m", "unittest"], "timeout": 600,
      "tests": [{"files": "lib.py", "tests": ["tests/test_lib.py"]}]}


def with_entry(**over):
    return dict(OK, tests=[dict(OK["tests"][0], **over)])


class EntryTimeout(tm.Fixture):
    def test_an_entry_timeout_is_accepted(self):
        self.assertEqual(mutate.mutation_errors(with_entry(timeout=1800)), [])

    def test_a_bad_entry_timeout_is_refused(self):
        for bad in (0, -1, True, 1.5, "600"):
            with self.subTest(timeout=bad):
                errs = mutate.mutation_errors(with_entry(timeout=bad))
                self.assertEqual(len(errs), 1, errs)
                self.assertIn("'mutation.tests[0].timeout'", errs[0])
                self.assertIn("a whole number of seconds above 0", errs[0])

    def test_the_plan_takes_the_entry_timeout_over_the_blocks(self):
        self.bind(timeout=600, tests=[{"files": "lib.py", "tests": ["tests/test_lib.py"], "timeout": 1800},
                                      {"files": "envlib.py", "tests": ["tests/test_env.py"]}])
        m = self.mutants(tm.KILL, ("M9", "envlib.py", "X = 1", "X = 2", "X is 2"))
        a = argparse.Namespace(mutants=str(m), record=str(self.rec), round="first", repo=str(self.repo),
                               commit="HEAD", binding=str(self.binding), work=str(self.work), by="reviewer")
        p = mutate.plan(a)
        self.assertEqual({t["id"]: t["timeout"] for t in p["todo"]}, {"M1": 1800, "M9": 600})
        self.assertEqual(p["timeout"], 600)

    def test_a_shared_control_gets_the_longest_entry_timeout(self):
        # review F12: two mutants share one control; the later one has the shorter timeout
        todo = [{"argv": ["t"], "file": "a.py", "timeout": 900}, {"argv": ["t"], "file": "b.py", "timeout": 60}]
        limit = mutate.run_limits(todo)
        self.assertEqual((limit[("t",)], limit[("a.py", ("t",))], limit[("b.py", ("t",))]), (900, 900, 60))

    def test_a_whole_suite_route_finishes_under_its_entry_timeout(self):
        # a route that takes about 2 s: the block's 1 s alone times out its control
        self.write({"tests/test_slow.py": "import time\nimport unittest\n\nimport lib\n\n\n"
                                          "class S(unittest.TestCase):\n    def test_add_slowly(self):\n"
                                          "        time.sleep(2)\n        self.assertEqual(lib.add(2, 3), 5)\n"})
        self.commit("a slow route")
        entry = {"files": "lib.py", "tests": ["tests/test_slow.py"]}
        self.bind(timeout=1, tests=[entry])
        code, out = self.run_(self.mutants(tm.KILL))
        self.assertEqual(code, 2, out)
        self.assertIn("the control", out)
        self.bind(timeout=1, tests=[dict(entry, timeout=30)])
        code, out = self.run_(self.mutants(tm.KILL))
        self.assertEqual(code, 0, out)
        self.assertIn("control ok", out)
        self.assertEqual([(r["id"], r["verdict"]) for r in self.rows()], [("M1", "killed")])

    def test_the_project_team_doc_tells_a_whole_suite_entry_to_use_the_parallel_runner(self):
        text = re.sub(r"\s+", " ", DOCS.read_text(encoding="utf-8"))
        self.assertIn("An entry's `command` replaces the block's, and its `timeout` (whole seconds above 0) replaces "
                      "the block's for the control, the probe and the mutants of the files it matches", text)
        self.assertIn("give that entry the suite's parallel runner as its `command` (in bakehouse, "
                      "`[\"bash\", \"tools/run-tests.sh\"]`", text)


if __name__ == "__main__":
    unittest.main()
