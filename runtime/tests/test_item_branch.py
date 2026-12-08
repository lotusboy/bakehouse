"""BK23 (the architect's option B): locator.item_branch is the one reader of a tracker item's `branch:` line; it
returns the branch the item whose `id:` is the work order names, or None. Seal and seal-code (BK18) and the stop
hook's gate-path reader (BK19) read the line only through it. Standard library only."""
import sys
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RUNTIME))
import locator  # noqa: E402

TRACKER = """## W-1: the first item

id: W-1
need: something
branch: fix/W-1-x

## W-2: the second item

id: W-2
branch: fix/W-2-y

## W-3: no branch yet

id: W-3
need: later
"""


class ItemBranch(unittest.TestCase):
    def test_the_items_branch_line_is_read(self):
        self.assertEqual(locator.item_branch(TRACKER, "W-1"), "fix/W-1-x")

    def test_an_item_with_no_branch_line_gives_none(self):
        self.assertIsNone(locator.item_branch(TRACKER, "W-3"))
        self.assertIsNone(locator.item_branch(TRACKER, "W-9"))

    def test_another_items_branch_line_is_not_taken(self):
        self.assertEqual(locator.item_branch(TRACKER, "W-2"), "fix/W-2-y")
        self.assertIsNone(locator.item_branch(TRACKER.replace("branch: fix/W-1-x\n", ""), "W-1"))

    def test_only_the_one_reader_parses_a_branch_line(self):
        """Poka-yoke: no runtime module but locator.py holds a pattern for a `branch:` line, and the two callers
        read it through locator.work_order_branch; a second parser fails here."""
        others = sorted(p.name for p in RUNTIME.glob("*.py") if p.name != "locator.py"
                        and "branch:\\s" in p.read_text(encoding="utf-8"))
        self.assertEqual(others, [])
        self.assertIn("branch:\\s", (RUNTIME / "locator.py").read_text(encoding="utf-8"))
        for name in ("predict-gate.py", "agent-roles.py"):
            self.assertIn("locator.work_order_branch(", (RUNTIME / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
