#!/usr/bin/env python3
"""The measure step for bakehouse's own work orders: each test's result, as one flat JSON file.
Usage: tools/measure-tests.py <out.json> runtime/tests/test_x.py ...
Each key is "<module>.<Class>.<test>"; each value is "pass", "fail", "error" or "skip". A file that is missing or
fails to import gives one key, "loader._FailedTest.<module>", with the value "error" (unittest reports the failed
import as a test); a run that reports no test line at all gives "<module>.load", "error". Writes the file and prints the counts."""
import json
import re
import subprocess
import sys
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
LINE = re.compile(r"^(test\w*) \((?:[\w.]+\.)?(\w+)\.(\w+)\.(\w+)\)(?:\n.*?)? \.\.\. (ok|FAIL|ERROR|skipped.*|expected failure|unexpected success)$",
                  re.M)
STATUS = {"ok": "pass", "FAIL": "fail", "ERROR": "error", "expected failure": "pass", "unexpected success": "fail"}


def measure(path):
    p = subprocess.run(["bash", str(TOP / "tools" / "run-tests.sh"), "-v", path], capture_output=True, text=True)
    out, module = {}, Path(path).stem
    for m in LINE.finditer(p.stderr):
        out[f"{m.group(2)}.{m.group(3)}.{m.group(4)}"] = STATUS.get(m.group(5), "skip")
    if not out:
        out[f"{module}.load"] = "error"
    return out


def main(argv):
    if len(argv) < 2:
        sys.exit("measure-tests: give <out.json> and one or more test files")
    result = {}
    for f in argv[1:]:
        result.update(measure(f))
    Path(argv[0]).write_text(json.dumps(dict(sorted(result.items())), indent=1) + "\n")
    counts = {v: list(result.values()).count(v) for v in sorted(set(result.values()))}
    print(f"measure-tests: {len(result)} tests: " + ", ".join(f"{n} {v}" for v, n in counts.items()))


if __name__ == "__main__":
    main(sys.argv[1:])
