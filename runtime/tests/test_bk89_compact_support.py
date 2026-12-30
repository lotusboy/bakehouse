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
            for value in ("auto", 0, -1, 2.5, True, None):
                self.save(autoCompactWindow=100_000, modelSettings={BIG: {"autoCompactWindow": value}})
                self.assert_limit(60_000)
        with self.subTest("at most 250,000"):
            self.save(autoCompactWindow=900_000)
            self.assert_limit(250_000)
        with self.subTest("at most the model's own window"):
            self.assert_limit(120_000, SHORT)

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
        self.assert_limit(600_000)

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


if __name__ == "__main__":
    unittest.main()
