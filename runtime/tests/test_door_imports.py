"""Tests for BK55: `bakehouse door` names each Python module in the code roots that imports a ground .py file and is
not in the ground; with --task such an importer, unless the work order's `not touched:` line names it, is a refusal
(exit 2, no route recorded). Standard library only; each test builds a scratch project."""
import ast
import json
import subprocess
import sys
import unittest
from pathlib import Path

import test_door

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bakehouse_door as door  # noqa: E402

TRACKED = {**test_door.TREE, "tracker": {"id": "^A[0-9]+$", "file": "docs/BACKLOG.md"}}
NOT_CHECKED = "door: imports: not checked: non-code consumers (schemas, fixtures) and modules loaded by file path"


class Scan(unittest.TestCase):
    """The pieces: module names, the names a file imports, the not touched: line."""

    def test_module_names_follow_the_code_roots(self):
        # fix2 H1 (the owner's ruling): from the repository root, and from every folder down to the code root
        self.assertEqual(door.modules_of("src/pkg/core.py", ["src"]), [("src.pkg.core", False), ("pkg.core", False)])
        self.assertEqual(door.modules_of("src/pkg/__init__.py", ["src/"]), [("src.pkg", True), ("pkg", True)])
        self.assertEqual(door.modules_of("src/a.py", ["."]), [("src.a", False)])
        self.assertEqual(door.modules_of("a/b/x.py", ["a/b"]), [("a.b.x", False), ("b.x", False), ("x", False)])
        self.assertEqual(door.modules_of("lib/a.py", ["src"]), [("lib.a", False)])
        self.assertEqual(door.modules_of("bin/tool", ["bin"]), [])
        self.assertEqual(door.modules_of("src/records-check.py", ["src"]), [], "loaded by file path only")

    def test_imported_names(self):
        tree = ast.parse("import a.b\nfrom c import d\nfrom . import e\nfrom ..f import g\n"
                         "def lazy():\n    import h\n")
        self.assertEqual(door.imported(tree, [("pkg.sub.mod", False)]),  # fix1 F6: each package on the way
                         {"a", "a.b", "c", "c.d", "pkg", "pkg.sub", "pkg.sub.e", "pkg.f", "pkg.f.g", "h"})
        self.assertEqual(door.imported(ast.parse("from . import x\n"), [("pkg", True)]), {"pkg", "pkg.x"})
        self.assertEqual(door.imported(ast.parse("from ... import x\n"), [("m", False)]), set(),
                         "a relative import above the top package resolves to nothing")

    def test_the_not_touched_line(self):
        text = ('- id: A7\n- ground: "src/a.py"\n- not touched: "src/b.py": reads one name; `src/c.py`: a test\n'
                '- not touched: "./src/d.py": why\n- not touched: "src/e.py":\n- not touched: src/f.py: no quotes\n'
                '\n- id: A8\n- ground: "src/x.py"\n- not touched: "src/y.py": not A7\'s\n')
        self.assertEqual(door.item_not_touched(text, "A7"),
                         {"src/b.py": "reads one name", "src/c.py": "a test", "src/d.py": "why"})
        self.assertEqual(door.item_not_touched('- id: A7\n- ground: "src/a.py"\n', "A7"), {})
        self.assertIsNone(door.item_not_touched("- id: A7\n- need: x\n", "A7"))


