"""BK25 amendment 1, the PM's triage of BACKLOG's older sections: (T1) agents/engineer.md's description names both
jobs it fills, the refactor and the change job's engineer; (T3) docs/GETTING-STARTED.md names the work order's
ground: line beside serves: and branch:; (T4) test_ground's projects turn off git's background maintenance; (T5)
bakehouse_ground reads a Site line "none.py" as a path, not as "none"; (T6) commands/refactor.md's reviewer brief
asks for Reach: and Layer: lines, as change.md's does; (T7) agents/reviewer.md's severity table has the P0 row the
briefs, the docs and bakehouse_ground name. T2 (README's "People and machines" below "Install") is checked by
reading. Standard library only."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bakehouse_ground  # noqa: E402
import test_ground as tg  # noqa: E402 - a module, so its tests are not collected here again


def text(rel):
    return " ".join((ROOT / rel).read_text(encoding="utf-8").split())


class Triage(unittest.TestCase):
    def test_t1_the_engineer_description_names_both_jobs(self):
        head = (ROOT / "agents" / "engineer.md").read_text(encoding="utf-8").split("\n---\n")[0]
        description = " ".join(head[head.index("description:"):head.index("\ntools:")].split())
        self.assertIn("behaviour-preserving restructure", description)
        self.assertIn("the change job's engineer (`role:change:engineer`)", description)

    def test_t3_getting_started_names_the_ground_line(self):
        guide = (ROOT / "docs" / "GETTING-STARTED.md").read_text(encoding="utf-8")
        section = guide[guide.index("## 6. Write the tracker item"):guide.index("## 7.")]
        self.assertRegex(section, r'(?m)^ground: "src/api/summarise\.js" "test/summarise\.test\.js"$')
        fields = " ".join(section[section.index("- `serves:`"):].split())
        self.assertLess(fields.index("- `serves:`"), fields.index("- `ground:`"))
        self.assertLess(fields.index("- `ground:`"), fields.index("- `branch:`"))
        for path in ("src/api/summarise.js", "test/summarise.test.js"):  # the example's ground is real
            self.assertTrue((ROOT / "examples" / "notes-app" / path).is_file(), path)

    def test_t4_the_ground_tests_turn_off_gits_background_work(self):
        g = tg.Ground("test_nothing_is_written")
        g.setUp()
        try:
            for key, want in (("maintenance.auto", "false"), ("gc.auto", "0")):
                with self.subTest(key=key):
                    got = subprocess.run(["git", "-C", str(g.repo), "config", "--get", key], capture_output=True,
                                         text=True, env=g.env).stdout.strip()
                    self.assertEqual(got, want)
        finally:
            g.tearDown()

    def test_t5_a_site_none_py_reads_as_a_path(self):
        site = bakehouse_ground.site
        self.assertIsNone(site("none.py", set()), "a path git never saw: not readable, not none")
        self.assertEqual(site("none.py", {"none.py"}), "none.py")
        self.assertEqual(site("none.py:4", {"none.py"}), "none.py")
        for none in ("none", "None.", "none (the release step)", "None**.", "none, nothing to fix", "none: n/a"):
            with self.subTest(none=none):
                self.assertEqual(site(none, set()), "")

    def test_t6_the_refactor_reviewer_brief_asks_for_reach_and_layer(self):
        for command in ("change", "refactor"):
            with self.subTest(command=command):
                t = (ROOT / "commands" / f"{command}.md").read_text(encoding="utf-8")
                block = re.search(r"^### Reviewer brief\n.*?^```text\n(.*?)^```", t, re.MULTILINE | re.DOTALL).group(1)
                brief = " ".join(block.split())
                self.assertIn('Give each finding its "Reach:", "Layer:", "Site:" and "Origin:" lines', brief)

    def test_t7_the_severity_table_has_the_p0_the_repo_names(self):
        reviewer = (ROOT / "agents" / "reviewer.md").read_text(encoding="utf-8")
        table = reviewer[reviewer.index("## 4. Severity"):reviewer.index("Judge a finding")]
        rows = re.findall(r"(?m)^\| (ANDON|P\d) \|", table)
        self.assertEqual(rows, ["ANDON", "P0", "P1", "P2", "P3"])
        self.assertEqual(bakehouse_ground.SERIOUS, ("ANDON", "P0", "P1"))
        for rel in ("commands/change.md", "commands/refactor.md"):
            with self.subTest(rel=rel):
                self.assertIn("Fix every ANDON, P0 and P1 finding before the pull request.", text(rel))


if __name__ == "__main__":
    unittest.main()
