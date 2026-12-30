"""Tests for BK83, the beat: at each prompt runtime/prompt-beat.py counts the session's loops and prints the project's
plan at the size that is due. The size is decided by one pure function, tested here as a function; the hook is run as
a process against a made-up project, machine folder and hook input. Standard library only; nothing outside a temporary
folder is read or written."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_plan as tp  # noqa: E402
import test_python_check as pc  # noqa: E402
import test_run_folders as rf  # noqa: E402

ROOT = TESTS.parent.parent
HOOK = ROOT / "runtime" / "prompt-beat.py"
SESSION = "0a1b2c3d-made-up-1"


def load():
    spec = importlib.util.spec_from_file_location("prompt_beat", HOOK)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


beat = load()


class SizeDue(unittest.TestCase):
    """size_due(loop, gap, numbers): expected (2)."""

    def due(self, loop, gap=None):
        return beat.size_due(loop, gap, beat.NUMBERS)

    def test_the_numbers_are_the_owners(self):
        self.assertEqual(beat.NUMBERS, (5, 20, 3600))

    def test_with_no_gap_the_loops_number_decides_1_to_20_and_40(self):
        loop, fifth, twentieth = (1, "loop"), (2, "fifth"), (3, "twentieth")
        four = [loop] * 4
        self.assertEqual([self.due(n) for n in range(1, 21)],
                         four + [fifth] + four + [fifth] + four + [fifth] + four + [twentieth])
        self.assertEqual(self.due(40), twentieth)

    def test_a_gap_of_an_hour_or_more_gives_size_3_and_a_second_less_does_not(self):
        self.assertEqual(self.due(2, 3599), (1, "loop"))
        self.assertEqual(self.due(2, 3600), (3, "gap"))

    def test_a_gap_comes_before_a_loop_that_divides_by_5_or_by_20(self):
        self.assertEqual(self.due(5, 3600), (3, "gap"))
        self.assertEqual(self.due(20, 3600), (3, "gap"))


def heading(loop, size, reason):
    return f"bakehouse: loop {loop}, the plan at size {size} ({reason}); `bakehouse plan --size 3` prints every node:\n"


class Hook(rf.Project):
    """The hook run as a process: expected (3), (4) and (5). Every run exits 0 (run)."""

    def setUp(self):
        super().setUp()
        self.machine = self.t / "machine"
        self.plan = self.records / "plan.md"
        self.plan.write_text(tp.GOOD, encoding="utf-8")

    def run_hook(self, text, stdout=subprocess.PIPE, python=sys.executable, **more):
        env = {**self.env, "CLAUDE_PROJECT_DIR": str(self.repo), **more}
        p = subprocess.run([python, str(HOOK)], input=text, stdout=stdout, stderr=subprocess.PIPE,
                           text=True, encoding="utf-8", env=env, cwd=self.repo)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p

    def prompt(self, session=SESSION, **more):
        """What one prompt of a session prints."""
        return self.run_hook(json.dumps({"session_id": session, "hook_event_name": "UserPromptSubmit",
                                         "prompt": "go on"}), **more).stdout

    def log(self, session=SESSION):
        return self.machine / "beat" / f"{session}.jsonl"

    def rows(self, session=SESSION):
        return [json.loads(x) for x in self.log(session).read_text().splitlines()]

    def seed(self, n, ago=60, last=""):
        """A loop file of n lines, the last one `ago` seconds old, then the text `last`."""
        when = (datetime.now(timezone.utc) - timedelta(seconds=ago)).isoformat(timespec="seconds")
        self.log().parent.mkdir(exist_ok=True)
        self.log().write_text("".join(json.dumps({"time": when, "loop": i, "size": 1, "reason": "loop",
                                                  "characters": 9}) + "\n" for i in range(1, n + 1)) + last)

    def test_three_prompts_give_loops_1_2_and_3_at_size_1_and_a_line_each_in_the_loop_file(self):
        printed = [self.prompt() for _ in range(3)]
        self.assertEqual(printed, [heading(n, 1, "loop") + tp.SIZE_1 + "\n" for n in (1, 2, 3)])
        rows = self.rows()
        self.assertEqual([(r["loop"], r["size"], r["reason"], r["characters"]) for r in rows],
                         [(n, 1, "loop", len(x)) for n, x in enumerate(printed, 1)])
        for r in rows:
            age = datetime.now(timezone.utc) - datetime.fromisoformat(r["time"])
            self.assertTrue(timedelta(0) <= age < timedelta(minutes=5), r)

    def test_the_5th_loop_prints_size_2_and_the_20th_size_3(self):
        self.seed(4)
        self.assertEqual(self.prompt(), heading(5, 2, "fifth") + tp.SIZE_2 + "\n")
        self.seed(19)
        self.assertEqual(self.prompt(), heading(20, 3, "twentieth") + tp.SIZE_3 + "\n")

    def test_a_last_line_an_hour_old_gives_size_3_for_the_gap(self):
        self.seed(2, ago=3600)
        self.assertEqual(self.prompt(), heading(3, 3, "gap") + tp.SIZE_3 + "\n")
        self.assertEqual(self.prompt(), heading(4, 1, "loop") + tp.SIZE_1 + "\n")

    def test_a_second_session_starts_at_loop_1(self):
        self.seed(3)
        self.assertEqual(self.prompt("another-1"), heading(1, 1, "loop") + tp.SIZE_1 + "\n")
        self.assertEqual((len(self.rows()), len(self.rows("another-1"))), (3, 1))

    def test_a_plan_too_long_is_cut_at_a_line_end_within_6000_characters_and_says_so(self):
        self.plan.write_text(tp.GOOD + "".join(f"- a shelf of loaves, row {i}\n" for i in range(400)), encoding="utf-8")
        self.seed(19)
        out = self.prompt()
        self.assertLessEqual(len(out), 6000)
        self.assertGreater(len(out), 5800)
        *_, node, says = out.splitlines()
        self.assertRegex(node, r"^├─ a shelf of loaves, row \d+ \(serves: not named\)$")
        self.assertEqual(says, "(cut at 6,000 characters, at a line end: `bakehouse plan --size 3` prints every node)")
        self.assertEqual(self.rows()[-1]["characters"], len(out))

    def test_a_print_of_6000_characters_goes_out_whole_and_one_of_6001_is_cut(self):
        def out(last):
            self.plan.write_text(tp.GOOD + "".join(f"- shelf {i}\n" for i in range(100)) + f"- {last}\n",
                                 encoding="utf-8")
            self.seed(19)
            return self.prompt()
        room = 6000 - len(out("x")) + 1  # the length of the last node's words that fills the bound
        whole, cut = out("x" * room), out("x" * (room + 1))
        self.assertEqual(len(whole), 6000)
        self.assertEqual(whole.splitlines()[-1], f"└─ {'x' * room} (serves: not named)")
        self.assertEqual(cut.splitlines(), whole.splitlines()[:-1] + [
            "(cut at 6,000 characters, at a line end: `bakehouse plan --size 3` prints every node)"])

    @unittest.skipUnless(pc.old_python(), "no python3 older than 3.10 on this machine")
    def test_the_hook_runs_under_a_python_older_than_3_10(self):
        self.seed(4)
        self.assertEqual(self.prompt(python=pc.old_python()), heading(5, 2, "fifth") + tp.SIZE_2 + "\n")
        self.assertEqual([r["loop"] for r in self.rows()], [1, 2, 3, 4, 5])

    def test_an_output_that_cannot_hold_the_box_characters_gets_plain_ones(self):
        self.assertEqual(self.prompt(PYTHONIOENCODING="ascii"), heading(1, 1, "loop") + tp.plain(tp.SIZE_1) + "\n")

    def silent(self, text=json.dumps({"session_id": SESSION}), **more):
        self.assertEqual(self.run_hook(text, **more).stdout, "")
        self.assertFalse((self.machine / "beat").exists())

    def test_an_input_that_names_no_usable_session_prints_and_writes_nothing(self):
        for text in ("", "{broken", "[]", "{}", *(json.dumps({"session_id": x}) for x in (
                None, 5, "", "a/b", "../../up", "a b", "a.b", "a\n"))):
            with self.subTest(text=text):
                self.silent(text)
        self.assertEqual(self.rows_after_a_prompt(), 1)

    def rows_after_a_prompt(self):
        """The same project does print and write for a usable session: the silence above is the input's."""
        self.prompt()
        return len(self.rows())

    def test_the_role_none_prints_and_writes_nothing(self):
        (self.machine / "role").write_text("none\n")
        self.silent()

    def test_no_plan_file_prints_and_writes_nothing(self):
        self.plan.unlink()
        self.silent()

    def test_no_team_prints_and_writes_nothing(self):
        self.silent(CLAUDE_PROJECT_DIR=str(self.t / "home"))

    def test_setup_needed_prints_and_writes_nothing(self):
        self.git(self.repo, "config", "--unset", "bakehouse.records")
        self.silent()

    def test_a_broken_line_in_the_loop_file_is_not_counted(self):
        self.seed(4, last='{"time": "2026-\n[]\n{}\n')
        self.assertEqual(self.prompt(), heading(5, 2, "fifth") + tp.SIZE_2 + "\n")

    def test_a_line_whose_time_has_no_zone_is_not_counted_and_the_beat_goes_on(self):
        self.seed(4, last='{"time": "2026-12-28T10:00:00"}\n{"time": "2026-12-28"}\n')
        self.assertEqual(self.prompt(), heading(5, 2, "fifth") + tp.SIZE_2 + "\n")
        self.assertEqual(self.prompt(), heading(6, 1, "loop") + tp.SIZE_1 + "\n")

    def test_after_a_last_line_with_no_line_end_the_new_line_starts_on_a_line_of_its_own(self):
        self.seed(4, last='{"time": "2026')
        before = self.log().read_text()
        self.assertEqual(self.prompt(), heading(5, 2, "fifth") + tp.SIZE_2 + "\n")
        self.assertEqual(self.prompt(), heading(6, 1, "loop") + tp.SIZE_1 + "\n")
        after = self.log().read_text()
        self.assertTrue(after.startswith(before + "\n{"), after)
        self.assertEqual([json.loads(x)["loop"] for x in after.splitlines()[5:]], [5, 6])

    def test_a_loop_file_that_cannot_be_read_counts_as_none(self):
        self.seed(4)
        self.log().chmod(0o200)
        self.assertEqual(self.prompt(), heading(1, 1, "loop") + tp.SIZE_1 + "\n")

    def test_when_anything_raises_nothing_is_printed(self):
        (self.machine / "beat").write_text("a file where the folder goes\n")
        self.assertEqual(self.prompt(), "")

    def test_an_output_closed_by_its_reader_still_exits_0(self):
        reader, writer = os.pipe()
        os.close(reader)
        self.addCleanup(os.close, writer)
        self.run_hook(json.dumps({"session_id": SESSION}), stdout=writer)


class Wired(unittest.TestCase):
    """Expected (1), as amended."""

    def setUp(self):
        self.data = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))

    def test_hooks_json_runs_the_beat_at_every_prompt_and_its_description_names_it(self):
        self.assertEqual(self.data["hooks"]["UserPromptSubmit"], [{"hooks": [{
            "type": "command", "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/runtime/prompt-beat.py" || true',
            "timeout": 15}, self.data["hooks"]["UserPromptSubmit"][0]["hooks"][1]]}])
        self.assertIn("the beat", self.data["description"])

    def test_the_command_ends_0_and_prints_nothing_when_the_plugin_root_holds_no_such_script(self):
        """Python exits 2 on a missing file, and a prompt hook's exit 2 blocks the prompt."""
        command = self.data["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        with tempfile.TemporaryDirectory() as root:
            p = subprocess.run(["sh", "-c", command], input="{}", capture_output=True, text=True,
                               env={**os.environ, "CLAUDE_PLUGIN_ROOT": root})
        self.assertEqual((p.returncode, p.stdout), (0, ""), p.stderr)


if __name__ == "__main__":
    unittest.main()
