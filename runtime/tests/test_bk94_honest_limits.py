"""Tests for BK94: the reminder to compact and the day's start mislead nobody without a word. The reminder runs as the
hook runs it, with BK89's made-up home. Standard library only; nothing outside a temporary folder is read or written."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_bk89_compact_support as bk89  # noqa: E402

BIG, SHORT, OPUS = bk89.BIG, bk89.SHORT, "claude-opus-4-6"


class Home(bk89.Home):
    def setUp(self):
        super().setUp()
        self.env = {k: v for k, v in self.env.items() if not k.startswith("ANTHROPIC_")}
        self.project = self.t / "project"
        self.sub = self.project / "sub"
        self.sub.mkdir(parents=True)
        self.env["CLAUDE_PROJECT_DIR"] = str(self.project)

    def put(self, folder, name="settings.json", **settings):
        path = folder / ".claude" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(settings), encoding="utf-8")
        return path

    def local(self, folder, **settings):
        return self.put(folder, "settings.local.json", **settings)


class OwnLimit(Home):
    def test_a_limit_under_the_point_of_compaction_counts_as_it_is_set(self):
        for asked in (150_000, 167_000):
            self.compact_at.write_text(f"{asked}\n", encoding="utf-8")
            self.assert_limit(asked, SHORT)
            self.assertNotIn("cannot work", self.remind(asked, SHORT))

    def test_a_limit_that_claude_code_compacts_before_is_named_with_the_reason(self):
        for asked in (167_001, 200_000, 900_000):
            self.compact_at.write_text(f"{asked}\n", encoding="utf-8")
            self.assert_limit(120_000, SHORT)
            out = self.remind(120_000, SHORT)
            self.assertIn(f"Its {asked:,} cannot work here: Claude Code compacts first, at about 167,000", out)


class ProjectSettings(Home):
    def test_a_size_in_either_project_file_counts_and_the_local_one_wins(self):
        self.save(autoCompactWindow=400_000, modelSettings={BIG: {"autoCompactWindow": 390_000}})
        self.put(self.project, autoCompactWindow=200_000)
        self.assert_limit(120_000)
        self.local(self.project, autoCompactWindow=250_000)
        self.assert_limit(150_000)
        self.assert_limit(180_000, CLAUDE_CODE_AUTO_COMPACT_WINDOW="300000")

    def test_auto_for_the_model_in_a_project_file_wins_over_the_users_size(self):
        self.save(autoCompactWindow=200_000)
        self.put(self.project, autoCompactWindow=100_000, modelSettings={BIG: {"autoCompactWindow": "auto"}})
        self.assert_limit(250_000)

    def test_a_project_file_that_gives_no_size_leaves_it_to_the_next(self):
        self.save(autoCompactWindow=200_000)
        path = self.local(self.project)
        for text in ("{", "[]", *(json.dumps({"autoCompactWindow": v}) for v in (99_999, "auto", "100000", True, None))):
            with self.subTest(text):
                path.write_text(text, encoding="utf-8")
                self.assert_limit(120_000)
        path.unlink()
        path.mkdir()
        self.assert_limit(120_000)

    def test_from_a_subfolder_the_shared_file_is_the_subfolders_and_the_local_one_the_repositorys(self):
        (self.project / ".git").mkdir()
        self.env["CLAUDE_PROJECT_DIR"] = str(self.sub)
        self.put(self.project, autoCompactWindow=100_000)
        self.assert_limit(250_000)
        self.local(self.sub, autoCompactWindow=300_000)
        self.assert_limit(180_000)
        self.local(self.project, autoCompactWindow=200_000)
        self.assert_limit(120_000)

    def test_a_linked_worktree_goes_by_the_main_checkouts_local_file(self):
        kept = self.project / ".git" / "worktrees" / "wt"
        kept.mkdir(parents=True)
        (kept / "commondir").write_text("../..\n", encoding="utf-8")
        (self.sub / ".git").write_text(f"gitdir: {kept}\n", encoding="utf-8")
        self.local(self.project, autoCompactWindow=200_000)
        self.assert_limit(120_000, CLAUDE_PROJECT_DIR=str(self.sub))

    def test_with_no_variable_the_inputs_folder_is_the_project(self):
        del self.env["CLAUDE_PROJECT_DIR"]
        self.put(self.t, autoCompactWindow=200_000)
        self.assert_limit(120_000)


class SavedModel(Home):
    def test_a_model_saved_with_1m_has_1000000(self):
        for model in (OPUS, "claude-sonnet-4-6"):
            self.save(model=model + "[1m]")
            self.assert_limit(250_000, model)
            self.assert_limit(120_000, model, CLAUDE_CODE_DISABLE_1M_CONTEXT="1")
        self.save(model="opus[1m]")
        self.assert_limit(250_000, OPUS, ANTHROPIC_DEFAULT_OPUS_MODEL=OPUS)

    def test_a_session_on_another_model_or_set_without_1m_keeps_its_200000(self):
        self.save(model=OPUS + "[1m]")
        for model in (SHORT, "claude-sonnet-4-6", "claude-opus-4-5"):
            self.assert_limit(120_000, model)
        self.assert_limit(120_000, OPUS, ANTHROPIC_MODEL=OPUS)
        self.put(self.project, model=OPUS)
        self.assert_limit(120_000, OPUS)


@unittest.skipIf(os.geteuid() == 0, "root opens every folder")
class Reset(Home):
    def test_both_commands_say_that_a_reset_in_a_folder_with_no_rights_was_not_read(self):
        self.rows({**bk89.turn(1000), "timestamp": "2026-12-01T10:00:00.000Z", "requestId": "r1"})
        file = self.machine / "team-readings.json"
        for command in ("team", "usage"):
            args = [str(bk89.ROOT / "bin" / "bakehouse"), command, "--day", "2026-12-01", "--transcript",
                    str(self.record)]

            def run():
                return subprocess.run(args, capture_output=True, text=True, env=self.env, cwd=self.t, timeout=60).stdout
            with self.subTest(command):
                self.assertNotIn("problem:", run().replace("problem: the spend", ""))
                self.machine.chmod(0)
                try:
                    out = run()
                finally:
                    self.machine.chmod(0o700)
                self.assertIn(f"problem: {file} cannot be read (PermissionError)", out)


if __name__ == "__main__":
    unittest.main()
