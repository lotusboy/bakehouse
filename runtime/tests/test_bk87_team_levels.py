"""BK87: the team's levels are held apart from the PM's: normal, set, follow.

team_levels.py owns the levels a project holds: their one file in the machine folder, and the moves on them, which
are pure functions from state to state. What a role gets stays role_levels' formula, given a base.
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bk76_hook import FABLE, HookFixture  # noqa: E402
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


class Hook(HookFixture):
    """Expected (6), (7), (8) and (11): the dispatch hook reads the held levels."""

    PM = {"model": "claude-opus-4-8", "effort": {"level": "medium"}}  # the session: opus at medium
    UNREAD = "does not read"

    def setUp(self):
        super().setUp()
        self.env_held = {"BAKEHOUSE_MACHINE_DIR": str(self.machine)}

    def hold(self, base=None, records=None, **roles):
        state = team_levels.normal(base, NOW) if base else None
        for role, (model, effort) in roles.items():
            state = team_levels.set_role(state, role.replace("__", ":"), model, effort, NOW)
        team_levels.write(records or self.records, state, self.env_held)

    def dispatched(self, st, **extra):
        """(model, effort, the message, the log) of one dispatch from the session self.PM."""
        out, log = self.run_hook(st, **{**self.PM, **extra})
        sent = self.sent(out)
        return sent.get("model"), sent.get("effort"), out.get("systemMessage", ""), log

    def plugin(self, name="plugin", tail=None, text=None):
        """The hook of a copy of the plugin's runtime, team_levels.py ending in tail, or holding text."""
        rt = Path(self.tmp.name) / name / "runtime"
        shutil.copytree(RUNTIME, rt, ignore=shutil.ignore_patterns("tests", "__pycache__"))
        module = rt / "team_levels.py"
        module.write_text(text if text is not None else module.read_text() + (tail or ""))
        return rt / "agent-roles.py"

    RAISES = "\n\ndef file_for(*a, **k):\n    raise RuntimeError('planted')\n"

    def test_a_held_base_is_the_base_in_force_and_pm_base_json_keeps_the_sessions_own(self):
        self.hold(("fable", "high"))
        model, effort, said, log = self.dispatched("role:architect")
        self.assertEqual((model, effort), ("fable", "high"))
        self.assertNotIn("bakehouse agent-roles", said)  # no lowered message: the base in force is not lowered
        self.assertIn("; base fable (held) at high (held)", log)
        kept = json.loads((self.machine / "pm-base.json").read_text())
        self.assertEqual((kept["model"], kept["effort"], kept["modelSource"]), ("opus", "medium", "input"))

    def test_a_setting_of_a_role_goes_first_and_its_pm_form_is_of_the_base_in_force(self):
        self.hold(architect=("haiku", None))
        model, effort, _, log = self.dispatched("role:architect")
        self.assertEqual((model, effort), ("haiku", "medium"))
        self.assertIn("model from team-levels key 'architect' (haiku); effort from runtime/agent-roles.json", log)
        self.assertIn("base opus (input) at medium (input)", log)
        self.hold(("fable", "high"), architect=("pm-1", None))
        self.assertEqual(self.dispatched("role:architect")[:2], ("opus", "high"))

    def test_a_job_and_role_takes_its_own_keys_setting_first_then_the_roles(self):
        self.hold(change__architect=("sonnet", None), architect=("haiku", "low"))
        self.assertEqual(self.dispatched("role:change:architect")[:2], ("sonnet", "low"))
        self.assertEqual(self.dispatched("role:architect")[:2], ("haiku", "low"))

    def test_a_plain_dispatch_of_a_listed_agent_takes_the_setting_of_its_role(self):
        self.hold(architect=("haiku", None))
        self.assertEqual(self.dispatched("bakehouse:architect")[:2], ("haiku", "medium"))

    def test_a_role_whose_entry_gives_no_value_takes_the_setting_too(self):
        self.install("my-agent")
        self.personal({"mine": {"providers": ["my-agent"]}})
        self.assertEqual(self.dispatched("role:mine")[:2], (None, None))
        self.hold(mine=("haiku", "max"))
        for st in ("role:mine", "my-agent"):
            with self.subTest(st=st):
                self.assertEqual(self.dispatched(st)[:2], ("haiku", "max"))

    def test_a_nested_ceiling_is_of_the_base_in_force_and_the_parents_setting_does_not_move_it(self):
        self.hold(("fable", "high"), reviewer=("haiku", None))
        model, _, _, log = self.dispatched("general-purpose", agent_type="bakehouse:reviewer", agent_id="a1",
                                           ti={"model": "fable"},
                                           transcript_path=self.transcript("claude-sonnet-4-6", "high"))
        self.assertEqual(model, "opus")
        self.assertIn("nested spawn by bakehouse:reviewer: model fable -> opus", log)

    def test_the_marker_keeps_what_is_typed_over_a_held_base_and_a_setting(self):
        self.hold(("fable", "high"), architect=("haiku", None))
        model, effort, said, log = self.dispatched("role:architect", description="x [model-approved]",
                                                   ti={"model": "sonnet", "effort": "low"})
        self.assertEqual((model, effort), ("sonnet", "low"))
        self.assertNotIn("bakehouse agent-roles", said)
        self.assertIn("kept as typed ([model-approved])", log)

    def test_a_lowered_held_level_is_named_with_the_command_that_raises_it(self):
        self.hold(("sonnet", "high"))
        said = self.dispatched("role:architect", **FABLE)[2]
        self.assertIn("bakehouse agent-roles: the level held for this project's team is lowered: its model is "
                               "below opus at high, and every role worked out from it is lowered with it (`bakehouse "
                               "roles normal --as <model> <effort>` raises it). This dispatch was worked out from a "
                               "base of sonnet at high.", said)
        self.assertNotIn("the session that dispatches", said)

    def test_a_lowered_session_with_settings_only_is_still_named_as_the_session(self):
        self.hold(architect=("haiku", None))
        said = self.dispatched("role:architect")[2]
        self.assertIn("the session that dispatches is lowered: its effort is below opus at high", said)
        self.assertNotIn("held", said)

    def test_a_file_that_does_not_read_holds_nothing_and_one_message_names_it(self):
        self.personal({})
        plain = self.dispatched("role:architect")[:3]
        path = team_levels.file_for(self.records, self.env_held)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"base": None, "roles": {"architect": {"model": "gpt"}}, "time": NOW}))
        model, effort, said, _ = self.dispatched("role:architect")
        self.assertEqual((model, effort), plain[:2])
        self.assertIn(f"bakehouse agent-roles: the held levels file {path} does not read (role 'architect' has "
                      "`model` \"gpt\"", said)
        self.assertEqual(said.count(self.UNREAD), 1)
        self.assertNotIn("agent-roles.json role", said)
        out, _ = self.run_hook("general-purpose", **self.PM)
        self.assertIn(self.UNREAD, out["systemMessage"])
        self.assertNotIn("hookSpecificOutput", out)

    def test_a_records_folder_that_is_not_found_with_a_file_held_gives_one_message(self):
        self.hold(("fable", "high"), records=self.other)
        subprocess.run(["git", "-C", str(self.repo), "config", "bakehouse.records", str(self.other / "gone")],
                       check=True)
        out, log = self.run_hook("general-purpose", **self.PM)
        self.assertEqual(list(out), ["systemMessage"])
        self.assertIn("a level is held on this computer and this project's records folder was not found (",
                      out["systemMessage"])
        self.assertIn(str(self.other / "gone"), out["systemMessage"])
        self.assertIn("NO records worktree for ", log)

    def test_a_folder_with_no_team_holds_nothing_and_gets_no_message(self):
        self.hold(("fable", "high"), records=self.other)
        self.repo = self.other
        out, log = self.run_hook("general-purpose", **self.PM)
        self.assertEqual(out, {})
        self.assertNotIn("records", log)

    def test_another_projects_held_levels_move_nothing_here(self):
        before = self.dispatched("role:architect")[:3]
        self.hold(("haiku", "low"), records=self.other, architect=("haiku", None))
        self.assertEqual(self.dispatched("role:architect")[:3], before)

    def test_with_nothing_held_a_file_for_that_raises_changes_no_output_and_no_log_line(self):
        def one(hook):
            shutil.rmtree(self.machine, ignore_errors=True)
            self.hook = hook
            runs = [self.run_hook(st, **self.PM) for st in ("role:architect", "bakehouse:architect",
                                                            "general-purpose")]
            return [out for out, _ in runs], re.sub(r"(?m)^\S+ \S+ ", "", runs[-1][1])

        sound = one(self.hook)
        self.assertEqual(one(self.plugin(tail=self.RAISES)), sound)
        self.assertNotIn("ERROR", sound[1])

    def test_a_step_that_raises_with_a_file_held_leaves_the_dispatch_to_the_sessions_level(self):
        self.hold(("fable", "high"))
        self.hook = self.plugin(tail=self.RAISES)
        model, effort, _, log = self.dispatched("role:architect")
        self.assertEqual((model, effort), ("opus", "medium"))
        self.assertIn("ERROR role levels: RuntimeError('planted')", log)

    def test_a_team_levels_that_cannot_be_loaded_is_named_to_the_user(self):
        self.hold(("fable", "high"))
        self.hook = self.plugin(text="def (:\n")
        model, effort, said, log = self.dispatched("role:architect")
        self.assertEqual((model, effort), ("opus", "medium"))
        self.assertIn("the plugin's own module runtime/team_levels.py could not be loaded, so no held level of this "
                      "project was read for this dispatch", said)
        self.assertIn("(import team_levels)", log)


if __name__ == "__main__":
    unittest.main()
