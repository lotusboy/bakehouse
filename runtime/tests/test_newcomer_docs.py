"""BK25 (backlog 6, the outside review's newcomer list): README's status agrees with docs/GETTING-STARTED.md section 10
(more than one machine or person works in records format 2, after `bakehouse setup migrate`); the newcomer pages give
commands a user can run (`bakehouse run <script>`, never a bare script name with arguments, nor runtime/<script>);
GETTING-STARTED holds one glossary of at most 20 terms. Standard library only."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGES = ("README.md", "docs/GETTING-STARTED.md", "examples/notes-app/README.md", "examples/notes-app/WALKTHROUGH.md",
         "examples/notes-app/.team/gates.json")
# a script named with arguments after it, inside backticks or quotes: a command line
COMMAND = re.compile(r"""[`"]((?:[\w./-]*/)?[\w-]+\.(?:sh|py) [^`"\n]*)[`"]""")


def norm(s):
    return " ".join(s.split())


class Newcomer(unittest.TestCase):
    def test_readme_status_agrees_with_section_10(self):
        readme = norm((ROOT / "README.md").read_text(encoding="utf-8"))
        status = readme[readme.index("Status:"):readme.index("## Docs")]
        self.assertNotIn("on one machine", status)
        self.assertIn("Two or more machines, or two or more people, work once the records are in format 2 "
                      "(`bakehouse setup migrate`)", status)
        self.assertIn("(docs/GETTING-STARTED.md#10-a-second-machine-or-a-second-developer)", status)
        guide = (ROOT / "docs" / "GETTING-STARTED.md").read_text(encoding="utf-8")
        self.assertIn("## 10. A second machine or a second developer", guide)
        self.assertIn("Move the records to format 2: ```bash bakehouse setup migrate ```", norm(guide))

    def test_the_newcomer_pages_give_runnable_commands(self):
        bare = []
        for page in PAGES:
            for m in COMMAND.finditer((ROOT / page).read_text(encoding="utf-8")):
                if not m.group(1).startswith(("bakehouse run ", "node ", "npm ")):
                    bare.append(f"{page}: {m.group(1)}")
        self.assertEqual(bare, [])

    def test_the_pattern_finds_a_bare_command(self):
        self.assertEqual([m.group(1) for m in COMMAND.finditer("run `predict-gate.sh close T1` or `runtime/x.py a`; "
                                                               "`spend.sh` is a name")],
                         ["predict-gate.sh close T1", "runtime/x.py a"])

    def test_one_glossary_of_at_most_20_terms(self):
        guide = (ROOT / "docs" / "GETTING-STARTED.md").read_text(encoding="utf-8")
        self.assertEqual(guide.count("## Words this guide uses"), 1)
        table = guide[guide.index("## Words this guide uses"):guide.index("## 1. Install the plugin")]
        rows = [x for x in table.splitlines() if x.startswith("| ") and not x.startswith("| Word ")]
        self.assertLessEqual(len(rows), 20)
        self.assertGreater(len(rows), 0)
        for other in ("README.md", "docs/PROJECT-TEAM.md", "docs/PREDICT-GATE.md", "docs/TOOLS.md"):
            with self.subTest(other=other):
                self.assertNotIn("## Words this guide uses", (ROOT / other).read_text(encoding="utf-8"))
                self.assertNotRegex((ROOT / other).read_text(encoding="utf-8"), r"(?im)^#+ .*glossary")


if __name__ == "__main__":
    unittest.main()
