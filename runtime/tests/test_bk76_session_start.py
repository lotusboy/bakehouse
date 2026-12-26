"""BK76: at a session start (and so after every compaction) the role `pm` is told in one line what the team follows,
after the running mode line, when the hook's input names the session's model. With no model in the input the output
is as it was, line for line. The input is read once and handed on to the locator, which still reads its `cwd`.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_run_folders as rf  # noqa: E402
from test_run_mode import ModeProject  # noqa: E402

FABLE = {"model": "claude-fable-5-2", "effort": {"level": "xhigh"}}
FOLLOWS = "bakehouse: the team follows this session: "


class FollowsLine(ModeProject):
    def setUp(self):
        super().setUp()
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.machine = Path(self.scratch.name).resolve() / "machine"
        self.machine.mkdir()
        self.set_mode("fast")

    def start(self, d, project_dir=True, cwd=None):
        """The stdout lines of a session start whose input is d."""
        env = dict(self.env, BAKEHOUSE_MACHINE_DIR=str(self.machine))
        env.pop("CLAUDE_PROJECT_DIR", None)
        if project_dir:
            env["CLAUDE_PROJECT_DIR"] = str(self.repo)
        p = subprocess.run(["python3", str(rf.RUNTIME / "session-start.py")], input=json.dumps(d),
                           capture_output=True, text=True, env=env, cwd=cwd or self.repo)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return p.stdout.splitlines()

    def test_one_line_after_the_running_mode_line_with_the_word_the_id_and_the_effort(self):
        out = self.start(FABLE)
        self.assertIn("Running mode: fast", out[-2])
        self.assertEqual(out[-1], FOLLOWS + "fable (claude-fable-5-2), at xhigh: each role's model and effort are "
                                            "worked out from it.")
        # the first review's F4: the session start reads the base and does not keep it; only a dispatch writes it
        self.assertFalse((self.machine / "pm-base.json").exists())

    def test_the_effort_comes_from_the_transcript_when_the_input_gives_none_and_else_is_left_to_each_dispatch(self):
        t = Path(self.scratch.name) / "session.jsonl"
        t.write_text(json.dumps({"type": "assistant", "message": {"model": "claude-opus-4-8"}, "effort": "max"}) + "\n")
        out = self.start({"model": "claude-fable-5-2", "transcript_path": str(t)})
        self.assertTrue(out[-1].startswith(FOLLOWS + "fable (claude-fable-5-2), at max:"), out[-1])
        self.assertFalse((self.machine / "pm-base.json").exists())
        out = self.start({"model": "claude-fable-5-2"})
        self.assertTrue(out[-1].startswith(FOLLOWS + "fable (claude-fable-5-2), its effort is read at each dispatch:"),
                        out[-1])
        self.assertNotIn("lowered", out[-1])

    def test_a_session_below_opus_at_high_is_said_to_be_lowered_naming_which_value(self):
        for model, effort, told in (("claude-sonnet-4-6", "high", "its model below opus at high"),
                                    ("claude-opus-4-8", "medium", "its effort below opus at high"),
                                    ("claude-haiku-4-5", "low", "its model and its effort below opus at high")):
            with self.subTest(model=model, effort=effort):
                line = self.start({"model": model, "effort": {"level": effort}})[-1]
                self.assertIn(f"This session is lowered ({told}), and every role that follows it is lowered", line)
        self.assertNotIn("lowered", self.start(FABLE)[-1])

    def test_with_no_model_in_the_input_every_line_is_as_with_an_empty_input(self):
        plain = self.start({})
        self.assertIn("Running mode: fast", plain[-1])
        for d in ({"effort": {"level": "low"}}, {"model": 5}, {"model": "some-other-model"},
                  {"session_id": "s1", "source": "compact"}):
            with self.subTest(d=d):
                self.assertEqual(self.start(d), plain)

    def test_with_no_model_in_the_input_a_model_the_transcript_gives_prints_no_line(self):
        # the re-check's G4: the line is for a model the input names; a base read from the transcript prints none
        t = Path(self.scratch.name) / "session.jsonl"
        row = {"type": "assistant", "message": {"model": "claude-fable-5-2"}, "effort": "max"}
        t.write_text(json.dumps(row) + "\n")
        plain = self.start({})
        self.assertIn("Running mode: fast", plain[-1])
        for d in ({"transcript_path": str(t)}, {"transcript_path": str(t), "effort": {"level": "low"}}):
            with self.subTest(d=d):
                self.assertEqual(self.start(d), plain)

    def test_the_role_none_prints_nothing(self):
        (self.machine / "role").write_text("none\n")
        self.assertEqual([x for x in self.start(FABLE) if FOLLOWS in x], [])

    def test_the_locator_still_reads_the_inputs_cwd_when_no_project_dir_is_set(self):
        # the input is read once here and the same text handed on: the project is found from its cwd, as before
        out = self.start({"cwd": str(self.repo), **FABLE}, project_dir=False, cwd=self.scratch.name)
        self.assertIn("Running mode: fast", out[-2])
        self.assertTrue(out[-1].startswith(FOLLOWS + "fable"), out[-1])
        self.assertEqual(self.start({"cwd": str(self.repo)}, project_dir=False, cwd=self.scratch.name), out[:-1])


if __name__ == "__main__":
    unittest.main()
