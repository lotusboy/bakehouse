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
        self.env = {k: v for k, v in self.env.items() if not k.startswith(("ANTHROPIC_", "DISABLE_"))}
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


class CompactionOff(Home):
    """Fix round 1, F1."""

    def assert_off(self, **env):
        """The person's limit holds up to 33,000 before the window's end; past that the line gives the true reason."""
        for asked in (150_000, 167_000):
            self.compact_at.write_text(f"{asked}\n", encoding="utf-8")
            self.assert_limit(asked, SHORT, **env)
        for asked in (167_001, 180_000, 200_000):
            self.compact_at.write_text(f"{asked}\n", encoding="utf-8")
            self.assert_limit(120_000, SHORT, **env)
            out = self.remind(120_000, SHORT, **env)
            self.assertIn(f"Its {asked:,} cannot work here: auto-compaction is off and the session is full first, at "
                          "about 167,000 of a window of 200,000", out)
            self.assertNotIn("Claude Code compacts first", out)

    def test_with_auto_compaction_off_a_limit_holds_or_the_true_reason_is_given(self):
        for name in ("DISABLE_AUTO_COMPACT", "DISABLE_COMPACT"):
            with self.subTest(name):
                self.assert_off(**{name: "1"})
        with self.subTest("the user's settings"):
            self.save(autoCompactEnabled=False)
            self.assert_off()
        with self.subTest("a project file comes first"):
            self.save(autoCompactEnabled=True)
            self.put(self.project, autoCompactEnabled=False)
            self.assert_off()
        with self.subTest("the file beside the settings folder"):
            self.save()
            self.put(self.project)
            for folder, env in ((self.home, {}), (self.t, {"CLAUDE_CONFIG_DIR": str(self.t)})):
                file = folder / ".claude.json"
                file.write_text('{"autoCompactEnabled": false}', encoding="utf-8")
                self.assert_off(**env)
                file.unlink()

    def test_with_auto_compaction_off_a_saved_size_does_not_count_and_the_variables_does(self):
        self.save(autoCompactEnabled=False, autoCompactWindow=200_000)
        self.put(self.project, modelSettings={BIG: {"autoCompactWindow": 200_000}})
        self.assert_limit(250_000)
        self.assert_limit(120_000, CLAUDE_CODE_AUTO_COMPACT_WINDOW="200000")
        self.compact_at.write_text("967000\n", encoding="utf-8")
        self.assert_limit(967_000)
        self.compact_at.write_text("967001\n", encoding="utf-8")
        self.assert_limit(600_000)
        self.assertIn("at about 967,000 of a window of 1,000,000", self.remind(600_000))

    def test_switched_on_again_by_a_file_that_comes_first_or_a_variable_of_0_it_is_on(self):
        self.compact_at.write_text("180000\n", encoding="utf-8")
        self.save(autoCompactEnabled=False)
        self.put(self.project, autoCompactEnabled=True)
        self.assertIn("Claude Code compacts first", self.remind(120_000, SHORT, DISABLE_AUTO_COMPACT="0"))


class NewerVersion(Home):
    """Fix round 1, F2."""

    def at(self, size, version="2.1.334", model=BIG, **env):
        self.rows({**bk89.turn(size, model), "version": version}, {"type": "last-prompt"})
        return self.run_script("remind", **env)

    def test_with_no_size_saved_the_window_is_400000_and_a_limit_past_367000_says_why(self):
        self.assertEqual(self.at(239_999), "")
        self.assertIn("limit of 240,000", self.at(240_000))
        self.compact_at.write_text("367001\n", encoding="utf-8")
        for saved in ({}, {"modelSettings": {BIG: {"autoCompactWindow": "auto"}}}):
            self.save(**saved)
            out = self.at(240_000, "2.2.0")
            self.assertIn("Its 367,001 cannot work here: Claude Code compacts first, at about 367,000 of a window of "
                          "400,000", out)
        self.compact_at.write_text("367000\n", encoding="utf-8")
        self.assertEqual(self.at(366_999), "")
        self.assertIn("limit of 367,000", self.at(367_000))

    def test_each_family_of_current_models_has_the_400000(self):
        for model in ("claude-haiku-5-5", "claude-sonnet-5", "claude-opus-4-7", "claude-fable-5-2"):
            with self.subTest(model):
                self.assertIn("limit of 240,000", self.at(240_000, model=model))

    def test_every_other_session_keeps_the_models_own_window(self):
        for version in ("2.1.333", "2.0.999", None, 5, "new"):
            with self.subTest(version=version):
                self.assertEqual(self.at(249_999, version), "")
        for model in ("a-model-nobody-knows", "claude-opus-4-6"):
            self.save(model="claude-opus-4-6[1m]")
            self.assertEqual(self.at(249_999, model=model), "")
        for env in ({"DISABLE_AUTO_COMPACT": "1"}, {"CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "90"}):
            self.assertEqual(self.at(249_999, **env), "")
        self.compact_at.write_text("500000\n", encoding="utf-8")
        self.assertEqual(self.at(400_001), "")  # past 400,000 the window is a larger one
        self.save(autoCompactWindow=1_000_000)
        self.assertEqual(self.at(300_000), "")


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
        sizes = [json.dumps({"autoCompactWindow": v}) for v in (99_999, "auto", "100000", True, None)]
        for text in ("{", "[]", *sizes):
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


class ResetElsewhere(Home):
    """Fix round 1, F5 and F6."""

    def run_day(self, *args):
        self.rows({**bk89.turn(1000), "timestamp": "2026-12-01T10:00:00.000Z", "requestId": "r1"})
        p = subprocess.run([str(bk89.ROOT / "bin" / "bakehouse"), *args, "--transcript", str(self.record)],
                           capture_output=True, text=True, env=self.env, cwd=self.t, timeout=60)
        return p.stdout, p.stderr

    def test_a_machine_folder_that_is_a_link_to_nowhere_is_named_and_no_folder_is_silent(self):
        self.machine.rmdir()
        file = self.machine / "team-readings.json"
        for command in ("team", "usage"):
            self.assertNotIn(str(file), self.run_day(command, "--day", "2026-12-01")[0])
        self.machine.symlink_to(self.t / "nowhere")
        for command in ("team", "usage"):
            self.assertIn(f"problem: {file} cannot be read (FileNotFoundError)",
                          self.run_day(command, "--day", "2026-12-01")[0])

    def test_the_table_alone_gives_the_reason_on_the_error_output(self):
        file = self.machine / "team-readings.json"
        for day in ("2026-12-01", "2026-12-05"):  # with a row, and with none
            args = ("team", "--table-only", "--day", day)
            alone, quiet = self.run_day(*args)
            self.assertEqual(quiet, "")
            file.write_text("{", encoding="utf-8")
            self.assertEqual(self.run_day(*args), (alone, f"problem: {file} cannot be read (JSONDecodeError)\n"))
            file.unlink()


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
