"""BK25 (bare names): the commands and agents name predict-gate.sh through `bakehouse run`, the stable way to name a
plugin script (its folder changes on every update), so a command line copied from them runs. A backtick span that
starts with `predict-gate.sh ` is a bare command line. Standard library only."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BARE = re.compile(r"`(predict-gate\.sh(?:\s[^`]*)?)`")
# shortcut: agents/engineer.md keeps these two bare spans, because test_role_prompts (a released test the owner has
# not approved changing) asserts them word for word; upgrade when the owner approves that test's change: empty this.
HELD = {("agents/engineer.md", "predict-gate.sh seal"), ("agents/engineer.md", "predict-gate.sh seal-code")}


def bare_sites():
    """(file, span, line) for each bare predict-gate.sh command span in agents/ and commands/."""
    out = []
    for f in sorted([*(ROOT / "agents").glob("*.md"), *(ROOT / "commands").glob("*.md")]):
        text = f.read_text(encoding="utf-8")
        for m in BARE.finditer(text):
            out.append((str(f.relative_to(ROOT)), " ".join(m.group(1).split()), text.count("\n", 0, m.start()) + 1))
    return out


class BareNames(unittest.TestCase):
    def test_no_bare_predict_gate_command_line_in_agents_or_commands(self):
        self.assertEqual([s for s in bare_sites() if s[:2] not in HELD], [])

    def test_the_held_spans_are_the_only_ones_left(self):
        self.assertEqual(sorted(s[:2] for s in bare_sites()), sorted(HELD))

    def test_change_md_names_it_through_bakehouse_run(self):
        text = (ROOT / "commands" / "change.md").read_text(encoding="utf-8")
        self.assertGreaterEqual(text.count("`bakehouse run predict-gate.sh "), 12)
        self.assertIn("(section 2 of `bakehouse run predict-gate.sh check`)", " ".join(text.split()))

    def test_the_pattern_finds_a_bare_span(self):
        self.assertEqual(BARE.findall("run `predict-gate.sh check --x`, not `bakehouse run predict-gate.sh check`"),
                         ["predict-gate.sh check --x"])


if __name__ == "__main__":
    unittest.main()
