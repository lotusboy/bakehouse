"""0.18.9, from the second project (STATUS 8 note 1): a reviewer dispatch was refused as "not under a project's
records runs/ folder" when the hook's time ran out before it looked for the records worktree (its log: the locator
"was not run: no time was left before the deadline"). A lookup that did not happen was read as a path in no
project. Now a records lookup that timed out or was not run is the hook's own input it cannot read: the dispatch is
refused naming the locator, "Nothing in the brief is the cause", as a binding lookup that timed out already is.
The hook is loaded in this process and the locator stubbed, so the test does not depend on timing.
"""

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
NOT_RUN = ("the project locator `locator.py --owner records /p` was not run: no time was left before the deadline")
NO_ANSWER = "the project locator `locator.py --owner records /p` did not answer within 2.0 s"


class RecordsLookupNotRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["BAKEHOUSE_MACHINE_DIR"] = self.tmp.name
        sys.path.insert(0, str(RUNTIME))
        spec = importlib.util.spec_from_file_location("agent_roles_records_not_run", RUNTIME / "agent-roles.py")
        self.hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.hook)
        self.hook.bound = lambda path, named=False: {"owned": True, "runs": "records"}
        real = self.hook.team_roles.locate
        self.addCleanup(setattr, self.hook.team_roles, "locate", real)
        self.path = str(Path(self.tmp.name) / "proj.bakehouse-records" / "runs" / "r1")

    def locator_says(self, why):
        self.hook.team_roles.locate = lambda kind, at, log, **kw: (None, why)

    def test_a_records_lookup_that_was_not_run_is_unreadable_input(self):
        for why in (NOT_RUN, NO_ANSWER):
            with self.subTest(why=why):
                self.hook._RECORDS.clear()
                self.locator_says(why)
                with self.assertRaises(self.hook.Unreadable) as c:
                    self.hook.place(self.path)
                self.assertIn(why, str(c.exception))

    def test_a_path_in_no_records_worktree_still_places_nowhere(self):
        self.locator_says(None)
        self.assertIsNone(self.hook.place(self.path))


if __name__ == "__main__":
    unittest.main()
