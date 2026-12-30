#!/usr/bin/env python3
"""The plugin's UserPromptSubmit hook, the beat (BK83, BK84): at each prompt it counts the session's loops and prints
the blocks that are due. Standard library only, Python 3.9 or later. A prompt is never held back or changed: it always
exits 0, and prints nothing when anything raises.

With a schedule file in the records (runtime/bakehouse_schedule.py) a block is the plan at a size or a board, and the
print is two groups, the owner's and the agent's. With none, the print is the project's plan at the size that is due;
with one that gives no row it is that print too, then the schedule's problems: a faulty schedule never hides the plan.

The order is read, decide, run the commands of the boards and the counts, build, write one loop line, print. size_due
is the one place a size is decided with no schedule, and bakehouse_schedule.due the one place the blocks are decided
with one. The loop file, <machine folder>/beat/<session id>.jsonl, is an append-only log with this hook as its one
writer: one line a loop, the loop's number worked out from its lines, so it goes on across a compaction and a resume.

The print of a schedule never hides a fault and never waits long: a block that raises is one line, the commands of one
loop and its counts (BK90: the plan's measures and the boards' `from: count <name>`, run by runtime/bakehouse_counts.py,
a name once a loop) share BOARD_SECONDS, with a schedule or with none, and the whole print is at most
bakehouse_plan.LIMIT characters. When the schedule or the boards cannot be read at all (a raise), the loop goes on as if
there were no schedule.

It prints nothing and writes nothing with no team, with setup needed, for a role that is not `pm`, with neither a plan
file nor a schedule file, and with an input that names no usable session. The session-start hook's own reader of the
input and of the role is used, so the two hooks judge alike.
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
BOARD_SECONDS = 8  # the commands of one loop's boards share them; the harness stops the hook at 15
HEADS = {"owner": "for the reply, as it is (the owner's blocks):", "agent": "for the agent, not for the reply:"}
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


def told(problems) -> list:
    """The lines for one print's problems: the first bakehouse_plan.SHOWN, then one that counts the rest."""
    from bakehouse_plan import SHOWN
    more = len(problems) - SHOWN
    return [f"problem: {x}\n" for x in problems[:SHOWN]] + (
        [f"{more} more problems are not printed: a print shows the first {SHOWN}\n"] if more > 0 else [])


def scheduled(project, plan, loop, gap, now):
    """What the schedule gives this loop: (the due blocks to print, each a row and its board, None for the plan; the
    problem lines, told()'s). With no schedule file, or one that gives no row, None stands in place of the blocks: the loop
    prints as with none. `plan` is what bakehouse_plan.tree gives."""
    import bakehouse_board
    import bakehouse_schedule
    s = bakehouse_schedule.read(project)
    if not s["rows"]:
        return None, told(s["problems"])
    boards = {b["name"]: b for b in bakehouse_board.boards(project)}
    due, bad = [], []
    for r in bakehouse_schedule.due(loop, gap, s["rows"], now, NUMBERS[2]):
        name = r["block"]
        if name in bakehouse_schedule.PLAN:
            due += [(r, None)] if plan["present"] else []
        elif name in bakehouse_board.RESERVED:
            bad.append(f"{bakehouse_schedule.FILE} names {name}, a reserved name: it is not a board that can be scheduled")
        elif name not in boards:
            bad.append(f"{bakehouse_schedule.FILE} names the board {name}, and there is no board of that name "
                       f"({bakehouse_board.FOLDER}/{name}.md in the records)")
        elif bakehouse_board.in_force(boards[name], now)[0] != "paused":
            due.append((r, boards[name]))
    return due, told(bad + s["problems"])


def share(seconds):
    """A function that gives what is left of `seconds`, counted from its first call: the start of the first command or
    count of a loop."""
    first = None

    def left():
        nonlocal first
        first = time.monotonic() if first is None else first
        return seconds - (time.monotonic() - first)
    return left


