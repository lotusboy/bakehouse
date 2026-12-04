"""0.18.6: `spend.sh wave raise <wave> --ceiling <tokens> --decision <id>` raises an open wave's ceiling, approved by
an owner's decision and recorded in the spend ledger, so one chain's spend stays in one wave (a second project's
report: with no raise, it closed a wave and opened another for the same chain).
Uses test_spend_and_save_report's fixture; only the tests defined here run from this file.
"""

import json
import unittest

import test_spend_and_save_report as sr

OK_ID, NO_ID, ASSUMED_ID, PLAIN_ID, UNANSWERED_ID, PLAIN_NO_ID = (
    "d20261130-aaaaa1", "d20261130-aaaaa2", "d20261130-aaaaa3", "d20261130-aaaaa4", "d20261130-aaaaa5",
    "d20261130-aaaaa6")
OK2_ID = "d20261130-aaaaa7"  # 0.18.42: a second approving decision (a plain ask approves no raise)


class WaveRaise(sr.Spend):
    def setUp(self):
        super().setUp()
        led = self.records / "decisions" / "ledger.jsonl"
        led.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        for did, approves, answer in (
                (OK_ID, "raise", {"choice": "raise", "agreed": True}),
                (NO_ID, "raise", {"choice": "keep", "agreed": True}),
                (ASSUMED_ID, "raise", {"choice": "raise", "agreed": True, "assumed": True}),
                (PLAIN_ID, None, {"choice": "yes", "agreed": True}),
                (UNANSWERED_ID, "raise", None),
                (PLAIN_NO_ID, None, {"choice": "no", "agreed": False}),
                (OK2_ID, "raise", {"choice": "raise", "agreed": True})):
            rows.append({"kind": "ask", "id": did, "ts": "2026-11-30T10:00:00+00:00", "stream": "repo",
                         "category": "spend", "question": "raise the wave?", "options": ["raise", "keep"],
                         "recommendation": "raise", "confidence": 0.9, "blind": False, "autonomous": False,
                         **({"approves": approves} if approves else {})})
            if answer:
                rows.append({"kind": "answer", "id": did, "ts": "2026-11-30T10:05:00+00:00", **answer})
        led.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.run_("wave", "open", "w1", "--ceiling", "1000")

    def rows(self):
        return [json.loads(x) for x in self.spent.read_text().splitlines() if x.strip()]

    def raise_(self, *args, ok=True):
        return self.run_("wave", "raise", *args, ok=ok)

    def test_a_raise_keeps_the_spend_in_one_wave_and_is_recorded(self):
        self.rec("e1", 900)
        p = self.raise_("w1", "--ceiling", "2,000", "--decision", OK_ID)
        self.assertIn("ceiling raised from 1,000 to 2,000 tokens (decision d20261130-aaaaa1); spent 900, 1,100 left",
                      p.stdout)
        last = self.rows()[-1]
        self.assertEqual({k: last[k] for k in ("event", "wave", "ceiling", "from", "decision")},
                         {"event": "wave-raise", "wave": "w1", "ceiling": 2000, "from": 1000, "decision": OK_ID})
        self.rec("e1", 1500, "--correct")
        st = json.loads(self.run_("status", "--json").stdout)
        w = st[0] if isinstance(st, list) else st["waves"][0]
        self.assertEqual((w["wave"], w["ceiling"], w["spent"], w["level"]), ("w1", 2000, 1500, "ok"))
        self.run_("headroom", "w1", "--est", "500")
        self.assertNotEqual(self.run_("headroom", "w1", "--est", "501", ok=False).returncode, 0)

    def test_a_plain_ask_answered_agreed_does_not_approve(self):
        """0.18.42 (review of v0.18.34, D1): an ask with no --approves approves no raise, whatever its answer."""
        p = self.raise_("w1", "--ceiling", "1001", "--decision", PLAIN_ID, ok=False)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("asked with no approving option", p.stderr)

    def test_each_refusal_names_its_fix_and_writes_nothing(self):
        self.run_("wave", "open", "w2", "--ceiling", "500")
        self.run_("wave", "close", "w2")
        before = len(self.rows())
        for args, said in (
                ((), "name the wave to raise"),
                (("w9", "--ceiling", "2000", "--decision", OK_ID), "no wave w9 in"),
                (("w2", "--ceiling", "2000", "--decision", OK_ID), "a closed wave's ceiling stays as it was"),
                (("w1", "--decision", OK_ID), "give --ceiling <tokens>"),
                (("w1", "--ceiling", "1000", "--decision", OK_ID), "--ceiling 1,000 is not above the wave's ceiling"),
                (("w1", "--ceiling", "2000"), "give --decision <id>"),
                (("w1", "--ceiling", "2000", "--decision", "yes"), "is not a decision id"),
                (("w1", "--ceiling", "2000", "--decision", "d20261130-ffffff"), "is not in"),
                (("w1", "--ceiling", "2000", "--decision", UNANSWERED_ID), "has no answer yet"),
                (("w1", "--ceiling", "2000", "--decision", NO_ID), "chose 'keep', not the approving option 'raise'"),
                (("w1", "--ceiling", "2000", "--decision", ASSUMED_ID), "an assumed yes, not the owner's"),
                (("w1", "--ceiling", "2000", "--decision", PLAIN_NO_ID), "asked with no approving option")):  # 0.18.42
            with self.subTest(args=args):
                p = self.raise_(*args, ok=False)
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn(said, p.stderr)
                self.assertTrue(p.stderr.startswith("spend: wave raise "), p.stderr)
        self.assertEqual(len(self.rows()), before)
        self.assertEqual(self.refusals()[-1]["gate"], "spend:wave-raise")

    def test_a_decision_approves_one_raise_only(self):
        """0.18.6 review F2: one approving decision raised any wave, any number of times."""
        self.raise_("w1", "--ceiling", "2000", "--decision", OK_ID)
        self.run_("wave", "open", "w2", "--ceiling", "10")
        before = len(self.rows())
        for wave in ("w1", "w2"):
            with self.subTest(wave=wave):
                p = self.raise_(wave, "--ceiling", "9000000", "--decision", OK_ID, ok=False)
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn(f"decision {OK_ID} already approved a raise (wave w1 to 2000, ", p.stderr)
                self.assertIn("each raise needs its own decision", p.stderr)
        self.assertEqual(len(self.rows()), before)
        self.raise_("w1", "--ceiling", "3000", "--decision", OK2_ID)  # 0.18.42: was PLAIN_ID

    def test_open_and_close_are_unchanged_by_a_raise(self):
        self.raise_("w1", "--ceiling", "3000", "--decision", OK_ID)
        p = self.run_("wave", "close", "w1")
        self.assertIn("of 3,000", p.stdout)
        self.assertNotEqual(self.run_("wave", "open", "w1", "--ceiling", "5", ok=False).returncode, 0)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's module holds the other spend tests."""
    names = [n for n in WaveRaise.__dict__ if n.startswith("test_")]
    return unittest.TestSuite(WaveRaise(n) for n in sorted(names))


if __name__ == "__main__":
    unittest.main()
