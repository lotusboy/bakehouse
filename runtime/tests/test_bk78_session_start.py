"""BK78 (b): a PM session that starts again after a compaction or a resume is told which plugin version runs and where
its skill and command texts are. runtime/session-start.py reads the input's `source`; when it is `compact` or `resume`,
the role is `pm` and the project has a team, it prints one more line straight after the PM line. The version and the
root are those of the plugin whose hook runs ($CLAUDE_PLUGIN_ROOT); with a version that cannot be read, no line. With
any other source, or none, the whole output is byte for byte what it is with no plugin root.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_main_follows as tmf  # noqa: E402
import test_run_folders as rf  # noqa: E402
from test_run_mode import ModeProject  # noqa: E402

FABLE = {"model": "claude-fable-5-2", "effort": {"level": "xhigh"}}
PM = ("bakehouse: this project has a team. Be its PM: load the `bakehouse:pm` skill now and follow it for the whole "
      "session.")


def version_line(root, version="0.18.99"):
    return (f"bakehouse: plugin {version} runs here. Skill or command text in this conversation from another "
            "version's folder is old: call the skill again, and if the answer is the earlier text, read "
            f"{root}/skills/pm/SKILL.md and {root}/commands/change.md.")


class VersionLine(ModeProject):
    def setUp(self):
        super().setUp()
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.machine = Path(self.scratch.name).resolve() / "machine"
        self.machine.mkdir()
        self.root = self.plugin("0.18.99")
        self.set_mode("fast")

    def plugin(self, version, name="plugin"):
        """A plugin root whose plugin.json holds version (any JSON value); None: a root with no plugin.json."""
        root = Path(self.scratch.name).resolve() / name / "bakehouse"
        (root / ".claude-plugin").mkdir(parents=True)
        if version is not None:
            (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "bakehouse", "version": version}))
        return root

    def start(self, d, root="", repo=None):
        """The stdout of a session start whose input is d (a str is sent as it is). root: $CLAUDE_PLUGIN_ROOT; the
        test's own plugin root by default, none set when it is None."""
        env = dict(self.env, BAKEHOUSE_MACHINE_DIR=str(self.machine), CLAUDE_PROJECT_DIR=str(repo or self.repo))
        env.pop("CLAUDE_PLUGIN_ROOT", None)
        if root is not None:
            env["CLAUDE_PLUGIN_ROOT"] = str(root or self.root)
        p = subprocess.run(["python3", str(rf.RUNTIME / "session-start.py")],
                           input=d if isinstance(d, str) else json.dumps(d), capture_output=True, text=True, env=env,
                           cwd=self.repo)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return p.stdout

    def test_after_a_compaction_or_a_resume_one_line_straight_after_the_pm_line(self):
        plain = self.start({"session_id": "s1"}, root=None).splitlines()
        self.assertEqual(plain[0], PM)
        self.assertIn("Running mode: fast", plain[1])
        for source in ("compact", "resume"):
            with self.subTest(source=source):
                out = self.start({"session_id": "s1", "source": source}).splitlines()
                self.assertEqual(out, [PM, version_line(self.root)] + plain[1:])

    def test_every_other_line_stays_in_its_place_with_a_model_in_the_input(self):
        plain = self.start({"source": "startup", **FABLE}, root=None).splitlines()
        self.assertEqual(len(plain), 3)
        self.assertTrue(plain[2].startswith("bakehouse: the team follows this session: fable"), plain[2])
        self.assertEqual(self.start({"source": "compact", **FABLE}).splitlines(),
                         [plain[0], version_line(self.root)] + plain[1:])

    def test_a_role_file_read_as_pm_gets_the_line_after_its_note_and_the_pm_line(self):
        (self.machine / "role").write_text("boss\n")
        out = self.start({"source": "compact"}).splitlines()
        self.assertIn("holds 'boss', not `pm` or `none`; treating it as `pm`", out[0])
        self.assertEqual(out[1:3], [PM, version_line(self.root)])

    def test_any_other_source_or_none_is_byte_for_byte_the_output_with_no_plugin_root(self):
        for d in ({}, {"session_id": "s1"}, {"source": "startup"}, {"source": "clear"}, {"source": "Compact"},
                  {"source": "compact "}, {"source": None}, {"source": 5}, {"source": ["compact"]},
                  {"source": {"compact": 1}}, {"hook_event_name": "SessionStart", "source": "startup", **FABLE},
                  "", "not json", "[]", '"compact"', '["source", "compact"]'):
            with self.subTest(d=d):
                plain = self.start(d, root=None)
                self.assertTrue(plain.startswith(PM + "\nbakehouse: Running mode: fast"), plain)
                self.assertEqual(self.start(d), plain)

    def test_a_version_that_cannot_be_read_prints_no_line(self):
        d = {"session_id": "s1", "source": "compact"}
        plain = self.start({"session_id": "s1"}, root=None)
        self.assertEqual(self.start(d, root=None), plain)
        for n, version in enumerate((None, "1.2", "v0.18.99", 18, ["0.18.99"])):
            with self.subTest(version=version):
                self.assertEqual(self.start(d, root=self.plugin(version, f"p{n}")), plain)
        self.assertEqual(self.start(d, root=self.root / "no-such-folder"), plain)

    def test_the_role_none_prints_no_line(self):
        (self.machine / "role").write_text("none\n")
        out = self.start({"source": "compact"})
        self.assertNotIn("runs here", out)
        self.assertEqual(out, self.start({"source": "compact"}, root=None))

    def test_a_folder_with_no_team_prints_nothing(self):
        plain = Path(self.scratch.name).resolve() / "plain"
        plain.mkdir()
        self.git(plain, "init", "-q", "-b", "main")
        self.assertEqual(self.start({"source": "compact"}, repo=plain), "")


class ThePlaceAndTheFiles(unittest.TestCase):
    def test_with_a_main_follows_notice_the_line_is_straight_after_the_pm_line_and_before_the_notice(self):
        # the first review's F5 (S9): a project whose main has an engine commit this branch lacks
        f = tmf.MainFollows("session")
        f.setUp()
        self.addCleanup(f.tearDown)
        f.on_main("engine change", {"src/engine.py": "e = 1\n"})
        root = Path(f.env["TMPDIR"]) / "plugin"
        (root / ".claude-plugin").mkdir(parents=True)
        (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "bakehouse", "version": "0.18.99"}))
        p = subprocess.run(["python3", str(rf.RUNTIME / "session-start.py")], input=json.dumps({"source": "compact"}),
                           capture_output=True, text=True, cwd=f.repo,
                           env=dict(f.env, CLAUDE_PROJECT_DIR=str(f.repo), CLAUDE_PLUGIN_ROOT=str(root)))
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        out = p.stdout.splitlines()
        self.assertEqual(out[:2], [PM, version_line(root)])
        self.assertIn("bakehouse: main has 1 engine commit this branch does not have", out[2])

    def test_the_two_files_the_line_names_are_in_the_plugin(self):
        # F6: the line sends a PM to these two files of the plugin whose hook runs
        for rel in ("skills/pm/SKILL.md", "commands/change.md"):
            self.assertTrue((rf.RUNTIME.parent / rel).is_file(), rel)


if __name__ == "__main__":
    unittest.main()
