"""`bakehouse plan` (BK80, the reply frame, work order 1 of 5): a project's plan is one tree file, `<records>/plan.md`,
with the owner's aim as its root. Standard library only, Python 3.9 or later (a session start will read it). Run
through bin/bakehouse. It writes nothing.

  bakehouse plan [--size 1|2|3] [--repo <folder>]     the aim, the rule, the measures, then the tree at a size
                                                      (default 3)

The plan file. The header lines may be in any order; the tree's lines are in the order they are shown:
  # <title>                      optional
  aim: <the owner's words>
  said: <YYYY-MM-DD>             the date of the aim's words
  decision: <decision id>
  rule: <the owner's words>      optional: printed as written, after the aim (BK90)
  measure: <one line: the number, and what last moved it>     up to 5, printed in file order (BK90)
  measured: <YYYY-MM-DD>
  done: <when it is done>        optional
  count: <name>                  optional: the count of the binding that gives the number (bakehouse_counts.py)
`measured:`, `done:` and `count:` belong to the nearest `measure:` line above, or to the first measure when none is
above.
  ## Tree
  - <words>                      a node of level 1; each level under it is two spaces more
    serves: <a few words>        optional: under its node, one level deeper than it
    - <words> <- in hand         ` <- in hand` at the end of a node's line marks a step in hand
The file holds no branch characters: the view draws them.

The pattern is MVC. The file is the model: the project writes it, and the aim's words are the owner's. tree() is the
one reader of it, as data. kept() is the controller: the size cut lives there, and no other code decides a size.
lines() is the one view, and text() is its lines: an agent reads them in its context and the owner reads them in a
reply. session_text() is that view for a session start: one heading line, then the largest of four cuts that fits
its limit, each cut with one line naming `bakehouse plan --size 3`: the whole tree; levels 1 and 2 with each path to
a step in hand; the paths alone (size 1); the paths cut from the end at a line end. The aim, the rule and the measures
are the first lines, so they go last.

The three sizes. Every size prints the aim, then the rule, then each measure, then its nodes, then the problems:
  3   every node
  2   every node of level 1 or 2
  1   each node in hand with its ancestors; with no node in hand, what 2 shows and `step in hand: not marked`; with
      two or more, every path, ancestors shared, and `<n> steps in hand`

Constraints (each is why a line is where it is):
  1. A fault never hides the tree (expected (4)). A line whose level does not read (an indent that is not two spaces
     a level, a tab, a jump of two levels) is kept, one level under the nearest line above it whose level read (level
     1 when there is none), so such lines never step down one after the other; a line under `## Tree` that is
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
  5. The view draws a node's branch characters from the nodes a size keeps, so a kept node's parent is always kept
     (kept). kept() and lines() pass over the nodes a fixed number of times: a file of MOST bytes can hold thousands
     of nodes, and a pass per node would take minutes.
  6. Every print is bounded, as the read is: at most SHOWN problem lines at any size, then one line with the count of
     the rest; and no size prints more than PRINT_MOST characters (fit): a longer print is cut at a line end, with
     one line saying so. lines() gives one line at a time, so a print that is cut is never built whole.
  7. An output that cannot hold the box characters still gets the tree (for_output): the view draws it with plain
     ASCII branch characters, and a character of the plan's words that the output cannot hold is replaced, never
     dropped. A print never ends with an encoding error. The view alone knows the two sets of characters.
  8. Nothing is kept at module level, on disk or between runs.
  9. This module imports the standard library, locator and bakehouse_counts only (the work orders' layer lines), the
     two of bakehouse lazily in main: a session start that reads a plan loads no more than it does today.
 10. The view runs no program: it is handed the function that gives a count by its name (BK90). With none, as at a
     session start, a measure that names a count says the next prompt counts it.
"""

from __future__ import annotations

import argparse
import itertools
import os
import re
import stat
import sys
from pathlib import Path

