"""0.18.30: two command-line frictions from a second project (STATUS 11 note 4).
1. The five runtime modules behind bakehouse's commands printed nothing when run directly with python3. Each now
   names the bin/bakehouse command to run, on stderr, and exits 2.
2. spend.sh record named a first record's missing result flags and its missing --kind in two errors, one after the
   other. One error now names them all.
Standard library only.
"""

import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_spend_and_save_report as sr  # noqa: E402

RUNTIME = Path(__file__).resolve().parent.parent
COMMANDS = {"bakehouse_record": "record", "bakehouse_ground": "ground", "bakehouse_door": "door",
            "bakehouse_setup": "setup", "bakehouse_status": "status", "bakehouse_scents": "scents",
            "bakehouse_board": "board", "bakehouse_frame": "frame"}


class DirectRun(unittest.TestCase):
    def test_each_command_module_names_its_bin_bakehouse_command(self):
        for mod, cmd in COMMANDS.items():
            with self.subTest(module=mod):
                p = subprocess.run([sys.executable, str(RUNTIME / f"{mod}.py")], capture_output=True, text=True,
                                   timeout=60)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertEqual(p.stdout, "")
                self.assertIn(f"{mod}.py is the `bakehouse {cmd}` command", p.stderr)
                self.assertIn(f"bin/bakehouse {cmd}", p.stderr)


class OneSpendError(sr.Spend):
    def test_missing_result_flags_and_kind_are_named_in_one_error(self):
        p = self.run_("record", "--agent", "x1", "--label", "j", "--tokens", "100", ok=False)
        self.assertNotEqual(p.returncode, 0)
        for flag in ("--why", "--predicted", "--predicted-tokens", "--result", "--outcome", "--kind"):
            self.assertIn(flag, p.stderr)
        self.assertFalse(self.spent.exists())

    def test_kind_alone_missing_is_still_named(self):
        p = self.run_("record", "--agent", "x2", "--label", "j", "--tokens", "100", *self.RESULT, ok=False)
        self.assertIn("--kind", p.stderr)
        self.assertNotIn("--why", p.stderr)


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the spend fixture's module holds other tests."""
    suite = loader.loadTestsFromTestCase(DirectRun)
    suite.addTests(OneSpendError(n) for n in sorted(OneSpendError.__dict__) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
