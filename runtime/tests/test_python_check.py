"""BK10 and BK25 amendment 2 (c): a tool started under a Python older than 3.10 stops at once with one plain line
naming the Python it found and 3.10. The 13 runtime/*.sh wrappers source runtime/python-check.sh before they call
python3; bin/bakehouse checks its own interpreter. A wrapper with a 3.10 or later python3 runs as today. The hooks
call python3 directly and still load under 3.9, and every runtime/*.py compiles under 3.9's syntax rules (spend.py:185
had a backslash inside an f-string expression). Standard library only; a fake python3 stands in for an old one, and a
real one is used where this machine has it."""

import ast
import importlib.machinery
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "runtime"
BIN = ROOT / "bin" / "bakehouse"
CHECK = RUNTIME / "python-check.sh"
WRAPPERS = sorted(p for p in RUNTIME.glob("*.sh") if p != CHECK)
HOOKS = ("agent-roles.py", "session-start.py", "stop-line.py")
HOOK_STARTED = ("ops-gap.sh", "ops-event.sh")  # started by a hook, so they check only that python3 is there


def old_python():
    """A real python3 older than 3.10 on this machine (macOS's /usr/bin/python3 is 3.9), or None."""
    for c in ("/usr/bin/python3", shutil.which("python3.9")):
        if c and Path(c).is_file():
            p = subprocess.run([c, "-c", "import sys; print(sys.version_info < (3, 10))"], capture_output=True,
                               text=True)
            if p.stdout.strip() == "True":
                return c
    return None


