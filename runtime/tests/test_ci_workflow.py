"""Backlog 7: CI runs once per commit. .github/workflows/ci.yml runs on a push to main and on a pull request; a branch
push with an open pull request ran the whole suite twice, and a release tag ran it again. Read as text (the standard
library has no YAML reader): the `on:` block's lines. Standard library only."""

import unittest
from pathlib import Path

CI = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"


def on_block():
    """{trigger: [its lines, stripped]} of the workflow's top-level `on:` block."""
    lines, block, cur = CI.read_text(encoding="utf-8").splitlines(), {}, None
    i = lines.index("on:")
    for ln in lines[i + 1:]:
        if ln and not ln.startswith(" ") and not ln.startswith("#"):
            break
        if ln.startswith("  ") and not ln.startswith("   ") and ln.strip().endswith(":"):
            cur = ln.strip()[:-1]
            block[cur] = []
        elif ln.strip() and not ln.strip().startswith("#") and cur:
            block[cur].append(ln.strip())
    return block


class CiTriggers(unittest.TestCase):
    def test_a_push_runs_on_main_only(self):
        self.assertEqual(on_block()["push"], ["branches: [main]"])

    def test_a_pull_request_runs_once(self):
        b = on_block()
        self.assertIn("pull_request", b)
        self.assertEqual(b["pull_request"], [])
        self.assertEqual(sorted(b), ["pull_request", "push"])

    def test_a_tag_push_runs_nothing_more(self):
        b = on_block()
        self.assertFalse(any("tags" in x for x in b["push"]))
        # a push filtered by branches alone does not run for a tag (GitHub: a branches filter with no tags filter)
        self.assertTrue(all(x.startswith("branches:") for x in b["push"]))
        self.assertNotIn("release", b)
        self.assertNotIn("workflow_dispatch", b)


if __name__ == "__main__":
    unittest.main()