FILE = "plan.md"  # at the top of the records worktree
MEASURE = ("measure", "measured", "done", "count")  # the lines of one measure
MEASURES = 5  # the measures a plan may hold
NUMBER = 200  # characters of a count's first line that a measure prints
HEADER = ("aim", "said", "decision", "rule", *MEASURE)
PART = "Tree"
SERVES = "serves:"
MARK = " <- in hand"  # at the end of the line of a step in hand
MOST = 65536  # bytes of the file that are read
SIZES = (1, 2, 3)
SHOWN = 5  # problem lines a print shows
PRINT_MOST = 262144  # characters a print of any size holds
# shortcut: the harness's own limit on a hook's output is not measured; measure it before a frame print joins the tree
LIMIT = 6000  # characters of session_text
BOX, PLAIN = ("├─ ", "└─ ", "│  "), ("|- ", "`- ", "|  ")  # a branch, the last branch, a level that goes on
EXAMPLE = Path(__file__).resolve().parent.parent / "templates" / FILE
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


def level_of(indent, above, read) -> tuple:
    """(the level an indent gives, None), or (one level under the nearest node above whose level read, why the indent
    does not read): constraint 1. `above` is the level of the node above and `read` the level of the nearest node
    above whose level read; each is 0 when there is none (the aim is the root)."""
    n = len(indent)
    if indent.strip(" "):
        why = "its indent holds a tab or another character that is not a space"
    elif n % 2:
        why = f"an indent of {n} spaces is not two spaces per level"
    elif n // 2 > above:
        why = f"level {n // 2 + 1} straight under level {above}, a jump of {n // 2 + 1 - above} levels"
    else:
        return n // 2 + 1, None
    return read + 1, why


def tree(project) -> dict:
    """The project's plan as data, the one reader of it: "file" (the path), "present" (False when there is no such
    path), "title", the header values (HEADER; None when not named; the four of MEASURE are the first measure's),
    "more" (the second to the fifth measure, each a dict of MEASURE), "nodes" in file order (each "level", "words",
    "serves", "inHand") and "problems", each a sentence. Never raises (constraints 1 to 4)."""
    path = Path(project.records) / FILE
    t = {"file": str(path), "present": True, "title": None, **{k: None for k in HEADER}, "more": [], "nodes": [],
         "problems": []}
    nodes, bad, at = t["nodes"], t["problems"], t  # at: the measure that a line of MEASURE belongs to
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
    part, parts, sound, read = None, [], True, 0  # sound: the level of the node above read; read: the last that did
    for n, line in enumerate(raw.decode("utf-8-sig", "replace").split("\n"), 1):
        s = line.strip()
        if s.startswith("## "):
            part = s[3:].strip()
            parts.append(part)
            if part != PART:
                shown = part if len(part) <= 80 else part[:80] + "..."  # a long heading must not fill a print
                bad.append(f"line {n}: `## {shown}` is not a part of a plan (## {PART}), so its lines are not read")
        elif not s:
            continue
        elif part is None:
            m = re.fullmatch(r"([a-z]+):\s*(.*)", s)
            if s.startswith("# ") and t["title"] is None:
                t["title"] = s[2:].strip()
            elif not m or m.group(1) not in HEADER:
                bad.append(f"line {n} of the header does not read: a header line is one of "
                           + ", ".join(f"{k}:" for k in HEADER))
            elif m.group(1) == "measure" and at["measure"] is not None:  # the next measure
                at = dict.fromkeys(MEASURE)
                at["measure"] = m.group(2)
                if len(t["more"]) < MEASURES - 1:
                    t["more"].append(at)
                else:  # `at` is held by nothing, so the lines under this one are dropped with it
                    bad.append(f"line {n}: a plan takes up to {MEASURES} `measure:` lines, so this one and the "
                               "`measured:`, `done:` and `count:` lines under it are not read")
            else:
                into = at if m.group(1) in MEASURE else t
                if into[m.group(1)] is not None:
                    bad.append(f"line {n}: a second `{m.group(1)}:` line; the first one counts")
                else:
                    into[m.group(1)] = m.group(2)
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
            level, why = level_of(indent, nodes[-1]["level"] if nodes else 0, read)
            words, sound, read = s[2:].strip() if s.startswith("- ") else "", why is None, read if why else level
            hand = words.endswith(MARK)
            if not words:
                words = s
                bad.append(f"line {n}: neither a node (`- <words>`) nor a `{SERVES}` line, so it is kept as a node "
                           "with its words as written")
            elif why:
                bad.append(f"line {n}: its level does not read ({why}), so it is shown at level {level}: one level "
                           "under the nearest line above it whose level read, or level 1 when there is none")
            nodes.append({"level": level, "words": words[:-len(MARK)].rstrip() if hand else words, "serves": None,
                          "inHand": hand})
    for i, d in enumerate((t, *t["more"]), 1):
        if (d["count"] or d["done"]) and not d["measure"]:
            bad.append(f"measure {i} has a `count:` or `done:` line and no words on a `measure:` line, so it reads as "
                       "not named and neither line is used")
    if PART not in parts:
        bad.append(f"no `## {PART}` heading, so the plan has no node")
    for d, keys in ((t, HEADER), *((x, MEASURE) for x in t["more"])):
        for k in keys:
            d[k] = d[k] or None
    return t