class Wrappers(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def fake(self, version):
        """A folder whose python3 prints `version` and exits 0, whatever it is asked."""
        d = self.tmp / version
        d.mkdir()
        (d / "python3").write_text(f"#!/bin/sh\necho {version}\n")
        (d / "python3").chmod(0o755)
        return d

    def run_with(self, folder, wrapper, *args):
        env = {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}",
               "_bakehouse_python_search": ""}  # BK43: only python3 is tried, whatever else this machine has
        return subprocess.run(["bash", str(wrapper), *args], capture_output=True, text=True, env=env, cwd=self.tmp)

    def test_the_13_wrappers_source_the_check_and_keep_no_presence_line_of_their_own(self):
        self.assertEqual(len(WRAPPERS), 13, [p.name for p in WRAPPERS])
        for w in WRAPPERS:
            with self.subTest(wrapper=w.name):
                t = w.read_text()
                self.assertEqual(t.count('. "$(dirname "$0")/python-check.sh"\n'), 1)
                self.assertNotIn("command -v python3", t)

    def test_an_old_python3_first_on_path_stops_every_wrapper_with_one_line(self):
        d = self.fake("3.9")
        for w in (w for w in WRAPPERS if w.name not in HOOK_STARTED):
            with self.subTest(wrapper=w.name):
                p = self.run_with(d, w, "--help")
                self.assertEqual((p.returncode, p.stdout), (127, ""))
                self.assertEqual(p.stderr, f"{w.name}: {d / 'python3'} is Python 3.9; this tool needs Python 3.10 or "
                                           "later.\n")

    def test_python_2_and_an_unreadable_version_stop_too(self):
        for version in ("2.7", ""):
            with self.subTest(version=version):
                d = self.tmp / f"v{version}"
                d.mkdir()
                (d / "python3").write_text(f"#!/bin/sh\necho {version}\n")
                (d / "python3").chmod(0o755)
                p = self.run_with(d, RUNTIME / "mutate.sh", "--help")
                self.assertEqual(p.returncode, 127)
                self.assertEqual(len(p.stderr.splitlines()), 1, p.stderr)
                self.assertIn("this tool needs Python 3.10 or later", p.stderr)

    def test_the_two_git_hook_paths_run_under_an_old_python3_as_before(self):
        """Review F2, F3: the pre-commit gate (predict-gate.sh hook) and the post-commit report (ops-gap.sh) check only
        that python3 is there, so a commit runs under 3.9 as it did before BK10."""
        d = self.fake("3.9")
        p = self.run_with(d, RUNTIME / "predict-gate.sh", "hook")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "3.9\n", ""))
        p = self.run_with(d, RUNTIME / "ops-gap.sh", "5")
        self.assertNotIn("needs Python 3.10", p.stderr)
        self.assertIn("not inside a git repository", p.stderr)
        p = self.run_with(d, RUNTIME / "predict-gate.sh", "check")
        self.assertEqual(p.returncode, 127)
        self.assertIn("this tool needs Python 3.10 or later", p.stderr)

    def test_the_gate_event_writer_runs_under_an_old_python3_as_before(self):
        """Blind review F1: every hook's refusal starts ops-event.sh to write its gate event, so it checks only that
        python3 is there; under a 3.9 python3 it reaches its own work instead of stopping at 127."""
        p = self.run_with(self.fake("3.9"), RUNTIME / "ops-event.sh", "gate-refused", "-", "probe")
        self.assertNotIn("needs Python 3.10", p.stderr)
        self.assertNotEqual(p.returncode, 127, p.stderr)

    @unittest.skipUnless(old_python(), "no python3 older than 3.10 on this machine")
    def test_a_real_old_python3_runs_the_gate_event_writer(self):
        d = self.tmp / "old"
        d.mkdir()
        (d / "python3").symlink_to(old_python())
        p = self.run_with(d, RUNTIME / "ops-event.sh", "gate-refused", "-", "probe")
        self.assertNotIn("needs Python 3.10", p.stderr)
        self.assertNotEqual(p.returncode, 127, p.stderr)

    def test_a_git_hook_path_still_needs_python3_to_be_there(self):
        empty = self.tmp / "nopython"
        empty.mkdir()
        for tool in ("bash", "dirname", "basename", "git"):
            found = shutil.which(tool)
            if found:
                (empty / tool).symlink_to(found)
        env = {**os.environ, "PATH": str(empty)}
        p = subprocess.run([str(empty / "bash"), str(RUNTIME / "predict-gate.sh"), "hook"], capture_output=True,
                           text=True, env=env, cwd=self.tmp)
        self.assertEqual(p.returncode, 127)
        self.assertIn("python3 not found on PATH", p.stderr)

    @unittest.skipUnless(old_python(), "no python3 older than 3.10 on this machine")
    def test_a_real_old_python3_runs_the_pre_commit_gate(self):
        d = self.tmp / "old"
        d.mkdir()
        (d / "python3").symlink_to(old_python())
        repo = self.tmp / "repo"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        env = {**os.environ, "PATH": f"{d}{os.pathsep}{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1"}
        p = subprocess.run(["bash", str(RUNTIME / "predict-gate.sh"), "hook"], capture_output=True, text=True,
                           env=env, cwd=repo)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("needs Python 3.10", p.stderr)

    def test_a_3_10_python3_passes_the_check_and_is_run(self):
        p = self.run_with(self.fake("3.10"), RUNTIME / "mutate.sh", "--help")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "3.10\n", ""))

    @unittest.skipIf(sys.version_info < (3, 10), "the runner itself is older than 3.10")
    def test_a_wrapper_runs_as_today_with_a_current_python3(self):
        d = self.tmp / "now"
        d.mkdir()
        (d / "python3").symlink_to(sys.executable)
        p = self.run_with(d, RUNTIME / "mutate.sh", "--help")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertTrue(p.stdout.startswith("usage: mutate.py"), p.stdout)

    @unittest.skipUnless(old_python(), "no python3 older than 3.10 on this machine")
    def test_a_real_old_python3_stops_a_wrapper(self):
        d = self.tmp / "old"
        d.mkdir()
        (d / "python3").symlink_to(old_python())
        p = self.run_with(d, RUNTIME / "spend.sh", "report")
        self.assertEqual((p.returncode, p.stdout), (127, ""))
        self.assertEqual(len(p.stderr.splitlines()), 1, p.stderr)
        self.assertRegex(p.stderr, r"is Python 3\.[0-9]; this tool needs Python 3\.10 or later\.\n$")


def load_bin():
    loader = importlib.machinery.SourceFileLoader("bakehouse_bin", str(BIN))
    spec = importlib.util.spec_from_loader("bakehouse_bin", loader)
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    return m


