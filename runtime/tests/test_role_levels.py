"""BK76 step 2: runtime/role_levels.py, the two ladders and the pure function that gives a role's model and effort
from a base; and `is_above` of the agent-roles hook, which reads the same model ladder. Standard library only."""
import ast
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
import role_levels  # noqa: E402

HOOK = RUNTIME / "agent-roles.py"
BASES = (("fable", "high"), ("opus", "high"), ("sonnet", "medium"), ("haiku", "low"))
# design-notes.md, "The table the owner saw": the entry of each row, then what it gives for each base of BASES
TABLE = (
    ("engineer, reviewer, architect, design-author, design-reviewer", {"model": "pm", "effort": "pm"},
     (("fable", "high"), ("opus", "high"), ("sonnet", "medium"), ("haiku", "low"))),
    ("absence-check, count-check, blast-radius, code-review", {"model": "pm-1", "effort": "pm-1"},
     (("opus", "medium"), ("sonnet", "medium"), ("haiku", "low"), ("haiku", "low"))),
    ("expert", {"model": "pm+1", "effort": "pm"},
     (("fable", "high"), ("fable", "high"), ("opus", "medium"), ("sonnet", "low"))),
)
NESTED = ("opus", "sonnet", "haiku", "haiku")  # the cap `pm-1` for each base of BASES; a cap has no effort


class Ladders(unittest.TestCase):
    def test_the_two_ladders_in_order(self):
        self.assertEqual(role_levels.MODELS, ("haiku", "sonnet", "opus", "fable"))
        self.assertEqual(role_levels.EFFORTS, ("low", "medium", "high", "xhigh", "max"))

    def test_the_module_reads_no_file_and_no_hook_field(self):
        tree = ast.parse((RUNTIME / "role_levels.py").read_text(encoding="utf-8"))
        imports = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        self.assertEqual(imports, ["re"])
        self.assertEqual([n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)], [])
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        self.assertEqual(names & {"open", "input", "exec", "eval", "__import__"}, set())


class Family(unittest.TestCase):
    def test_an_exact_id_gives_the_ladder_word_it_holds(self):
        for text, want in (("claude-fable-5-2", "fable"), ("claude-opus-5-5", "opus"), ("claude-sonnet-5-6", "sonnet"),
                           ("claude-haiku-4-5", "haiku"), ("claude-opus-5-5[1m]", "opus"), ("opus", "opus")):
            with self.subTest(text=text):
                self.assertEqual(role_levels.family(text), want)

    def test_a_text_with_no_ladder_word_gives_none(self):
        for text in ("<synthetic>", "", "claude-5", "inherit", "pm", None, 7, ["opus"], {"opus": 1}):
            with self.subTest(text=text):
                self.assertIsNone(role_levels.family(text))


class Values(unittest.TestCase):
    def test_a_ladder_word_and_each_pm_form_is_a_value(self):
        for ladder in (role_levels.MODELS, role_levels.EFFORTS):
            for text in (*ladder, "pm", "pm-1", "pm+1", "pm-0", "pm+0", "pm-12", "pm+12"):
                with self.subTest(ladder=ladder, text=text):
                    self.assertTrue(role_levels.is_value(text, ladder))

    def test_anything_else_is_not_a_value(self):
        bad = ("claude-fable-5-2", "claude-opus-5-5", "inherit", "", " pm", "pm ", "PM", "Opus", "pm - 1", "pm+",
               "pm-", "pm1", "pm-1.5", "pm--1", "pm+-1", "pm-x", "pm\n", "opus\n", "opusplan", "best", None, 2, True,
               ["pm"], {"pm": 1})
        for ladder in (role_levels.MODELS, role_levels.EFFORTS):
            for text in bad:
                with self.subTest(ladder=ladder, text=text):
                    self.assertFalse(role_levels.is_value(text, ladder))
                    self.assertIsNone(role_levels.level(text, ladder[0], ladder))

    def test_a_word_of_the_other_ladder_is_not_a_value(self):
        self.assertFalse(role_levels.is_value("high", role_levels.MODELS))
        self.assertFalse(role_levels.is_value("opus", role_levels.EFFORTS))
        self.assertEqual(role_levels.resolve(("opus", "high"), {"model": "high", "effort": "opus"}), (None, None))


