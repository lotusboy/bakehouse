"""The plan (BK80, the reply frame, work order 1 of 5): a project's plan is one tree file, `<records>/plan.md`, with
the owner's aim as its root. Standard library only, Python 3.9 or later (a session start will read it). It writes
nothing.

The plan file. The header lines may be in any order; the tree's lines are in the order they are shown:
  # <title>                      optional
  aim: <the owner's words>
  said: <YYYY-MM-DD>             the date of the aim's words
  decision: <decision id>
  measure: <one line: the number, and what last moved it>
  measured: <YYYY-MM-DD>
  ## Tree
  - <words>                      a node of level 1; each level under it is two spaces more
    serves: <a few words>        optional: under its node, one level deeper than it
    - <words> <- in hand         ` <- in hand` at the end of a node's line marks a step in hand
The file holds no branch characters: the view draws them.

The pattern is MVC. The file is the model: the project writes it, and the aim's words are the owner's. tree() is the
one reader of it, as data.

Constraints (each is why a line is where it is):
  1. A fault never hides the tree (expected (4)). A line whose level does not read (an indent that is not two spaces
     a level, a tab, a jump of two levels) is kept, one level under the line above it; a line under `## Tree` that is
     neither a node nor `serves:` is kept as a node with its words as written; an unknown `## ` part is not read.
     Each is one problem, a sentence that names its line number.
  2. tree() never raises, and a session start reads it, so it never waits either. It never opens a path that is not
     a regular file (file_bytes): a FIFO's open waits for a writer, and the session-start hook has no time limit of
     its own. A link is not a regular file and is never followed (lstat): the records come from other machines, and
     a link could name any file on this one. The open does not wait and follows no link, and the handle is judged
     again, because the path may change after the first look.
  3. It never reads more than MOST bytes, in one read: a file over that is read to the last line end inside them,
     and one problem says the rest is not read. The header is at the top, so the aim survives.
  4. A `serves:` line belongs to the node line above it, whatever its own indent. An indent that is not one level
     deeper than that node is one problem; under a node whose own level did not read it is not judged.
  5. Nothing is kept at module level, on disk or between runs.
  6. This module imports the standard library only.
"""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

FILE = "plan.md"  # at the top of the records worktree
HEADER = ("aim", "said", "decision", "measure", "measured")
PART = "Tree"
SERVES = "serves:"
MARK = " <- in hand"  # at the end of the line of a step in hand
MOST = 65536  # bytes of the file that are read
FLAGS = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)  # the open: constraint 2


def file_bytes(path) -> tuple:
    """(the first MOST bytes of a regular file, whether it holds more), or (None, False) for a path that is not a
    regular file: it is never opened (constraints 2 and 3). Raises as a read does (OSError; a ValueError for a NUL
    byte in the path)."""
    if not stat.S_ISREG(os.lstat(path).st_mode):
        return None, False
    fd = os.open(path, FLAGS)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OSError(f"{path} is not a regular file any more")
        raw = os.read(fd, MOST)
        return raw, st.st_size > len(raw)
    finally:
        os.close(fd)


def level_of(indent, above) -> tuple:
    """(the level an indent gives, None), or (one level under the line above, why the indent does not read):
    constraint 1. `above` is the level of the node above, 0 when there is none (the aim is the root)."""
    n = len(indent)
    if indent.strip(" "):
        why = "its indent holds a tab or another character that is not a space"
    elif n % 2:
        why = f"an indent of {n} spaces is not two spaces per level"
    elif n // 2 > above:
        why = f"level {n // 2 + 1} straight under level {above}, a jump of {n // 2 + 1 - above} levels"
    else:
        return n // 2 + 1, None
    return above + 1, why


def tree(project) -> dict:
    """The project's plan as data, the one reader of it: "file" (the path), "present" (False when there is no such
    path), "title", the five header values (None when not named), "nodes" in file order (each "level", "words",
    "serves", "inHand") and "problems", each a sentence. Never raises (constraints 1 to 4)."""
    path = Path(project.records) / FILE
    t = {"file": str(path), "present": True, "title": None, **{k: None for k in HEADER}, "nodes": [], "problems": []}
    nodes, bad = t["nodes"], t["problems"]
    try:
        raw, more = file_bytes(path)
    except (FileNotFoundError, NotADirectoryError):
        t["present"] = False
        return t
    except (OSError, ValueError) as e:
        bad.append(f"{path} cannot be read ({e.__class__.__name__})")
        return t
    if raw is None:
        bad.append(f"{path} is not a regular file, so it is not opened")
        return t
    if more:
        raw = raw[:raw.rfind(b"\n") + 1]
        bad.append(f"the file is larger than {MOST:,} bytes: the first {MOST:,} are read, to the last line end, and "
                   "the rest is not read")
    part, parts, sound = None, [], True  # sound: the level of the node above read
    for n, line in enumerate(raw.decode("utf-8", "replace").split("\n"), 1):
        s = line.strip()
        if s.startswith("## "):
            part = s[3:].strip()
            parts.append(part)
            if part != PART:
                bad.append(f"line {n}: `## {part}` is not a part of a plan (## {PART}), so its lines are not read")
        elif not s:
            continue
        elif part is None:
            m = re.fullmatch(r"([a-z]+):\s*(.*)", s)
            if s.startswith("# ") and t["title"] is None:
                t["title"] = s[2:].strip()
            elif not m or m.group(1) not in HEADER:
                bad.append(f"line {n} of the header does not read: a header line is one of "
                           + ", ".join(f"{k}:" for k in HEADER))
            elif t[m.group(1)] is not None:
                bad.append(f"line {n}: a second `{m.group(1)}:` line; the first one counts")
            else:
                t[m.group(1)] = m.group(2)
        elif part == PART:
            indent = re.match(r"\s*", line).group()
            if s.startswith(SERVES) and nodes:  # constraint 4
                if sound and indent != "  " * nodes[-1]["level"]:
                    bad.append(f"line {n}: this `{SERVES}` line is not indented one level deeper than the node above "
                               "it; it is read as that node's")
                if nodes[-1]["serves"] is None:
                    nodes[-1]["serves"] = s[len(SERVES):].strip() or None
                else:
                    bad.append(f"line {n}: a second `{SERVES}` line for one node; the first one counts")
                continue
            level, why = level_of(indent, nodes[-1]["level"] if nodes else 0)
            words, sound = s[2:].strip() if s.startswith("- ") else "", why is None
            hand = words.endswith(MARK)
            if not words:
                words = s
                bad.append(f"line {n}: neither a node (`- <words>`) nor a `{SERVES}` line, so it is kept as a node "
                           "with its words as written")
            elif why:
                bad.append(f"line {n}: its level does not read ({why}), so it is shown at level {level}, one level "
                           "under the line above it")
            nodes.append({"level": level, "words": words[:-len(MARK)].rstrip() if hand else words, "serves": None,
                          "inHand": hand})
    if PART not in parts:
        bad.append(f"no `## {PART}` heading, so the plan has no node")
    for k in HEADER:
        t[k] = t[k] or None
    return t
