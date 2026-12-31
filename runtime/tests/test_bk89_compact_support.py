"""Tests for BK89, compact support: runtime/compact_support.py run as a process, the way the hooks run it, against a
made-up user settings file, session record and machine folder under a temporary home. Standard library only; nothing
outside a temporary folder is read or written."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "runtime" / "compact_support.py"
BIG = "claude-opus-5-6"  # a model with a 1,000,000 window
SHORT = "claude-haiku-4-5-20251001"  # one on the short list


def turn(size, model=BIG, **more):
    """One turn's row of a session record, its context `size` tokens split over the three counts."""
    return {"type": "assistant", "isSidechain": False, **more, "message": {"model": model, "usage": {
        "input_tokens": size - 2 * (size // 3), "cache_read_input_tokens": size // 3,
        "cache_creation_input_tokens": size // 3, "output_tokens": 999_999}}}


COMPACTION = {"type": "system", "subtype": "compact_boundary", "isSidechain": False}


class Home(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name).resolve()
        self.home, self.machine = self.t / "home", self.t / "machine"
        (self.home / ".claude").mkdir(parents=True)
        self.machine.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_", "BAKEHOUSE_"))}
        self.env.update(HOME=str(self.home), BAKEHOUSE_MACHINE_DIR=str(self.machine), PYTHONDONTWRITEBYTECODE="1")
        self.settings = self.home / ".claude" / "settings.json"
        self.record = self.t / "session.jsonl"
        self.compact_at = self.machine / "compact-at"

    def save(self, **settings):
        self.settings.write_text(json.dumps(settings), encoding="utf-8")

    def rows(self, *rows):
        self.record.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def run_script(self, kind, text=None, **env):
        """What `compact_support.py <kind>` prints; every run exits 0."""
        if text is None:
            text = json.dumps({"session_id": "made-up-1", "cwd": str(self.t), "transcript_path": str(self.record)})
        p = subprocess.run([sys.executable, str(SCRIPT), kind], input=text, capture_output=True, text=True,
                           encoding="utf-8", env={**self.env, **env}, cwd=self.t, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def remind(self, size, model=BIG, **env):
        self.rows(turn(size, model))
        return self.run_script("remind", **env)

    def assert_limit(self, limit, model=BIG, **env):
        """The reminder comes at `limit` tokens and names it; one token below, nothing is printed."""
        self.assertEqual(self.remind(limit - 1, model, **env), "")
        out = self.remind(limit, model, **env)
        self.assertIn(f"limit of {limit:,}", out)
        self.assertEqual(out.count("\n"), 1, out)


class Window(Home):
    """Expected (3): one test per row of the window table."""

    def test_a_size_that_is_set_gives_60_percent_of_it_at_most_250000(self):
        with self.subTest("the variable"):
            self.assert_limit(180_000, CLAUDE_CODE_AUTO_COMPACT_WINDOW="300000")
        with self.subTest("saved for every model"):
            self.save(autoCompactWindow=100_000)
            self.assert_limit(60_000)
        with self.subTest("the model's own comes first"):
            self.save(autoCompactWindow=100_000, modelSettings={BIG: {"autoCompactWindow": 200_000}})
            self.assert_limit(120_000)
        with self.subTest("the variable comes before both"):
            self.assert_limit(180_000, CLAUDE_CODE_AUTO_COMPACT_WINDOW="300000")
        with self.subTest("a variable that is no size leaves it to the settings"):
            for value in ("auto", "0", "-5", ""):
                self.assert_limit(120_000, CLAUDE_CODE_AUTO_COMPACT_WINDOW=value)
        with self.subTest("a saved value that is no size"):
            for value in (0, -1, 2.5, True, None):
                self.save(autoCompactWindow=100_000, modelSettings={BIG: {"autoCompactWindow": value}})
                self.assert_limit(60_000)
        with self.subTest("at most 250,000"):
            self.save(autoCompactWindow=900_000)
            self.assert_limit(250_000)
        with self.subTest("at most the model's own window"):
            self.assert_limit(120_000, SHORT)

    def test_the_variable_takes_k_and_m_and_one_under_100000_counts_as_100000(self):
        self.save(autoCompactWindow=200_000)  # so that a variable that is not read shows as 120,000
        for value, limit in (("300k", 180_000), ("300K", 180_000), ("1m", 250_000), ("1M", 250_000),
                             ("50000", 60_000), ("1k", 60_000)):
            with self.subTest(value):
                self.assert_limit(limit, CLAUDE_CODE_AUTO_COMPACT_WINDOW=value)
        self.save(autoCompactWindow=50_000)  # the minimum is the variable's alone
        self.assert_limit(30_000)

    def test_a_saved_name_and_the_records_name_are_compared_without_a_date_or_1m(self):
        for saved, model in (("claude-haiku-4-5", SHORT), ("claude-opus-4@20250514", "claude-opus-4-20250514"),
                             ("claude-opus-5-6[1m]", BIG), (BIG, BIG + "[1m]")):
            with self.subTest(saved=saved, model=model):
                self.save(modelSettings={saved: {"autoCompactWindow": 100_000}})
                self.assert_limit(60_000, model)

    def test_an_entry_with_no_size_is_passed_over(self):
        effort, size = {"effortLevel": "high"}, {"autoCompactWindow": 100_000}
        with self.subTest("the size for every model counts"):
            self.save(autoCompactWindow=100_000, modelSettings={BIG: effort})
            self.assert_limit(60_000)
        with self.subTest("the size under the model's dated key counts"):
            self.save(modelSettings={"claude-haiku-4-5": effort, SHORT: size})
            self.assert_limit(60_000, SHORT)

    def test_of_two_keys_of_one_model_the_bare_keys_size_counts_whichever_is_written_first(self):
        entries = [("claude-haiku-4-5", {"autoCompactWindow": 100_000}), (SHORT, {"autoCompactWindow": 150_000})]
        for first, order in (("the bare key", entries), ("the dated key", entries[::-1])):
            with self.subTest(written_first=first):
                self.save(modelSettings=dict(order))
                self.assert_limit(60_000, SHORT)

    def test_auto_saved_for_the_model_is_its_own_window_whatever_is_saved_for_every_model(self):
        for model, limit in ((BIG, 250_000), (SHORT, 120_000)):
            with self.subTest(model):
                self.save(autoCompactWindow=100_000, modelSettings={model: {"autoCompactWindow": "auto"}})
                self.assert_limit(limit, model)
                self.assert_limit(90_000, model, CLAUDE_CODE_AUTO_COMPACT_WINDOW="150000")  # the variable comes first

    def test_1m_is_switched_off_by_true_yes_and_on_too(self):
        for value in ("true", "yes", "on"):
            with self.subTest(value):
                self.assert_limit(120_000, CLAUDE_CODE_DISABLE_1M_CONTEXT=value)

    def test_1m_switched_off_or_a_model_on_the_short_list_gives_120000(self):
        self.assert_limit(120_000, CLAUDE_CODE_DISABLE_1M_CONTEXT="1")
        for model in ("claude-opus-4-6", "claude-sonnet-4-6", "claude-opus-4-5-20251101", "claude-opus-4-1-20250805",
                      "claude-opus-4-20250514", "claude-opus-4@20250514", "claude-sonnet-4-5-20250929",
                      "claude-sonnet-4-20250514", "claude-sonnet-4@20250514", SHORT):
            with self.subTest(model):
                self.assert_limit(120_000, model)

    def test_any_other_model_a_name_not_known_included_gives_250000(self):
        for model in (BIG, "claude-opus-4-7", "a-model-nobody-knows"):
            with self.subTest(model):
                self.assert_limit(250_000, model)


class Reminder(Home):
    """Expected (1), (2) and (4)."""

    def test_the_context_is_the_input_cache_read_and_cache_creation_tokens(self):
        self.assertIn("300,001 tokens", self.remind(300_001))  # output_tokens is in the row and is not counted

    def test_the_last_main_thread_turn_decides(self):
        synthetic = {"type": "assistant", "message": {"model": "<synthetic>", "usage": {"input_tokens": 0}}}
        self.rows(turn(300_000), turn(10, isSidechain=True), turn(10, agentId="a1"), synthetic,
                  {"type": "user", "message": {"content": "go on"}})
        self.assertIn("300,000 tokens", self.run_script("remind"))
        self.rows(turn(300_000), turn(10))
        self.assertEqual(self.run_script("remind"), "")

    def test_a_compaction_later_than_that_row_counts_as_no_size(self):
        self.save(autoCompactWindow=1)  # a limit of 0: any known size is at or past it
        self.rows(turn(300_000), COMPACTION)
        self.assertEqual(self.run_script("remind"), "")
        self.rows(turn(300_000), COMPACTION, turn(260_000))
        self.assertIn("260,000 tokens", self.run_script("remind"))

    def test_the_line_gives_the_size_and_the_limit_what_to_do_and_the_settings_file_with_its_two_forms(self):
        out = self.remind(262_000)
        for part in ("262,000 tokens", "limit of 250,000", "write down what is not yet in a file",
                     "next natural break", "ask the owner to type /compact", str(self.compact_at),
                     "a whole number of tokens", "`paused until <time>`"):
            self.assertIn(part, out)
        self.assertNotIn("does not read", out)

    def test_the_limit_is_the_smaller_of_the_setting_and_60_percent_of_the_window(self):
        self.compact_at.write_text("100000\n", encoding="utf-8")
        self.assert_limit(100_000)
        self.compact_at.write_text("900000\n", encoding="utf-8")
        self.assert_limit(900_000)

    def test_a_pause_holds_the_reminder_back_and_ends_by_itself(self):
        for until in ("2999-01-01", "2999-01-01T10:00Z"):
            self.compact_at.write_text(f"paused until {until}\n", encoding="utf-8")
            self.assertEqual(self.remind(900_000), "")
        for until in ("2020-01-01", "2020-01-01T10:00Z"):
            self.compact_at.write_text(f"paused until {until}\n", encoding="utf-8")
            out = self.remind(250_000)
            self.assertIn("limit of 250,000", out)
            self.assertNotIn("does not read", out)

    def test_a_line_that_does_not_read_counts_as_no_setting_and_the_reminder_says_so(self):
        for line in ("lots", "0", "250,000", "paused until tomorrow", "paused", "", "1000\n2000"):
            with self.subTest(line=line):
                self.compact_at.write_text(line + "\n", encoding="utf-8")
                self.assert_limit(250_000)
                self.assertIn("does not read", self.remind(250_000))
        self.compact_at.write_bytes(b"\xff\xfe")
        self.assertIn("does not read", self.remind(250_000))
        self.compact_at.unlink()
        self.compact_at.mkdir()
        self.assertIn("does not read", self.remind(250_000))


class Summary(Home):
    """Expected (5)."""

    def test_summary_prints_one_fixed_text_under_2000_characters_that_says_what_to_keep(self):
        out = self.run_script("summary", text="")
        self.assertEqual(self.run_script("summary", text='{"trigger": "auto", "custom_instructions": "x"}'), out)
        self.assertLess(len(out), 2000)
        for part in ("the task in hand and its state", "each open decision, and whose it is",
                     "branch names, commit ids and counts, as written", "what the owner said to do or not to do",
                     "List apart what was decided or done and is in no file yet",
                     "Drop tool output and file contents"):
            self.assertIn(part, out)


class Counterparts(Home):
    """Expected (6): one test per row of the table of who prints."""

    def setUp(self):
        super().setUp()
        scripts = self.home / "other" / "runtime"
        scripts.mkdir(parents=True)
        self.meter, self.compact = scripts / "context-meter.sh", scripts / "pre-compact.sh"
        for f in (self.meter, self.compact):
            f.write_text("exit 1\n", encoding="utf-8")
        self.rows(turn(300_000))

    def wire(self, prompt=None, compaction=None):
        given = {"UserPromptSubmit": prompt, "PreCompact": compaction}
        self.save(hooks={e: [{"hooks": [{"type": "command", "command": c}]}] for e, c in given.items() if c})

    def printed(self, **env):
        """(whether the reminder is printed, whether the summary's text is)."""
        return bool(self.run_script("remind", **env)), bool(self.run_script("summary", **env))

    def test_with_neither_counterpart_wired_both_print(self):
        self.save(hooks={})
        self.assertEqual(self.printed(), (True, True))
        self.wire(prompt=f"bash {self.compact}", compaction=f"bash {self.meter}")  # each under the other's event
        self.assertEqual(self.printed(), (True, True))

    def test_with_both_counterparts_wired_and_on_the_disk_neither_prints(self):
        self.wire(f"bash {self.meter}", f"bash {self.compact}")
        self.assertEqual(self.printed(), (False, False))

    def test_with_the_prompt_hooks_counterpart_alone_the_summary_alone_prints(self):
        self.wire(prompt=f"bash {self.meter}")
        self.assertEqual(self.printed(), (False, True))

    def test_with_the_compaction_hooks_counterpart_alone_the_reminder_alone_prints(self):
        self.wire(compaction=f"bash {self.compact}")
        self.assertEqual(self.printed(), (True, False))

    def test_a_wired_counterpart_whose_file_is_gone_does_not_count(self):
        self.wire(f"bash {self.meter}", f"bash {self.compact}")
        self.meter.unlink()
        self.compact.unlink()
        self.assertEqual(self.printed(), (True, True))

    def test_with_the_settings_file_missing_or_not_reading_both_print(self):
        self.assertEqual(self.printed(), (True, True))
        for text in (b"not json", b"[]", b"\xff\xfe", b'{"hooks": []}', b'{"hooks": {"UserPromptSubmit": 5}}',
                     b'{"hooks": {"UserPromptSubmit": [5, {"hooks": 5}, {"hooks": [5, {"command": 5}]}]}}',
                     b'{"hooks": {"UserPromptSubmit": [{"hooks": [{"command": "bash \'open"}]}]}}'):
            with self.subTest(text=text):
                self.settings.write_bytes(text)
                self.assertEqual(self.printed(), (True, True))
        self.settings.unlink()
        self.settings.mkdir()
        self.assertEqual(self.printed(), (True, True))

    def test_the_path_may_be_quoted_hold_home_or_a_tilde_and_follow_bash_or_an_assignment(self):
        for command in ("~/other/runtime/context-meter.sh", "$HOME/other/runtime/context-meter.sh",
                        'bash "${HOME}/other/runtime/context-meter.sh"', f"bash '{self.meter}'",
                        f"METER=1 bash {self.meter} || true", f"bash {self.meter}; exit 0"):
            with self.subTest(command=command):
                self.wire(prompt=command)
                self.assertEqual(self.printed(), (False, True))

    def test_the_settings_file_is_the_one_under_claude_config_dir_when_that_is_set(self):
        self.wire(prompt=f"bash {self.meter}")
        other = self.t / "config"
        other.mkdir()
        self.assertEqual(self.printed(CLAUDE_CONFIG_DIR=str(other)), (True, True))
        self.settings.rename(other / "settings.json")
        self.assertEqual(self.printed(CLAUDE_CONFIG_DIR=str(other)), (False, True))

    def test_a_counterpart_is_looked_for_on_the_disk_and_not_opened(self):
        self.wire(prompt=f"bash {self.meter}")
        self.meter.chmod(0)
        self.assertEqual(self.printed(), (False, True))


class ExitZero(Home):
    """Expected (7). run_script holds the exit code at 0."""

    def test_a_transcript_that_is_missing_or_wrongly_formed_prints_nothing(self):
        self.save(autoCompactWindow=1)  # a limit of 0: any size that is read is printed
        self.assertEqual(self.run_script("remind"), "")  # no file
        for data in (b"", b"\xff\xfe\n", b"[]\n5\nnot json\n", b'{"type": "assistant", "message": 5}\n',
                     b'{"type": "assistant", "message": {"model": 5, "usage": []}}\n', b"[" * 100_000 + b"\n"):
            with self.subTest(data=data[:60]):
                self.record.write_bytes(data)
                self.assertEqual(self.run_script("remind"), "")
        self.record.unlink()
        self.record.mkdir()
        self.assertEqual(self.run_script("remind"), "")

    def test_an_input_that_is_wrongly_formed_prints_no_reminder_and_the_summary_still(self):
        for text in ("", "not json", "[]", "{}", '{"transcript_path": 5}'):
            with self.subTest(text=text):
                self.assertEqual(self.run_script("remind", text=text), "")
                self.assertNotEqual(self.run_script("summary", text=text), "")

    def test_a_word_that_is_neither_of_the_two_prints_nothing(self):
        self.assertEqual(self.run_script("other"), "")

    def test_an_output_closed_by_its_reader_still_ends_0(self):
        self.rows(turn(300_000))
        for kind in ("remind", "summary"):
            read, write = os.pipe()
            os.close(read)
            try:
                p = subprocess.run([sys.executable, str(SCRIPT), kind], stdout=write, stderr=subprocess.PIPE,
                                   input=json.dumps({"transcript_path": str(self.record)}), text=True,
                                   env=self.env, timeout=60)
            finally:
                os.close(write)
            self.assertEqual(p.returncode, 0, p.stderr)


class Wiring(unittest.TestCase):
    """Expected (7)'s end, (8) and (9)."""

    def setUp(self):
        self.data = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        self.commands = {kind: f'python3 "${{CLAUDE_PLUGIN_ROOT}}/runtime/compact_support.py" {kind} || true'
                         for kind in ("remind", "summary")}

    def test_hooks_json_runs_the_reminder_after_the_beat_and_the_summary_before_a_compaction(self):
        def entry(kind):
            return {"type": "command", "command": self.commands[kind], "timeout": 15}
        beat, remind = self.data["hooks"]["UserPromptSubmit"][0]["hooks"]
        self.assertIn("/runtime/prompt-beat.py", beat["command"])
        self.assertEqual(remind, entry("remind"))
        self.assertEqual(self.data["hooks"]["PreCompact"], [{"hooks": [entry("summary")]}])
        for part in ("a reminder at a set context size", "instructions for a compaction's summary"):
            self.assertIn(part, self.data["description"])

    def test_each_command_ends_0_and_prints_nothing_when_the_plugin_root_holds_no_such_script(self):
        """Python exits 2 on a missing file, and either hook's exit 2 blocks."""
        ran = [h["command"] for groups in self.data["hooks"].values() for g in groups for h in g["hooks"]
               if "compact_support.py" in h["command"]]
        self.assertEqual(ran, list(self.commands.values()))
        for command in ran:
            with self.subTest(command=command), tempfile.TemporaryDirectory() as root:
                p = subprocess.run(["sh", "-c", command], input="{}", capture_output=True, text=True,
                                   env={**os.environ, "CLAUDE_PLUGIN_ROOT": root}, timeout=60)
                self.assertEqual((p.returncode, p.stdout), (0, ""), p.stderr)

    def test_the_pm_skill_and_the_two_documents_say_it(self):
        def read(*path):
            return ROOT.joinpath(*path).read_text(encoding="utf-8")
        closing = read("skills", "pm", "SKILL.md").split("## 5. Closing a session")[1].split("## 6.")[0]
        self.assertIn("save the state at the next natural break, then ask the owner to compact",
                      " ".join(closing.split()))
        self.assertIn("\n## Compact support", read("docs", "PROJECT-TEAM.md"))
        self.assertIn("\n| `compact_support.py` |", read("docs", "TOOLS.md"))


if __name__ == "__main__":
    unittest.main()
