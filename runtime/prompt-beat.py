#!/usr/bin/env python3
"""The plugin's UserPromptSubmit hook, the beat (BK83): at each prompt it counts the session's loops and prints the
project's plan at the size that is due, then each board that is due (BK84). Standard library only, Python 3.9 or
later. A prompt is never held back or changed: it always exits 0, and prints nothing when anything raises.

main reads, size_due and boards_due decide, main runs the due boards and builds the text (boards_text fits it), then
writes one loop line, then prints. size_due is the one place a size is decided. The loop file,
<machine folder>/beat/<session id>.jsonl, is an append-only log with this hook as its one writer: one line a loop, the
count worked out from its lines, so it goes on across a compaction and a resume.

A board is on the beat when its header says `shown: every <N> loops`, paused or not. The due boards share BOARD_SECONDS
for their commands, and the whole print is never longer than bakehouse_plan.LIMIT characters: up to KEPT of them are
kept back from the plan, so that it leaves room for the line that names a due board. A board that raises is one line.

It prints nothing and writes nothing with no team, with setup needed, for a role that is not `pm`, with neither a plan
file nor a board on the beat, and with an input that names no usable session. The session-start hook's own reader of
the input and of the role is used, so the two hooks judge alike.
"""
import itertools
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

NUMBERS = (5, 20, 3600)  # every 5th loop, every 20th loop, a gap in seconds (the owner's, d20261227-2ecb63)
BOARD_SECONDS = 8  # the commands of one loop's due boards share them; the harness stops the hook at 15
KEPT = 3000  # characters: the most that is kept back from the plan for the due boards' short lines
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


def due_texts(project, due, loop, now, session) -> list:
    """(the whole text, the short line) of each due board, each with its line end. `due` holds (board, N). Each command
    gets what is left of BOARD_SECONDS, counted from the first command's start. A board that raises is one line, so it
    hides neither the plan nor another board."""
    import bakehouse_board
    got, first = [], None
    for b, n in due:
        name = f"bakehouse: loop {loop}, the board {b['name']} (every {n} loops)"
        if b["source"] == "command" and first is None:
            first = time.monotonic()
        left = None if first is None else BOARD_SECONDS - (time.monotonic() - first)
        try:
            d = bakehouse_board.data(b, project, now, limit=left, session=session)
            whole = "\n".join([f"{name}; it goes into the reply as it is:", *bakehouse_board.beat_lines(d)])
        except Exception as e:  # noqa: BLE001 - one board never hides the plan or another board
            whole = f"{name} could not be read ({e.__class__.__name__})"
        got.append((f"{whole}\n", f"{name} is not printed here, for room: `bakehouse board {b['name']}` prints it\n"))
    return got


def boards_text(texts, room) -> str:
    """The due boards in at most `room` characters: each whole when the room left holds it and the short line of each
    later one, else its short line when the room left holds that, else nothing. `texts` is what due_texts gives."""
    out = ""
    for i, (whole, short) in enumerate(texts):
        left = room - len(out)
        if len(whole) + sum(len(s) for _, s in texts[i + 1:]) <= left:
            out += whole
        elif len(short) <= left:
            out += short
    return out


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
    import bakehouse_board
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
    now = datetime.now(timezone.utc)
    try:
        on_beat = {b["name"]: (b, n, bakehouse_board.in_force(b, now)[0]) for b in bakehouse_board.boards(project)
                   if (n := bakehouse_board.beat_loops(b))}
    except Exception:  # noqa: BLE001 - the boards never hide the plan: this loop goes on with none on the beat
        on_beat = {}
    if not plan["present"] and not on_beat:
        return
    log = locator.machine_dir(env) / "beat" / f"{session}.jsonl"
    before = log_text(log)
    times = loop_times(before)
    loop = len(times) + 1
    size, reason = (size_due(loop, (now - times[-1]).total_seconds() if times else None, NUMBERS) if plan["present"]
                    else (None, None))
    due = boards_due(loop, [(name, n, state) for name, (_, n, state) in on_beat.items()])
    texts = due_texts(project, [on_beat[name][:2] for name in due], loop, now, session)
    head = f"bakehouse: loop {loop}, the plan at size {size} ({reason}); {ALL}:"
    limit = bakehouse_plan.LIMIT
    room = limit - min(KEPT, sum(len(short) for _, short in texts))  # the plan's; the whole limit with no board due

    def build(plain):
        text = "" if size is None else bakehouse_plan.fit(
            itertools.chain([head], bakehouse_plan.lines(plan, size, plain=plain)), room - 1,  # 1: the last line's end
            f"(cut at {room:,} characters, at a line end: {ALL})") + "\n"
        return text + boards_text(texts, limit - len(text))
    out = bakehouse_plan.for_output(sys.stdout, build)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:  # before the print: when it raises, nothing is printed
        if before and not before.endswith("\n"):  # a write that was cut off: its line stays apart from this one
            f.write("\n")
        f.write(json.dumps({"time": now.isoformat(timespec="seconds"), "loop": loop, "size": size, "reason": reason,
                            "characters": len(out), **({"boards": due} if due else {})}) + "\n")
    sys.stdout.write(out)
    sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 - a prompt is never held back
        print(f"bakehouse: prompt-beat failed: {e!r}", file=sys.stderr)
    os._exit(0)  # not sys.exit: a reader that closed the output would make Python's own last flush exit 120
