"""BK37: CI skips the test suite when a change touches only docs/TRACKER.md, CHANGELOG.md and
.claude-plugin/plugin.json (tools/ci-changed-only.sh). That is safe only while no test reads those files of this
repository: a test that did would not run on the very change that could break it. This test fails when a file under
runtime/tests names one of the three in this repository.

How it tells this repository's file from a fixture: it reads each test file's syntax tree and, without running it,
works out every path built from the test file's own location (`__file__`) and string literals: Path(...), `/`, `+`,
.parent, .parents[n], .resolve(), .absolute(), .joinpath(...), str(...), os.path.join, dirname, abspath and
realpath, and names assigned such paths. A path that comes out as one of the three files of this repository is a hit.
A fixture is built on a temporary folder (tempfile.mkdtemp(), self.tmp, self.work), never on `__file__`, so it is
never worked out and never a hit; a path in this repository that is not one of the three (the example project's
examples/notes-app/docs/TRACKER.md) comes out as itself, not as the repository's tracker. A text search would not do:
the three names appear in fixtures, bindings and messages throughout the suite.
shortcut: a test that reads one of the three through a shell or git command run in this repository (cat CHANGELOG.md,
git show HEAD:CHANGELOG.md), or through a path built in a way not listed above (an f-string, a loop variable), is not
caught; upgrade when a test needs to read this repository's files in such a way.
Standard library only."""

import ast
import os
import tempfile
import unittest
from pathlib import Path, PurePath

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "runtime" / "tests"
OWN = ("docs/TRACKER.md", "CHANGELOG.md", ".claude-plugin/plugin.json")


class Unknown(Exception):
    """The expression is not built from `__file__` and literals alone."""


OS_PATH = {"os.path.join": os.path.join, "os.path.dirname": os.path.dirname, "os.path.abspath": os.path.abspath,
           "os.path.realpath": os.path.realpath}
PATH_METHODS = {"resolve", "absolute", "joinpath"}


