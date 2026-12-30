"""`bakehouse board` (BK73, the reply frame, F1): a project's boards, each one file `<records>/boards/<name>.md`.
Standard library only, Python 3.9 or later (a session start will read it). Run through bin/bakehouse. It writes nothing.

  bakehouse board [--json] [--repo <folder>]          every board with its state in force
  bakehouse board <name> [--json] [--repo <folder>]   one board, with its rows

A board file (<name>: 1 to 32 lower-case letters, digits or hyphens). The header lines may be in any order: the
order below is the usual one, and it is not checked.
  # <title>
  board: <name>                  the file's name
  source: records | command | tracker
  from: <one value>              records: `this file`, or a file inside the records; command: one of COMMANDS, or
                                 `count <name>`, a count the binding holds (bakehouse_counts.py); tracker: the
                                 tracker (the PM writes the rows: no tracker is fetched yet)
  shown: every reply | on demand
  state: on | paused | until     paused: not shown; until: shown, temporary. Both need `until:`
  until: <YYYY-MM-DD, or YYYY-MM-DDTHH:MMZ (UTC; a date alone is the start of that day)>   a pause needs one of
                                 these two; a temporary board (state until) may name a condition in words instead
  changed: <YYYY-MM-DD>
  words: <the owner's words that made or last changed it>
  decision: <decision id, or ->
  columns: | col | col |
  ## Rules     plain lines: how a row is written
  ## Rows      a table with the columns
`boards/lanes.md` is reserved: its `columns:` line holds the project's extra lanes columns. README.md is no board.
`bakehouse board lanes` and `bakehouse board README` say so (RESERVED); they do not say a file is missing.

Constraints (each is why a line is where it is):
  1. A fault never hides a board (expected (3)): a header that does not read, or a pause or temporary state with no
     `until:`, or a pause whose `until:` is not a date or a time that reads, reads as on, with one line saying why
     (in_force): a pause always ends by itself. read() and rows() never raise: one board whose
     rows cannot be read never hides another. Neither opens a path that is not a regular file (file_text): a
     FIFO's read would wait for a writer, and a hang hides every board.
  2. A board never holds a command line: `from:` of a command source is a name in COMMANDS, a closed list, run with
     no shell and --repo (not NO_REPO's), or `count <name>`: the board holds the name, the binding the command
     (BK90); any other value is a fault and nothing runs.
  3. A records source never reads outside the records worktree: the named file is resolved first (rows). It never
     reads more than FROM_MAX bytes and one of it either (the read is bounded, not a size check before it): a
     session start reads these rows.
  4. This module imports locator and bakehouse_counts only (the work orders' layer lines), and each lazily: locator
     in main, bakehouse_counts where a board names a count.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

FOLDER = "boards"  # in the records worktree
LANES = "lanes"  # boards/lanes.md: the project's extra lanes columns, not a board
RESERVED = ("README", LANES)  # names in boards/ that are not boards
UNREAD = "the file cannot be read"  # how the problem of a board whose file cannot be read starts
NAME = re.compile(r"[a-z0-9-]{1,32}")
HEADER = ("board", "source", "from", "shown", "state", "until", "changed", "words", "decision", "columns")
SOURCES = ("records", "command", "tracker")
SHOWN = ("every reply", "on demand")
STATES = ("on", "paused", "until")
THIS = "this file"
_SPEND = ["bash", str(HERE / "spend.sh")]
COMMANDS = {"spend status": [*_SPEND, "status"], "spend report": [*_SPEND, "report"],
            "spend orders": [*_SPEND, "orders"],
            "status": [sys.executable, str(HERE.parent / "bin" / "bakehouse"), "status"],
            "usage": [sys.executable, str(HERE.parent / "bin" / "bakehouse"), "usage"],
            "team": [sys.executable, str(HERE.parent / "bin" / "bakehouse"), "team"]}
NO_REPO = ("usage",)  # the COMMANDS that take no --repo: usage reads the session's record, not the project
TIMEOUT = 30  # seconds one command of a board may take
FROM_MAX = 1024 * 1024  # bytes (1 MB): a records `from:` file gives no rows past it; its read stops one byte on
TIME = re.compile(r"(\d{4}-\d{2}-\d{2})(?:T(\d{2}:\d{2})Z)?")


def count_name(b):
    """The name a command board's `from: count <name>` gives (BK90), or None."""
    m = re.fullmatch(f"count ({NAME.pattern})", b["from"] or "") if b["source"] == "command" else None
    return m and m.group(1)


