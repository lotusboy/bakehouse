"""BK79: one `bakehouse scents` process scans the code roots once. bakehouse_door.importers takes an optional memo,
a dict its caller makes and owns; bakehouse_scents.main makes one per run and hands it to both of its calls. With a
memo each file is read and parsed at most once and git's file list is asked for once per distinct argument set;
every result is the plain call's. With no memo every call reads afresh.
Standard library only; each test builds a scratch project (test_door's); nothing outside a temporary folder is read
or written."""
import collections
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import test_door
import test_scents

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
import bakehouse_door as door  # noqa: E402

# bakehouse_scents.main as bin/bakehouse runs it, with ast.parse counted per file name; the counts go to stderr
COUNTED = ("import ast, collections, json, sys\n"
           "from pathlib import Path\n"
           "sys.path.insert(0, sys.argv[1])\n"
           "seen, real = collections.Counter(), ast.parse\n"
           "def parse(source, filename='<unknown>', *a, **k):\n"
           "    seen[str(filename)] += 1\n"
           "    return real(source, filename, *a, **k)\n"
           "ast.parse = parse\n"
           "import bakehouse_scents\n"
           "rc = bakehouse_scents.main(sys.argv[2:], Path(sys.argv[1]).parent)\n"
           "sys.stdout.flush()\n"
           "print(json.dumps(seen), file=sys.stderr)\n"
           "sys.exit(rc)\n")
CORE = ["src/pkg/core.py"]


class OneRun(test_scents.Scratch):
    ONCE = dict.fromkeys(["src/a.py", "src/b.py", "src/many/one.py", "src/many/two.py", "src/many/three.py",
                          "src/many/four.py"], 1)

    def counted(self, *args):
        """(the run's JSON, {a file under src/: how often the run parsed it}) for three work orders with a record."""
        self.backlog('- id: A1\n- ground: "src/a.py"\n\n- id: A2\n- ground: "src/b.py"\n\n'
                     '- id: A3\n- ground: "src/many"\n')
        for task in ("A1", "A2", "A3"):
            self.ask(task)
        p = subprocess.run([sys.executable, "-c", COUNTED, str(RUNTIME), "--json", *args], cwd=self.repo,
                           capture_output=True, text=True, env=self.env, timeout=300)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(p.stdout), {f: n for f, n in json.loads(p.stderr.splitlines()[-1]).items()
                                      if f.startswith("src/")}

    def test_one_run_of_scents_over_three_work_orders_parses_each_file_at_most_once(self):
        out, seen = self.counted()
        self.assertEqual(sorted(o["task"] for o in out["workOrders"]), ["A1", "A2", "A3"])
        # every file is outside the ground of at least one of the three work orders, so each one is parsed
        self.assertEqual(seen, self.ONCE)

    def test_fix_round_1_f5_one_run_of_scents_on_a_path_parses_each_file_at_most_once(self):
        # main's own call of importers, for the path, takes the run's memo too: it parses no file a second time
        out, seen = self.counted("src/a.py")
        self.assertEqual(out["paths"]["paths"], ["src/a.py"])
        self.assertEqual(seen, self.ONCE)


class Memo(test_door.Door):
    def setUp(self):
        super().setUp()
        self.write(self.repo, {
            "src/pkg/__init__.py": "", "src/pkg/core.py": "x = 1\n", "src/pkg/user.py": "from .core import x\n",
            "src/lazy.py": "def f():\n    import pkg.core\n", "src/plain.py": "import os\n",
            "src/broken.py": "import pkg.core\ndef (:\n",  # it does not parse
            "src/tool": "#!/usr/bin/env python3\nimport pkg.core\n",  # a shebang script
            "src/gone.py": "import pkg.core\n",  # in git's index, gone from the working tree
            "src/a2/x.py": "from . import y\n", "a2/y.py": "y = 1\n"})
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "modules")
        (self.repo / "src/gone.py").unlink()

    def write(self, repo, files):
        for f, text in files.items():
            (repo / f).parent.mkdir(parents=True, exist_ok=True)
            (repo / f).write_text(text)

    def test_with_one_memo_each_of_a_list_of_path_sets_gives_the_plain_call_s_result(self):
        other = self.project("other", test_door.TREE)  # a second repository: the same names, other imports
        self.write(other, {"src/pkg/core.py": "x = 1\n", "src/lazy.py": "import os\n",
                           "src/only.py": "import pkg.core\n"})  # fix round 1 (F6): a file only it has
        sets = [(self.repo, ["src"], ["src"]),  # F6: the code root as the ground: its list is read with no scripts
                (self.repo, ["src"], ["src/pkg"]),  # user.py is inside this ground, and outside the next one
                (self.repo, ["src"], CORE),
                (self.repo, ["src"], ["src/broken.py"]),  # the file that does not parse, inside the ground
                (self.repo, ["src"], CORE),  # a second time: all of it from the memo
                (self.repo, ["src"], ["src/lazy.py", "src/plain.py"]),
                (self.repo, ["src"], ["a2/y.py"]),  # `from . import y` in src/a2/x.py: a2.y under the root src
                (self.repo, ["."], ["a2/y.py"]),  # and only src.a2.y from the repository root
                (other, ["src"], CORE)]
        plain = [door.importers(*args) for args in sets]
        self.assertEqual(plain[0], ({}, []))
        self.assertEqual(plain[2], ({"src/pkg/core.py": ["src/lazy.py", "src/pkg/user.py", "src/tool"]},
                                    ["src/broken.py"]))
        self.assertEqual(plain[3], ({}, []))
        self.assertEqual((plain[6], plain[7], plain[8]), (
            ({"a2/y.py": ["src/a2/x.py"]}, ["src/broken.py"]), ({}, ["src/broken.py"]),
            ({"src/pkg/core.py": ["src/only.py"]}, [])))
        memo, parsed, asked = {}, collections.Counter(), collections.Counter()
        parse, git_out = door.ast.parse, door.ground.git_out

        def counted_parse(source, filename="<unknown>", *a, **k):
            parsed[filename] += 1
            return parse(source, filename, *a, **k)

        def counted_git(root, *args):
            asked[args] += 1
            return git_out(root, *args)

        with mock.patch.object(door.ast, "parse", counted_parse), \
                mock.patch.object(door.ground, "git_out", counted_git):
            for i, args in enumerate(sets):
                self.assertEqual(door.importers(*args, memo), plain[i], args)
                if i == 6:  # the seven sets of one repository and one list of roots
                    self.assertEqual(set(parsed.values()), {1}, parsed)
                    self.assertGreater(len(parsed), 10)
                    # git is asked once for each of six distinct paths, and twice for `src`: once as the first
                    # set's ground and once as the code roots, whose list is kept apart because it holds the scripts
                    self.assertEqual(sorted(asked.values()), [1, 1, 1, 1, 1, 1, 2], asked)

    def test_with_no_memo_a_second_call_reads_a_file_rewritten_since_the_first(self):
        self.assertNotIn("src/plain.py", door.importers(self.repo, ["src"], CORE)[0]["src/pkg/core.py"])
        self.write(self.repo, {"src/plain.py": "import pkg.core\n"})
        self.assertIn("src/plain.py", door.importers(self.repo, ["src"], CORE)[0]["src/pkg/core.py"])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the bases, test_door.Door and test_scents.Scratch, hold other files' tests."""
    suite = unittest.TestSuite()
    for case in (OneRun, Memo):
        suite.addTests(case(n) for n in sorted(case.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
