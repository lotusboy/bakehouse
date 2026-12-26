"""BK76 step 3: runtime/pm_base.py, the adapter that reads the base (the model family and the effort of the session
that dispatches) from a hook's input and the session's transcript, and keeps the last one in the machine folder; and
the three functions moved from the agent-roles hook to runtime/team_roles.py. Standard library only."""
import ast
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
import pm_base  # noqa: E402
import team_roles  # noqa: E402

HOOK = RUNTIME / "agent-roles.py"
DEFAULT = {"id": None, "model": "opus", "effort": "high", "modelSource": "default", "effortSource": "default"}
MB = 1 << 20


def row(model="claude-fable-5-2", effort="high", **more):
    """One assistant row of the session's own chain, as a transcript holds it."""
    r = {"type": "assistant", "isSidechain": False, "message": {"role": "assistant", "model": model},
         "version": "2.1.355"}
    if effort is not None:
        r["effort"] = effort
    r.update(more)
    return r


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.machine = self.tmp / "machine"
        env = mock.patch.dict(os.environ, {"BAKEHOUSE_MACHINE_DIR": str(self.machine)})
        env.start()
        self.addCleanup(env.stop)
        self.kept = self.machine / "pm-base.json"

    def transcript(self, *rows):
        """A session file holding rows (a dict, or bytes written as they are), and its path as text."""
        p = self.tmp / "session.jsonl"
        with open(p, "wb") as f:
            for r in rows:
                f.write(r if isinstance(r, bytes) else json.dumps(r).encode() + b"\n")
        return str(p)

    def base(self, **d):
        return pm_base.read({"session_id": "s1", "cwd": "/Users/Bob/work", **d})


class NotKept(Base):
    def test_a_read_told_not_to_write_gives_the_same_base_and_leaves_no_file(self):
        # the first review's F4: the session start reads this way, so the file holds only what a dispatch read
        d = {"session_id": "s1", "cwd": "/Users/Bob/work", "model": "claude-fable-5-2", "effort": {"level": "xhigh"}}
        got = pm_base.read(d, write=False)
        self.assertFalse(self.kept.exists())
        self.assertEqual(pm_base.read(d), got)
        self.assertTrue(self.kept.exists())


class Input(Base):
    def test_model_and_effort_both_from_the_input(self):
        got = self.base(model="claude-fable-5-2", effort={"level": "xhigh"}, transcript_path=self.transcript(row()))
        self.assertEqual(got, {"id": "claude-fable-5-2", "model": "fable", "effort": "xhigh",
                               "modelSource": "input", "effortSource": "input"})

    def test_with_model_and_without_effort_the_effort_is_the_transcripts(self):
        got = self.base(model="claude-fable-5-2", transcript_path=self.transcript(row("claude-opus-5-5", "medium")))
        self.assertEqual(got, {"id": "claude-fable-5-2", "model": "fable", "effort": "medium",
                               "modelSource": "input", "effortSource": "transcript"})

    def test_without_model_and_with_effort_the_model_is_the_transcripts(self):
        got = self.base(effort={"level": "low"}, transcript_path=self.transcript(row("claude-sonnet-5-6", "max")))
        self.assertEqual(got, {"id": "claude-sonnet-5-6", "model": "sonnet", "effort": "low",
                               "modelSource": "transcript", "effortSource": "input"})

    def test_without_either_and_with_no_transcript_the_base_is_opus_at_high(self):
        self.assertEqual(self.base(), DEFAULT)
        self.assertEqual(pm_base.read({}), DEFAULT)
        self.assertEqual(pm_base.read(None), DEFAULT)

    def test_with_agent_id_or_agent_type_the_inputs_own_values_are_the_subagents_and_are_not_read(self):
        for key, value in (("agent_id", "a1b2"), ("agent_type", "bakehouse:reviewer")):
            with self.subTest(key=key):
                nested = {key: value, "model": "claude-sonnet-5-6", "effort": {"level": "low"}}
                got = self.base(transcript_path=self.transcript(row("claude-fable-5-2", "high")), **nested)
                self.assertEqual(got, {"id": "claude-fable-5-2", "model": "fable", "effort": "high",
                                       "modelSource": "transcript", "effortSource": "transcript"})
                self.assertEqual(self.base(**nested), DEFAULT)

    def test_a_model_id_with_no_ladder_word_is_not_a_model(self):
        got = self.base(model="claude-next-9", effort={"level": "medium"})
        self.assertEqual(got, {"id": None, "model": "opus", "effort": "medium",
                               "modelSource": "default", "effortSource": "input"})
        got = self.base(model="claude-next-9", transcript_path=self.transcript(row("claude-haiku-4-5", "low")))
        self.assertEqual((got["id"], got["model"], got["modelSource"]), ("claude-haiku-4-5", "haiku", "transcript"))

    def test_an_effort_that_is_not_a_level_object_is_not_an_effort(self):
        for effort in ("high", {"level": "turbo"}, {"level": None}, {}, ["high"], 3, {"level": ["high"]}):
            with self.subTest(effort=effort):
                got = self.base(model="claude-opus-5-5", effort=effort)
                self.assertEqual((got["effort"], got["effortSource"]), ("high", "default"))