class Bin(unittest.TestCase):
    def test_bin_bakehouse_under_an_old_python_says_one_line_and_runs_nothing(self):
        m = load_bin()
        with mock.patch.object(sys, "version_info", (3, 9, 6, "final", 0)), \
                mock.patch.object(m.importlib, "import_module") as imp, mock.patch.object(m, "run") as run, \
                mock.patch.object(m, "rerun", return_value=127) as rerun:  # BK43: the search's line, tested there
            rc = m.main(["door"])
            rc2 = m.main(["run", "spend.sh"])
        self.assertEqual((rc, rc2), (127, 127))
        imp.assert_not_called()
        run.assert_not_called()
        self.assertEqual(rerun.call_args_list, [mock.call(["door"]), mock.call(["run", "spend.sh"])])

    def test_bin_bakehouse_under_a_current_python_goes_on(self):
        m = load_bin()
        err = io.StringIO()
        with redirect_stderr(err):
            rc = m.main([])
        self.assertEqual(rc, 2)
        self.assertTrue(err.getvalue().startswith("usage: bakehouse <"), err.getvalue())

    @unittest.skipUnless(old_python(), "no python3 older than 3.10 on this machine")
    def test_a_real_old_python_running_bin_bakehouse_stops_with_one_line(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        (d / "python3").symlink_to(old_python())
        p = subprocess.run([old_python(), str(BIN), "door"], capture_output=True, text=True,  # BK43: none else found
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "_bakehouse_python_search": "",
                                "PATH": f"{d}{os.pathsep}/bin{os.pathsep}/usr/bin"})
        self.assertEqual((p.returncode, p.stdout), (127, ""))
        self.assertEqual(len(p.stderr.splitlines()), 1, p.stderr)
        self.assertRegex(p.stderr, r"^bakehouse: .* is Python 3\.9; this tool needs Python 3\.10 or later\.\n$")


def backslash_in_fstring_expressions(path):
    """Each line where an f-string's expression part holds a backslash (a SyntaxError before Python 3.12)."""
    src = path.read_text(encoding="utf-8")
    hits = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.JoinedStr):
            for v in node.values:
                if isinstance(v, ast.FormattedValue) and "\\" in (ast.get_source_segment(src, v.value) or ""):
                    hits.append(f"{path.name}:{v.lineno}")
    return hits


class OldSyntax(unittest.TestCase):
    FILES = sorted(RUNTIME.glob("*.py")) + [BIN]

    @unittest.skipUnless(old_python(), "no python3 older than 3.10 on this machine")
    def test_every_runtime_module_compiles_under_python_3_9(self):
        code = ("import sys\nbad = []\nfor f in sys.argv[1:]:\n    try:\n"
                "        compile(open(f, encoding='utf-8').read(), f, 'exec')\n"
                "    except SyntaxError as e:\n        bad.append(f'{f}:{e.lineno}')\nprint(bad)")
        p = subprocess.run([old_python(), "-c", code, *map(str, self.FILES)], capture_output=True, text=True,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "[]\n", ""))

    @unittest.skipIf(sys.version_info < (3, 12), "the expression's source is read with Python 3.12's parser")
    def test_no_runtime_module_has_a_backslash_inside_an_f_string_expression(self):
        self.assertEqual([h for f in self.FILES for h in backslash_in_fstring_expressions(f)], [])

    @unittest.skipIf(sys.version_info < (3, 12), "the expression's source is read with Python 3.12's parser")
    def test_the_scan_finds_the_form_spend_py_185_had(self):
        f = Path(tempfile.mkdtemp()) / "x.py"
        self.addCleanup(shutil.rmtree, f.parent, True)
        f.write_text("import re\nx = f\"{re.sub(r'[^\\w.-]', '_', 'a')}.json\"\n")
        self.assertEqual(backslash_in_fstring_expressions(f), ["x.py:2"])

    @unittest.skipUnless(old_python(), "no python3 older than 3.10 on this machine")
    def test_the_hooks_still_load_under_python_3_9(self):
        code = ("import importlib.util, sys; sys.path.insert(0, sys.argv[1]); "
                "s = importlib.util.spec_from_file_location('m', sys.argv[2]); "
                "m = sys.modules['m'] = importlib.util.module_from_spec(s); s.loader.exec_module(m)")
        for name in HOOKS:
            with self.subTest(hook=name):
                p = subprocess.run([old_python(), "-c", code, str(RUNTIME), str(RUNTIME / name)], capture_output=True,
                                   text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
                self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
