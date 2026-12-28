#!/usr/bin/env python3
"""The plugin's UserPromptSubmit hook, the beat (BK83): at each prompt it counts the session's loops and prints the
project's plan at the size that is due. Standard library only, Python 3.9 or later. A prompt is never held back or
changed: it always exits 0, and prints nothing when anything raises.

main reads, size_due decides, main writes. size_due is the one place a size is decided. The loop file,
<machine folder>/beat/<session id>.jsonl, is an append-only log with this hook as its one writer: one line a loop, the
count worked out from its lines, so it goes on across a compaction and a resume.

It prints nothing and writes nothing with no team, with setup needed, for a role that is not `pm`, with no plan file,
and with an input that names no usable session. The session-start hook's own reader of the input and of the role is
used, so the two hooks judge alike.
"""
import itertools
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

NUMBERS = (5, 20, 3600)  # every 5th loop, every 20th loop, a gap in seconds (the owner's, d20261227-2ecb63)
ALL = "`bakehouse plan --size 3` prints every node"


def size_due(loop, gap, numbers) -> tuple:
    """(the size of the plan that is due, the reason in one word). `loop` is 1 for a session's first prompt; `gap` is
    the seconds since the session's last loop, None for the first; `numbers` is NUMBERS."""
    fifth, twentieth, hour = numbers
    if gap is not None and gap >= hour:
        return 3, "gap"
    if loop % twentieth == 0:
        return 3, "twentieth"
    if loop % fifth == 0:
        return 2, "fifth"
    return 1, "loop"


def boards_due(loop, boards) -> list:
    """The names of the boards due at this loop, in name order: each that is not paused and whose N divides the loop's
    number. `boards` holds (name, N, state in force) for each board on the beat."""
    return sorted(name for name, n, state in boards if state != "paused" and loop % n == 0)


def session_start():
    """runtime/session-start.py as a module, for its hook_input and role. It imports locator only when it runs as the
    hook, so it is given it here."""
    import importlib.util
    import locator
    spec = importlib.util.spec_from_file_location("session_start", HERE / "session-start.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.locator = locator
    return m


def session_id(text):
    """The hook input's session id, or None when it names none that can be a file's name (no slash, no dot)."""
    try:
        found = json.loads(text or "{}").get("session_id")
    except (ValueError, AttributeError):
        return None
    return found if isinstance(found, str) and re.fullmatch(r"[A-Za-z0-9-]+", found) else None


def log_text(log) -> str:
    """The loop file's text; empty when it is absent or cannot be read."""
    try:
        return log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def loop_times(text) -> list:
    """The time of each loop in the loop file's text, in order: the lines that can be read."""
    times = []
    for line in text.splitlines():
        try:
            when = datetime.fromisoformat(json.loads(line)["time"])
        except (ValueError, KeyError, TypeError):
            continue
        if when.utcoffset() is not None:  # a time with no zone gives no gap: the line does not read
            times.append(when)
    return times


def main(env=os.environ, stream=sys.stdin):
    import bakehouse_plan
    import locator
    start = session_start()
    text, handed = start.hook_input(stream)
    session = session_id(text)
    if session is None:
        return
    try:
        project = locator.find(locator.hook_folder(env, handed), env)
    except locator.SetupNeeded:  # the session start says it
        return
    if project is None or start.role(env)[0] != "pm":
        return
    plan = bakehouse_plan.tree(project)
    if not plan["present"]:
        return
    log = locator.machine_dir(env) / "beat" / f"{session}.jsonl"
    before = log_text(log)
    times, now = loop_times(before), datetime.now(timezone.utc)
    loop = len(times) + 1
    size, reason = size_due(loop, (now - times[-1]).total_seconds() if times else None, NUMBERS)
    head = f"bakehouse: loop {loop}, the plan at size {size} ({reason}); {ALL}:"
    limit = bakehouse_plan.LIMIT
    out = bakehouse_plan.for_output(sys.stdout, lambda plain: bakehouse_plan.fit(
        itertools.chain([head], bakehouse_plan.lines(plan, size, plain=plain)), limit - 1,  # 1: the last line's end
        f"(cut at {limit:,} characters, at a line end: {ALL})")) + "\n"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:  # before the print: when it raises, nothing is printed
        if before and not before.endswith("\n"):  # a write that was cut off: its line stays apart from this one
            f.write("\n")
        f.write(json.dumps({"time": now.isoformat(timespec="seconds"), "loop": loop, "size": size, "reason": reason,
                            "characters": len(out)}) + "\n")
    sys.stdout.write(out)
    sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 - a prompt is never held back
        print(f"bakehouse: prompt-beat failed: {e!r}", file=sys.stderr)
    os._exit(0)  # not sys.exit: a reader that closed the output would make Python's own last flush exit 120
