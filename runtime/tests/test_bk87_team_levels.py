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
import time
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bk76_hook import FABLE, HookFixture  # noqa: E402
import test_bk76_roles_view as rv  # noqa: E402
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


def stuck_shapes(path):
    """The two things no move clears, path being the held file's: each made in turn, given as (its name, the path only
    the owner can move away), and taken away again."""
    def a_file():
        path.parent.parent.mkdir(parents=True, exist_ok=True)
        path.parent.write_text("x")

    def a_full_folder():
        path.mkdir(parents=True)
        (path / "kept").write_text("x")

    for name, make, stuck in (("team-levels is a file", a_file, path.parent),
                              ("a folder that holds something", a_full_folder, path)):
        make()
        yield name, stuck
        shutil.rmtree(stuck) if stuck.is_dir() else stuck.unlink()


NAMES_A_MOVE = r"roles (follow|normal)"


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
                 "nested too deep for the parser": "[" * 200000,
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
                               "roles normal --as <model> <effort>` raises it, and clears the settings of single roles). This "
                               "dispatch was worked out from a base of sonnet at high.", said)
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

    def test_a_team_levels_that_cannot_be_listed_is_not_taken_as_nothing_held(self):
        folder = self.machine / "team-levels"
        folder.parent.mkdir(parents=True, exist_ok=True)
        folder.write_text("x")  # a file in its place cannot be listed, with no change of rights
        self.assertTrue(team_levels.any_held(self.env_held))
        said = self.dispatched("role:architect")[2]
        path = team_levels.file_for(self.records, self.env_held)
        self.assertIn(f"the held levels file {path} does not read (", said)

    def test_over_what_no_move_clears_the_dispatchs_message_names_the_path_to_move_away_and_no_command(self):
        path = team_levels.file_for(self.records, self.env_held)
        for name, stuck in stuck_shapes(path):
            with self.subTest(name=name):
                said = self.dispatched("role:architect")[2]
                self.assertIn(f"{path} does not read (", said)
                self.assertIn(f"move {stuck} away by hand", said)
                self.assertNotRegex(said, NAMES_A_MOVE)
        path.write_text("{")
        self.assertIn("(`bakehouse roles normal` makes the file new, `bakehouse roles follow` clears it).",
                      self.dispatched("role:architect")[2])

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


CALL = "bakehouse roles normal"


def row_of(block, model="claude-opus-5-6", effort="high", message=None):
    """A session record's row for one block of a message of the PM's."""
    said = {"model": model, "content": [block], **({"id": message} if message else {})}
    return json.dumps({"type": "assistant", "message": said, "effort": effort}) + "\n"