def kept(nodes, size, paths=False) -> list:
    """The controller, the one place a size is decided: the indexes of the nodes a size shows, in file order. A kept
    node's parent is kept (constraint 5). `paths` (session_text's second cut) adds to size 2 what size 1 shows."""
    if size not in SIZES or size is True:
        raise ValueError(f"a plan's size is 1, 2 or 3, not {size!r}")
    if size == 3:
        return list(range(len(nodes)))
    low = [i for i, n in enumerate(nodes) if n["level"] <= 2]
    if size == 2 and not paths:
        return low
    hand, above = set(), []  # above: the index of the node above this one at each level, the nearest last
    for i, n in enumerate(nodes):
        del above[n["level"] - 1:]
        above.append(i)
        if n["inHand"]:
            for j in reversed(above):  # an ancestor already kept has its own ancestors kept
                if j in hand:
                    break
                hand.add(j)
    return sorted(hand.union(low) if size == 2 else hand) or low


def measure(m, count) -> str:
    """One measure as its line: the first of these that fits decides. `count` is None at a session start."""
    if not m["measure"]:
        return "measure: not named"
    if not m["count"]:
        known = f" ({m['measured'] or 'date not named'})"
    elif count is None:
        known = ": not counted at a session start (the next prompt counts it)"
    else:
        got, why = count(m["count"])
        number = got[0].strip()[:NUMBER] if got else ""
        known = f": {number} (counted now)" if number else f": not counted ({why or 'it printed no number'})"
    return f"measure: {m['measure']}{known}" + (f"; done when {m['done']}" if m["done"] else "")


def lines(t, size, paths=False, plain=False, count=None):
    """The view: the lines of a plan (what tree() returns) at a size, one at a time. `plain`: the branch characters
    are ASCII (constraint 7). `count`: the function that gives a count by its name (constraint 10)."""
    nodes, (branch, end_, bar) = t["nodes"], PLAIN if plain else BOX
    shown = [nodes[i] for i in kept(nodes, size, paths)]
    yield (f"aim: {t['aim']} (the owner's words, {t['said'] or 'date not named'}, "
           f"{t['decision'] or 'decision not named'})" if t["aim"] else "aim: not named")
    if t["rule"]:
        yield f"rule: {t['rule']}"
    for m in (t, *t["more"]):
        yield measure(m, count)
    last, later = [], []  # later[level]: a line shown further down is this line's sibling at that level
    for n in reversed(shown):
        del later[n["level"] + 1:]
        later += [False] * (n["level"] + 1 - len(later))
        last.append(not later[n["level"]])
        later[n["level"]] = True
    bars = []  # the branch characters of the levels above the line
    for n, end in zip(shown, reversed(last)):
        del bars[n["level"] - 1:]
        yield ("".join(bars) + (end_ if end else branch) + f"{n['words']} (serves: {n['serves'] or 'not named'})"
               + (" <- the step in hand" if n["inHand"] else ""))
        bars.append("   " if end else bar)
    hands = sum(n["inHand"] for n in nodes)
    if size == 1 and hands != 1:
        yield f"{hands} steps in hand" if hands else "step in hand: not marked"
    for x in t["problems"][:SHOWN]:
        yield f"problem: {x}"
    if len(t["problems"]) > SHOWN:
        yield f"{len(t['problems']) - SHOWN} more problems are not printed: a print shows the first {SHOWN}"


