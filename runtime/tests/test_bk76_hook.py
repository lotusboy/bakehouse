"""BK76: the dispatch hook sets a role's model and effort from the base of the session that dispatches.

One function in the hook (role_levels_for) works both out, from the base pm_base.read gives and the entries that win,
and the model step and the nested cap both call it. Every resolved dispatch writes one LEVELS line to the log; the
user is told (a systemMessage) only of a lowered session or of a value no source gave. The shipped table holds `pm`
forms that give today's model for a base of opus at high. The two new modules load under the old Python.
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_team_roles import Fixture  # noqa: E402

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
import role_levels  # noqa: E402

OLD_PYTHON = Path("/usr/bin/python3")
FABLE = {"model": "claude-fable-5-2", "effort": {"level": "xhigh"}}


class HookFixture(Fixture):
    def setUp(self):
        super().setUp()
        self.install("architect", "reviewer", "count-check")
        self.binding({})

    def run_hook(self, st, description="x", **extra):
        """(the hook's whole output, its log's text) for one dispatch from the bound repo; extra: the tool input's
        own `model` and `effort` under ti, every other key a field of the hook input."""
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(self.repo),
             "tool_input": {"subagent_type": st, "description": description, "prompt": "Review T7.",
                            **extra.pop("ti", {})}, **extra}
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env(), check=False)
        self.assertEqual(p.stderr, "")
        log = self.machine / "logs" / "agent-roles.log"
        return json.loads(p.stdout) if p.stdout.strip() else {}, log.read_text() if log.is_file() else ""

    def sent(self, out):
        return out.get("hookSpecificOutput", {}).get("updatedInput", {})

    def transcript(self, model, effort):
        t = Path(self.tmp.name) / "session.jsonl"
        t.write_text(json.dumps({"type": "assistant", "message": {"model": model}, "effort": effort}) + "\n")
        return str(t)


class ModelAndEffort(HookFixture):
    def test_a_role_follows_the_base_up_and_the_user_is_told_nothing(self):
        out, log = self.run_hook("role:architect", **FABLE)
        self.assertEqual((self.sent(out)["model"], self.sent(out)["effort"]), ("fable", "xhigh"))
        self.assertNotIn("the session that dispatches", out.get("systemMessage", ""))
        self.assertIn("LEVELS bakehouse:architect: role architect, model fable, effort xhigh; model from "
                      "runtime/agent-roles.json key 'architect' (pm); effort from runtime/agent-roles.json key "
                      "'architect' (pm); base fable (input) at xhigh (input)", log)
        kept = json.loads((self.machine / "pm-base.json").read_text())
        self.assertEqual((kept["id"], kept["model"], kept["effort"]), ("claude-fable-5-2", "fable", "xhigh"))

    def test_a_role_follows_the_base_down_and_the_user_is_told_which_value_is_low(self):
        for model, effort, told in (("claude-sonnet-4-6", "high", "its model is below opus at high"),
                                    ("claude-opus-4-8", "medium", "its effort is below opus at high"),
                                    ("claude-haiku-4-5", "low", "its model and its effort are below opus at high")):
            with self.subTest(model=model, effort=effort):
                out, _ = self.run_hook("role:architect", model=model, effort={"level": effort})
                self.assertEqual((self.sent(out)["model"], self.sent(out)["effort"]),
                                 (role_levels.family(model), effort))
                self.assertIn("the session that dispatches is lowered: " + told, out["systemMessage"])
                self.assertIn(f"a base of {role_levels.family(model)} at {effort}.", out["systemMessage"])

    def test_a_checker_is_one_step_below_the_base_on_both_ladders(self):
        out, _ = self.run_hook("role:count-check", **FABLE)
        self.assertEqual((self.sent(out)["model"], self.sent(out)["effort"]), ("opus", "high"))

    def test_a_base_no_source_gave_is_opus_at_high_and_the_message_names_which_value(self):
        for extra, told in (({}, "no source gave the model and the effort of the session that dispatches, so the "
                                 "default was used for them"),
                            ({"model": "claude-fable-5-2"}, "no source gave the effort of the session that "
                                                            "dispatches, so the default was used for it"),
                            ({"effort": {"level": "max"}}, "no source gave the model of the session that "
                                                           "dispatches, so the default was used for it")):
            with self.subTest(extra=extra):
                out, log = self.run_hook("role:architect", **extra)
                self.assertEqual((self.sent(out)["model"], self.sent(out)["effort"]),
                                 (role_levels.family(extra.get("model", "opus")),
                                  extra.get("effort", {"level": "high"})["level"]))
                self.assertIn(told, out["systemMessage"])
                self.assertNotIn("lowered", out["systemMessage"])
                self.assertIn("(default)", log)

    def test_the_marker_keeps_a_typed_model_and_effort_and_without_it_both_are_overwritten_and_logged(self):
        typed = {"ti": {"model": "haiku", "effort": "low"}}
        # with the marker nothing is worked out from the base: it is not read, and no message speaks of it
        out, log = self.run_hook("role:architect", description="x [model-approved]", **typed)
        self.assertEqual((self.sent(out)["model"], self.sent(out)["effort"]), ("haiku", "low"))
        self.assertIn("role architect, model haiku, effort low, kept as typed ([model-approved])", log)
        self.assertNotIn("the session that dispatches", out.get("systemMessage", ""))
        out, _ = self.run_hook("role:architect", description="x [model-approved]", ti={"model": "haiku"}, **FABLE)
        self.assertEqual(self.sent(out)["model"], "haiku")
        self.assertNotIn("effort", self.sent(out))
        out, log = self.run_hook("role:architect", **typed, **FABLE)
        self.assertEqual((self.sent(out)["model"], self.sent(out)["effort"]), ("fable", "xhigh"))
        self.assertIn("model haiku -> fable; effort low -> xhigh", log)

    def test_a_plain_dispatch_of_a_listed_agent_is_resolved_too(self):
        out, _ = self.run_hook("bakehouse:architect", **FABLE)
        self.assertEqual((self.sent(out)["model"], self.sent(out)["effort"]), ("fable", "xhigh"))

    def test_a_dispatch_no_role_resolves_reads_no_base_and_passes_unchanged(self):
        out, log = self.run_hook("general-purpose", **FABLE)
        self.assertEqual(out, {})
        self.assertNotIn("LEVELS", log)
        self.assertFalse((self.machine / "pm-base.json").exists())


class NestedCap(HookFixture):
    def test_the_cap_is_resolved_against_the_sessions_base_not_the_subagents_own_model(self):
        # inside a subagent the input's model is the subagent's: the base is the session transcript's
        for base, cap in (("claude-fable-5-2", "opus"), ("claude-opus-4-8", "sonnet"), ("claude-sonnet-4-6", "haiku")):
            with self.subTest(base=base):
                out, log = self.run_hook("general-purpose", agent_type="bakehouse:reviewer", agent_id="a1",
                                         model="claude-haiku-4-5", transcript_path=self.transcript(base, "high"))
                self.assertEqual(self.sent(out)["model"], cap)
                self.assertNotIn("effort", self.sent(out))
                self.assertIn(f"nested spawn by bakehouse:reviewer: model None -> {cap}", log)

    def test_a_model_at_or_below_the_resolved_cap_is_left_and_the_marker_does_not_lift_the_cap(self):
        t = self.transcript("claude-fable-5-2", "high")
        nested = {"agent_type": "bakehouse:reviewer", "agent_id": "a1", "transcript_path": t}
        self.assertEqual(self.run_hook("general-purpose", ti={"model": "sonnet"}, **nested)[0], {})
        out, _ = self.run_hook("general-purpose", description="x [model-approved]", ti={"model": "fable"}, **nested)
        self.assertEqual(self.sent(out)["model"], "opus")

    def test_with_the_marker_under_a_lowered_base_the_cap_applies_and_the_message_names_the_base(self):
        # the first review's F2: the marker keeps the dispatch's own model and effort unread from the base; the cap of
        # a nested dispatch is resolved against the base with the marker too, and the base message prints for it
        t = self.transcript("claude-sonnet-4-6", "high")
        out, log = self.run_hook("general-purpose", description="x [model-approved]",
                                 ti={"model": "fable", "effort": "max"}, agent_type="bakehouse:reviewer",
                                 agent_id="a1", transcript_path=t)
        self.assertEqual((self.sent(out)["model"], self.sent(out)["effort"]), ("haiku", "max"))
        self.assertIn("nested spawn by bakehouse:reviewer: model fable -> haiku", log)
        self.assertEqual(out["systemMessage"],
                         "bakehouse agent-roles: the session that dispatches is lowered: its model is below opus at "
                         "high, and every role that follows the session is lowered with it (raise the session's model "
                         "or effort to raise the team). This dispatch was worked out from a base of sonnet at high.")
        # a `role:` dispatch with the marker: one log line says the base was not read for its own model and effort
        out, log = self.run_hook("role:architect", description="x [model-approved]", ti={"model": "fable"},
                                 agent_type="bakehouse:reviewer", agent_id="a1", transcript_path=t)
        self.assertEqual(self.sent(out)["model"], "haiku")
        self.assertIn("role architect, model fable, effort None, kept as typed ([model-approved]): the base was not "
                      "read for the dispatch's own model and effort", log)


class ShippedTable(unittest.TestCase):
    ROLES = json.loads((RUNTIME / "agent-roles.json").read_text())["roles"]

    def test_for_a_base_of_opus_at_high_every_role_has_the_model_it_had_and_the_named_efforts(self):
        want = {**{k: ("opus", "high") for k in ("engineer", "reviewer", "architect", "design-author",
                                                 "design-reviewer")},
                **{k: ("sonnet", "medium") for k in ("absence-check", "count-check", "blast-radius", "code-review")},
                "expert": ("fable", "high"), "tester": (None, None)}
        self.assertEqual({k: role_levels.resolve(("opus", "high"), e) for k, e in self.ROLES.items()}, want)

    def test_each_nested_cap_is_one_step_below_the_base(self):
        caps = {k: e["nested_model"] for k, e in self.ROLES.items() if "nested_model" in e}
        self.assertEqual(caps, {"reviewer": "pm-1", "design-reviewer": "pm-1"})
        self.assertEqual(role_levels.level("pm-1", "opus", role_levels.MODELS), "sonnet")


class Lowered(unittest.TestCase):
    def test_it_names_each_value_below_opus_at_high(self):
        for base, want in ((("opus", "high"), []), (("fable", "max"), []), (("sonnet", "high"), ["model"]),
                           (("opus", "medium"), ["effort"]), (("haiku", "low"), ["model", "effort"])):
            self.assertEqual(role_levels.lowered(base), want, base)


class FailOpen(HookFixture):
    def test_without_the_two_modules_the_dispatch_keeps_what_it_was_given_and_the_failure_is_logged(self):
        rt = Path(self.tmp.name) / "plugin" / "runtime"
        shutil.copytree(RUNTIME, rt, ignore=shutil.ignore_patterns("tests", "__pycache__", "role_levels.py"))
        self.hook = rt / "agent-roles.py"
        out, log = self.run_hook("role:architect", ti={"model": "haiku"}, **FABLE)
        self.assertEqual(self.sent(out)["subagent_type"], "bakehouse:architect")
        self.assertEqual(self.sent(out)["model"], "haiku")
        self.assertNotIn("effort", self.sent(out))
        self.assertIn("ERROR role levels: ModuleNotFoundError", log)

    BROKEN = (("role_levels", None, "no model and no effort was worked out for this dispatch, and no nested ceiling "
                                    "was applied"),
              ("role_levels", "def (:\n", "no nested ceiling was applied"),
              ("pm_base", "def (:\n", "a nested ceiling written as a fixed model name is still applied, and one "
                                      "written as a `pm` form is not"))

    def test_a_level_module_that_cannot_be_loaded_loses_no_output_and_the_user_is_told_which(self):
        # the first review's F3: role_levels.py missing, role_levels.py with a syntax error, pm_base.py alone broken;
        # each for a `role:` dispatch, a plain dispatch of a listed agent and a nested dispatch
        nested = {"agent_type": "bakehouse:reviewer", "agent_id": "a1",
                  "transcript_path": self.transcript("claude-fable-5-2", "high")}
        for n, (name, text, told) in enumerate(self.BROKEN):
            with self.subTest(name=name, text=text):
                rt = Path(self.tmp.name) / f"plugin{n}" / "runtime"
                shutil.copytree(RUNTIME, rt, ignore=shutil.ignore_patterns("tests", "__pycache__"))
                (rt / f"{name}.py").write_text(text) if text else (rt / f"{name}.py").unlink()
                self.hook = rt / "agent-roles.py"
                said = f"bakehouse agent-roles: the plugin's own module runtime/{name}.py could not be loaded, so "
                self.personal({})

                def check(out, log):
                    self.assertIn(said, out["systemMessage"])
                    self.assertIn(told, out["systemMessage"])
                    self.assertIn("ERROR role levels: ", log)
                    self.assertIn(f"(import {name})", log)

                out, log = self.run_hook("role:architect", ti={"model": "haiku"}, **FABLE)
                check(out, log)
                self.assertEqual(self.sent(out)["subagent_type"], "bakehouse:architect")
                self.assertEqual((self.sent(out)["model"], self.sent(out).get("effort")), ("haiku", None))
                out, log = self.run_hook("bakehouse:architect", ti={"model": "haiku"}, **FABLE)
                check(out, log)
                self.assertEqual(self.sent(out), {})  # nothing rewritten: the dispatch passes as it was sent
                # nested: the `role:` name is still rewritten, and the shipped ceiling (`pm-1`) cannot be applied
                out, log = self.run_hook("role:count-check", ti={"model": "fable"}, **nested)
                check(out, log)
                self.assertEqual(self.sent(out)["subagent_type"], "bakehouse:count-check")
                self.assertEqual((self.sent(out)["model"], self.sent(out).get("effort")), ("fable", None))
                # a refusal of that dispatch is kept
                out, _ = self.run_hook("role:nosuchrole", **nested)
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                # a ceiling written as a fixed name needs role_levels' ladder only: applied when pm_base alone is broken
                self.personal({"reviewer": {"providers": ["bakehouse:reviewer"], "nested_model": "sonnet"}})
                out, log = self.run_hook("general-purpose", ti={"model": "fable"}, **nested)
                check(out, log)
                self.assertEqual(self.sent(out).get("model"), "sonnet" if name == "pm_base" else None)
                # the re-check's G2: the closing sentence is true for each module, with a ceiling applied too
                self.assertIn(("The dispatch passed with the effort it was given, and with the model it was given "
                               "unless such a ceiling lowered it." if name == "pm_base" else
                               "The dispatch passed with the model and effort it was given.") + " The reason is in",
                              out["systemMessage"])

    def test_on_a_sound_install_no_message_speaks_of_a_module(self):
        out, log = self.run_hook("role:architect", **FABLE)
        self.assertNotIn("could not be loaded", json.dumps(out) + log)


@unittest.skipUnless(OLD_PYTHON.is_file(), "needs /usr/bin/python3")
class OldPython(unittest.TestCase):
    """The hooks run bare `python3`, which may be 3.9: the two modules BK76 adds to what they import load there, as
    test_setup.OldPython checks for its own list."""

    def test_the_two_new_modules_load(self):
        code = ("import importlib.util, sys; sys.path.insert(0, sys.argv[1]); "
                "s = importlib.util.spec_from_file_location('m', sys.argv[2]); "
                "m = sys.modules['m'] = importlib.util.module_from_spec(s); s.loader.exec_module(m)")
        for name in ("role_levels.py", "pm_base.py"):
            with self.subTest(name=name):
                p = subprocess.run([str(OLD_PYTHON), "-c", code, str(RUNTIME), str(RUNTIME / name)],
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