def cells(line) -> list:
    """A table row's cells: `| a | b |` gives ["a", "b"]; a `\\|` is a bar inside a cell."""
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def row(cs) -> str:
    return "|" + "".join(f" {c} |" if c else " |" for c in cs)


def when(text):
    """The UTC time a `until:` value names, or None when it does not read as one (a temporary board's condition in
    words; under a pause that is a fault)."""
    m = TIME.fullmatch(text or "")
    try:
        return datetime.strptime(f"{m.group(1)}T{m.group(2) or '00:00'}", "%Y-%m-%dT%H:%M").replace(
            tzinfo=timezone.utc) if m else None
    except ValueError:
        return None


def file_text(path, most=None) -> tuple:
    """(a regular file's text, None), or (None, why it is not read). A path that is not a regular file (a FIFO, a
    device, a folder) is never opened: a read of a FIFO waits for a writer. With `most` (FROM_MAX, its one use) the read
    itself takes at most that many bytes and one more, so a file that grows after any size check is still bounded.
    Raises as a read does (OSError, UnicodeDecodeError)."""
    if not stat.S_ISREG(os.stat(path).st_mode):
        return None, "not a file"
    with open(path, "rb") as f:
        raw = f.read(-1 if most is None else most + 1)
    if most is not None and len(raw) > most:
        return None, "larger than 1 MB"
    return raw.decode("utf-8"), None


def table(lines) -> tuple:
    """(the heading's cells or None, the rows' cells) of the first table in the lines; its |---| line is dropped."""
    got = []
    for line in lines:
        if line.strip().startswith("|"):
            got.append(cells(line))
        elif got:
            break
    got = [r for r in got if not all(re.fullmatch(r":?-+:?", c) for c in r)]
    return (got[0] if got else None), got[1:]


def state_fault(b):
    """The one line saying why the state written does not count, or None (constraint 1)."""
    st = b["state"]
    if st is None:
        return "no `state:` line, so the board reads as on"
    if st not in STATES:
        return f"`state: {st}` is not one of {', '.join(STATES)}, so the board reads as on"
    if st != "on" and not b["until"]:
        return (f"`state: {st}` has no `until:`, so the board reads as on: a pause or a temporary board always names "
                "a date or a time; a temporary board may name a condition instead")
    if st == "paused" and when(b["until"]) is None:
        return (f"`state: paused` with `until: {b['until']}`: a pause needs a date or a time that reads (YYYY-MM-DD or "
                "YYYY-MM-DDTHH:MMZ), so the pause does not count and the board reads as on")
    return None


