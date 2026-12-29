"""BK87: the team's levels are held apart from the PM's: normal, set, follow.

team_levels.py owns the levels a project holds: their one file in the machine folder, and the moves on them, which
are pure functions from state to state. What a role gets stays role_levels' formula, given a base.
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
import role_levels  # noqa: E402
import team_levels  # noqa: E402

NOW, LATER = "2026-01-02T10:00:00+00:00", "2026-01-02T11:00:00+00:00"
PM = {"id": "claude-fable-5-2", "model": "fable", "effort": "xhigh", "modelSource": "input", "effortSource": "input"}
TABLE = {"model": "pm", "effort": "pm-1"}


def got(state, own=PM, entry=TABLE, spec="change:engineer"):
    """(model, effort) of a role from the state, the session's base and its table entry."""
    base = team_levels.base_in_force(state, own)
    chain = [*team_levels.entries(state, spec), ("table", "engineer", entry)]
    out = role_levels.read_chain((base["model"], base["effort"]), chain)
    return out["model"], out["effort"]


class CaseTable(unittest.TestCase):
    """One test for each row of the work order's case table."""

    def test_no_base_and_no_setting_is_the_table_entry_from_the_pms_session(self):
        self.assertEqual(got(None), ("fable", "high"))
        self.assertEqual(team_levels.base_in_force(None, PM), PM)

    def test_no_base_and_a_setting_takes_that_field_from_it_and_the_other_from_the_entry_and_the_session(self):
        self.assertEqual(got(team_levels.set_role(None, "engineer", "sonnet", None, NOW)), ("sonnet", "high"))
        self.assertEqual(got(team_levels.set_role(None, "engineer", None, "pm", NOW)), ("fable", "xhigh"))

    def test_a_base_is_what_the_entry_is_worked_out_from_and_a_change_of_the_pm_moves_nothing(self):
        state = team_levels.normal(("opus", "high"), NOW)
        for own in (PM, {**PM, "model": "haiku", "effort": "low"}):
            self.assertEqual(got(state, own), ("opus", "medium"))
        self.assertEqual(team_levels.base_in_force(state, PM),
                         {"id": None, "model": "opus", "effort": "high", "modelSource": "held", "effortSource": "held"})

    def test_a_base_and_a_setting_take_that_field_from_it_and_the_other_from_the_entry_and_the_base(self):
        state = team_levels.set_role(team_levels.normal(("opus", "high"), NOW), "engineer", "pm-1", None, NOW)
        self.assertEqual(got(state), ("sonnet", "medium"))

    def test_a_file_that_does_not_read_is_as_nothing_held_and_the_reason_names_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"BAKEHOUSE_MACHINE_DIR": str(Path(tmp) / "machine")}
            path = team_levels.file_for(tmp, env)
            path.parent.mkdir(parents=True)
            path.write_text("{")
            state, why = team_levels.read(tmp, env)
        self.assertEqual(got(state), got(None))
        self.assertIn(f"the held levels file {path} does not read", why)

    def test_a_tables_fixed_name_stays_with_a_base_held(self):
        state = team_levels.normal(("opus", "high"), NOW)
        self.assertEqual(got(state, entry={"model": "haiku", "effort": "max"}), ("haiku", "max"))


class Moves(unittest.TestCase):
    def test_normal_holds_the_base_and_clears_every_setting(self):
        self.assertEqual(team_levels.normal(("fable", "high"), NOW),
                         {"base": {"model": "fable", "effort": "high", "time": NOW}, "roles": {}, "time": NOW})

    def test_set_keeps_a_field_left_out_and_the_bases_own_time_and_changes_no_state_given_to_it(self):
        first = team_levels.set_role(team_levels.normal(("fable", "high"), NOW), "reviewer", "opus", None, NOW)
        kept = copy.deepcopy(first)
        second = team_levels.set_role(first, "reviewer", None, "medium", LATER)
        self.assertEqual(second["roles"], {"reviewer": {"model": "opus", "effort": "medium"}})
        self.assertEqual((second["time"], second["base"]["time"]), (LATER, NOW))
        self.assertEqual(first, kept)

    def test_clear_takes_one_roles_setting_and_one_that_leaves_nothing_gives_no_state(self):
        one = team_levels.set_role(None, "reviewer", "opus", None, NOW)
        two = team_levels.set_role(one, "engineer", "opus", None, NOW)
        self.assertEqual(team_levels.clear_role(two, "engineer", LATER), {**one, "time": LATER})
        self.assertIsNone(team_levels.clear_role(one, "reviewer", LATER))
        base = team_levels.set_role(team_levels.normal(("fable", "high"), NOW), "reviewer", "opus", None, NOW)
        self.assertEqual(team_levels.clear_role(base, "reviewer", NOW), team_levels.normal(("fable", "high"), NOW))
        self.assertEqual(team_levels.clear_role(one, "architect", LATER), one)

    def test_a_job_and_role_takes_its_own_keys_setting_first_then_the_roles_each_field_on_its_own(self):
        state = team_levels.set_role(None, "engineer", "haiku", "low", NOW)
        state = team_levels.set_role(state, "change:engineer", "sonnet", None, NOW)
        self.assertEqual(got(state), ("sonnet", "low"))
        self.assertEqual(got(state, spec="engineer"), ("haiku", "low"))
        self.assertEqual(team_levels.entries(state, None), [])


