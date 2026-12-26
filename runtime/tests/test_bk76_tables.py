"""BK76 step 5: the `effort` key and the `pm` forms in a binding roles entry and in the personal table.

Each of `model` and `effort` is read on its own, table by table, in the order of winners (the binding, the personal
table, the shipped table), a binding entry only under the ruling d20261218-a7b267. A value that is text and neither a
ladder word nor a `pm` form (an exact model id too) is ignored for its key: the next table's value applies on the
`role:` path and its fallback, and on the plain-name path the key is left as dispatched. It is named, with its file,
key and value, in a systemMessage on that dispatch and in a note of preflight check 5. No dispatch is refused for it
and preflight does not fail for it.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_team_preflight  # noqa: E402
from test_bk76_hook import FABLE, HookFixture  # noqa: E402

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
import team_roles  # noqa: E402

NOT_A_VALUE = "which is neither a ladder word nor a `pm` form (`pm`, `pm-N`, `pm+N`), so it is ignored"


class Tables(HookFixture):
    def levels(self, out):
        return self.sent(out).get("model"), self.sent(out).get("effort")


class BindingEntry(Tables):
    def test_an_effort_alone_sets_the_effort_and_leaves_the_model_to_the_next_table(self):
        self.binding({"architect": {"effort": "low"}})
        out, log = self.run_hook("role:architect", **FABLE)
        self.assertEqual(self.levels(out), ("fable", "low"))
        self.assertIn("model from runtime/agent-roles.json key 'architect' (pm); effort from binding roles key "
                      "'architect' (low)", log)

    def test_a_model_alone_pins_the_model_and_leaves_the_effort_to_the_next_table(self):
        self.binding({"architect": {"model": "sonnet"}})
        self.assertEqual(self.levels(self.run_hook("role:architect", **FABLE)[0]), ("sonnet", "xhigh"))

    def test_the_pm_forms_are_read_against_the_base_and_stop_at_a_ladders_end(self):
        self.binding({"architect": {"model": "pm-1", "effort": "pm+1"}})
        self.assertEqual(self.levels(self.run_hook("role:architect", **FABLE)[0]), ("opus", "max"))
        self.binding({"architect": {"model": "pm+2", "effort": "pm-9"}})
        self.assertEqual(self.levels(self.run_hook("role:architect", **FABLE)[0]), ("fable", "low"))

    def test_the_ruling_holds_for_effort_as_for_model(self):
        # d20261218-a7b267: an entry whose providers name no agent that runs sets nothing for the agent that does
        self.binding({"architect": {"providers": ["not-installed"], "model": "haiku", "effort": "low"}})
        self.assertEqual(self.levels(self.run_hook("role:architect", **FABLE)[0]), ("fable", "xhigh"))
        # an entry whose own provider runs sets both
        self.binding({"architect": {"providers": ["architect"], "model": "haiku", "effort": "low"}})
        out, _ = self.run_hook("role:architect", **FABLE)
        self.assertEqual((self.sent(out)["subagent_type"], *self.levels(out)), ("architect", "haiku", "low"))

    def test_a_plain_dispatch_of_a_listed_agent_takes_the_bindings_effort_under_the_same_role_key(self):
        self.binding({"architect": {"effort": "pm-2"}})
        self.assertEqual(self.levels(self.run_hook("bakehouse:architect", **FABLE)[0]), ("fable", "medium"))

    def test_a_value_that_is_no_value_is_ignored_for_its_key_and_named_and_the_dispatch_is_not_refused(self):
        self.binding({"architect": {"model": "claude-fable-5-2", "effort": "highest"}})
        out, log = self.run_hook("role:architect", **FABLE)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
        self.assertEqual(self.levels(out), ("fable", "xhigh"))  # the shipped table's `pm`, each key on its own
        for key, value in (("model", "claude-fable-5-2"), ("effort", "highest")):
            said = f"the binding {self.bpath} role 'architect' has `{key}` \"{value}\", {NOT_A_VALUE}"
            self.assertIn(said, out["systemMessage"])
            self.assertIn(said, log)
        self.assertIn("No dispatch is refused for it", out["systemMessage"])

    def test_only_the_ignored_key_is_named(self):
        self.binding({"architect": {"model": "opus", "effort": "hi"}})
        out, _ = self.run_hook("role:architect", **FABLE)
        self.assertEqual(self.levels(out), ("opus", "xhigh"))
        self.assertIn("has `effort` \"hi\"", out["systemMessage"])
        self.assertNotIn("has `model`", out["systemMessage"])

    def test_a_value_that_is_read_is_not_named_and_neither_is_one_under_the_marker(self):
        self.binding({"architect": {"model": "pm-1", "effort": "max"}})
        self.assertNotIn("ignored", self.run_hook("role:architect", **FABLE)[0].get("systemMessage", ""))
        self.binding({"architect": {"model": "best"}})
        out, _ = self.run_hook("role:architect", description="x [model-approved]", ti={"model": "haiku"}, **FABLE)
        self.assertEqual(self.levels(out), ("haiku", None))
        self.assertNotIn("ignored", out.get("systemMessage", ""))


class PersonalTable(Tables):
    def setUp(self):
        super().setUp()
        self.install("my-arch")
        self.table = self.machine / "agent-roles.json"

    def test_on_the_fallback_each_key_is_read_table_by_table(self):
        # the binding names an agent no table lists: the dispatched role's values, the personal table's first
        self.binding({"architect": "my-arch"})
        self.personal({"architect": {"effort": "pm-1"}})
        out, log = self.run_hook("role:architect", **FABLE)
        self.assertEqual((self.sent(out)["subagent_type"], *self.levels(out)), ("my-arch", "fable", "high"))
        self.assertIn("model from runtime/agent-roles.json key 'architect' (pm); effort from personal "
                      "agent-roles.json key 'architect' (pm-1)", log)

    def test_on_the_fallback_an_ignored_value_leaves_the_next_tables_and_is_named(self):
        self.binding({"architect": "my-arch"})
        self.personal({"architect": {"model": "opus-4", "effort": "low"}})
        out, _ = self.run_hook("role:architect", **FABLE)
        self.assertEqual(self.levels(out), ("fable", "low"))
        self.assertIn(f"{self.table} role 'architect' has `model` \"opus-4\", {NOT_A_VALUE}", out["systemMessage"])

    def test_on_the_role_path_the_entry_that_lists_the_agent_gives_both_keys(self):
        self.personal({"architect": {"providers": ["my-arch"], "model": "pm-1", "effort": "pm+1"}})
        out, _ = self.run_hook("role:architect", **FABLE)
        self.assertEqual((self.sent(out)["subagent_type"], *self.levels(out)), ("my-arch", "opus", "max"))

    def test_on_the_plain_path_the_personal_entry_is_the_only_table_read(self):
        # a key it lacks is left as dispatched: the shipped table's entry of the same role is not read for it
        self.personal({"architect": {"providers": ["my-arch"], "effort": "pm-2"}})
        out, _ = self.run_hook("my-arch", **FABLE)
        self.assertEqual(self.levels(out), (None, "medium"))
        out, _ = self.run_hook("my-arch", ti={"model": "haiku"}, **FABLE)
        self.assertEqual(self.levels(out), ("haiku", "medium"))

    def test_on_the_plain_path_an_ignored_value_is_left_as_dispatched_and_named(self):
        self.personal({"architect": {"providers": ["my-arch"], "model": "claude-opus-4-8", "effort": "pm"}})
        out, _ = self.run_hook("my-arch", ti={"model": "haiku"}, **FABLE)
        self.assertEqual(self.levels(out), ("haiku", "xhigh"))
        self.assertIn(f"{self.table} role 'architect' has `model` \"claude-opus-4-8\", {NOT_A_VALUE}",
                      out["systemMessage"])

    def test_a_dispatch_whose_only_values_are_ignored_passes_with_the_message_alone(self):
        self.personal({"architect": {"providers": ["my-arch"], "model": "best"}})
        out, _ = self.run_hook("my-arch", **FABLE)
        self.assertNotIn("hookSpecificOutput", out)
        self.assertIn("has `model` \"best\"", out["systemMessage"])

    def test_the_binding_wins_over_the_personal_table_key_by_key(self):
        self.personal({"architect": {"providers": ["my-arch"], "model": "haiku", "effort": "low"}})
        self.binding({"architect": {"effort": "max"}})
        self.assertEqual(self.levels(self.run_hook("role:architect", **FABLE)[0]), ("haiku", "max"))


class IgnoredValues(Tables):
    def test_every_text_that_is_no_value_is_listed_with_its_table_and_key_and_nothing_else_is(self):
        lvls = [("binding roles", {"a": {"model": "pm+1", "effort": "pm+"}, "b": "an-agent", "c": ["x"],
                                   "d": {"model": 7, "effort": None}}),
                ("personal agent-roles.json", {"a": {"model": "claude-opus-4-8", "effort": "max"},
                                               "e": {"model": "", "effort": "PM", "nested_model": "any"}})]
        self.assertEqual(team_roles.ignored_values(lvls),
                         [("binding roles", "a", "effort", "pm+"),
                          ("personal agent-roles.json", "a", "model", "claude-opus-4-8"),
                          ("personal agent-roles.json", "e", "effort", "PM")])

    def test_the_shipped_table_holds_none(self):
        self.assertEqual(team_roles.ignored_values(team_roles.levels({})[2:]), [])


class PreflightCheck5(test_team_preflight.Fixture):
    def test_each_ignored_value_is_a_note_and_not_a_failure(self):
        self.owned(roles={"engineer": {"model": "claude-opus-4-8", "effort": "pm"}, "reviewer": {"effort": "top"}})
        personal = Path(self.env["BAKEHOUSE_MACHINE_DIR"]) / "agent-roles.json"
        personal.parent.mkdir(parents=True, exist_ok=True)
        personal.write_text(json.dumps({"roles": {"architect": {"model": "pm 1"}}}))
        code, out = self.pre("change", "T1")
        for file, key, field, value in ((f"the binding {self.binding.resolve()}", "engineer", "model",
                                         "claude-opus-4-8"),
                                        (f"the binding {self.binding.resolve()}", "reviewer", "effort", "top"),
                                        (personal, "architect", "model", "pm 1")):
            self.assertIn(f"note check 5: {file} role '{key}' has `{field}` \"{value}\", {NOT_A_VALUE}", out)
        self.assertNotIn("FAIL check 5", out)
        self.assertIn("note check 5: role change:engineer -> ", out)
        self.assertEqual(out.count(NOT_A_VALUE), 3, out)

    def test_tables_with_values_only_print_no_such_note(self):
        self.owned(roles={"engineer": {"model": "pm-1", "effort": "max"}})
        self.assertNotIn("ignored", self.pre("change", "T1")[1])


if __name__ == "__main__":
    import unittest
    unittest.main()