def fit(some, room, says=None):
    """The lines joined, when that is no longer than `room` characters. Else None; or, with `says`, the first lines
    that leave room for it, then `says` as the last line: a cut at a line end. It reads one line at a time and stops
    at the first that does not fit (constraint 6)."""
    out, used = [], -1  # used: the length of the lines so far, joined
    for line in some:
        if used + 1 + len(line) > room:
            if says is None:
                return None
            while out and used + 1 + len(says) > room:
                used -= len(out.pop()) + 1
            return "\n".join(out + [says])[:room]
        out.append(line)
        used += len(line) + 1
    return "\n".join(out)


def for_output(stream, make):
    """What make(plain) gives, for an output stream (constraint 7): with the box characters when the stream's encoding
    holds them, else in the plain form; either way each character the stream cannot hold is replaced. None stays
    None."""
    name = getattr(stream, "encoding", None) or "utf-8"
    try:
        "".join(BOX).encode(name)
        got = make(False)
    except LookupError:  # an encoding this Python does not know
        name, got = "ascii", make(True)
    except UnicodeEncodeError:
        got = make(True)
    return got and got.encode(name, "replace").decode(name, "replace")


def text(project, size, plain=False, count=None) -> str:
    """The project's plan at a size (1, 2 or 3), or one line when it has no plan file."""
    t = tree(project)
    if not t["present"]:
        return (f"bakehouse plan: no plan here: {t['file']} is absent. A plan is one file, the owner's aim and a tree "
                f"of the work under it; the example is {EXAMPLE}")
    return fit(lines(t, size, plain=plain, count=count), PRINT_MOST,
               f"(cut at {PRINT_MOST:,} characters, at a line end: the rest of the plan is not printed)")


def session_text(project, limit=LIMIT, plain=False):
    """The plan for a session start: None when there is no path <records>/plan.md; else one heading line, then the
    largest cut that fits. Never longer than `limit` characters, its says-so line included, and it never raises into
    a hook. Each cut is read one line at a time and left at the first line that does not fit (constraint 6)."""
    try:
        t = tree(project)
        if not t["present"]:
            return None
        head, of = [f"The plan ({t['file']}; `bakehouse plan` prints it):"], len(t["nodes"])
        more = "`bakehouse plan --size 3` prints every node)"
        for size, paths, says in ((3, False, None), (2, True, "levels 1 and 2 and each path to a step in hand"),
                                  (1, False, "size 1")):
            says = says and f"(cut to {says}, {len(kept(t['nodes'], size, paths))} of {of} nodes: {more}"
            got = fit(itertools.chain(head, lines(t, size, paths, plain)), limit - (len(says) + 1 if says else 0))
            if got is not None:
                return got + (f"\n{says}" if says else "")
        # the last cut: size 1 with its line did not fit, so this is always cut, and its own line is the last
        return fit(itertools.chain(head, lines(t, 1, plain=plain), [says]), limit,
                   f"(cut at {limit:,} characters, at a line end: {more}")
    except Exception as e:  # noqa: BLE001 - a notice never stops a session
        head, tail = "bakehouse plan: the plan could not be read (", "): run `bakehouse plan`"
        return (head + repr(e)[:max(limit - len(head) - len(tail), 0)] + tail)[:limit]


def main(argv, root=None) -> int:
    import bakehouse_counts
    import locator
    ap = argparse.ArgumentParser(prog="bakehouse plan", description="The project's plan: the aim, then the tree.")
    ap.add_argument("--size", type=int, choices=SIZES, default=3,
                    help="3: every node (the default); 2: levels 1 and 2; 1: each step in hand with its ancestors")
    ap.add_argument("--repo", help="a folder in the project (default: the working folder)")
    a = ap.parse_args(argv)
    where = a.repo or Path.cwd()
    try:
        project = locator.find(where, {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
    except locator.SetupNeeded as e:
        print(f"bakehouse: {e}", file=sys.stderr)
        return locator.SETUP_NEEDED
    if project is None:
        print(f"bakehouse plan: {where}: no team here (no .team/binding.json)", file=sys.stderr)
        return locator.NO_TEAM
    count = bakehouse_counts.counter(project)
    print(for_output(sys.stdout, lambda plain: text(project, a.size, plain, count)))
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_plan.py is the `bakehouse plan` command: run it as bin/bakehouse plan ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse plan)", file=sys.stderr)
    sys.exit(2)
