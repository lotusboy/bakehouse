"""0.18.37, from the review of v0.18.34 (4 Dec), mutation and the signals:
1. Every mutant copy used one path, so with PYTHONPYCACHEPREFIX set two same-size mutants planted in the same
   second shared bytecode: an untested mutant was recorded killed. Each copy now has its own path.
2. A failing test that printed bytes that are not UTF-8 stopped the batch (exit 3, no row). Output is decoded
   with replacement, and a test group already gone is no error.
3. A probe that timed out printed "probe ok". It now refuses (exit 2), naming the timeout.
4. A failed git archive ended in a traceback. It is now named (exit 2, nothing written).
5. health-signal: a decision on a part whose signal was 0.0 was ready-again for ever (0 >= 0 x regrowth). A part
   decided at 0 is raised again when it reaches the threshold.
6. health-signal and driver-signal: an empty decision ({}) skipped the check and was dropped. It is refused.
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_driver_signal as tds  # noqa: E402
import test_health_signal as ths  # noqa: E402
import test_mutate as tm  # noqa: E402


class Mutation(tm.Fixture):
    def test_each_mutant_runs_its_own_bytecode_with_a_pycache_prefix(self):
        self.write({"lib.py": "def add(a, b):\n    return a + b\n\n\ndef dbl(c):\n    return c * 2\n"})
        self.commit("same-size mutants")
        prefix = Path(self.tmp.name) / "pyc"
        self.bind(env={"PYTHONPYCACHEPREFIX": str(prefix), "PYTHONDONTWRITEBYTECODE": ""})
        code, out = self.run_(self.mutants(("M1", "lib.py", "a + b", "a - b", "add subtracts"),
                                           ("M2", "lib.py", "c * 2", "c * 3", "dbl is untested")))
        self.assertEqual(code, 0, out)
        self.assertEqual({r["id"]: r["verdict"] for r in self.rows()}, {"M1": "killed", "M2": "survived"})

    def test_a_failing_test_that_prints_bytes_that_are_not_text_is_a_kill(self):
        self.write({"tests/test_lib.py": "import sys\nsys.path.insert(0, '.')\nimport lib\n\nif lib.add(2, 3) != 5:\n"
                                         "    sys.stdout.buffer.write(bytes([0xff, 0xfe, 10]))\n    sys.exit(1)\n"})
        self.commit("bytes")
        self.bind(command=[sys.executable])
        code, out = self.run_(self.mutants(tm.KILL))
        self.assertEqual(code, 0, out)
        self.assertEqual([r["verdict"] for r in self.rows()], ["killed"])

    def test_a_probe_that_times_out_refuses(self):
        self.write({"tests/test_lib.py": "import sys\nimport time\nsys.path.insert(0, '.')\nimport lib\n\nif not hasattr(lib, 'add'):\n"
                                         "    time.sleep(30)\nassert lib.add(2, 3) == 5\n"})
        self.commit("slow when emptied")
        self.bind(command=[sys.executable], timeout=2)
        code, out = self.run_(self.mutants(tm.KILL))
        self.assertEqual(code, 2, out)
        self.assertIn("timed out", out)
        self.assertNotIn("probe ok", out)

    def test_a_failed_git_archive_is_named(self):
        work = Path(self.tmp.name) / "w"
        orig = tm.mutate.plan
        tm.mutate.plan = lambda a: {"work": work, "repo": Path(self.tmp.name) / "not-a-repo", "sha": "HEAD",
                                    "data": {}}
        try:
            code = tm.mutate.main(["--mutants", "x", "--record", "r", "--round", "first"])
        finally:
            tm.mutate.plan = orig
        self.assertEqual(code, 2)


class HealthDecision(ths.Fixture):
    def setUp(self):
        super().setUp()
        self.commit("init", {"src/a/x.py": 1, "src/b/y.py": 1})
        for i in range(3):
            self.commit(f"fix: a{i}", {"src/a/x.py": 5 + i})

    def test_a_part_decided_at_signal_zero_is_not_ready_again(self):
        d = {"date": "2026-06-01", "decision": "accept"}
        self.register.write_text(json.dumps({"parts": {"b": {"decision": d}}}))
        self.assertEqual(self.run_signal()[0], 0)
        b = self.reg()["parts"]["b"]
        self.assertEqual((b["decision"]["signalAtDecision"], b["state"]), (0.0, "kept"))

    def test_an_empty_decision_is_refused(self):
        self.register.write_text(json.dumps({"parts": {"a": {"decision": {}}}}))
        code, out = self.run_signal()
        self.assertNotEqual(code, 0, out)
        self.assertIn("needs a date", out)


class DriverDecision(tds.Fixture):
    def test_an_empty_decision_is_refused(self):
        for i, d in enumerate((25, 20, 15)):
            self.put(f"{tds.day(d)}-r{i}", "drivers/probe.py", tds.body("same"))
        r = self.ok()
        r["families"]["name:probe"]["decision"] = {}
        self.register.write_text(json.dumps(r))
        code, out = self.run_signal()
        self.assertNotEqual(code, 0, out)
        self.assertIn("needs a date", out)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the fixtures' modules hold their own."""
    suite = unittest.TestSuite()
    for cls in (Mutation, HealthDecision, DriverDecision):
        suite.addTests(cls(n) for n in sorted(cls.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