class Level(unittest.TestCase):
    def test_every_pm_form_at_both_ends_of_both_ladders(self):
        for ladder in (role_levels.MODELS, role_levels.EFFORTS):
            low, high = ladder[0], ladder[-1]
            cases = ((low, "pm", low), (low, "pm-0", low), (low, "pm+0", low), (low, "pm-1", low),
                     (low, "pm-99", low), (low, "pm+1", ladder[1]), (low, f"pm+{len(ladder) - 1}", high),
                     (low, "pm+99", high),
                     (high, "pm", high), (high, "pm-0", high), (high, "pm+0", high), (high, "pm+1", high),
                     (high, "pm+99", high), (high, "pm-1", ladder[-2]), (high, f"pm-{len(ladder) - 1}", low),
                     (high, "pm-99", low))
            for base, value, want in cases:
                with self.subTest(base=base, value=value):
                    self.assertEqual(role_levels.level(value, base, ladder), want)

    def test_each_step_from_each_rung(self):
        for ladder in (role_levels.MODELS, role_levels.EFFORTS):
            for i, base in enumerate(ladder):
                for n in range(len(ladder) + 2):
                    with self.subTest(base=base, n=n):
                        self.assertEqual(role_levels.level(f"pm+{n}", base, ladder),
                                         ladder[min(i + n, len(ladder) - 1)])
                        self.assertEqual(role_levels.level(f"pm-{n}", base, ladder), ladder[max(i - n, 0)])

    def test_a_ladder_word_is_itself_for_every_base(self):
        for ladder in (role_levels.MODELS, role_levels.EFFORTS):
            for base in ladder:
                for word in ladder:
                    self.assertEqual(role_levels.level(word, base, ladder), word)

    def test_a_base_that_is_not_on_the_ladder_is_an_error_not_a_guess(self):
        for base in ("claude-opus-5-5", "", None, "high"):
            for value in ("pm", "opus", "claude-opus-5-5"):
                with self.subTest(base=base, value=value):
                    with self.assertRaises(ValueError):
                        role_levels.level(value, base, role_levels.MODELS)
        with self.assertRaises(ValueError):
            role_levels.resolve(("opus", "opus"), {"model": "pm", "effort": "pm"})


class Resolve(unittest.TestCase):
    def test_the_table_the_owner_saw_cell_by_cell(self):
        for row, entry, cells in TABLE:
            for base, want in zip(BASES, cells):
                with self.subTest(row=row, base=base):
                    self.assertEqual(role_levels.resolve(base, entry), want)

    def test_the_nested_cap_for_each_base(self):
        for (model, _), want in zip(BASES, NESTED):
            with self.subTest(base=model):
                self.assertEqual(role_levels.level("pm-1", model, role_levels.MODELS), want)

    def test_a_fixed_name_does_not_follow_the_base(self):
        for base in BASES:
            self.assertEqual(role_levels.resolve(base, {"model": "sonnet", "effort": "max"}), ("sonnet", "max"))

    def test_each_field_is_read_on_its_own(self):
        base = ("opus", "high")
        self.assertEqual(role_levels.resolve(base, {"model": "pm-1"}), ("sonnet", None))
        self.assertEqual(role_levels.resolve(base, {"effort": "pm+1"}), (None, "xhigh"))
        self.assertEqual(role_levels.resolve(base, {"model": "claude-opus-5-5", "effort": "pm"}), (None, "high"))
        self.assertEqual(role_levels.resolve(base, {"model": "pm", "effort": 3}), ("opus", None))
        self.assertEqual(role_levels.resolve(base, {"providers": ["x"], "prompt_append": "pm"}), (None, None))

    def test_an_entry_that_is_not_a_table_entry_gives_nothing(self):
        for entry in (None, {}, "pm", ["pm"], 3):
            with self.subTest(entry=entry):
                self.assertEqual(role_levels.resolve(("opus", "high"), entry), (None, None))


class IsAbove(unittest.TestCase):
    """`is_above` of the hook: the same answers as before BK76 for every fixed name, read from the module's ladder."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        spec = importlib.util.spec_from_file_location("agent_roles_bk76", HOOK)
        cls.hook = importlib.util.module_from_spec(spec)
        with mock.patch.dict(os.environ, {"BAKEHOUSE_MACHINE_DIR": cls.tmp.name}):
            spec.loader.exec_module(cls.hook)

    def test_every_pair_of_fixed_names_answers_as_before(self):
        order = {"haiku": 0, "sonnet": 1, "opus": 2, "fable": 3}  # the ladder `is_above` held before BK76
        for ceiling in order:
            for model in order:
                with self.subTest(model=model, ceiling=ceiling):
                    self.assertIs(self.hook.is_above(model, ceiling), order[model] > order[ceiling])

    def test_no_model_reads_as_above_any_ceiling(self):
        for ceiling in role_levels.MODELS:
            for model in (None, ""):
                with self.subTest(model=model, ceiling=ceiling):
                    self.assertIs(self.hook.is_above(model, ceiling), True)

    def test_a_model_with_no_ladder_word_reads_as_above(self):
        self.assertIs(self.hook.is_above("inherit", "sonnet"), True)

    def test_a_ceiling_with_no_ladder_word_gives_false(self):
        for ceiling in ("pm-1", "pm", "best", ""):
            for model in (None, "fable", "haiku"):
                with self.subTest(model=model, ceiling=ceiling):
                    self.assertIs(self.hook.is_above(model, ceiling), False)

    def test_an_exact_id_reads_as_its_ladder_word(self):
        self.assertIs(self.hook.is_above("claude-fable-5-2", "sonnet"), True)
        self.assertIs(self.hook.is_above("claude-haiku-4-5", "claude-sonnet-5-6"), False)

    def test_it_reads_the_modules_ladder(self):
        """Poka-yoke: a second ladder written in the hook would not follow this one."""
        with mock.patch.object(role_levels, "MODELS", ("fable", "opus", "sonnet", "haiku")):
            self.assertIs(self.hook.is_above("haiku", "fable"), True)
            self.assertIs(self.hook.is_above("fable", "haiku"), False)
        self.assertNotIn('"haiku": 0', HOOK.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
