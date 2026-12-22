"""BK67 step 1: today's behaviour each BK67 change must keep, pinned before any code edit (at 8bbb925).
The open-id rule (records-check.py check_mutations): an `open:` id not in the findings file beside its row is refused,
in a first round and in a fix round whose earlier round names the id. An earlier round's `open:` row with no settles
row is still flagged by the register. The stop check's verdict for a first round, and for a fix round that wrote only
its own files. (TestTestAddedOrder in test_records_check.py is run unchanged.)
Standard library only; every test builds scratch folders in a temporary folder.
"""

import importlib.util
import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
RUNTIME = TESTS.parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(RUNTIME))
import test_bk66_pins as p66  # noqa: E402

_spec = importlib.util.spec_from_file_location("records_check_bk67_pins", RUNTIME / "records-check.py")
rc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rc)

ROW = p66.ROW
SURVIVED = dict(ROW, id="M2", verdict="survived")
D, STEP = p66.D, p66.STEP
JOB = rc.load_contracts()["jobs"]["reviewer"]


class Mem:
    """A record folder in memory for check_folder: a file's handle is its name; tests/test_a.py exists."""

    def __init__(self, files):
        self.files = {k: v if isinstance(v, str) else json.dumps(v) for k, v in files.items()}

    def text(self, h):
        return self.files[h]

    def exists(self, p):
        return p == "tests/test_a.py"

    def file_text(self, p):
        return "def test_a():\n    pass\n" if p == "tests/test_a.py" else None


def folder(files, **kw):
    """check_folder's [what is wrong] for one reviewer folder held in memory, as the register reads it."""
    m = Mem(files)
    return [w for _, _, w in rc.check_folder({n: n for n in m.files}, JOB, m, **kw)]


class PinOpenIdRule(unittest.TestCase):
    NOT_BESIDE = "'s disposition names finding \"F5\", which the findings file beside it does not name"

    def test_a_first_round_open_id_not_in_its_findings_is_refused(self):
        _, bad = rc.check_mutations(json.dumps([dict(SURVIVED, disposition="open: F5")]), set(),
                                    lambda p: p == "tests/test_a.py", findings="F1\n")
        self.assertEqual(bad, ["M2" + self.NOT_BESIDE])

    def test_a_fix_round_open_id_only_in_the_earlier_findings_is_refused(self):
        got = folder({"findings.md": "F5\n", "mutations.json": [ROW], "findings-fix1.md": "N1\n",
                      "mutations-fix1.json": [dict(SURVIVED, id="R1", disposition="open: F5")]})
        self.assertEqual(got, ["mutations-fix1.json: R1" + self.NOT_BESIDE])


class PinRegisterOpenRow(unittest.TestCase):
    def test_an_earlier_open_row_with_no_settles_row_stays_flagged(self):
        got = folder({"findings.md": "F5\n", "mutations.json": [dict(SURVIVED, disposition="open: F5")],
                      "findings-fix1.md": "N1\n", "mutations-fix1.json": [dict(ROW, id="R1")]})
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].startswith("mutations.json: M2 survived and is open (F5): "), got)

    def test_an_earlier_row_rewritten_in_place_reads_as_written(self):
        got = folder({"findings.md": "F5\n", "mutations.json": [dict(SURVIVED, disposition="accepted: reach 0")],
                      "findings-fix1.md": "N1\n", "mutations-fix1.json": [dict(ROW, id="R1")]})
        self.assertEqual(got, [])


class PinStopCheckVerdicts(unittest.TestCase):
    BASE = {f"{STEP}/contract.md": "c", f"{D}/findings.md": "F1"}

    def test_a_first_round_with_an_open_survivor_stops_clean(self):
        rows = [dict(SURVIVED, disposition="open: F1")]
        self.assertEqual(p66.first_round({**self.BASE, f"{D}/mutations.json": rows}), [])

    def test_a_fix_round_that_wrote_only_its_own_files_stops_clean(self):
        old = {f"{STEP}/contract.md": "c", f"{D}/findings.md": "F1",
               f"{D}/mutations.json": [dict(SURVIVED, disposition="open: F1")]}
        new = {f"{D}/findings-fix1.md": "N1", f"{D}/mutations-fix1.json": [dict(ROW, id="R1")]}
        self.assertEqual(p66.first_round(new, old=old), [])

    def test_a_fix_round_open_id_from_the_earlier_round_is_refused_in_todays_words(self):
        old = {f"{STEP}/contract.md": "c", f"{D}/findings.md": "F1",
               f"{D}/mutations.json": [dict(SURVIVED, disposition="open: F1")]}
        new = {f"{D}/findings-fix1.md": "N1",
               f"{D}/mutations-fix1.json": [dict(SURVIVED, id="R1", disposition="open: F1")]}
        self.assertEqual(p66.first_round(new, old=old), [
            f'{D}: mutations-fix1.json: R1\'s disposition names finding "F1", which the findings file beside it '
            "does not name"])


if __name__ == "__main__":
    unittest.main()