def read(path) -> dict:
    """One board file: its name, title, the ten header fields (columns as a list), rules, rows, and "problems", each
    a sentence; "faults" counts the problems in the header. Never raises."""
    path = Path(path)
    b = {"name": path.stem, "file": path.name, "title": path.stem, **{k: None for k in HEADER}, "rules": [],
         "rows": [], "problems": [], "faults": 0}
    bad, part, parts, body, titled = b["problems"], None, [], [], False
    try:
        got, why = file_text(path)
    except (OSError, UnicodeDecodeError) as e:
        got, why = None, e.__class__.__name__
    lines = (got or "").splitlines()
    if why:
        bad.append(f"{UNREAD} ({why})")
    if not NAME.fullmatch(b["name"]):
        bad.append(f"the file's name {b['name']} is not 1 to 32 lower-case letters, digits or hyphens")
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith("## "):
            part = s[3:].strip()
            parts.append(part)
            if part not in ("Rules", "Rows"):
                body.append(f"`## {part}` is not a part of a board (## Rules, then ## Rows)")
        elif part == "Rules":
            b["rules"] += [s] if s else []
        elif part == "Rows":
            body.append(s)
        elif part is None and s:
            m = re.fullmatch(r"([a-z]+):\s*(.*)", s)
            if s.startswith("# ") and not titled:
                b["title"], titled = s[2:].strip(), True
            elif not m:
                bad.append(f"line {n} of the header does not read: a header line is `<name>: <value>`")
            elif m.group(1) not in HEADER:
                bad.append(f"`{m.group(1)}:` is not a header line ({', '.join(HEADER)})")
            elif b[m.group(1)] is not None:
                bad.append(f"a second `{m.group(1)}:` line; the first one counts")
            else:
                b[m.group(1)] = m.group(2)
    rows_, body = body, [x for x in body if x.startswith("`## ")]
    if not bad or lines:
        if not titled:
            bad.append(f"no `# <title>` line; the name {b['name']} is its title")
        for k in ("until", "decision"):
            b[k] = "" if b[k] == "-" else b[k]
        for k in HEADER:
            if b[k] is None and k not in ("until", "state"):
                bad.append(f"no `{k}:` line")
            elif b[k] == "" and k in ("from", "words", "changed"):
                bad.append(f"`{k}:` is empty")
        if b["board"] and b["board"] != b["name"]:
            bad.append(f"`board: {b['board']}` is not the file's name ({b['name']})")
        for k, allowed in (("source", SOURCES), ("shown", SHOWN)):
            if b[k] and b[k] not in allowed:
                bad.append(f"`{k}: {b[k]}` is not one of {', '.join(allowed)}"
                           + ("; the board reads as shown in every reply" if k == "shown" else ""))
        if b["source"] == "command" and b["from"] and b["from"] not in COMMANDS and not count_name(b):
            bad.append(f"`from: {b['from']}` is not a command a board may name ({', '.join(COMMANDS)}, count <name>); "
                       "nothing runs")
        fault = state_fault(b)
        if fault:
            bad.append(fault)
        elif b["until"] and re.match(r"\d{4}-\d", b["until"]) and when(b["until"]) is None:
            bad.append(f"`until: {b['until']}` looks like a time but does not read (YYYY-MM-DD or YYYY-MM-DDTHH:MMZ)")
        if b["changed"] and not (TIME.fullmatch(b["changed"]) and len(b["changed"]) == 10 and when(b["changed"])):
            bad.append(f"`changed: {b['changed']}` is not a date (YYYY-MM-DD)")
        col = b["columns"] or ""
        b["columns"] = cells(col) if col.startswith("|") and col.endswith("|") and len(col) > 1 else []
        if col and not b["columns"]:
            bad.append("`columns:` names no column: write them as a table row, `| col | col |`")
    b["faults"] = len(bad)
    b["columns"] = b["columns"] or []
    bad += body + [f"no `## {p}` heading" for p in ("Rules", "Rows") if p not in parts and lines]
    head, b["rows"] = table(rows_)
    if not b["columns"]:  # the columns do not read: the rows are not judged against them
        return b
    if head is not None and head != b["columns"]:
        bad.append("the table's heading under `## Rows` is not the `columns:` line")
    bad += [f"row {i} has {len(r)} cells; the columns are {len(b['columns'])}" for i, r in enumerate(b["rows"], 1)
            if len(r) != len(b["columns"])]
    return b


def folder(project) -> Path:
    return Path(project.records) / FOLDER


def boards(project) -> list:
    """Every board of the project, read, in name order (none when boards/ is absent). README.md and the lanes file
    are not boards; a file with a name outside the form is still a board, with a problem (constraint 1)."""
    d = folder(project)
    files = sorted(d.glob("*.md"), key=lambda f: f.stem) if d.is_dir() else []
    return [read(f) for f in files if f.stem not in RESERVED]


def lanes_columns(project) -> list:
    """The project's extra lanes columns: the `columns:` line of boards/lanes.md, or none."""
    try:
        for line in (file_text(folder(project) / f"{LANES}.md")[0] or "").splitlines():
            if line.startswith("columns:"):
                return [c for c in cells(line[8:]) if c]
    except (OSError, UnicodeDecodeError):
        pass
    return []


def in_force(b, now=None) -> tuple:
    """(the state in force at `now`: on, paused or until; one line saying why, or None when it is the state written
    and nothing needs saying). `now` is a datetime (UTC when it has no zone; default: the clock). Constraint 1."""
    now = now or datetime.now(timezone.utc)
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    fault = state_fault(b)
    if fault or b["state"] == "on":
        return "on", fault
    t = when(b["until"])
    if b["state"] == "until":
        return "until", (f"its `until:` time {b['until']} has passed; it stays shown until the owner removes it or "
                         "sets a new one") if t and now >= t else None
    if b["faults"]:
        return "on", "its header does not read, so its pause does not count and the board reads as on"
    if t and now >= t:
        return "on", f"its pause ended at {b['until']}, so it is on again"
    return "paused", None


