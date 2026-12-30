"""The base of a dispatch (BK76): the model family and the effort of the session that dispatches. The one adapter
that knows Claude Code's fields: a hook's input, the session's transcript, and the last-base file it keeps. The
formula that uses the base is role_levels.py, which reads none of these. Standard library only.

read(d) takes a hook's input and gives the base with each value's source. Each of the two values comes from the first
source that gives it, so the two may come from different sources:

  1. "input": the input's own `model` (an exact id; the base is the ladder word it holds) and `effort.level`. Used
     only when the input holds no `agent_id` and no `agent_type`: inside a subagent the input's `model` is the
     subagent's, so a nested dispatch starts at source 2.
  2. "transcript": the last row of the file at the input's `transcript_path` (the session's file, inside a subagent
     too) whose `type` is assistant, whose `isSidechain` is not true, that has no `agentId`, whose `message.model`
     holds a ladder word and whose `effort` is a level. A row is used only when it has both. The file is read from its
     end: 1 MB first, doubling to 8 MB, then given up (one row measured 677,759 bytes, and a session file 577 MB).
  3. "default": opus and high.

Nothing here raises for a base that cannot be read, and no dispatch is refused for one. When a real source gave a
value, the base is written to pm-base.json in the machine folder (locator.machine_dir, as spend.start_up_file finds
it), for a view that runs outside a hook; last() reads it. A default base is never written, so the file always holds
what a session really had. Only a dispatch writes it: the session start reads with write=False.

Named limit (the work order's expected 9): when the input gives no model, the first dispatch after a model change may
read the old base from the transcript.
"""
import datetime
import json
import os

import locator
import role_levels

DEFAULT = ("opus", "high")
FILE = "pm-base.json"
FIRST_READ = 1 << 20  # bytes of the transcript's end read first
LAST_READ = 8 << 20  # the read doubles up to this, then the transcript is given up


def own_row(line):
    """(exact model id, effort) when line is a transcript row the base can be read from, else None."""
    try:
        r = json.loads(line)
    except ValueError:
        return None
    if not isinstance(r, dict) or r.get("type") != "assistant" or r.get("isSidechain") is True \
            or r.get("agentId") is not None:
        return None
    msg = r.get("message")
    model = msg.get("model") if isinstance(msg, dict) else None
    if role_levels.family(model) and r.get("effort") in role_levels.EFFORTS:
        return model, r["effort"]
    return None


COMPACTED = (None, None)  # size_row: a compaction of the session's own chain; no row before it gives the size now
CONTEXT = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def size_row(line):
    """(exact model id, the context's tokens) when line is a turn's row of the session's own chain, COMPACTED when it
    is that chain's compaction row, else None. The context is the sum of CONTEXT. A row with no tokens is no turn:
    Claude Code writes such rows itself (model "<synthetic>")."""
    try:
        r = json.loads(line)
    except ValueError:
        return None
    if not isinstance(r, dict) or r.get("isSidechain") is True or r.get("agentId") is not None:
        return None
    if r.get("type") == "system" and r.get("subtype") == "compact_boundary":
        return COMPACTED
    msg = r.get("message") if r.get("type") == "assistant" else None
    if not isinstance(msg, dict):
        return None
    model, usage = msg.get("model"), msg.get("usage")
    if not isinstance(model, str) or not isinstance(usage, dict):
        return None
    size = sum(v for v in map(usage.get, CONTEXT) if type(v) is int)
    return (model, size) if size > 0 else None


def last_row(path, judge):
    """The first truthy value judge gives for a line of the transcript at path, the lines taken from the file's end; None
    when it gives none in the last LAST_READ bytes, or the file cannot be read. read() judges with own_row,
    compact_support.py with size_row."""
    if not isinstance(path, str):  # a number would be read as an open file descriptor
        return None
    try:
        size, n = os.path.getsize(path), FIRST_READ
        with open(path, "rb") as f:
            while True:
                start = max(0, size - n)
                f.seek(start)
                lines = f.read(size - start).split(b"\n")
                # a read that starts inside the file starts inside a row: that piece is left to the next, larger read
                for line in reversed(lines[1:] if start else lines):
                    row = judge(line)
                    if row:
                        return row
                if not start or n >= LAST_READ:
                    return None
                n *= 2
    except (OSError, ValueError):
        return None


def read(d, write=True):
    """The base for the hook input d: {"id": the exact model id or None, "model": its family, "effort": the level,
    "modelSource" and "effortSource": "input", "transcript" or "default"}. Kept by keep() when a real source gave a
    value, unless write is False: a session start reads the base and does not keep it, so that the file holds only
    what a dispatch read."""
    d = d if isinstance(d, dict) else {}
    model = effort = None  # (value, source), once a source gives it
    if not d.get("agent_id") and not d.get("agent_type"):
        if role_levels.family(d.get("model")):
            model = (d["model"], "input")
        e = d.get("effort")
        e = e.get("level") if isinstance(e, dict) else None
        if e in role_levels.EFFORTS:
            effort = (e, "input")
    if model is None or effort is None:
        row = last_row(d.get("transcript_path"), own_row)
        if row:
            model, effort = model or (row[0], "transcript"), effort or (row[1], "transcript")
    base = {"id": model[0] if model else None,
            "model": role_levels.family(model[0]) if model else DEFAULT[0],
            "effort": effort[0] if effort else DEFAULT[1],
            "modelSource": model[1] if model else "default",
            "effortSource": effort[1] if effort else "default"}
    if write and (model or effort):
        keep(base, d)
    return base


def last_file():
    return locator.machine_dir(os.environ) / FILE


def keep(base, d):
    """Write base to the last-base file, with the time, and the session id and cwd of the input d. A write that fails
    is passed over: the file serves a view, and its time shows its age."""
    try:
        out = last_file()
        out.parent.mkdir(parents=True, exist_ok=True)
        # shortcut: a plain write, so two dispatches at once may leave a torn file and last() then gives None until
        # the next dispatch; upgrade to a write beside it and a rename if the view ever shows that
        out.write_text(json.dumps({**base, "time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                                   "session": d.get("session_id"), "cwd": d.get("cwd")}) + "\n", encoding="utf-8")
    except (OSError, TypeError, ValueError):
        pass


def last():
    """The base keep() wrote last on this machine, with its time, session and cwd; None when there is no such file,
    or it does not hold a base on the two ladders."""
    try:
        b = json.loads(last_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(b, dict) and b.get("model") in role_levels.MODELS and b.get("effort") in role_levels.EFFORTS:
        return b
    return None
