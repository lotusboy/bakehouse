"""BK76 step 6: `bakehouse roles`, the read-only view of each role's model and effort for a base.

The view prints what the owners of each fact give: the base from pm_base.last (the last base a dispatch read), a
role's entries from team_roles.role_chain, and their model and effort from role_levels.read_chain, the function the
dispatch hook reads a chain through. So a role's row and a `role:` dispatch of that role give the same answer. It
writes nothing.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bk76_hook import FABLE, HookFixture  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "runtime"))
import role_levels  # noqa: E402

NOT_A_VALUE = "which is neither a ladder word nor a `pm` form (`pm`, `pm-N`, `pm+N`), so it is ignored"


class View(HookFixture):
    def setUp(self):
        super().setUp()
        self.install("my-arch")

    def roles(self, *args, env=None, code=0, cwd=None):
        p = subprocess.run([sys.executable, str(ROOT / "bin" / "bakehouse"), "roles", *args], capture_output=True,
                           text=True, cwd=cwd or self.repo, env={**self.env(), **(env or {})}, check=False)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout if code == 0 else p.stderr

    def row(self, role, *args):
        return next(r for r in json.loads(self.roles("--json", *args))["roles"] if r["role"] == role)

    def files(self):
        return {str(f.relative_to(self.tmp.name)): f.read_bytes() for f in Path(self.tmp.name).rglob("*")
                if f.is_file()}


class Base(View):
    def test_with_no_last_base_it_is_opus_at_high_said_as_the_default_and_every_role_has_todays_model(self):
        out = self.roles()
        self.assertIn("base: opus at high; model and effort: the default, because no dispatch has been read on this "
                      f"machine (no {self.machine / 'pm-base.json'})", out)
        self.assertNotIn("lowered", out)
        shipped = ROOT / "runtime" / "agent-roles.json"
        self.assertIn(f"  architect: model opus and effort high; agent bakehouse:architect; model `pm` and effort "
                      f"`pm` in {shipped}", out)
        self.assertIn("  count-check: model sonnet and effort medium; agent bakehouse:count-check; model `pm-1` and "
                      "effort `pm-1` in", out)
        # the launcher's own plugin's agents count as installed, as a hook's own plugin's do
        self.assertIn("  expert: model fable and effort high; agent bakehouse:human-expert; model `pm+1` and effort "
                      "`pm` in", out)

    def test_a_last_base_file_that_is_there_and_cannot_be_read_is_said_as_that_and_not_as_absent(self):
        # the re-check's G3: torn, off the ladders, a list, an effort that is a number; the default and exit 0 stay
        self.machine.mkdir(exist_ok=True)
        file = self.machine / "pm-base.json"
        for text in ('{"model": "fa', '{"model": "other", "effort": "high"}', "[]", '{"model": "opus", "effort": 3}'):
            with self.subTest(text=text):
                file.write_text(text)
                out = self.roles()
                self.assertIn(f"base: opus at high; model and effort: the default, because {file} is there and "
                              "cannot be read as a base (the next dispatch writes it again)", out)
                self.assertNotIn(f"(no {file})", out)
                self.assertIn("  architect: model opus and effort high;", out)

    def test_a_role_no_installed_agent_fills_is_said_as_refused(self):
        self.personal({"mine": {"providers": ["not-installed"], "model": "pm"}})
        self.assertIn("  mine: no installed agent fills it here, so a `role:` dispatch of it is refused",
                      self.roles())

    def test_the_last_base_a_dispatch_read_is_the_default_base_with_its_age_cwd_and_sources(self):
        self.run_hook("role:architect", **FABLE)
        out = self.roles()
        self.assertRegex(out.splitlines()[0],
                         r"^base: fable at xhigh; model and effort from \S+/pm-base\.json, the last base a dispatch "
                         r"read: under a minute ago \(\S+\) in " + str(self.repo)
                         + r"; model from input, effort from input \(claude-fable-5-2\)$")
        self.assertIn("  architect: model fable and effort xhigh;", out)
        self.assertIn("  count-check: model opus and effort high;", out)

    def test_a_flag_gives_its_value_and_the_other_stays_the_last_bases(self):
        self.run_hook("role:architect", **FABLE)
        out = self.roles("--pm-model", "sonnet")
        self.assertIn("base: sonnet at xhigh (model from --pm-model); effort from ", out)
        self.assertIn("this base is lowered: its model is below opus at high, and every role that follows the base "
                      "is lowered with it", out)
        self.assertIn("  count-check: model haiku and effort high;", out)
        out = self.roles("--pm-model", "haiku", "--pm-effort", "low")
        self.assertEqual(out.splitlines()[0], "base: haiku at low (model from --pm-model and effort from --pm-effort)")
        self.assertIn("this base is lowered: its model and its effort are below opus at high", out)

    def test_a_base_off_its_ladder_is_refused_before_the_formula_reads_it(self):
        for args in (("--pm-model", "claude-fable-5-2"), ("--pm-effort", "highest"), ("--pm-model", "pm")):
            with self.subTest(args=args):
                err = self.roles(*args, code=2)
                self.assertIn("invalid choice", err)
                self.assertNotIn("Traceback", err)

    def test_one_line_when_either_variable_is_set_and_none_when_neither_is(self):
        self.assertNotIn("set in this shell", self.roles())
        out = self.roles(env={"CLAUDE_CODE_EFFORT_LEVEL": "low"})
        self.assertEqual([x for x in out.splitlines() if "CLAUDE_CODE_" in x],
                         ["set in this shell: CLAUDE_CODE_EFFORT_LEVEL=low: Claude Code uses it over the effort a "
                          "dispatch sets, so no agent gets the effort printed here"])
        out = self.roles(env={"CLAUDE_CODE_EFFORT_LEVEL": "low", "CLAUDE_CODE_SUBAGENT_MODEL": "haiku"})
        self.assertEqual(len([x for x in out.splitlines() if "CLAUDE_CODE_" in x]), 1)
        self.assertIn("CLAUDE_CODE_SUBAGENT_MODEL=haiku: ", out)
        self.assertEqual(json.loads(self.roles("--json", env={"CLAUDE_CODE_SUBAGENT_MODEL": "haiku"}))["env"],
                         {"CLAUDE_CODE_SUBAGENT_MODEL": "haiku"})


class Rows(View):
    TABLES = (({}, {}),
              ({"architect": {"effort": "low"}}, {}),
              ({"architect": {"model": "sonnet"}}, {"architect": {"providers": ["my-arch"], "effort": "pm+1"}}),
              ({"architect": {"providers": ["not-installed"], "model": "haiku", "effort": "low"}}, {}),
              ({"architect": "my-arch"}, {"architect": {"model": "opus-4", "effort": "pm-1"}}),
              ({}, {"architect": {"providers": ["my-arch"], "effort": "pm-2"}}),
              ({"architect": {"model": "claude-fable-5-2", "effort": "highest"}}, {}))

    # the first review's F5: sets that reach the other roles, a job-qualified key and the fallback agent
    WIDE = TABLES + (
        ({"change:engineer": {"model": "sonnet"}, "code-review": {"effort": "max"}, "reviewer": {"effort": "low"},
          "expert": {"model": "pm"}}, {}),
        ({"count-check": "my-arch", "engineer": {"providers": ["my-arch"], "model": "haiku"}},
         {"change:engineer": {"effort": "pm-1"}, "code-review": {"model": "haiku"},
          "design-reviewer": {"providers": ["not-installed"], "effort": "low"}}),
        ({}, {"change:engineer": {"providers": ["my-arch"], "model": "pm-2", "effort": "low"},
              "absence-check": {"model": "fable-ish", "effort": "pm+1"}, "blast-radius": "my-arch"}))
    SHIPPED = json.loads((ROOT / "runtime" / "agent-roles.json").read_text())["roles"]

    def compare(self, cwd):
        """Every row of the view from cwd against a real `role:` dispatch of that role from cwd: the agent, the model
        and the effort; a dispatch the hook refuses against a row with no agent. Gives the rows by role. The view is
        given the dispatch's base by its flags, and the brief the record folder line a reviewer's dispatch needs."""
        rows = {r["role"]: r for r in json.loads(self.roles("--json", "--pm-model", "fable", "--pm-effort", "xhigh",
                                                            cwd=cwd))["roles"]}
        brief = f"Review it.\nRecord folder: {self.records}/runs/2026-01-03-T7-x/\nStop line: 90,000\n"
        for role, row in rows.items():
            with self.subTest(role=role):
                out = self.run_hook(f"role:{role}", cwd=str(cwd), ti={"prompt": brief}, **FABLE)[0]
                if out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
                    self.assertIsNone(row["agent"], out)
                    continue
                sent = self.sent(out)
                self.assertEqual((row["agent"], row["model"], row["effort"]),
                                 (sent["subagent_type"], sent.get("model"), sent.get("effort")))
        return rows

    def test_a_roles_row_is_what_a_role_dispatch_of_it_gets(self):
        # the view builds its chain beside the hook's (team_roles.role_chain): the two are held to one answer here,
        # for every role key the tables hold, from the bound repository and from a folder with no binding
        self.plugin_root = ROOT  # the hook's own plugin's agents count as installed, as the launcher's do in the view
        unbound = []
        for binding, personal in self.WIDE:
            with self.subTest(binding=binding, personal=personal):
                self.binding(binding)
                self.personal(personal)
                rows = self.compare(self.repo)
                self.assertEqual(set(rows), set(self.SHIPPED) | set(binding) | set(personal))
                # every shipped role with a provider is filled, and code-review by the fallback agent
                self.assertEqual({k for k, r in rows.items() if not r["agent"]}, {"tester"})
                self.assertTrue(rows["code-review"]["fallback"])
            if personal not in unbound:  # no binding is read there: once for each personal table
                unbound.append(personal)
                with self.subTest(unbound=personal):
                    rows = self.compare(self.other)
                    self.assertEqual(set(rows), set(self.SHIPPED) | set(personal))
        self.assertEqual(sum("change:engineer" in b or "change:engineer" in p for b, p in self.WIDE), 3)

    def test_each_value_names_the_file_it_came_from(self):
        self.binding({"architect": {"effort": "low"}})
        row = self.row("architect")
        self.assertEqual(row["from"], {
            "model": {"file": str(ROOT / "runtime" / "agent-roles.json"), "key": "architect", "value": "pm"},
            "effort": {"file": f"the binding {self.bpath}", "key": "architect", "value": "low"}})
        self.assertIn(f"  architect: model opus and effort low; agent bakehouse:architect; model `pm` in "
                      f"{ROOT / 'runtime' / 'agent-roles.json'}; effort `low` in the binding {self.bpath}",
                      self.roles("--pm-model", "opus", "--pm-effort", "high"))

    def test_a_key_no_entry_gives_is_said_as_left_as_dispatched(self):
        self.install("my-other")
        self.personal({"architect": {"providers": ["my-arch"], "effort": "pm"}, "mine": {"providers": ["my-other"]},
                       "second": {"providers": ["my-arch"], "model": "haiku"}})
        out = self.roles().splitlines()
        table = self.machine / "agent-roles.json"
        self.assertIn("  architect: no model (left as dispatched) and effort high; agent my-arch; effort `pm` in "
                      f"{table}", out)
        self.assertIn("  mine: no model (left as dispatched) and no effort (left as dispatched); agent my-other; no "
                      "entry sets either", out)
        # as at a dispatch, the agent's values are those of the first entry that lists it: the key is named
        self.assertIn("  second: no model (left as dispatched) and effort high; agent my-arch; effort `pm` in "
                      f"{table} (key 'architect', the first entry that lists my-arch)", out)

    def test_each_ignored_value_is_named_as_preflight_names_it(self):
        self.binding({"architect": {"model": "claude-fable-5-2"}, "reviewer": {"effort": "top"}})
        out = self.roles()
        for key, field, value in (("architect", "model", "claude-fable-5-2"), ("reviewer", "effort", "top")):
            self.assertIn(f"ignored: the binding {self.bpath} role '{key}' has `{field}` \"{value}\", {NOT_A_VALUE} "
                          "at a dispatch", out)
        self.assertEqual(json.loads(self.roles("--json"))["ignored"],
                         [{"file": f"the binding {self.bpath}", "key": "architect", "field": "model",
                           "value": "claude-fable-5-2"},
                          {"file": f"the binding {self.bpath}", "key": "reviewer", "field": "effort", "value": "top"}])

    def test_a_table_that_cannot_be_used_is_named_and_no_row_is_printed(self):
        self.machine.mkdir(exist_ok=True)
        (self.machine / "agent-roles.json").write_text('{"roles": ')
        err = self.roles(code=1)
        self.assertIn(f"bakehouse roles: the role table {self.machine / 'agent-roles.json'} cannot be read", err)


class WritesNothing(View):
    def test_no_file_is_made_or_changed_with_or_without_a_last_base(self):
        for first in (False, True):
            with self.subTest(after_a_dispatch=first):
                if first:
                    self.run_hook("role:architect", **FABLE)
                before = self.files()
                self.roles()
                self.roles("--json", "--pm-model", "sonnet", "--pm-effort", "low")
                self.assertEqual(self.files(), before)


class ReadChain(View):
    def test_the_first_value_wins_key_by_key_and_a_text_that_is_no_value_is_listed(self):
        chain = [("a", "k", {"model": "opus-4", "effort": "pm+1"}), ("b", "k", {"model": "pm-1", "effort": "low"}),
                 ("c", "k", {"model": "bad-but-after-the-winner", "effort": 3})]
        self.assertEqual(role_levels.read_chain(("fable", "high"), chain),
                         {"model": "opus", "effort": "xhigh",
                          "from": {"model": ("b", "k", "pm-1"), "effort": ("a", "k", "pm+1")},
                          "ignored": [("a", "k", "model", "opus-4")]})
        self.assertEqual(role_levels.read_chain(("opus", "high"), []),
                         {"model": None, "effort": None, "from": {}, "ignored": []})


class Launcher(View):
    def test_the_command_is_listed_and_the_module_run_directly_names_it(self):
        p = subprocess.run([sys.executable, str(ROOT / "bin" / "bakehouse"), "nope"], capture_output=True, text=True,
                           env=self.env(), check=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn("|roles|", p.stderr)
        p = subprocess.run([sys.executable, str(ROOT / "runtime" / "bakehouse_roles.py")], capture_output=True,
                           text=True, env=self.env(), check=False)
        self.assertEqual((p.returncode, p.stdout), (2, ""))
        self.assertIn("bakehouse_roles.py is the `bakehouse roles` command", p.stderr)
        self.assertIn("  bakehouse roles [--pm-model M] [--pm-effort E] [--json]",
                      (ROOT / "bin" / "bakehouse").read_text())


if __name__ == "__main__":
    import unittest
    unittest.main()