def value(node, env, here):
    """The value of `node` when it is built from `__file__`, names in `env` and literals only; else Unknown."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int)):
        return node.value
    if isinstance(node, ast.Name):
        if node.id == "__file__":
            return here
        if node.id in env:
            return env[node.id]
        raise Unknown
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Add)):
        left, right = value(node.left, env, here), value(node.right, env, here)
        if isinstance(node.op, ast.Div) and isinstance(left, PurePath) and isinstance(right, (str, PurePath)):
            return left / right
        if isinstance(node.op, ast.Add) and isinstance(left, str) and isinstance(right, str):
            return left + right
        raise Unknown
    if isinstance(node, ast.Attribute):
        base = value(node.value, env, here)
        if isinstance(base, PurePath) and node.attr in ("parent", "parents"):
            return getattr(base, node.attr)
        raise Unknown
    if isinstance(node, ast.Subscript):
        base, i = value(node.value, env, here), value(node.slice, env, here)
        if isinstance(i, int) and not isinstance(base, (str, PurePath)):
            return base[i]
        raise Unknown
    if isinstance(node, ast.Call) and not node.keywords:
        name = ast.unparse(node.func)
        if name in ("Path", "pathlib.Path", "str") or name in OS_PATH:
            args = [value(a, env, here) for a in node.args]
            if not all(isinstance(a, (str, PurePath)) for a in args):
                raise Unknown
            if name == "str":
                return str(*args)
            return Path(*args) if name.endswith("Path") else OS_PATH[name](*args)
        if isinstance(node.func, ast.Attribute) and node.func.attr in PATH_METHODS:
            base = value(node.func.value, env, here)
            args = [value(a, env, here) for a in node.args]
            if isinstance(base, PurePath) and all(isinstance(a, (str, PurePath)) for a in args):
                return getattr(base, node.func.attr)(*args)
        raise Unknown
    raise Unknown


def names(tree, here):
    """{name: its value} for every name assigned a value built from `__file__` and literals. A name assigned two
    different such values is left out, as is one assigned anything else as well."""
    assigns = [(n.targets[0].id, n.value) for n in ast.walk(tree)
               if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)]
    assigns += [(n.target.id, n.value) for n in ast.walk(tree)
                if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None]
    env, changed = {}, True
    while changed:
        changed = False
        for name in {k for k, _ in assigns}:
            vals = []
            for k, v in assigns:
                if k != name:
                    continue
                try:
                    vals.append(value(v, env, here))
                except Unknown:
                    vals.append(Unknown)
            ok = vals and all(x is not Unknown for x in vals) and all(x == vals[0] for x in vals)
            if ok and env.get(name) != vals[0]:
                env[name] = vals[0]
                changed = True
    return env


def paths(source, here):
    """[(line, the absolute path)] for every expression in `source` that is a path built from `__file__`."""
    tree = ast.parse(source)
    env = names(tree, here)
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, (ast.BinOp, ast.Call, ast.Attribute, ast.Subscript)):
            continue
        try:
            v = value(n, env, here)
        except (Unknown, TypeError, ValueError, IndexError):
            continue
        if isinstance(v, (str, PurePath)) and os.path.isabs(str(v)):
            out.append((n.lineno, Path(os.path.normpath(str(v)))))
    return out


def hits(source, here, root):
    """[(line, the repository path)] for every path in `source` that is one of the three files of `root`."""
    own = {Path(os.path.normpath(str(Path(root).resolve() / rel))): rel for rel in OWN}
    return sorted({(line, own[p]) for line, p in paths(source, here) if p in own})


class TheCheck(unittest.TestCase):
    """The check itself, on made-up test files in a made-up repository: a wrong check must fail here."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.here = str(self.root / "runtime" / "tests" / "test_made_up.py")

    def tearDown(self):
        os.rmdir(self.root)

    def hits(self, body):
        head = "import os\nimport tempfile\nfrom pathlib import Path\nROOT = Path(__file__).resolve().parents[2]\n"
        return [rel for _, rel in hits(head + body, self.here, self.root)]

    def test_each_of_the_three_built_on_the_repository_is_a_hit(self):
        self.assertEqual(self.hits('X = ROOT / "docs" / "TRACKER.md"\n'), ["docs/TRACKER.md"])
        self.assertEqual(self.hits('X = (ROOT / "CHANGELOG.md").read_text()\n'), ["CHANGELOG.md"])
        self.assertEqual(self.hits('X = ROOT / ".claude-plugin" / "plugin.json"\n'), [".claude-plugin/plugin.json"])
        self.assertEqual(self.hits('X = ROOT / "docs/TRACKER.md"\n'), ["docs/TRACKER.md"])

    def test_other_ways_of_building_the_path_are_hits(self):
        self.assertEqual(self.hits('X = Path(__file__).resolve().parent.parent.parent / "CHANGELOG.md"\n'),
                         ["CHANGELOG.md"])
        self.assertEqual(self.hits('X = Path(__file__).parents[2].joinpath("docs", "TRACKER.md")\n'),
                         ["docs/TRACKER.md"])
        self.assertEqual(self.hits('X = str(ROOT) + "/CHANGELOG.md"\n'), ["CHANGELOG.md"])
        self.assertEqual(self.hits(
            'D = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))\n'
            'X = open(os.path.join(D, ".claude-plugin", "plugin.json"))\n'), [".claude-plugin/plugin.json"])
        self.assertEqual(self.hits('X = ROOT / "runtime" / ".." / "CHANGELOG.md"\n'), ["CHANGELOG.md"])

    def test_a_name_built_from_another_name_is_followed(self):
        self.assertEqual(self.hits('DOCS = ROOT / "docs"\n\ndef f():\n    return (DOCS / "TRACKER.md").read_text()\n'),
                         ["docs/TRACKER.md"])

    def test_a_fixture_in_a_temporary_folder_is_not_a_hit(self):
        self.assertEqual(self.hits(
            'class T:\n'
            '    def setUp(self):\n'
            '        self.work = Path(tempfile.mkdtemp())\n'
            '        (self.work / "docs" / "TRACKER.md").write_text("x")\n'
            '        (self.work / ".claude-plugin" / "plugin.json").write_text("{}")\n'
            '        root = Path(tempfile.mkdtemp())\n'
            '        (root / "CHANGELOG.md").write_text("x")\n'), [])

    def test_other_files_of_the_repository_are_not_hits(self):
        self.assertEqual(self.hits('X = ROOT / "examples" / "notes-app" / "docs" / "TRACKER.md"\n'), [])
        self.assertEqual(self.hits('X = ROOT / "docs" / "CHANGELOG.md"\n'), [])
        self.assertEqual(self.hits('X = ROOT / "plugin.json"\n'), [])
        self.assertEqual(self.hits('X = ROOT / ".github" / "workflows" / "ci.yml"\n'), [])

    def test_the_names_as_text_are_not_hits(self):
        self.assertEqual(self.hits('B = {"tracker": {"file": "docs/TRACKER.md"}}\nM = "CHANGELOG.md has no section"\n'),
                         [])

    def test_a_name_with_two_values_is_not_followed(self):
        self.assertEqual(self.hits('D = ROOT\nD = Path(tempfile.mkdtemp())\nX = D / "CHANGELOG.md"\n'), [])


class TheSuite(unittest.TestCase):
    def files(self):
        fs = sorted(TESTS.rglob("*.py"))
        self.assertGreater(len(fs), 100)
        return fs

    def test_no_test_file_names_this_repositorys_release_files(self):
        found = []
        for f in self.files():
            for line, rel in hits(f.read_text(encoding="utf-8"), str(f), ROOT):
                found.append(f"{f.relative_to(ROOT)}:{line}: {rel}")
        self.assertEqual(found, [], "a test reads a file a change can skip the suite for (tools/ci-changed-only.sh)")

    def test_the_check_works_out_the_paths_the_suite_really_builds(self):
        # without this, a check that worked out nothing would pass the test above for the wrong reason
        f = TESTS / "test_ci_tag_release.py"
        self.assertIn(ROOT / ".github" / "workflows" / "ci.yml", [p for _, p in paths(f.read_text(), str(f))])
        f = TESTS / "test_example_project.py"
        self.assertIn(ROOT / "examples" / "notes-app", [p for _, p in paths(f.read_text(), str(f))])


if __name__ == "__main__":
    unittest.main()
