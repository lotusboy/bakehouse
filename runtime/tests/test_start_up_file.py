"""BK25 (start-up files and BK5's agent id; amendment 2 (b)): `spend.sh record` removes the agent's start-up file once
its row is written, and the row holds startUp; a `--correct` row keeps the earlier row's startUp, so the medians keep
it; a first record that finds no start-up file says so in one stdout line, its row and exit code unchanged; a
`--correct` or SPEND_TS row prints no such line. Standard library only; every test builds a scratch project
(test_team_roles.Fixture) and borrows test_start_up's helpers."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_start_up as tsu  # noqa: E402
import test_team_roles as ttr  # noqa: E402

NO_FILE = "no start-up file for {}: its row has no startUp (kept by the agent-roles hook at SubagentStop)"


class StartUpFile(ttr.Fixture):
    run_hook, stop, record, rows, report = (tsu.StartUp.run_hook, tsu.StartUp.stop, tsu.StartUp.record,
                                            tsu.StartUp.rows, tsu.StartUp.report)

    def file(self, agent):
        return self.machine / "start-up" / f"{agent}.json"

    def again(self, agent, *extra, env=None):
        p = subprocess.run([str(tsu.SPEND), "record", "--agent", agent, "--label", f"job {agent}", "--tokens",
                            "95000", "--no-ops", *extra], cwd=self.repo, capture_output=True, text=True,
                           env={**self.env(), **(env or {})})
        self.assertEqual(p.returncode, 0, p.stderr)
        return p

    def test_record_removes_the_start_up_file_and_the_row_holds_it(self):
        self.stop("a1", tsu.usage(37_512), tsu.usage(90_000))
        self.assertTrue(self.file("a1").exists())
        p = self.record("a1")
        self.assertFalse(self.file("a1").exists())
        (row,) = self.rows()
        self.assertEqual(row["startUp"], 37_512)
        self.assertNotIn("no start-up file", p.stdout)

    def test_a_correct_row_keeps_the_earlier_rows_start_up_and_the_median_keeps_it(self):
        self.stop("a1", tsu.usage(37_512), tsu.usage(90_000))
        self.record("a1")
        p = self.again("a1", "--correct")
        first, second = self.rows()
        self.assertTrue(second["corrects"])
        self.assertEqual((first["startUp"], second["startUp"]), (37_512, 37_512))
        self.assertNotIn("no start-up file", p.stdout)
        self.assertEqual(json.loads(self.report("--json"))["startUp"], {"engineer": {"median": 37_512, "agents": 1}})

    def test_a_first_record_with_no_start_up_file_says_so_in_one_line(self):
        p = self.record("a2")
        self.assertEqual(p.stdout.splitlines().count(NO_FILE.format("a2")), 1, p.stdout)
        self.assertEqual(p.stdout.count("no start-up file"), 1)
        (row,) = self.rows()
        self.assertNotIn("startUp", row)
        self.assertEqual(row["tokens"], 90_000)

    def test_a_correct_or_backfilled_row_with_no_start_up_prints_no_line(self):
        self.record("a3")
        p = self.again("a3", "--correct")
        self.assertNotIn("no start-up file", p.stdout)
        self.assertNotIn("startUp", self.rows()[-1])
        p = self.again("a4", "--note", "from the old notes", env={"SPEND_TS": "2026-12-04T09:00:00+00:00"})
        self.assertNotIn("no start-up file", p.stdout)
        self.assertTrue(self.rows()[-1]["backfilled"])

    @unittest.skipIf(os.geteuid() == 0, "root removes a file from a read-only folder")
    def test_a_start_up_file_that_cannot_be_removed_is_named_and_the_row_stands(self):
        self.stop("a5", tsu.usage(37_512), tsu.usage(90_000))
        folder = self.file("a5").parent
        folder.chmod(0o500)
        try:
            p = self.record("a5")
        finally:
            folder.chmod(0o700)  # before tearDown removes the scratch tree
        self.assertIn("start-up file for a5 not removed (", p.stdout)
        self.assertEqual(self.rows()[-1]["startUp"], 37_512)


if __name__ == "__main__":
    unittest.main()
