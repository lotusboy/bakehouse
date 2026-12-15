"""BK39 (6): each door event names the running mode and its decision (runtime/run_mode.py), after the reasons, inside
the note's cut (gate_event.NOTE_CHARS). With no mode set the note is the reasons, as in 0.18.54 (test_door_record);
the route, the reasons and the printed text never change.
Standard library only; every test builds scratch repositories in a temporary folder.
"""

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))
import gate_event  # noqa: E402
import test_door_record  # noqa: E402

DID = "d20261210-aaaaaa"


class DoorMode(test_door_record.DoorRecord):
    def mode(self, mode="fast", answered=True):
        rec = self.records()
        (rec / "modes").mkdir(exist_ok=True)
        (rec / "modes" / "current.json").write_text(json.dumps({"mode": mode, "by": "owner", "decision": DID}))
        if answered:
            (rec / "decisions").mkdir(exist_ok=True)
            with (rec / "decisions" / "ledger.jsonl").open("a") as f:
                f.write(json.dumps({"kind": "ask", "id": DID, "ts": "2026-12-10T18:13:00+00:00",
                                    "options": [f"{mode} mode", "b"], "approves": f"{mode} mode"})
                        + "\n" + json.dumps({"kind": "answer", "id": DID, "ts": "2026-12-10T18:17:00+00:00",
                                             "choice": f"{mode} mode", "agreed": True}) + "\n")

    def test_the_door_event_names_the_mode_and_its_decision(self):
        self.commit("A1: x", "src/a.py")
        quiet = self.run_door("src/a.py").stdout
        self.mode("fast")
        p = self.run_door("--task", "A7", "src/a.py")
        self.assertEqual((p.returncode, p.stderr, p.stdout), (0, "", quiet))  # the text and the route unchanged
        (ev,) = self.doors()
        reasons = quiet.splitlines()[0][len("door: fast: "):]
        self.assertEqual((ev["outcome"], ev["note"]), ("fast", f"{reasons}; running mode fast (decision {DID})"))

    def test_a_long_note_keeps_the_mode_inside_the_cut(self):
        import bakehouse_door
        sfx = "; running mode fast (decision d20261210-aaaaaa)"
        note = bakehouse_door.with_mode("x" * 400, "fast (decision d20261210-aaaaaa)")
        self.assertEqual(len(note), gate_event.NOTE_CHARS)
        self.assertTrue(note.endswith(sfx), note)
        self.assertEqual(bakehouse_door.with_mode("x" * 400, None), "x" * gate_event.NOTE_CHARS)

    def test_a_kept_route_keeps_the_mode_last(self):
        self.mode("normal")
        self.by_hand("look-around")
        out = self.door("--task", "A7", "src/many")
        self.assertTrue(out["recorded"])
        note = self.doors()[-1]["note"]
        self.assertLessEqual(len(note), gate_event.NOTE_CHARS)
        self.assertTrue(note.startswith("kept look-around"), note)
        self.assertTrue(note.endswith(f"; running mode normal (decision {DID})"), note)

    def test_a_mode_not_in_force_is_named_as_such(self):
        self.mode("fast", answered=False)
        self.assertTrue(self.door("--task", "A7", "src/a.py")["recorded"])
        self.assertTrue(self.doors()[-1]["note"].endswith("; running mode not in force"), self.doors()[-1]["note"])


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixture's inherited ones run in test_door_record."""
    return unittest.TestSuite(DoorMode(n) for n in sorted(vars(DoorMode)) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