class Transcript(Base):
    def read(self, *rows):
        return self.base(transcript_path=self.transcript(*rows))

    def test_the_last_row_is_the_base_not_the_most_common_one(self):
        got = self.read(*[row("claude-opus-5-5", "high")] * 5, row("claude-fable-5-2", "xhigh"))
        self.assertEqual(got, {"id": "claude-fable-5-2", "model": "fable", "effort": "xhigh",
                               "modelSource": "transcript", "effortSource": "transcript"})

    def test_a_synthetic_row_last_is_passed_over(self):
        got = self.read(row("claude-opus-5-5", "medium"), row("<synthetic>", None))
        self.assertEqual((got["id"], got["effort"]), ("claude-opus-5-5", "medium"))

    def test_a_sidechain_row_or_an_agents_row_last_is_passed_over(self):
        for more in ({"isSidechain": True}, {"agentId": "a1b2"}, {"isSidechain": True, "agentId": "a1b2"}):
            with self.subTest(more=more):
                got = self.read(row("claude-opus-5-5", "medium"), row("claude-sonnet-5-6", "low", **more))
                self.assertEqual((got["id"], got["effort"]), ("claude-opus-5-5", "medium"))

    def test_a_row_needs_both_a_model_and_a_level(self):
        for last in (row(effort=None), row(effort="turbo"), row(effort={"level": "high"}), row(model=None),
                     row(model="claude-next-9"), {**row(), "message": "text"}, {**row(), "type": "user"},
                     {"type": "assistant"}, ["assistant"], b"not json\n", b'{"type": "assistant", "eff'):
            with self.subTest(last=last):
                got = self.read(row("claude-opus-5-5", "medium"), last)
                self.assertEqual((got["id"], got["effort"]), ("claude-opus-5-5", "medium"))

    def test_a_row_larger_than_1_mb_last_is_read_whole(self):
        big = row("claude-fable-5-2", "max", message={"model": "claude-fable-5-2", "content": "x" * (MB + MB // 2)})
        got = self.read(row("claude-opus-5-5", "medium"), big)
        self.assertEqual((got["id"], got["effort"]), ("claude-fable-5-2", "max"))

    def test_a_row_larger_than_1_mb_that_is_not_the_sessions_is_read_past(self):
        big = {"type": "user", "message": {"content": "x" * (MB + MB // 2)}}
        got = self.read(row("claude-opus-5-5", "medium"), big)
        self.assertEqual((got["id"], got["effort"]), ("claude-opus-5-5", "medium"))

    def test_the_read_is_given_up_after_8_mb(self):
        filler = json.dumps({"type": "user", "message": {"content": "x" * MB}}).encode() + b"\n"
        self.assertEqual(self.read(row(), *[filler] * 9), DEFAULT)
        got = self.read(row(), *[filler] * 6)
        self.assertEqual((got["id"], got["modelSource"]), ("claude-fable-5-2", "transcript"))

    def test_the_first_row_of_a_small_file_is_read(self):
        self.assertEqual(self.read(row("claude-haiku-4-5", "low"))["model"], "haiku")

    def test_no_usable_row_a_missing_file_or_no_path_gives_the_default(self):
        self.assertEqual(self.read({"type": "user"}, row("<synthetic>", None)), DEFAULT)
        self.assertEqual(self.read(), DEFAULT)
        for path in (str(self.tmp / "none.jsonl"), str(self.tmp), None, 7, ["x"], ""):
            with self.subTest(path=path):
                self.assertEqual(self.base(transcript_path=path), DEFAULT)


class Kept(Base):
    def test_a_base_from_a_real_source_is_written_with_its_sources_time_session_and_cwd(self):
        got = self.base(model="claude-fable-5-2", transcript_path=self.transcript(row("claude-opus-5-5", "medium")))
        kept = json.loads(self.kept.read_text(encoding="utf-8"))
        self.assertEqual(sorted(kept), ["cwd", "effort", "effortSource", "id", "model", "modelSource", "session",
                                        "time"])
        self.assertEqual({k: kept[k] for k in got}, got)
        self.assertEqual((kept["session"], kept["cwd"]), ("s1", "/Users/Bob/work"))
        self.assertRegex(kept["time"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")
        self.assertEqual(pm_base.last(), kept)

    def test_one_value_from_a_real_source_is_enough_to_write(self):
        self.base(effort={"level": "low"})
        self.assertEqual(pm_base.last()["effortSource"], "input")
        self.assertEqual((pm_base.last()["model"], pm_base.last()["modelSource"]), ("opus", "default"))

    def test_the_default_is_never_written(self):
        self.assertEqual(self.base(), DEFAULT)
        self.assertFalse(self.kept.exists())
        self.assertIsNone(pm_base.last())
        self.base(model="claude-sonnet-5-6", effort={"level": "low"})
        before = self.kept.read_text(encoding="utf-8")
        self.assertEqual(self.base(session_id="s2"), DEFAULT)
        self.assertEqual(self.kept.read_text(encoding="utf-8"), before)

    def test_a_file_that_holds_no_base_reads_as_none(self):
        self.machine.mkdir()
        for text in ("", "not json", "[]", '{"model": "opus"}', '{"model": "claude-opus-5-5", "effort": "high"}',
                     '{"model": "opus", "effort": "turbo"}'):
            with self.subTest(text=text):
                self.kept.write_text(text, encoding="utf-8")
                self.assertIsNone(pm_base.last())

    def test_a_machine_folder_that_cannot_be_written_does_not_stop_the_read(self):
        self.machine.write_text("a file where the folder would be")
        got = self.base(model="claude-fable-5-2", effort={"level": "high"})
        self.assertEqual((got["model"], got["effort"]), ("fable", "high"))

    def test_the_ladders_are_not_written_again_here(self):
        tree = ast.parse((RUNTIME / "pm_base.py").read_text(encoding="utf-8"))
        words = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertEqual(words & {"haiku", "sonnet", "fable", "low", "medium", "xhigh", "max"}, set())


class Moved(unittest.TestCase):
    """binding_applies, binding_entry and table_model answer from team_roles.py, and the hook keeps the three names
    by import: one definition each."""

    def test_the_hook_holds_the_three_names_and_no_definition_of_its_own(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"BAKEHOUSE_MACHINE_DIR": tmp}):
            spec = importlib.util.spec_from_file_location("agent_roles_bk76_moved", HOOK)
            hook = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(hook)
        defined = {n.name for n in ast.parse(HOOK.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef)}
        for name in ("binding_applies", "binding_entry", "table_model"):
            with self.subTest(name=name):
                self.assertIs(getattr(hook, name), getattr(team_roles, name))
                self.assertNotIn(name, defined)

    def test_binding_applies_is_the_ruling(self):
        for e, picked, want in (({"providers": ["a"]}, True, True), ({"providers": ["a"]}, False, False),
                                ({}, False, True), ({"model": "opus"}, False, True), ({"providers": []}, False, True),
                                ({"providers": "a"}, False, False), ({"providers": 3}, False, False),
                                ({"providers": None}, False, False), ({"providers": "a"}, True, True),
                                (None, True, False), ("x", True, False), (["x"], False, False)):
            with self.subTest(e=e, picked=picked):
                self.assertIs(team_roles.binding_applies(e, picked), want)

    def test_binding_entry_reads_the_job_key_first_and_takes_an_entry_with_providers_only_when_picked(self):
        own, bare = {"providers": ["a"], "model": "sonnet"}, {"model": "haiku"}
        binding = {"roles": {"change:reviewer": own, "reviewer": bare}}
        picked = {"where": "binding roles", "key": "change:reviewer"}
        self.assertIs(team_roles.binding_entry("change:reviewer", picked, binding), own)
        for res in ({"where": "binding roles", "key": "reviewer"}, {"where": "the shipped table", "key": "reviewer"},
                    {"where": "the shipped table", "key": "change:reviewer"}):
            with self.subTest(res=res):
                self.assertIs(team_roles.binding_entry("change:reviewer", res, binding), bare)
        self.assertIs(team_roles.binding_entry("reviewer", picked, binding), bare)
        both = {"roles": {"change:reviewer": {"model": "opus"}, "reviewer": bare}}
        self.assertEqual(team_roles.binding_entry("change:reviewer", picked, both), {"model": "opus"})
        self.assertIsNone(team_roles.binding_entry("change:reviewer", {"where": "x", "key": "y"}, {"roles": {
            "change:reviewer": own, "reviewer": {"providers": ["b"]}}}))
        for b in (None, {}, {"roles": []}, {"roles": "x"}, "x", {"roles": {"architect": bare}}):
            with self.subTest(binding=b):
                self.assertIsNone(team_roles.binding_entry("change:reviewer", picked, b))

    def test_table_model_reads_each_table_in_turn_the_job_key_first_and_passes_over_a_model_that_is_not_text(self):
        personal = {"change:reviewer": {"model": "sonnet"}, "reviewer": {"model": "haiku"}}
        shipped = {"reviewer": {"model": "opus"}}
        lvls = [("personal", personal), ("shipped", shipped)]
        self.assertEqual(team_roles.table_model("change:reviewer", lvls), "sonnet")
        self.assertEqual(team_roles.table_model("reviewer", lvls), "haiku")
        self.assertEqual(team_roles.table_model("refactor:reviewer", lvls), "haiku")
        self.assertEqual(team_roles.table_model("reviewer", lvls[::-1]), "opus")
        for bad in ({"model": 3}, {"model": ""}, {"model": None}, {"model": ["opus"]}, {}, "opus", None):
            with self.subTest(bad=bad):
                first = {"change:reviewer": bad, "reviewer": bad}
                self.assertEqual(team_roles.table_model("change:reviewer", [("personal", first), *lvls[1:]]), "opus")
        self.assertEqual(team_roles.table_model("change:reviewer", [("personal", {"change:reviewer": {"model": 3},
                                                                                  "reviewer": {"model": "fable"}})]),
                         "fable")
        self.assertIsNone(team_roles.table_model("architect", lvls))
        self.assertIsNone(team_roles.table_model("reviewer", []))


if __name__ == "__main__":
    unittest.main()
