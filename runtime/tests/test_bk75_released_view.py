"""BK75: a released test that a work order line forces is edited in a commit of its own, whose message carries the
trailer `Released-test-forced-by: <the line>`. One view, built from git, lists the released files a work order's
commits changed: `predict-gate.sh released <id>`, and the same lines at the first close, outside the notes that
enter the `work-order-closed` event. A released file is a file under the binding's test roots (records.testRoots,
else the shipped ones) that a commit naming the work order changes, removes or renames and that no commit naming
the work order added. The view refuses nothing and writes nothing.
Standard library only; every test but the first builds scratch repositories in a temporary folder.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_folders as rf  # noqa: E402

class OwnBinding(unittest.TestCase):
    def test_this_repository_s_binding_names_its_test_folder_as_a_test_root(self):
        binding = json.loads((rf.RUNTIME.parent / ".team" / "binding.json").read_text())
        self.assertEqual(binding["records"]["testRoots"], ["runtime/tests/"])


if __name__ == "__main__":
    unittest.main()
