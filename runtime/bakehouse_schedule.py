"""The beat's schedule (BK84): one table file, `<records>/schedule.md`, that says which blocks the beat prints, for
which reader and every how many loops. Standard library only, Python 3.9 or later. It writes nothing.

The schedule is the file's first table whose heading holds `block`, `reader` and `every`; the columns are in any order,
and any other column and any text outside that table are not read:
  block    step, road or plan: the plan at size 1, 2 or 3 (PLAN); any other name is a board's name
  reader   owner | agent
  every    <N> loops, or 1 loop; N is 1 to 999, with no leading zero
  state    optional: empty or on, or `paused until <time>`, the time in the form of a board's `until:`
  why      optional, for people

The pattern is a registry with one reader: read() is the one place the file is read, and due() is the one place it is
decided what a loop prints. due() is pure: it opens no file and reads no clock. The hook (runtime/prompt-beat.py)
reads, asks due(), then builds and prints.

Constraints (each is why a line is where it is):
  1. read() never raises on what the file holds. A row with a fault is left out and is one problem that names the
     row's number (row 1 is the first under the heading); the other rows count.
  2. The file is read as the plan is (bakehouse_plan.file_bytes): bounded, following no link, and never waiting on a
     path that is not a regular file, because a prompt waits for the hook.
"""

from __future__ import annotations

import itertools
import re
from pathlib import Path

import bakehouse_board as board
import bakehouse_plan

FILE = "schedule.md"  # at the top of the records worktree
PLAN = {"step": 1, "road": 2, "plan": 3}  # the blocks that are the plan, and the size of each
READERS = ("owner", "agent")  # in print order
NEEDED = ("block", "reader", "every")
EVERY = re.compile(r"([1-9][0-9]{0,2}) loops|1 loop")
PAUSED = "paused until "


def row(cells) -> tuple:
    """(a row as data: block, reader, every (N) and until (the end of its pause, or None), None), or (None, its first
    fault). `cells`: the row's cells by column name."""
    block, reader, every, state = (cells.get(k, "") for k in (*NEEDED, "state"))
    n = EVERY.fullmatch(every)
    until = board.when(state[len(PAUSED):]) if state.startswith(PAUSED) else None
    if not board.NAME.fullmatch(block):
        return None, f"its block `{block[:80]}` is not a name (1 to 32 lower-case letters, digits or hyphens)"
    if reader not in READERS:
        return None, f"its reader `{reader[:80]}` is not one of {', '.join(READERS)}"
    if not n:
        return None, f"its every `{every[:80]}` is not `<N> loops`, with N from 1 to 999"
    if state not in ("", "on") and until is None:
        return None, (f"its state `{state[:80]}` is not `on` or `paused until <time>`, the time as YYYY-MM-DD or "
                      "YYYY-MM-DDTHH:MMZ")
    return {"block": block, "reader": reader, "every": int(n.group(1) or 1), "until": until}, None


def read(project) -> dict:
    """The project's schedule as data, the one reader of it: "present" (False when there is no such path), "rows" (each
    what row() gives, in file order) and "problems", each a sentence (constraints 1 and 2)."""
    s = {"present": True, "rows": [], "problems": []}
    try:
        raw, more = bakehouse_plan.file_bytes(Path(project.records) / FILE)
        text = (raw or b"").decode("utf-8-sig")
    except (FileNotFoundError, NotADirectoryError):
        return dict(s, present=False)
    except (OSError, ValueError) as e:  # ValueError: bytes that are not text
        return dict(s, problems=[f"{FILE} cannot be read ({e.__class__.__name__})"])
    if raw is None or more:
        why = "it is not a regular file" if raw is None else f"it is larger than {bakehouse_plan.MOST:,} bytes"
        return dict(s, problems=[f"{FILE} cannot be read ({why})"])
    for bar, some in itertools.groupby(text.splitlines(), lambda x: x.strip().startswith("|")):
        head, rows = board.table(some) if bar else (None, [])
        if head and all(k in head for k in NEEDED):
            break
    else:
        return dict(s, problems=[f"{FILE} holds no table whose heading names {', '.join(NEEDED)}"])
    for i, cells in enumerate(rows, 1):
        got, fault = row(dict(zip(head, cells)))
        if fault:
            s["problems"].append(f"row {i} of {FILE} is left out: {fault}")
        else:
            s["rows"].append(got)
    return s


def due(loop, gap, rows, now, away) -> list:
    """The rows whose blocks a loop prints, in row order. `loop` is 1 for a session's first prompt; `gap` is the
    seconds since the session's last loop, None for the first; `now` is a UTC time; `away` is the gap in seconds that
    counts as a walk-away, when each row is due whatever its N. A block is held once per reader, by its first row due;
    a block due for both readers is the owner's; of the plan's sizes each reader gets its largest, and the agent gets
    one when it is larger than the owner's."""
    some = [r for r in rows if (r["until"] is None or now >= r["until"])
            and (gap is not None and gap >= away or loop % r["every"] == 0)]
    most = {who: max((PLAN.get(r["block"], 0) for r in some if r["reader"] == who), default=0) for who in READERS}
    held, out = {r["block"] for r in some if r["reader"] == "owner"}, []
    for r in some:
        size, agent = PLAN.get(r["block"], 0), r["reader"] == "agent"
        if size and (size < most[r["reader"]] or agent and size <= most["owner"]):
            continue
        if agent and r["block"] in held or any((r["block"], r["reader"]) == (x["block"], x["reader"]) for x in out):
            continue
        out.append(r)
    return out
