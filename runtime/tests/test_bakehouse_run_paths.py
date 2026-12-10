"""BK7: briefs and drivers name plugin scripts through `bakehouse run`, never a versioned path. The change and
refactor templates and the PM skill name no plugin script by its ${CLAUDE_PLUGIN_ROOT} path (the PM's expansion of it
is one version's folder); the three uses that name a data file (agent-roles.json, agents/<name>.md) stay, as
`bakehouse run` runs scripts only. `bakehouse record commit` notes a committed driver that names a versioned plugin
folder, with its file and line, and commits it all the same. Standard library only."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_folders as rf  # noqa: E402
import test_stop_line_closing_commit as cc  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/runtime/[\w.-]+\.(?:sh|py)\b")


class Templates(unittest.TestCase):
    def test_no_template_line_names_a_plugin_script_by_its_plugin_root_path(self):
        hits = []
        for f in ("commands/change.md", "commands/refactor.md", "skills/pm/SKILL.md"):
            for n, line in enumerate((ROOT / f).read_text(encoding="utf-8").splitlines(), 1):
                if SCRIPT_PATH.search(line):
                    hits.append(f"{f}:{n}")
        self.assertEqual(hits, [])
        # the data-file uses stay: `bakehouse run` serves scripts only
        skill = (ROOT / "skills/pm/SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(skill.count("${CLAUDE_PLUGIN_ROOT}"), 3)
        self.assertIn("`bakehouse run spend.sh record`", skill)


class RecordCommit(rf.Project):
    PINNED = "/Users/Bob/.claude/plugins/cache/bakehouse/bakehouse/0.18.37/runtime/heavy-run.sh"

    def commit_driver(self, body):
        self.write(self.rec(), {"moves.prediction.json": rf.GOOD_P, "moves.baseline.json": rf.BASE_M,
                                "drivers/measure.sh": body})
        rc, out = self.bakehouse("record", "commit", str(self.rec()), "-m", "W-1: prediction")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.git(self.records, "status", "--porcelain", "--", str(self.rec())), "")
        return out

    def test_a_driver_naming_a_versioned_plugin_folder_is_noted_with_file_and_line_and_committed(self):
        out = self.commit_driver(f"#!/bin/sh\nset -e\n{self.PINNED} run\n")
        self.assertIn("note: drivers/measure.sh:3 names a versioned plugin folder", out)
        self.assertIn("bakehouse run <script>", out)
        self.assertIn("committed", out)

    def test_a_driver_keeping_the_versioned_root_in_a_variable_is_noted(self):
        # review F3: the version ends the path, and a pre-release version counts
        for root in ("/Users/Bob/.claude/plugins/cache/bakehouse/bakehouse/0.18.37",
                     "/Users/Bob/.claude/plugins/cache/bakehouse/bakehouse/0.18.37-rc1"):
            with self.subTest(root=root):
                out = self.commit_driver(f"#!/bin/sh\nset -e\nROOT={root}\n\"$ROOT/runtime/heavy-run.sh\" run\n")
                self.assertIn("note: drivers/measure.sh:3 names a versioned plugin folder", out)

    def test_a_driver_using_bakehouse_run_gets_no_note(self):
        out = self.commit_driver("#!/bin/sh\nset -e\nbakehouse run heavy-run.sh run\n")
        self.assertNotIn("note:", out)
        self.assertIn("committed", out)


class ClosingSealCode(cc.ClosingCommit):
    """The owner's blind review F1: past the stop line, the brief's own `bakehouse run predict-gate.sh seal-code`
    is the one closing commit, as predict-gate.sh by its full path is; `bakehouse run` of any other script is not."""

    def test_bakehouse_run_seal_code_is_a_closing_commit(self):
        self.assertEqual(self.call('bakehouse run predict-gate.sh seal-code W-1 first -- -q -m "W-1: the change"'), "")

    def test_bakehouse_run_of_another_script_is_not_a_closing_commit(self):
        self.denied(self.call('bakehouse run mutate.sh seal-code W-1 first -- -q -m "W-1: the change"'))


def load_tests(loader, tests, pattern):
    """This file's own tests: ClosingSealCode inherits the closing-commit fixture's tests, which run in their file."""
    own = [ClosingSealCode(n) for n in sorted(ClosingSealCode.__dict__) if n.startswith("test_")]
    return unittest.TestSuite([loader.loadTestsFromTestCase(Templates), loader.loadTestsFromTestCase(RecordCommit),
                               *own])


if __name__ == "__main__":
    unittest.main()