class TheFile(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.env = {"BAKEHOUSE_MACHINE_DIR": str(self.tmp / "machine")}
        self.records = self.tmp / "one" / "app.team-records"
        self.records.mkdir(parents=True)
        self.path = team_levels.file_for(self.records, self.env)
        self.state = team_levels.normal(("fable", "high"), NOW)

    def test_one_file_per_records_folder_in_the_machine_folder_named_by_its_name_and_its_paths_sha(self):
        self.assertEqual(self.path.parent, self.tmp / "machine" / "team-levels")
        self.assertRegex(self.path.name, r"^app\.team-records-[0-9a-f]{12}\.json$")
        link = self.tmp / "link"
        link.symlink_to(self.records)
        self.assertEqual(team_levels.file_for(link, self.env), self.path)
        self.assertNotEqual(team_levels.file_for(self.tmp / "two" / "app.team-records", self.env).name, self.path.name)

    def test_what_is_written_is_read_back_with_the_format_and_the_records_folder(self):
        self.assertFalse(team_levels.any_held(self.env))
        self.assertEqual(team_levels.read(self.records, self.env), (None, None))
        team_levels.write(self.records, self.state, self.env)
        self.assertTrue(team_levels.any_held(self.env))
        self.assertEqual(team_levels.read(self.records, self.env),
                         ({"format": 1, "records": str(self.records), **self.state}, None))

    def test_a_write_that_fails_leaves_the_file_as_it_was_and_nothing_beside_it(self):
        team_levels.write(self.records, self.state, self.env)
        before = self.path.read_bytes()
        with mock.patch("os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            team_levels.write(self.records, team_levels.normal(("opus", "low"), LATER), self.env)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(os.listdir(self.path.parent), [self.path.name])

    def test_a_state_that_holds_nothing_is_no_file(self):
        for nothing in (None, {"base": None, "roles": {}, "time": NOW}):
            team_levels.write(self.records, self.state, self.env)
            team_levels.write(self.records, nothing, self.env)
            self.assertFalse(self.path.exists(), nothing)
            self.assertFalse(team_levels.any_held(self.env))

    def test_each_way_a_file_does_not_read(self):
        good = {"base": {"model": "fable", "effort": "high", "time": NOW}, "roles": {}, "time": NOW}
        texts = {"not JSON": "{", "not an object": "[1]", "not text": "\udcff",
                 "a model off the ladder": json.dumps({**good, "base": {**good["base"], "model": "claude-fable-5-2"}}),
                 "an effort off the ladder": json.dumps({**good, "base": {**good["base"], "effort": "pm"}}),
                 "a base with no time": json.dumps({**good, "base": {"model": "fable", "effort": "high"}}),
                 "no roles": json.dumps({"base": good["base"], "time": NOW}),
                 "a role that is no object": json.dumps({**good, "roles": {"reviewer": "opus"}}),
                 "no time": json.dumps({"base": good["base"], "roles": {}}),
                 "a role's value off the ladder": json.dumps({**good, "roles": {"reviewer": {"model": "gpt"}}}),
                 "a role's value that is no text": json.dumps({**good, "roles": {"reviewer": {"effort": 3}}})}
        self.path.parent.mkdir(parents=True)
        for name, text in texts.items():
            with self.subTest(name=name):
                self.path.write_bytes(text.encode("utf-8", "surrogateescape"))
                state, why = team_levels.read(self.records, self.env)
                self.assertIsNone(state)
                self.assertIn(f"{self.path} does not read", why)
        self.path.unlink()
        self.path.mkdir()
        self.assertTrue(team_levels.any_held(self.env))
        state, why = team_levels.read(self.records, self.env)
        self.assertIsNone(state)
        self.assertIn(f"{self.path} does not read", why)

    def test_a_write_clears_or_makes_new_a_file_that_does_not_read_and_a_folder_at_its_path(self):
        self.path.parent.mkdir(parents=True)
        for spoil in (lambda: self.path.write_text("{"), self.path.mkdir):
            for state in (None, self.state):
                spoil()
                team_levels.write(self.records, state, self.env)
                self.assertEqual(team_levels.read(self.records, self.env)[1], None)
                self.assertEqual(self.path.is_file(), state is not None)
                team_levels.write(self.records, None, self.env)


if __name__ == "__main__":
    unittest.main()