def rows(b, project, fetch=True, limit=None, session=None, count=None) -> tuple:
    """(rows as cells, a command's output lines or None, one line about them or None). fetch False: a command source
    runs nothing (the frame, read at a session start, names the command that prints them). `limit`: the seconds a
    command may take (None: TIMEOUT, read at each call); with none left it is not started. `session`: the session id
    the command's environment holds (None: the environment's own, if any). `count`: bakehouse_counts.counter's
    function for this print (None: one of its own, with `limit`). Never raises: rows that cannot be read are
    one line (constraint 1)."""
    if b["source"] == "command":
        argv, name = COMMANDS.get(b["from"]), count_name(b)
        if name:
            import bakehouse_counts
        if argv is None and (not name or bakehouse_counts.command(project, name)[1]):
            return [], None, None
        if not fetch:
            return [], None, f"`bakehouse board {b['name']}` prints its rows (what `{b['from']}` prints)"
        if name:
            count = count or bakehouse_counts.counter(project, None if limit is None else lambda: limit)
            got, why = count(name)
            return [], got or [], why and f"`{b['from']}`: {why}"
        if limit is not None and limit <= 0:
            return [], [], f"`{b['from']}` was not started: no time was left for it"
        repo = [] if b["from"] in NO_REPO else ["--repo", str(project.root)]
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        if session is not None:
            env["CLAUDE_CODE_SESSION_ID"] = session
        try:
            p = subprocess.run([*argv, *repo], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               timeout=TIMEOUT if limit is None else limit, env=env)
        except (OSError, ValueError, subprocess.SubprocessError) as e:  # ValueError: output that is not UTF-8
            return [], [], f"`{b['from']}` could not be run, or what it printed does not read ({e.__class__.__name__})"
        err = (p.stderr.strip().splitlines() or [""])[0]
        return [], p.stdout.splitlines(), (f"`{b['from']}` ended with exit {p.returncode}: {err}" if p.returncode
                                           else None)
    if b["source"] == "records" and b["from"] and b["from"] != THIS:
        try:  # the resolve too: a NUL byte is a ValueError, a symlink loop a RuntimeError (or an OSError)
            top = Path(project.records).resolve()
            f = (top / b["from"]).resolve()
            if top not in f.parents:
                return [], None, f"`from: {b['from']}` is outside the records: it is not read"
            got, why = file_text(f, FROM_MAX)
            if why:
                return [], None, f"`from:` {b['from']} is {why}: it is not read"
            return table(got.splitlines())[1], None, None
        except (OSError, ValueError, RuntimeError):
            return [], None, f"`from:` {b['from']} cannot be read"
    return b["rows"], None, ("the PM writes these rows: bakehouse does not fetch a tracker yet"
                             if b["source"] == "tracker" else None)


def data(b, project, now=None, fetch=True, limit=None, session=None, count=None) -> dict:
    """A board as data: its fields, rows, state in force (inForce, why) and problems. `limit`, `session` and `count`
    are rows()'s. A count the binding does not hold is one of the problems, whether or not a command is run."""
    state, why = in_force(b, now)
    got, output, note = rows(b, project, fetch, limit, session, count)
    problems, name = b["problems"], count_name(b)
    if name:
        import bakehouse_counts
        no = bakehouse_counts.command(project, name)[1]
        if no:
            problems = [*problems, f"`from: {b['from']}`: {no}; nothing runs"]
    return {"name": b["name"], "file": f"{FOLDER}/{b['file']}", "title": b["title"], **{k: b[k] for k in HEADER[1:]},
            "rules": b["rules"], "rows": got, "output": output, "note": note, "inForce": state, "why": why,
            "problems": problems}


def state_text(d) -> str:
    s = {"on": "on", "paused": f"paused until {d['until']}", "until": f"until {d['until']} (temporary)"}[d["inForce"]]
    return s if d["state"] == d["inForce"] else f"{s} (written: {d['state']})"


def unread(d):
    """The one plain line for a board whose file cannot be read (every field of it is empty), or None."""
    p = next((x for x in d["problems"] if x.startswith(UNREAD)), None)
    return p and f"{p}: {d['file']}; it reads as on, with nothing to show"


def render(d) -> str:
    """A board's data (what data() returns) as text: the frame prints the data it has already read."""
    if unread(d):
        return "\n".join([f"board {d['name']}: {unread(d)}"]
                         + [f"  problem: {x}" for x in d["problems"] if not x.startswith(UNREAD)])
    out = [f"board {d['name']}: {d['title']}",
           f"  state: {state_text(d)}; shown: {d['shown']}; source: {d['source']} ({d['from']}); changed: "
           f"{d['changed']}; decision: {d['decision'] or '-'}", f"  words: {d['words']}"]
    out += [f"  note: {x}" for x in [d["why"]] if x] + [f"  problem: {x}" for x in d["problems"] if x != d["why"]]
    out += [f"  columns: {row(d['columns'])}", "  rules:"] + [f"    {x}" for x in d["rules"]]
    if d["output"] is not None:
        out += [f"  rows (what `{d['from']}` prints):"] + [f"    {x}" for x in d["output"]]
    elif d["source"] != "command" or d["note"] is None:
        out += ["  rows:", f"    {row(d['columns'])}", "    |" + "---|" * len(d["columns"])]
        out += [f"    {row(r)}" for r in d["rows"]]
    return "\n".join(out + ([f"  rows: {d['note']}"] if d["note"] else []))


