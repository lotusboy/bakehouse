"""BK28 (10), amendment 1: `spend.sh orders [--since] [--json]` prints one line per work order, from the spend ledger
and the decision ledger beside it: total tokens (each agent's latest row, so a continuation counts once), agents by
kind (count and tokens), the highest fix round, and the owner's asks. `report --json` is unchanged. Standard library
only; builds a scratch project (test_team_roles.Fixture) as test_spend_per_kind does."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_start_up as tsu  # noqa: E402
import test_team_roles as ttr  # noqa: E402

SPEND = Path(__file__).resolve().parent.parent / "spend.sh"


class Orders(ttr.Fixture):
    report = tsu.StartUp.report

    def ledgers(self, agents=(), asks=()):
        """Agent rows (ts, agent, kind, task, tokens) into the spend ledger; ask rows (ts, id, task, fixRound, extra)
        into the decision ledger."""
        for rel, rows in (("spend/ledger.jsonl", [
                {"ts": ts, "event": "agent", "agent": agent, "label": "x", "tokens": n, "wave": None, "kind": kind,
                 "source": "harness", **({"task": task} if task else {})} for ts, agent, kind, task, n in agents]),
                ("decisions/ledger.jsonl", [
                {"ts": ts, "kind": "ask", "id": did, "category": "c", "question": "q?", "options": ["a", "b"],
                 **({"task": task} if task else {}), **({"fixRound": fr} if fr else {}), **extra}
                for ts, did, task, fr, extra in asks])):
            f = self.records / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("".join(json.dumps(r) + "\n" for r in rows))

    def orders(self, *extra):
        p = subprocess.run([str(SPEND), "orders", *extra], cwd=self.repo, capture_output=True, text=True,
                           env=self.env())
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    AGENTS = (("2026-12-01T10:00:00+00:00", "a1", "architect", "BK25", 124_399),
              ("2026-12-01T11:00:00+00:00", "e1", "engineer", "BK25", 200_000),
              ("2026-12-01T12:00:00+00:00", "r1", "reviewer", "BK25", 150_000),
              ("2026-12-01T13:00:00+00:00", "r2", "reviewer", "BK25", 50_000),
              ("2026-12-02T09:00:00+00:00", "e1", "engineer", "BK25", 260_000),  # e1 continued: its new total
              ("2026-12-05T10:00:00+00:00", "e9", "engineer", "BK27", 120_000),
              ("2026-12-05T10:30:00+00:00", "x1", "engineer", None, 99_999))  # serves no work order
    ASKS = (("2026-12-01T09:00:00+00:00", "d20261201-000001", "BK25", None, {}),
            ("2026-12-01T14:00:00+00:00", "d20261201-000002", "BK25", 1, {}),
            ("2026-12-02T10:00:00+00:00", "d20261202-000003", "bk25", 3, {}),  # matched without regard to case
            ("2026-12-02T11:00:00+00:00", "d20261202-000004", "BK25", 2, {}),  # lower than the highest
            ("2026-12-02T12:00:00+00:00", "d20261202-000005", "BK25", 9, {"autonomous": True}),  # the PM's own (BK30)
            ("2026-12-06T09:00:00+00:00", "d20261206-000006", "BK28", None, {}),  # asks, no agent yet
            ("2026-12-06T09:30:00+00:00", "d20261206-000007", None, None, {}))  # names no work order

    def test_one_line_per_work_order_with_tokens_kinds_fix_round_and_asks(self):
        self.ledgers(self.AGENTS, self.ASKS)
        self.assertEqual(self.orders().splitlines(), [
            "BK25: 584,399 tokens; architect 1 (124,399), engineer 1 (260,000), reviewer 2 (200,000); fix round 9; "
            "4 asks",
            "BK27: 120,000 tokens; engineer 1 (120,000); fix round 0; 0 asks",
            "BK28: 0 tokens; no agents; fix round 0; 1 ask"])

    def test_a_continued_agent_counts_once_at_its_latest_total(self):
        self.ledgers(self.AGENTS[1:2] + self.AGENTS[4:5])
        self.assertEqual(self.orders().splitlines(), ["BK25: 260,000 tokens; engineer 1 (260,000); fix round 0; 0 asks"])

    def test_json_gives_the_same_figures(self):
        self.ledgers(self.AGENTS, self.ASKS)
        got = json.loads(self.orders("--json"))
        self.assertEqual(got["since"], None)
        self.assertEqual(got["orders"][0], {"task": "BK25", "tokens": 584_399, "fixRound": 9, "asks": 4, "kinds": {
            "architect": {"agents": 1, "tokens": 124_399}, "engineer": {"agents": 1, "tokens": 260_000},
            "reviewer": {"agents": 2, "tokens": 200_000}}})
        self.assertEqual([o["task"] for o in got["orders"]], ["BK25", "BK27", "BK28"])

    def test_since_keeps_whole_work_orders_that_start_on_or_after_the_day(self):
        self.ledgers(self.AGENTS, self.ASKS)
        # BK25 started on 12-01 and still has rows on 12-02: it is left out whole, never cut in part
        self.assertEqual([o["task"] for o in json.loads(self.orders("--since", "2026-12-02", "--json"))["orders"]],
                         ["BK27", "BK28"])
        # the day itself is in: BK27's first row is on 12-05
        self.assertEqual([o["task"] for o in json.loads(self.orders("--since", "2026-12-05", "--json"))["orders"]],
                         ["BK27", "BK28"])
        self.assertEqual(self.orders("--since", "2026-12-07"), "repo: no work order has an agent row or an ask since "
                                                               "2026-12-07\n")

    def test_work_orders_are_listed_by_their_first_time_not_by_ledger_order(self):
        # fix round 1 F11 (d20261212-b03ab8): BK20's ask is written after every agent row but is the earliest stamp
        asks = self.ASKS + (("2026-11-30T09:00:00+00:00", "d20261130-000008", "BK20", None, {}),)
        self.ledgers(self.AGENTS, asks)
        self.assertEqual([o["task"] for o in json.loads(self.orders("--json"))["orders"]],
                         ["BK20", "BK25", "BK27", "BK28"])

    def test_a_stamp_that_is_not_a_time_never_dates_a_work_order(self):
        # fix round 1 F9 (d20261212-b03ab8): an agent row's integer stamp (a hand edit; the decision reader already
        # skips such an ask) does not move BK27's first day, and BK29, whose one row has no stamp, sorts last and is
        # kept by --since (as text, "" sorted first and was never kept)
        self.ledgers(self.AGENTS + ((20261201, "e7", "engineer", "BK27", 1_000),), self.ASKS)
        with (self.records / "spend/ledger.jsonl").open("a") as f:
            f.write(json.dumps({"event": "agent", "agent": "e8", "label": "x", "tokens": 2_000, "wave": None,
                                "kind": "engineer", "source": "harness", "task": "BK29"}) + "\n")
        self.assertEqual([o["task"] for o in json.loads(self.orders("--json"))["orders"]],
                         ["BK25", "BK27", "BK28", "BK29"])
        self.assertEqual([o["task"] for o in json.loads(self.orders("--since", "2026-12-05", "--json"))["orders"]],
                         ["BK27", "BK28", "BK29"])

    def test_an_empty_ledger_says_so(self):
        self.assertEqual(self.orders(), "repo: no work order has an agent row or an ask\n")

    def test_an_autonomous_ask_raises_the_fix_round_but_is_not_an_ask(self):
        # BK30 (1): a fix round the PM opened itself counts; `asks` still counts the owner's asks only
        self.ledgers(asks=(("2026-12-08T09:00:00+00:00", "d20261208-000001", "BK31", 1, {}),
                           ("2026-12-08T10:00:00+00:00", "d20261208-000002", "BK31", 2, {"autonomous": True}),
                           ("2026-12-09T10:00:00+00:00", "d20261209-000003", "BK32", 4, {"autonomous": True})))
        # fix round 1 F1 (d20261216-b73113): BK32 has only the PM's own ask, so it is no order
        self.assertEqual(self.orders().splitlines(), ["BK31: 0 tokens; no agents; fix round 2; 1 ask"])

    def test_an_autonomous_ask_moves_no_date_sort_place_or_since_and_makes_no_order(self):
        # fix round 1 F1 (d20261216-b73113), from the first review's driver bk30_autonomous_dates.py: the PM's own ask
        # raises the fix round of an order that exists for other reasons and moves nothing else. BK1's ask on 12-01
        # does not date it before its agent row on 12-10; Backlog 33, with only the PM's own ask, is no order.
        self.ledgers((("2026-12-10T10:00:00+00:00", "a1", "engineer", "BK1", 100),
                      ("2026-12-09T10:00:00+00:00", "a2", "engineer", "BK2", 100)),
                     (("2026-12-01T10:00:00+00:00", "d20261201-000001", "BK1", 2, {"autonomous": True}),
                      ("2026-12-02T10:00:00+00:00", "d20261202-000002", "Backlog 33", 1, {"autonomous": True})))
        self.assertEqual(self.orders().splitlines(), ["BK2: 100 tokens; engineer 1 (100); fix round 0; 0 asks",
                                                      "BK1: 100 tokens; engineer 1 (100); fix round 2; 0 asks"])
        self.assertEqual([o["task"] for o in json.loads(self.orders("--since", "2026-12-05", "--json"))["orders"]],
                         ["BK2", "BK1"])
        self.assertEqual([o["task"] for o in json.loads(self.orders("--since", "2026-12-10", "--json"))["orders"]],
                         ["BK1"])

    def test_an_autonomous_ask_before_the_owners_ask_still_raises_the_fix_round(self):
        # fix round 1 F1: an order the owner's ask makes counts the PM's own ask written before it in the ledger
        self.ledgers(asks=(("2026-12-08T09:00:00+00:00", "d20261208-000001", "BK31", 5, {"autonomous": True}),
                           ("2026-12-08T10:00:00+00:00", "d20261208-000002", "bk31", 1, {})))
        self.assertEqual(self.orders().splitlines(), ["bk31: 0 tokens; no agents; fix round 5; 1 ask"])

    def test_a_row_the_harness_did_not_measure_is_left_out_and_marked(self):
        # BK30 (2): an estimate adds nothing to tokens or kinds; the order says how many were not measured
        self.ledgers(self.AGENTS[5:6])
        with (self.records / "spend/ledger.jsonl").open("a") as f:
            for agent, source, n in (("e2", "estimate", 500), ("r3", "self-reported", 1_500)):
                f.write(json.dumps({"ts": "2026-12-05T11:00:00+00:00", "event": "agent", "agent": agent, "label": "x",
                                    "tokens": n, "wave": None, "kind": "engineer", "source": source,
                                    "task": "BK27"}) + "\n")
            f.write(json.dumps({"ts": "2026-12-06T11:00:00+00:00", "event": "agent", "agent": "e3", "label": "x",
                                "tokens": 700, "wave": None, "kind": "engineer", "source": "estimate",
                                "task": "BK29"}) + "\n")
        self.assertEqual(self.orders().splitlines(), [
            "BK27: 120,000 tokens; engineer 1 (120,000); fix round 0; 0 asks; 2 not measured (2,000)",
            "BK29: 0 tokens; no agents; fix round 0; 0 asks; 1 not measured (700)"])
        got = json.loads(self.orders("--json"))["orders"]
        self.assertEqual(got[0], {"task": "BK27", "tokens": 120_000, "fixRound": 0, "asks": 0,
                                  "kinds": {"engineer": {"agents": 1, "tokens": 120_000}},
                                  "notMeasured": {"agents": 2, "tokens": 2_000}})
        self.assertEqual(got[1]["notMeasured"], {"agents": 1, "tokens": 700})
        self.ledgers(self.AGENTS[5:6])  # an order with measured rows only has no such key
        self.assertNotIn("notMeasured", json.loads(self.orders("--json"))["orders"][0])

    def test_since_takes_only_a_real_date(self):
        # BK30 (3): `--since 2026-12-2` printed "no work order ... since 2026-12-2"; now a usage error, exit 2
        self.ledgers(self.AGENTS, self.ASKS)
        for cmd in ("orders", "report"):
            for bad in ("2026-12-2", "20261202", "2026-02-30", "2026-12-02T00:00", "yesterday", ""):
                p = subprocess.run([str(SPEND), cmd, "--since", bad], cwd=self.repo, capture_output=True, text=True,
                                   env=self.env())
                self.assertEqual((p.returncode, p.stdout), (2, ""), (cmd, bad, p.stderr))
                self.assertIn("usage:", p.stderr)
                self.assertIn("YYYY-MM-DD", p.stderr, (cmd, bad))
        self.assertEqual(json.loads(self.report("--since", "2026-12-02", "--json"))["since"], "2026-12-02")
        self.assertEqual(json.loads(self.orders("--since", "2026-12-02", "--json"))["since"], "2026-12-02")

    def test_report_json_keeps_its_keys(self):
        self.ledgers(self.AGENTS, self.ASKS)
        self.assertEqual(sorted(json.loads(self.report("--json"))),
                         ["agents", "day", "kind", "since", "source", "stream", "total", "wave"])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds other tests."""
    names = [n for n in Orders.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(Orders(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