def call_row(command, model="claude-opus-5-6", effort="high", message=None, tid="toolu_1"):
    """A session record's row for a tool call of the PM's that runs command."""
    block = {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": command}}
    return row_of(block, model, effort, message)


def result_row(tid):
    """A session record's row that holds the result of the tool call tid: the call has ended."""
    content = [{"type": "tool_result", "tool_use_id": tid, "content": "done"}]
    return json.dumps({"type": "user", "message": {"content": content}}) + "\n"


# an older message of the PM's, on fable, whose text holds the words of the move
SAID = row_of({"type": "text", "text": f"You can run `{CALL}` for that."}, "claude-fable-5-2", message="msg_0")


class Commands(rv.View):
    """Expected (3), (4), (5), (9), and the view's half of (8): the three moves and what the view says is held."""

    def setUp(self):
        super().setUp()
        self.env_held = {"BAKEHOUSE_MACHINE_DIR": str(self.machine)}
        self.path = team_levels.file_for(self.records, self.env_held)

    def held(self):
        return team_levels.read(self.records, self.env_held)[0]

    def record(self, *rows, sid="s1"):
        """The session record of sid, holding rows; gives it and the environment that names the session."""
        path = self.home / ".claude" / "projects" / "-Users-Bob-app" / f"{sid}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(rows))
        return path, {"CLAUDE_CODE_SESSION_ID": sid}

    def refused(self, *args, env=None, cwd=None):
        """A move's one line on stderr; nothing was written and nothing else said."""
        before = self.files()
        err = self.roles(*args, env=env, cwd=cwd, code=1)
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(self.files(), before)
        return err

    def test_normal_as_holds_the_named_base_clears_every_setting_and_prints_the_level_then_the_view(self):
        self.roles("set", "reviewer", "--model", "haiku")
        self.roles("set", "architect", "--effort", "low")
        out = self.roles("normal", "--as", "fable", "high").splitlines()
        self.assertEqual(out[0], "held: fable at high, as named with --as")
        self.assertEqual(out[1], "cleared the settings of single roles: reviewer (model haiku), architect (effort low)")
        self.assertTrue(out[2].startswith("held for this project's team: fable at high, set "), out[2])
        self.assertEqual((self.held()["base"]["model"], self.held()["base"]["effort"], self.held()["roles"]),
                         ("fable", "high", {}))

    def test_normal_with_no_setting_to_clear_prints_the_level_and_then_the_view(self):
        for _ in range(2):  # with nothing held, then with a base alone
            out = self.roles("normal", "--as", "opus", "high").splitlines()
            self.assertTrue(out[1].startswith("held for this project's team: opus at high, set "), out[1])
            self.assertNotIn("cleared", "\n".join(out))

    def test_a_bare_normal_holds_the_level_of_the_call_that_runs_it_and_names_the_exact_model_id(self):
        _, env = self.record(call_row("ls", "claude-fable-5-2", "max"), call_row(CALL),
                             json.dumps({"type": "user"}) + "\n",
                             json.dumps({"type": "assistant", "isSidechain": True, "effort": "low",
                                         "message": {"model": "claude-haiku-4-5"}}) + "\n")
        out = self.roles("normal", env=env).splitlines()
        self.assertEqual(out[0], "held: opus at high, read from claude-opus-5-6 (the call that ran this command)")
        self.assertEqual((self.held()["base"]["model"], self.held()["base"]["effort"]), ("opus", "high"))

    def test_a_bare_normal_is_refused_when_the_last_row_does_not_hold_the_call_and_an_older_row_is_not_used(self):
        _, env = self.record(call_row(CALL, "claude-fable-5-2", "max"), call_row("ls"))
        for env in (env, {"CLAUDE_CODE_SESSION_ID": ""}, {"CLAUDE_CODE_SESSION_ID": "none-such"}):
            with self.subTest(env=env):
                err = self.refused("normal", env=env)
                self.assertIn("`bakehouse roles normal --as <model> <effort>`", err)
        self.assertFalse(self.path.exists())

    def test_a_bare_normal_takes_a_call_that_a_later_tool_call_of_the_same_message_follows(self):
        _, env = self.record(SAID, call_row(CALL, message="msg_2"), call_row("ls", message="msg_2", tid="toolu_2"),
                             result_row("toolu_2"))
        self.assertIn("held: opus at high, read from claude-opus-5-6", self.roles("normal", env=env))

    def test_a_bare_normal_does_not_use_a_call_of_a_message_before_the_last(self):
        _, env = self.record(call_row(CALL, message="msg_1"), call_row("ls", message="msg_2"))
        self.assertIn("--as <model> <effort>", self.refused("normal", env=env))
        self.assertFalse(self.path.exists())

    def late(self, *rows):
        """A bare normal over rows, the running call's own row (opus) landing a second after the command starts."""
        record, env = self.record(*rows)
        p = subprocess.Popen([sys.executable, str(rv.ROOT / "bin" / "bakehouse"), "roles", "normal"], cwd=self.repo,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**self.env(), **env})
        time.sleep(1)
        with open(record, "a") as f:
            f.write(call_row(CALL))
        out, err = p.communicate(timeout=30)
        self.assertEqual((p.returncode, err), (0, ""))
        return out

    def test_a_bare_normal_waits_for_a_row_that_lands_after_the_command_starts(self):
        out = self.late(call_row("ls", "claude-fable-5-2", "max", tid="toolu_0"))
        self.assertIn("held: opus at high, read from claude-opus-5-6", out)

    def test_the_words_in_an_older_reply_are_no_call_and_the_running_calls_late_row_is_waited_for(self):
        self.assertIn("held: opus at high, read from claude-opus-5-6", self.late(SAID))

    def test_an_older_call_that_has_its_result_is_not_taken_and_the_running_calls_late_row_is(self):
        out = self.late(call_row(CALL, "claude-fable-5-2", tid="toolu_0"), result_row("toolu_0"))
        self.assertIn("held: opus at high, read from claude-opus-5-6", out)

    def test_a_result_row_that_stands_before_its_calls_row_ends_that_call(self):
        _, env = self.record(result_row("toolu_1"), call_row(CALL, "claude-fable-5-2"))
        self.assertIn("--as <model> <effort>", self.refused("normal", env=env))

    def test_with_no_running_call_in_the_record_a_bare_normal_is_refused_whatever_older_text_says(self):
        agent = {"type": "tool_use", "id": "toolu_3", "name": "Agent", "input": {"command": CALL, "prompt": CALL}}
        for name, rows in (("the call's row is cut off", (SAID, call_row(CALL)[:-40])),
                           ("no call row", (SAID,)),
                           ("another tool's call", (row_of(agent, "claude-fable-5-2"),)),
                           ("a running call with other words", (call_row("bakehouse roles", "claude-fable-5-2"),))):
            with self.subTest(name=name):
                _, env = self.record(*rows)
                err = self.refused("normal", env=env)
                self.assertIn("holds no running `roles normal` call", err)
                self.assertIn("`bakehouse roles normal --as <model> <effort>`", err)
        self.assertFalse(self.path.exists())

    def test_normal_takes_two_ladder_words_and_makes_new_a_file_that_does_not_read(self):
        for args in (("claude-opus-5-6", "high"), ("opus", "pm"), ("pm", "high")):
            with self.subTest(args=args):
                self.assertIn("is not a", self.refused("normal", "--as", *args))
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{")
        self.roles("normal", "--as", "opus", "high")
        self.assertEqual(self.held()["base"]["model"], "opus")

    def test_set_gives_one_role_a_model_or_an_effort_and_a_field_left_out_keeps_what_it_had(self):
        self.roles("set", "reviewer", "--model", "opus")
        self.roles("set", "reviewer", "--effort", "pm-1")
        self.roles("set", "architect", "--model", "pm", "--effort", "low")
        self.assertEqual(self.held()["roles"], {"reviewer": {"model": "opus", "effort": "pm-1"},
                                                "architect": {"model": "pm", "effort": "low"}})
        self.assertIsNone(self.held()["base"])

    def test_set_clear_takes_the_roles_setting_away_and_one_that_leaves_nothing_removes_the_file(self):
        self.roles("set", "reviewer", "--model", "opus")
        self.roles("set", "architect", "--model", "opus")
        self.roles("set", "architect", "--clear")
        self.assertEqual(self.held()["roles"], {"reviewer": {"model": "opus"}})
        self.roles("set", "reviewer", "--clear")
        self.assertFalse(self.path.exists())

    def test_set_clear_takes_the_setting_of_a_role_that_has_left_every_table(self):
        self.binding({"gone": {"model": "haiku"}})
        self.roles("set", "gone", "--model", "opus")
        self.roles("set", "reviewer", "--model", "opus")
        self.binding({})
        for args in (("gone", "--model", "opus"), ("gone", "--effort", "low"), ("nobody", "--clear")):
            with self.subTest(args=args):
                self.assertIn(f"no role table holds a role '{args[0]}'", self.refused("set", *args))
        self.roles("set", "gone", "--clear")
        self.assertEqual(self.held()["roles"], {"reviewer": {"model": "opus"}})
        self.assertIn("no role table holds a role 'gone'", self.refused("set", "gone", "--clear"))

    def test_over_a_file_that_does_not_read_set_names_the_file_before_an_unknown_role(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{")
        self.assertIn(f"the held levels file {self.path} does not read (", self.refused("set", "gone", "--clear"))

    def test_set_takes_a_key_of_any_of_the_role_tables_from_the_records_worktree_too(self):
        self.binding({"change:engineer": {"effort": "low"}, "of-the-binding": {"model": "haiku"}})
        self.personal({"of-mine": {"model": "haiku"}})
        for cwd, role in ((self.repo, "change:engineer"), (self.repo, "of-mine"), (self.records, "of-the-binding")):
            self.roles("set", role, "--model", "opus", cwd=cwd)
        self.assertEqual(set(self.held()["roles"]), {"change:engineer", "of-mine", "of-the-binding"})

    def test_each_refusal_of_set_is_one_line_and_writes_nothing(self):
        self.roles("set", "reviewer", "--model", "opus")
        for args, said in ((("nobody", "--model", "opus"), "no role table holds a role 'nobody'"),
                           (("fix:reviewer", "--model", "opus"), "no role table holds a role 'fix:reviewer'"),
                           (("nobody", "--clear"), "no role table holds a role 'nobody'"),
                           (("reviewer", "--model", "claude-opus-5-6"), "--model \"claude-opus-5-6\" is neither"),
                           (("reviewer", "--model", "high"), "--model \"high\" is neither"),
                           (("reviewer", "--effort", ""), "--effort \"\" is neither"),
                           (("reviewer",), "give --model, --effort or --clear"),
                           (("reviewer", "--clear", "--effort", "low"), "--clear takes no --model or --effort")):
            with self.subTest(args=args):
                self.assertIn(said, self.refused("set", *args))
        self.path.write_text("{")
        for args in (("reviewer", "--model", "opus"), ("reviewer", "--clear")):
            with self.subTest(unread=args):
                self.assertIn(f"the held levels file {self.path} does not read", self.refused("set", *args))

    def test_a_folder_with_no_team_or_whose_records_are_not_found_refuses_the_three_moves(self):
        moves = (("normal", "--as", "opus", "high"), ("set", "reviewer", "--model", "opus"), ("follow",))
        for args in moves:
            with self.subTest(no_team=args):
                self.assertIn(f"{self.other} has no team", self.refused(*args, cwd=self.other))
        subprocess.run(["git", "-C", str(self.repo), "config", "bakehouse.records", str(self.other / "gone")],
                       check=True)
        for args in moves:
            with self.subTest(no_records=args):
                self.assertIn(str(self.other / "gone"), self.refused(*args))

    def test_follow_lets_the_base_go_and_clears_the_settings_and_a_file_that_does_not_read(self):
        self.roles("normal", "--as", "opus", "high")
        self.roles("set", "reviewer", "--model", "opus")
        for spoil in (lambda: None, lambda: self.path.write_text("{"), lambda: None):
            spoil()
            self.assertEqual(self.roles("follow"),
                             "nothing is held now: the team follows the PM's session again\n")
            self.assertFalse(self.path.exists())

    def test_follow_over_a_folder_that_holds_something_says_so_in_one_line(self):
        (self.path / "kept").mkdir(parents=True)
        for args in (("follow",), ("normal", "--as", "opus", "high")):
            with self.subTest(args=args):
                self.assertIn(f"the held levels file {self.path} was not written (", self.refused(*args))

    def test_over_what_no_move_clears_each_move_and_the_view_name_the_path_to_move_away(self):
        for name, stuck in stuck_shapes(self.path):
            with self.subTest(name=name):
                for args in (("follow",), ("normal", "--as", "opus", "high")):
                    err = self.refused(*args)
                    self.assertIn(f"the held levels file {self.path} was not written ({stuck} stands in the way: move "
                                  "it away by hand)", err)
                for said in (self.refused("set", "reviewer", "--model", "opus"), self.roles().splitlines()[0]):
                    self.assertIn(f"move {stuck} away by hand", said)
                    self.assertNotRegex(said, NAMES_A_MOVE)
                self.assertTrue(stuck.exists())
        self.path.write_text("{")
        words = "`bakehouse roles normal` makes it new, `bakehouse roles follow` clears it"
        self.assertIn(words, self.refused("set", "reviewer", "--model", "opus"))
        self.assertIn(f"so nothing is held ({words})", self.roles().splitlines()[0])

    def test_the_view_says_first_what_is_held_with_the_bases_own_time_and_the_last_dispatchs_level(self):
        self.run_hook("role:architect", **FABLE)
        self.roles("normal", "--as", "opus", "high")
        state = self.held()
        state["base"]["time"] = "2026-01-02T10:00:00+00:00"
        team_levels.write(self.records, state, self.env_held)
        self.roles("set", "reviewer", "--effort", "medium")
        out = self.roles().splitlines()
        self.assertRegex(out[0], r"^held for this project's team: opus at high, set 2026-01-02T10:00:00\+00:00; the "
                                 r"last level a dispatch of the PM's session was read at: fable at xhigh, under a "
                                 r"minute ago \(\S+\) in " + str(self.repo)
                                 + r"; set on their own: reviewer \(effort medium\)$")
        self.assertEqual(out[1], "base: opus at high; model and effort from the held base")
        self.assertIn(f"  reviewer: model opus and effort medium; agent bakehouse:reviewer; model `pm` in "
                      f"{rv.ROOT / 'runtime' / 'agent-roles.json'}; effort `medium` in {self.path}", out)

    def test_the_view_with_settings_only_says_no_base_and_keeps_todays_base_line(self):
        plain = self.roles().splitlines()[0]
        self.roles("set", "reviewer", "--model", "haiku", "--effort", "low")
        out = self.roles().splitlines()
        self.assertEqual(out[0], "held for this project's team: no base; the last level a dispatch of the PM's "
                                 "session was read at: none on this machine; set on their own: reviewer (model haiku, "
                                 "effort low)")
        self.assertEqual(out[1], plain)
        self.assertIn(f"model `haiku` and effort `low` in {self.path}", "\n".join(out))

    def test_a_flag_shows_another_base_than_the_held_one(self):
        self.roles("normal", "--as", "opus", "high")
        out = self.roles("--pm-model", "sonnet").splitlines()
        self.assertEqual(out[1], "base: sonnet at high (model from --pm-model); effort from the held base")

    def test_the_fixed_names_of_the_tables_are_listed_when_something_is_held_and_not_else(self):
        self.binding({"architect": {"model": "haiku", "effort": "max"}, "reviewer": {"effort": "low"}})
        self.assertNotIn("fixed by a table", self.roles())
        self.roles("set", "count-check", "--model", "haiku")
        lines = [x for x in self.roles().splitlines() if x.startswith("fixed by a table")]
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("fixed by a table, not worked out from the base: "), lines[0])
        for said in ("architect (model haiku, effort max)", "reviewer (effort low)"):
            self.assertIn(said, lines[0])
        self.assertNotIn("count-check", lines[0])  # a setting is not a table's fixed name

    def test_json_gains_the_one_key_held_only_when_something_is_held(self):
        plain = json.loads(self.roles("--json"))
        self.assertNotIn("held", plain)
        self.roles("set", "reviewer", "--model", "haiku")
        got = json.loads(self.roles("--json"))
        self.assertEqual(set(got), set(plain) | {"held"})
        self.assertEqual((got["held"]["file"], got["held"]["base"], got["held"]["roles"]),
                         (str(self.path), None, {"reviewer": {"model": "haiku"}}))

    def test_the_view_names_a_file_that_does_not_read_and_then_prints_as_today(self):
        plain, plain_json = self.roles(), self.roles("--json")
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{")
        first, rest = self.roles().split("\n", 1)
        self.assertTrue(first.startswith(f"the held levels file {self.path} does not read ("), first)
        self.assertEqual(rest, plain)
        self.assertEqual(self.roles("--json"), plain_json)

    def test_another_projects_held_levels_leave_the_view_as_it_is(self):
        plain = self.roles()
        team_levels.write(self.other, team_levels.normal(("haiku", "low"), NOW), self.env_held)
        self.assertEqual(self.roles(), plain)


class ViewAgainstHook(rv.View):
    """Expected (9) and (4): with levels held, a role's row is what a `role:` dispatch of it gets."""

    SETTINGS = {"architect": ("fable", "low"), "reviewer": ("haiku", None), "engineer": (None, "max"),
                "change:engineer": ("sonnet", None), "expert": ("pm-1", None), "code-review": (None, "pm+1")}

    def test_every_role_key_of_several_table_sets_with_held_levels(self):
        self.plugin_root = rv.ROOT
        env = {"BAKEHOUSE_MACHINE_DIR": str(self.machine)}
        brief = f"Review it.\nRecord folder: {self.records}/runs/2026-01-03-T7-x/\nStop line: 90,000\n"
        sets = rv.Rows.WIDE
        # (the table set, the held base, the view's flags): with no held base the view is given the dispatch's own
        for (binding, personal), base, flags in (
                (sets[0], ("opus", "medium"), ()), (sets[3], ("sonnet", "max"), ()), (sets[7], ("haiku", "low"), ()),
                (sets[8], ("opus", "high"), ()), (sets[9], None, ("--pm-model", "fable", "--pm-effort", "xhigh"))):
            self.binding(binding)
            self.personal(personal)
            state = team_levels.normal(base, NOW) if base else None
            for role, (model, effort) in self.SETTINGS.items():
                state = team_levels.set_role(state, role, model, effort, NOW)
            team_levels.write(self.records, state, env)
            rows = json.loads(self.roles("--json", *flags))["roles"]
            self.assertEqual({r["role"] for r in rows}, set(rv.Rows.SHIPPED) | set(binding) | set(personal))
            for row in rows:
                with self.subTest(binding=binding, personal=personal, base=base, role=row["role"]):
                    out = self.run_hook(f"role:{row['role']}", ti={"prompt": brief}, **FABLE)[0]
                    if out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
                        self.assertIsNone(row["agent"], out)
                        continue
                    sent = self.sent(out)
                    self.assertEqual((row["agent"], row["model"], row["effort"]),
                                     (sent["subagent_type"], sent.get("model"), sent.get("effort")))


class SessionStart(HookFixture):
    """Expected (10), and the session start's half of (8): what the PM is told is held."""

    OPUS = {"model": "claude-opus-4-8", "effort": {"level": "medium"}}
    FOLLOWS = "bakehouse: the team follows this session: "

    def setUp(self):
        super().setUp()
        self.env_held = {"BAKEHOUSE_MACHINE_DIR": str(self.machine)}

    def start(self, d):
        p = subprocess.run([sys.executable, str(RUNTIME / "session-start.py")], input=json.dumps(d),
                           capture_output=True, text=True, cwd=self.repo,
                           env={**self.env(), "CLAUDE_PROJECT_DIR": str(self.repo)})
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return p.stdout.splitlines()

    def hold(self, base=None, records=None, **roles):
        state = team_levels.normal(base, NOW) if base else None
        for role, (model, effort) in roles.items():
            state = team_levels.set_role(state, role, model, effort, LATER)
        team_levels.write(records or self.records, state, self.env_held)

    def test_a_held_base_takes_the_place_of_the_follows_line(self):
        plain = self.start(self.OPUS)
        self.assertTrue(plain[-1].startswith(self.FOLLOWS), plain)
        self.hold(("fable", "high"), reviewer=(None, "medium"))
        out = self.start(self.OPUS)
        self.assertEqual(out[:-1], plain[:-1])
        self.assertEqual(out[-1], "bakehouse: the team's levels are held at fable at high, set 2026-01-02; this "
                                  "session is opus (claude-opus-4-8), at medium, and does not move them; set on their "
                                  "own: reviewer (effort medium). `bakehouse roles normal` takes this session's level "
                                  "for the team, `bakehouse roles follow` lets the team follow the session again.")

    def test_a_held_base_is_said_when_the_input_names_no_model_too(self):
        plain = self.start({})
        self.hold(("fable", "high"))
        out = self.start({})
        self.assertEqual(out[:-1], plain)
        self.assertTrue(out[-1].startswith("bakehouse: the team's levels are held at fable at high, set 2026-01-02; "
                                           "set on their own: none. `bakehouse roles normal`"), out[-1])

    def test_with_settings_and_no_held_base_todays_line_stays_and_one_line_names_the_settings(self):
        plain = self.start(self.OPUS)
        self.hold(reviewer=("haiku", None), architect=(None, "max"))
        self.assertEqual(self.start(self.OPUS), [*plain, "bakehouse: roles held on a level of their own: reviewer "
                                                         "(model haiku), architect (effort max)."])

    def test_a_file_that_does_not_read_is_named_and_then_todays_line(self):
        plain = self.start(self.OPUS)
        path = team_levels.file_for(self.records, self.env_held)
        path.parent.mkdir(parents=True)
        path.write_text("{")
        out = self.start(self.OPUS)
        self.assertEqual((out[:-2], out[-1]), (plain[:-1], plain[-1]))
        self.assertTrue(out[-2].startswith(f"bakehouse: the held levels file {path} does not read ("), out[-2])

    def test_over_what_no_move_clears_the_session_start_names_the_path_to_move_away_and_no_command(self):
        path = team_levels.file_for(self.records, self.env_held)
        for name, stuck in stuck_shapes(path):
            with self.subTest(name=name):
                said = self.start(self.OPUS)[-2]
                self.assertIn(f"{path} does not read (", said)
                self.assertIn(f"move {stuck} away by hand", said)
                self.assertNotRegex(said, NAMES_A_MOVE)
        path.write_text("{")
        self.assertIn("(`bakehouse roles normal` makes it new, `bakehouse roles follow` clears it).",
                      self.start(self.OPUS)[-2])

    def test_another_projects_levels_and_the_role_none_leave_the_output_as_it_is(self):
        plain = self.start(self.OPUS)
        self.hold(("haiku", "low"), records=self.other)
        self.assertEqual(self.start(self.OPUS), plain)
        self.hold(("fable", "high"))
        (self.machine / "role").write_text("none\n")
        self.assertEqual([x for x in self.start(self.OPUS) if "held" in x], [])


class Words(unittest.TestCase):
    """Expected (12)."""

    def test_the_docs_and_the_skills_say_the_moves_and_that_a_held_base_stays_put(self):
        stays = "a change of the session's level does not move the team"
        said = {"docs/PROJECT-TEAM.md": ("`bakehouse roles normal [--as <model> <effort>]`", "`set <role> --clear`",
                                         "`bakehouse roles follow`", "| the held base | the role's setting |",
                                         "`team-levels/", "Named limits:", "`/model`, which the owner types", stays),
                "docs/TOOLS.md": ("| `bakehouse roles normal [--as <model> <effort>]` |",
                                  "| `bakehouse roles set <role>", "| `bakehouse roles follow` |",
                                  "| `team_levels.py` |", stays),
                "bin/bakehouse": ("bakehouse roles normal [--as", "bakehouse roles set <role>",
                                  "bakehouse roles follow"),
                "skills/pm/SKILL.md": ('"normal, as fable high"', '"the reviewer to opus medium"',
                                       '"follow me again"', "`/model`, which the owner types", stays),
                "skills/dev-team/SKILL.md": (stays,)}
        for rel, texts in said.items():
            flat = " ".join((RUNTIME.parent / rel).read_text(encoding="utf-8").split())
            for text in texts:
                with self.subTest(text=rel, said=text):
                    self.assertIn(text, flat)


if __name__ == "__main__":
    unittest.main()