def beat_lines(d) -> list:
    """A board's data (what data() returns) as the lines the beat prints: its title, its rows (the table, or what the
    command printed), its note, and one line for each problem. A command's note says that it failed, so it stands in
    place of the rows: half of a print is not shown as the whole. A file that cannot be read is unread()'s one line, with
    no title and no table, as in render()."""
    if unread(d):
        return [unread(d)] + [f"problem: {x}" for x in d["problems"] if not x.startswith(UNREAD)]
    if d["source"] == "command":
        got = [] if d["note"] else d["output"] or []
    else:
        got = [row(d["columns"]), "|" + "---|" * len(d["columns"])] + [row(r) for r in d["rows"]]
    return ([d["title"]] + got + ([f"note: {d['note']}"] if d["note"] else [])
            + [f"problem: {x}" for x in d["problems"]])


def text(b, project, now=None, fetch=True) -> str:
    return render(data(b, project, now, fetch))


def main(argv, root=None) -> int:
    import locator
    ap = argparse.ArgumentParser(prog="bakehouse board", description="A project's boards (the reply frame).")
    ap.add_argument("name", nargs="?", help="one board, with its rows (default: every board with its state)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--repo", help="a folder in the project (default: the working folder)")
    a = ap.parse_args(argv)
    where = a.repo or Path.cwd()
    try:
        project = locator.find(where, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
    except locator.SetupNeeded as e:
        print(f"bakehouse: {e}", file=sys.stderr)
        return locator.SETUP_NEEDED
    if project is None:
        print(f"bakehouse board: {where}: no team here (no .team/binding.json)", file=sys.stderr)
        return locator.NO_TEAM
    got, head = boards(project), {"format": 1, "team": True, "project": str(project.root)}
    sys.stdout.reconfigure(errors="surrogateescape")
    if a.name is not None:
        b = next((x for x in got if x["name"] == a.name), None)
        if b is None:
            what = (f"{a.name} is a reserved name and is not a board ({FOLDER}/{LANES}.md holds the lanes table's "
                    f"extra columns, and {FOLDER}/README.md says what a board is)" if a.name in RESERVED
                    else f"no board {a.name} ({FOLDER}/{a.name}.md in the records)")
            print(f"bakehouse board: {what}; the boards here: {', '.join(x['name'] for x in got) or 'none'}",
                  file=sys.stderr)
            return 1
        print(json.dumps({**head, "board": data(b, project)}, ensure_ascii=False, indent=2) if a.json
              else text(b, project))
        return 0
    extra = lanes_columns(project)
    if a.json:
        print(json.dumps({**head, "present": folder(project).is_dir(), "lanesColumns": extra,
                          "boards": [data(b, project, fetch=False) for b in got]}, ensure_ascii=False, indent=2))
        return 0
    if not folder(project).is_dir():
        print(f"bakehouse board: no boards here: {folder(project)}/ is absent. A board is a file there, <name>.md; "
              f"the examples and their README are in {HERE.parent / 'templates' / FOLDER}")
    for b in got:
        d = data(b, project, fetch=False)
        gone = unread(d)
        more = [x for x in d["problems"] if x != d["why"] and not x.startswith(UNREAD)]
        print(f"{d['name']}: {gone}" if gone
              else f"{d['name']}: {state_text(d)}; shown {d['shown']}; source {d['source']}; {d['title']}")
        for x in [d["why"]] if d["why"] and not gone else []:
            print(f"  {x}")
        if more:
            print(f"  {len(more)} problem{'s' if len(more) != 1 else ''}: `bakehouse board {d['name']}` prints "
                  f"{'them' if len(more) != 1 else 'it'}")
    if extra:
        print(f"{LANES}: the lanes table's extra columns: {row(extra)}")
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_board.py is the `bakehouse board` command: run it as bin/bakehouse board ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse board)", file=sys.stderr)
    sys.exit(2)
