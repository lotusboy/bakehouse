"""BK32 item (6): tools/run-tests.sh -j N runs N test files at once. Each file keeps its own HOME, git config, temp
folder and machine folder; each file's output is printed whole, never interleaved; the exit is 0 only when every file
passes; nothing is retried. With no -j it runs one file at a time, as before. Each test copies the script into a
scratch tree with planted test files. Standard library only.
python3 -m unittest runtime/tests/test_run_tests_parallel.py
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

# a file that prints five numbered lines to stderr, a little apart, then passes; its name labels its lines
NOISY = ("import sys\nimport time\nimport unittest\n\n\nclass T(unittest.TestCase):\n"
         "    def test_lines(self):\n"
         "        for i in range(5):\n"
         "            print(f'{__name__} line {i}', file=sys.stderr, flush=True)\n"
         "            time.sleep(0.05)\n")
# a file that says where its HOME, temp folder, machine folder and git config are, and that its HOME started empty
# of the marker every file writes there
ISOLATED = ("import os\nimport sys\nimport unittest\nfrom pathlib import Path\n\n\nclass T(unittest.TestCase):\n"
            "    def test_own_folders(self):\n"
            "        home = Path(os.environ['HOME'])\n"
            "        self.assertFalse((home / 'marker').exists())\n"
            "        (home / 'marker').write_text('x')\n"
            "        print('WHERE', os.environ['HOME'], os.environ['TMPDIR'], os.environ['BAKEHOUSE_MACHINE_DIR'],\n"
            "              os.environ['GIT_CONFIG_GLOBAL'], file=sys.stderr)\n")
# a file that waits until every file of the run has started: it passes only when they run at the same time
TOGETHER = ("import os\nimport time\nimport unittest\nfrom pathlib import Path\n\n\nclass T(unittest.TestCase):\n"
            "    def test_together(self):\n"
            "        shared = Path(os.environ['SHARED'])\n"
            "        (shared / __name__).write_text('')\n"
            "        end = time.monotonic() + 20\n"
            "        while len(list(shared.iterdir())) < int(os.environ['COUNT']) and time.monotonic() < end:\n"
            "            time.sleep(0.05)\n"
            "        self.assertEqual(len(list(shared.iterdir())), int(os.environ['COUNT']))\n")
FAILS = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_fails(self):\n        self.fail('planted')\n"
PASSES = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_passes(self):\n        pass\n"


class RunTests(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.t, True)
        (self.t / "tools").mkdir()
        shutil.copy2(ROOT / "tools" / "run-tests.sh", self.t / "tools" / "run-tests.sh")
        (self.t / "runtime" / "tests").mkdir(parents=True)

    def plant(self, files):
        for name, body in files.items():
            (self.t / "runtime" / "tests" / f"{name}.py").write_text(body)
        return [f"runtime/tests/{n}.py" for n in files]

    def run_tests(self, *args, env=None):
        p = subprocess.run(["bash", str(self.t / "tools" / "run-tests.sh"), *args], cwd=self.t, capture_output=True,
                           text=True, env=dict(os.environ, **(env or {})), timeout=120)
        return p.returncode, p.stdout + p.stderr

    def test_each_files_output_is_printed_whole(self):
        files = self.plant({f"test_noisy_{i}": NOISY for i in range(4)})
        rc, out = self.run_tests("-j", "4", *files)
        self.assertEqual(rc, 0, out)
        lines = [x for x in out.splitlines() if x.startswith("test_noisy_")]
        self.assertEqual(len(lines), 20, out)
        for k in range(0, 20, 5):  # five lines of one file, in order, then the next file's
            name = lines[k].split()[0]
            self.assertEqual(lines[k:k + 5], [f"{name} line {i}" for i in range(5)], out)
        self.assertEqual(sorted(x for x in out.splitlines() if x.startswith("run-tests: ok ")),
                         sorted(f"run-tests: ok {f}" for f in files))

    def test_the_files_run_at_the_same_time(self):
        shared = self.t / "shared"
        shared.mkdir()
        files = self.plant({f"test_together_{i}": TOGETHER for i in range(3)})
        rc, out = self.run_tests("-j", "3", *files, env={"SHARED": str(shared), "COUNT": "3"})
        self.assertEqual(rc, 0, out)

    def test_each_file_has_its_own_folders(self):
        files = self.plant({f"test_iso_{i}": ISOLATED for i in range(3)})
        for args in (("-j", "3"), ()):
            with self.subTest(args=args):
                rc, out = self.run_tests(*args, *files)
                self.assertEqual(rc, 0, out)
                where = [x.split()[1:] for x in out.splitlines() if x.startswith("WHERE ")]
                self.assertEqual(len(where), 3, out)
                for home, tmp, machine, config in where:
                    self.assertEqual((tmp, machine, config), (str(Path(home).parent / "tmp"), f"{home}/machine",
                                                              f"{home}/.gitconfig"))
                self.assertEqual(len({w[0] for w in where}), 3, out)

    def test_one_failing_file_exits_1_and_is_named_and_the_others_still_run(self):
        files = self.plant({"test_a_passes": PASSES, "test_b_fails": FAILS, "test_c_passes": PASSES})
        rc, out = self.run_tests("-j", "2", *files)
        self.assertEqual(rc, 1, out)
        self.assertIn("run-tests: FAILED runtime/tests/test_b_fails.py", out)
        self.assertIn("run-tests: ok runtime/tests/test_a_passes.py", out)
        self.assertIn("run-tests: ok runtime/tests/test_c_passes.py", out)
        self.assertIn("run-tests: 1 of 3 files failed: runtime/tests/test_b_fails.py", out)
        self.assertEqual(out.count("AssertionError: planted"), 1, out)  # run once: never retried

    def test_with_no_j_files_run_one_at_a_time_in_order_with_no_added_lines(self):
        files = self.plant({"test_noisy_b": NOISY, "test_noisy_a": NOISY, "test_z_fails": FAILS})
        rc, out = self.run_tests(*files)
        self.assertEqual(rc, 1, out)
        self.assertNotIn("run-tests:", out)
        names = [x.split()[0] for x in out.splitlines() if x.startswith("test_noisy_")]
        self.assertEqual(names, ["test_noisy_b"] * 5 + ["test_noisy_a"] * 5)

    def test_v_still_works_before_or_after_j(self):
        files = self.plant({"test_a_passes": PASSES})
        for args in (("-v", "-j", "2"), ("-j", "2", "-v"), ("-v",)):
            with self.subTest(args=args):
                rc, out = self.run_tests(*args, *files)
                self.assertEqual(rc, 0, out)
                self.assertIn("test_passes (test_a_passes.T", out)

    def test_a_bad_j_exits_2(self):
        files = self.plant({"test_a_passes": PASSES})
        for args in (("-j",), ("-j", "0"), ("-j", "x"), ("-j", "-v")):
            with self.subTest(args=args):
                rc, out = self.run_tests(*args, *files)
                self.assertEqual(rc, 2, out)
                self.assertIn("run-tests: -j takes how many files run at once", out)


if __name__ == "__main__":
    unittest.main()
