"""BK93: `decision.sh ask` stops a question whose yes could not raise the wave: --approves given more than once,
and --waves with an approving option that says raise. One test per row of the work order's case table, in its order
(the first row that fits decides), then what no row holds. Standard library only.
python3 -m unittest runtime/tests/test_bk93_ask_approves.py
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import decision  # noqa: E402
import test_gate_events as tge  # noqa: E402 - the module, so its tests are not collected here again

RAISE = "raise to 330,000"


class AskApproves(tge.Scratch):
    def setUp(self):
        super().setUp()
        self.src = self.work / "rates.csv"
        self.src.write_text("Band,Rate\n1 to 25,0.5\n")

    def tool(self, *args, env=None):
        env = dict({k: v for k, v in self.env.items() if k != "DECISION_NOW"}, **(env or {}))
        return subprocess.run([str(self.rt / "decision.sh"), *args], cwd=self.work, capture_output=True, text=True,
                              env=env)

    def ask(self, *extra, options=("accept", "no")):
        flags = [x for o in options for x in ("--option", o)]
        return self.tool("ask", "--category", "spend", "--question", "Close the wave over its ceiling?", *flags,
                         "--recommendation", options[0], "--confidence", "0.9", "--evidence-kind", "measured",
                         "--evidence", "WIP.md", "--read", str(self.src), "--read-what", "rows 1-2", *extra)

    def rows(self):
        ledger = self.records / "decisions" / "ledger.jsonl"
        return [json.loads(x) for x in ledger.read_text().splitlines()] if ledger.exists() else []

    def refused(self, *extra, **kw):
        """The ask is refused by decision:approves: no ledger row, and one refusal event. Returns stderr."""
        rows, events = len(self.rows()), len(self.refusals())
        p = self.ask(*extra, **kw)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(len(self.rows()), rows, p.stderr)
        self.assertEqual([e["gate"] for e in self.refusals()[events:]], ["decision:approves"], p.stderr)
        return p.stderr.strip()

    def recorded(self, *extra, **kw):
        """The ask is recorded. Returns its ledger row and the route notes on stderr."""
        p = self.ask(*extra, **kw)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        (row,) = [r for r in self.rows() if r["id"] == p.stdout.strip().splitlines()[-1]]
        return row, [x for x in p.stderr.splitlines() if x == f"decision: note: {decision.WAVES_ROUTE}"]

    def test_row1_approves_twice_or_more_is_refused(self):
        for values, more in ((("accept", "no"), ()), (("accept", "accept"), ()), (("elsewhere", "accept"), ()),
                             (("accept", "no", RAISE), ("--waves", "a"))):
            with self.subTest(values=values):
                flags = [x for v in values for x in ("--approves", v)]
                err = self.refused(*flags, *more, options=("accept", "no", RAISE))
                for part in ("one option approves", "is given once", "another option's raise needs its own ask"):
                    self.assertIn(part, err)

    def test_row2_approves_once_not_an_option_is_refused_as_before(self):
        for more in ((), ("--waves", "a")):
            with self.subTest(more=more):
                err = self.refused("--approves", "raise it", *more)
                self.assertEqual(err, "decision: --approves must be one of the --option values: 'accept' | 'no'")

    def test_row3_waves_and_an_approving_option_that_says_raise_is_refused(self):
        for option in (RAISE, "The second wave Raises to 330,000", "accept, RAISED to 330,000",
                       "yes: raising it to 330,000"):
            with self.subTest(option=option):
                err = self.refused("--approves", option, "--waves", "a,b", options=(option, "no"))
                self.assertIn(repr(option), err)
                self.assertTrue(err.endswith(decision.WAVES_ROUTE), err)
        # F1: a close that says "no raise" is also told how to word it, and doing that records it
        option = "accept both overruns, no raise"
        err = self.refused("--approves", option, "--waves", "beta,gamma", options=(option, "no"))
        self.assertIn("to close the waves and raise nothing, keep --waves and word the option without raise, raises, "
                      "raised or raising; " + decision.WAVES_ROUTE, err)
        option = "accept both overruns"
        row, _ = self.recorded("--approves", option, "--waves", "beta,gamma", options=(option, "no"))
        self.assertEqual((row["approves"], row["waves"]), (option, ["beta", "gamma"]))

    def test_row4_waves_and_an_approving_option_with_no_raise_is_recorded_with_the_note(self):
        option = "accept the fundraiser's overrun"  # "raise" inside a longer word is not the word
        row, notes = self.recorded("--approves", option, "--waves", "a,b", options=(option, RAISE))
        self.assertEqual((row["approves"], row["waves"], len(notes)), (option, ["a", "b"], 1))

    def test_row5_an_approving_option_that_says_raise_without_waves_is_recorded(self):
        for more in ((), ("--waves", "")):  # an empty --waves counts as not given
            with self.subTest(more=more):
                row, notes = self.recorded("--approves", RAISE, *more, options=(RAISE, "no"))
                self.assertEqual((row["approves"], "waves" in row, notes), (RAISE, False, []))

    def test_row6_no_approves_is_recorded(self):
        for more, waves, count in (((), None, 0), (("--waves", "a"), ["a"], 1)):
            with self.subTest(more=more):
                row, notes = self.recorded(*more, options=(RAISE, "no"))
                self.assertEqual(("approves" in row, row.get("waves"), len(notes)), (False, waves, count))

    def test_help_says_approves_is_given_once_and_also_approves_a_waves_raise_or_close(self):
        p = self.tool("ask", "--help", env={"COLUMNS": "1000"})
        self.assertEqual(p.returncode, 0, p.stderr)
        text = " ".join(p.stdout.split()).split("--approves APPROVES")[-1].split("--waves WAVES")[0]
        for part in ("given once", "a wave's raise or over-ceiling close", "predict-gate.sh close"):
            self.assertIn(part, text)

    def test_the_document_names_both_new_causes_and_the_refused_ask(self):
        doc = (Path(__file__).resolve().parents[2] / "docs" / "PROJECT-TEAM.md").read_text()
        (row,) = [x for x in doc.splitlines() if x.startswith("| `decision:approves` |")]
        for part in ("given more than once", "says raise and `--waves` is given"):
            self.assertIn(part, row)
        closing = " ".join(doc.split("**Closing a wave over its ceiling**")[1].split("\n\n")[0].split())
        self.assertIn("An ask with `--waves` whose approving option says raise, raises, raised or raising is refused",
                      closing)


if __name__ == "__main__":
    unittest.main()