class DoorImports(test_door.Door):
    def setUp(self):
        super().setUp()
        (self.repo / ".team" / "binding.json").write_text(json.dumps(TRACKED))
        self.write("src/pkg/__init__.py", "")
        self.write("src/pkg/core.py", "x = 1\n")
        self.write("src/pkg/user.py", "from .core import x\n")
        self.write("src/lazy.py", "def f():\n    import pkg.core\n")
        self.write("src/plain.py", "import os\n")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "modules")

    def write(self, f, text):
        (self.repo / f).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / f).write_text(text)

    def tracker(self, text):
        self.write("docs/BACKLOG.md", text)

    def run_door(self, *args):
        return subprocess.run([str(test_door.BAKEHOUSE), "door", *args], cwd=self.repo, capture_output=True,
                              text=True, env=self.env)

    def doors(self):
        rows = [json.loads(x) for x in (self.records() / "ops" / "events.jsonl").read_text().splitlines() if x]
        return [r for r in rows if r.get("kind") == "door"]

    def test_scan_lists_importers_of_each_ground_file(self):
        found, unread = door.importers(self.repo, ["src"], ["src/pkg/core.py"])
        self.assertEqual(found, {"src/pkg/core.py": ["src/lazy.py", "src/pkg/user.py"]})
        self.assertEqual(unread, [])

    def test_a_ground_folder_counts_every_py_file_in_it(self):
        self.write("src/pkg/deep/more.py", "y = 2\n")  # new, not yet tracked: counted
        self.write("src/deep_user.py", "from pkg.deep.more import y\n")
        found, _ = door.importers(self.repo, ["src"], ["src/pkg"])
        self.assertEqual({k: sorted(v) for k, v in found.items()},
                         {"src/pkg/core.py": ["src/lazy.py"], "src/pkg/deep/more.py": ["src/deep_user.py"],
                          "src/pkg/__init__.py": ["src/deep_user.py", "src/lazy.py"]})

    def test_a_package_init_has_the_importers_of_its_submodules(self):  # fix1 F6
        found, _ = door.importers(self.repo, ["src"], ["src/pkg/__init__.py"])
        self.assertEqual({k: sorted(v) for k, v in found.items()},
                         {"src/pkg/__init__.py": ["src/lazy.py", "src/pkg/user.py"]})

    def test_names_from_the_repository_root_are_found(self):  # fix2 H1
        self.write("app/__init__.py", "")
        self.write("app/models.py", "X = 1\n")
        self.write("app/views.py", "from app.models import X\n")
        self.write("tests/test_m.py", "import app.models as m\n")
        found, _ = door.importers(self.repo, ["app/", "tests/"], ["app/models.py"])
        self.assertEqual({k: sorted(v) for k, v in found.items()},
                         {"app/models.py": ["app/views.py", "tests/test_m.py"]})
        found, _ = door.importers(self.repo, ["app/", "tests/"], ["app/__init__.py"])
        self.assertEqual({k: sorted(v) for k, v in found.items()},
                         {"app/__init__.py": ["app/views.py", "tests/test_m.py"]})

    def test_a_syntax_warning_never_reaches_stderr(self):  # fix2 M1
        self.write("src/rx.py", 'import pkg.core\nPATTERN = "\\d+"\n')
        p = self.run_door("src/pkg/core.py")
        # BK63 (68, owner's yes d20261220-09bcfa): stderr holds the route line, last, and nothing else
        route = "door: route " + p.stdout.splitlines()[0][len("door: "):]
        self.assertEqual((p.returncode, p.stderr), (0, route + "\n"))
        self.assertIn("door: imports: src/rx.py imports src/pkg/core.py", p.stdout)

    def test_a_python_script_with_no_extension_is_scanned(self):  # fix2 L2 (a)
        self.write("src/tool", "#!/usr/bin/env python3\nimport pkg.core\n")
        self.write("src/notes", "import pkg.core\n")  # no shebang: not Python
        found, _ = door.importers(self.repo, ["src"], ["src/pkg/core.py"])
        self.assertEqual(sorted(found["src/pkg/core.py"]), ["src/lazy.py", "src/pkg/user.py", "src/tool"])

    def test_a_replay_names_the_importers_and_refuses_nothing(self):  # the owner's blind review of #38, F1
        self.tracker('- id: A7\n- ground: "src/pkg/core.py"\n')
        self.assertEqual(self.run_door("--task", "A7").returncode, 2)  # today: refused
        p = self.run_door("--task", "A7", "--as-of", "2099-01-01T12:00:00")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("door: imports: src/pkg/user.py imports src/pkg/core.py, and is not in the ground", p.stdout)
        self.assertEqual(self.doors(), [])  # a replay records no route

    def test_a_not_touched_entry_outside_the_repository_covers_nothing(self):  # fix2 L2 (b)
        self.tracker('- id: A7\n- ground: "src/pkg/core.py"\n- not touched: ".": all; " ": blank; "../x": up; '
                     '"/abs": absolute\n- not touched: "src/pkg/user.py": its own package\n')
        p = self.run_door("--task", "A7")
        self.assertEqual(p.returncode, 2, p.stdout)
        self.assertIn("door: imports: src/lazy.py imports src/pkg/core.py, and is not in the ground\n", p.stdout)
        for n in (".", "../x", "/abs"):
            self.assertIn(f'door: imports: not touched: "{n}" is not a path inside the repository', p.stdout)
        self.assertEqual(self.doors(), [])

    def test_a_file_that_does_not_parse_is_named_not_read(self):
        self.write("src/broken.py", "def f(:\n")
        self.write("src/nul.py", "x = 1\0\n")
        found, unread = door.importers(self.repo, ["src"], ["src/pkg/core.py"])
        self.assertEqual(sorted(unread), ["src/broken.py", "src/nul.py"])
        p = self.run_door("src/pkg/core.py")
        self.assertIn("2 files in the code roots could not be parsed: ", p.stdout)
        self.assertNotIn("Traceback", p.stderr)

    def test_a_file_that_does_not_parse_is_named_with_no_other_importer(self):  # fix1 F1
        self.write("src/broken.py", "import pkg.core\ndef f(:\n")
        self.tracker('- id: A7\n- ground: "src/pkg" "src/lazy.py"\n')
        p = self.run_door("--task", "A7")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.splitlines()[1:], [NOT_CHECKED + "; 1 file in the code roots could not be parsed:"
                                                     " src/broken.py"])

    def test_paths_alone_with_an_unparsed_file_and_no_importer_print_as_before(self):  # fix1 F1, narrowed
        self.write("src/broken.py", "import pkg.core\ndef f(:\n")
        p = self.run_door("src/pkg", "src/lazy.py")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(len(p.stdout.splitlines()), 1, p.stdout)
        self.assertNotIn("imports", p.stdout)

    def test_not_touched_is_read_from_the_ground_line_s_copy_only(self):  # fix1 F2
        self.git(self.repo, "checkout", "-q", "-b", "other")
        self.tracker('- id: A7\n- ground: "src/pkg/core.py"\n- not touched: "src/lazy.py": stale\n'
                     '- not touched: "src/pkg/user.py": stale\n')
        self.git(self.repo, "add", "docs/BACKLOG.md")
        self.git(self.repo, "commit", "-q", "-m", "tracker on a branch")
        self.git(self.repo, "checkout", "-q", "main")
        self.tracker('- id: A7\n- ground: "src/pkg/core.py"\n')
        p = self.run_door("--task", "A7")
        self.assertEqual(p.returncode, 2, p.stdout)
        self.assertNotIn("stale", p.stdout)
        self.assertEqual(self.doors(), [])

    def test_a_not_touched_folder_covers_the_files_under_it(self):  # fix1 F10, mutant I2
        self.tracker('- id: A7\n- ground: "src/pkg/core.py"\n- not touched: "src/pkg": its own package\n'
                     '- not touched: "src/lazy.py": reads x\n')
        p = self.run_door("--task", "A7")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("door: imports: src/pkg/user.py imports src/pkg/core.py, and is not in the ground: not touched"
                      " (its own package)", p.stdout)

    def test_task_with_an_importer_outside_is_refused_and_records_no_route(self):
        self.tracker('- id: A7\n- ground: "src/pkg/core.py"\n')
        p = self.run_door("--task", "A7")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertEqual(p.stdout.splitlines(), [
            "door: imports: src/lazy.py imports src/pkg/core.py, and is not in the ground",
            "door: imports: src/pkg/user.py imports src/pkg/core.py, and is not in the ground",
            NOT_CHECKED])
        self.assertIn("bakehouse door: 2 importers of the ground's .py files are outside the ground and not on A7's "
                      "`not touched:` line", p.stderr)
        self.assertNotIn("door: fast", p.stdout)
        self.assertEqual(self.doors(), [])

    def test_with_json_the_lines_go_to_stderr(self):
        self.tracker('- id: A7\n- ground: "src/pkg/core.py"\n')
        p = self.run_door("--json", "--task", "A7")
        self.assertEqual((p.returncode, p.stdout), (2, ""))
        self.assertIn("door: imports: src/lazy.py imports src/pkg/core.py", p.stderr)

    def test_an_importer_on_the_not_touched_line_is_accepted(self):
        self.tracker('- id: A7\n- ground: "src/pkg/core.py" "src/pkg/user.py"\n'
                     '- not touched: "src/lazy.py": it reads x and the change keeps x\n')
        p = self.run_door("--task", "A7")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        lines = p.stdout.splitlines()
        self.assertTrue(lines[0].startswith("door: fast: "), lines)
        self.assertEqual(lines[1:], ["door: imports: src/lazy.py imports src/pkg/core.py, and is not in the ground: "
                                     "not touched (it reads x and the change keeps x)", NOT_CHECKED])
        self.assertEqual([d["outcome"] for d in self.doors()], ["fast"])

    def test_a_not_touched_path_with_no_why_is_not_accepted(self):
        self.tracker('- id: A7\n- ground: "src/pkg"\n- not touched: "src/lazy.py":\n')
        self.assertEqual(self.run_door("--task", "A7").returncode, 2)

    def test_paths_only_print_the_importers_and_change_nothing_else(self):
        p = self.run_door("src/pkg/core.py")
        self.assertEqual(p.returncode, 0, p.stderr)
        lines = p.stdout.splitlines()
        self.assertTrue(lines[0].startswith("door: fast: "), lines)
        self.assertEqual(lines[1:], ["door: imports: src/lazy.py imports src/pkg/core.py, and is not in the ground",
                                     "door: imports: src/pkg/user.py imports src/pkg/core.py, and is not in the ground",
                                     NOT_CHECKED])
        self.assertEqual(self.doors(), [])
        out = self.door("src/pkg/user.py")  # nothing imports it: JSON and stderr as before (door() checks stderr)
        self.assertEqual(out["route"], "fast")

    def test_a_ground_with_no_importer_outside_it_prints_as_before(self):
        self.tracker('- id: A7\n- ground: "src/pkg" "src/lazy.py"\n')
        p = self.run_door("--task", "A7")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(len(p.stdout.splitlines()), 1, p.stdout)
        self.assertNotIn("imports", p.stdout)
        self.assertEqual(len(self.doors()), 1)


if __name__ == "__main__":
    unittest.main()