def parts(project, plan, due, bad, loop, now, session, plain, left, count) -> list:
    """The print's parts in print order, each (its row, its whole text, its short text), with their line ends. A part
    that is not a block printed whole (a heading, a problem, a block that raised or is too long) has no row and one
    text. The boards' commands and the counts run here: `left` is share()'s function, and `count` is the loop's
    bakehouse_counts.counter."""
    import bakehouse_board
    import bakehouse_plan
    from bakehouse_schedule import PLAN
    got = []
    for reader, says in HEADS.items():
        mine = [x for x in due if x[0]["reader"] == reader]
        problems = bad if reader == "agent" else []
        if mine or problems:
            got.append((None, *[f"bakehouse: loop {loop}, {says}\n"] * 2))
        for r, b in mine:
            name, size = r["block"], PLAN.get(r["block"])
            head = f"{name} (every loop)" if r["every"] == 1 else f"{name} (every {r['every']} loops)"
            short = (f"{head} is not printed here, for room: `bakehouse "
                     f"{f'plan --size {size}' if size else f'board {name}'}` prints it\n")
            limit = left() if b and b["source"] == "command" else None
            try:
                lines = (bakehouse_plan.lines(plan, size, plain=plain, count=count) if size
                         else bakehouse_board.beat_lines(
                             bakehouse_board.data(b, project, now, limit=limit, session=session, count=count)))
                whole = bakehouse_plan.fit(itertools.chain([f"{head}:"], lines), bakehouse_plan.LIMIT)
            except Exception as e:  # noqa: BLE001 - one block never hides another
                whole, r, short = None, None, f"{name} could not be read ({e.__class__.__name__})\n"
            got.append((None, short, short) if whole is None else (r, f"{whole}\n", short))
        got += [(None, x, x) for x in problems]
    return got


def fitted(some, room) -> tuple:
    """(the parts' text in at most `room` characters, the rows of the blocks it holds whole). A part is whole when the
    room left holds it and the short text of each later one, else it is its short text. At the first part whose text
    has no room the print ends, so no line stands under another group's heading."""
    out, rows = "", []
    for i, (r, whole, short) in enumerate(some):
        text = whole if len(out) + len(whole) + sum(len(x[2]) for x in some[i + 1:]) <= room else short
        if len(out) + len(text) > room:
            break
        out += text
        rows += [r] if r and text == whole else []
    return out, rows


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
    import bakehouse_counts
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
    log = locator.machine_dir(env) / "beat" / f"{session}.jsonl"
    before = log_text(log)
    times, now = loop_times(before), datetime.now(timezone.utc)
    loop = len(times) + 1
    gap = (now - times[-1]).total_seconds() if times else None
    try:
        due, bad = scheduled(project, plan, loop, gap, now)
    except Exception:  # noqa: BLE001 - the schedule never hides the plan: this loop goes on as with none
        due, bad = None, []
    size, reason = size_due(loop, gap, NUMBERS)
    limit, more = bakehouse_plan.LIMIT, {}
    left = share(BOARD_SECONDS)
    count = bakehouse_counts.counter(project, left)  # one for the loop: a name runs once
    if due is not None:
        from bakehouse_schedule import PLAN
        printed = []

        def build(plain):
            text, rows = fitted(parts(project, plan, due, bad, loop, now, session, plain, left, count), limit)
            printed.extend(rows)
            return text
        out = bakehouse_plan.for_output(sys.stdout, build)
        size = max((PLAN[r["block"]] for r in printed if r["block"] in PLAN), default=None)
        reason = "gap" if reason == "gap" else "schedule"
        more = {who: [r["block"] for r in printed if r["reader"] == who] for who in HEADS}
    elif plan["present"] or bad:
        head = f"bakehouse: loop {loop}, the plan at size {size} ({reason}); {ALL}:"
        tail = "".join(bad)
        size = size if plan["present"] else None

        def build(plain):
            return tail if size is None else bakehouse_plan.fit(
                itertools.chain([head], bakehouse_plan.lines(plan, size, plain=plain, count=count)),
                limit - 1 - len(tail),  # 1: the end of the plan's last line
                f"(cut at {limit:,} characters, at a line end: {ALL})") + "\n" + tail
        out = bakehouse_plan.for_output(sys.stdout, build)
    else:
        return
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:  # before the print: when it raises, nothing is printed
        if before and not before.endswith("\n"):  # a write that was cut off: its line stays apart from this one
            f.write("\n")
        f.write(json.dumps({"time": now.isoformat(timespec="seconds"), "loop": loop, "size": size, "reason": reason,
                            "characters": len(out), **more}) + "\n")
    sys.stdout.write(out)
    sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 - a prompt is never held back
        print(f"bakehouse: prompt-beat failed: {e!r}", file=sys.stderr)
    os._exit(0)  # not sys.exit: a reader that closed the output would make Python's own last flush exit 120
