"""`bakehouse frame` (BK73, the reply frame, F1): the parts of a PM's reply, then the project's boards that are on
and shown in every reply. Standard library only, Python 3.9 or later (a session start will read session_text). Run
through bin/bakehouse. It writes nothing.

  bakehouse frame [--json] [--repo <folder>]

The frame's one definition is runtime/reply-frame.json (DEFINITION): six parts in order, each with an id, the marker
text a reply carries and when it is shown. No copy of it goes into a project's records. A project's own are its
boards and its extra lanes columns (runtime/bakehouse_board.py).

Constraints (each is why a line is where it is):
  1. frame() is the one reader of what a reply holds now; text, --json and session_text are built from it, so a
     session start and a later reply check read the same thing, and a frame reads each board file once and, for each
     board, its `from:` file once. That is one read per board: two boards that name one file read it twice. A
     paused or an on-demand board's `from:` file is read too, though no row of it is shown.
  2. In the frame a command board runs nothing (fetch=False): a session start reads this text, and it names the
     command that prints the rows.
  3. session_text never raises into a hook, returns None when <records>/boards/ is absent (a project that has not
     taken the boards sees no change), and is never longer than LIMIT characters, its says-so line and its error line
     included: a longer text is cut at a line end, and its last line then says so. The cut is from the end, so
     text() names the boards on demand, paused and on the beat before any board's rows: a cut never drops them.
  4. This module imports bakehouse_board and locator only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bakehouse_board as board  # noqa: E402

DEFINITION = HERE / "reply-frame.json"
# shortcut: the harness's own limit on a hook's output is not measured; measure it when a session start prints this
LIMIT = 6000  # characters of session_text


def parts() -> list:
    """The frame's parts, in order, from its one definition."""
    return json.loads(DEFINITION.read_text(encoding="utf-8"))["parts"]


def frame(project, now=None) -> dict:
    """What a reply holds now (constraint 1): parts (the lanes marker with the project's extra columns), boards
    (each on and shown in every reply, as data, with the marker a reply carries for it), onDemand, paused and onBeat
    (the boards the beat prints: none of their rows is here)."""
    ps = [dict(p) for p in parts()]
    title = next(p["marker"] for p in ps if p["id"] == "boards")
    for p in ps:
        if p["id"] == "lanes":
            p["marker"] += "".join(f" {c} |" for c in board.lanes_columns(project))
    out = {"parts": ps, "present": board.folder(project).is_dir(), "boards": [], "onDemand": [], "paused": [],
           "onBeat": []}
    for b in board.boards(project):
        d = board.data(b, project, now, fetch=False)
        if d["inForce"] == "paused":
            out["paused"].append({"name": d["name"], "until": d["until"]})
        elif d["shown"] == "on demand":
            out["onDemand"].append(d["name"])
        elif board.beat_loops(d) is not None:
            out["onBeat"].append({"name": d["name"], "loops": board.beat_loops(d)})
        else:
            out["boards"].append(dict(d, marker=title.replace("<title>", d["title"])))
    return out


def text(project, now=None) -> str:
    f = frame(project, now)
    out = [f"The reply frame (built into bakehouse; its one definition is runtime/{DEFINITION.name}). A reply has "
           "these parts, in this order:"]
    for n, p in enumerate(f["parts"], 1):
        mark = f"marker `{p['marker']}`" if p["marker"] else p.get("place", "")
        out.append(f"{n}. {p['id'].replace('-', ' ')} (shown: {p['shown']}; {mark}): {p.get('holds', '')}")
    if not f["present"]:
        out += ["", f"No boards here: {board.folder(project)}/ is absent."]
    if f["onDemand"]:  # these three lines come before the boards' rows: session_text cuts from the end
        out += ["", "Boards on demand (`bakehouse board <name>` prints one): " + ", ".join(f["onDemand"])]
    if f["paused"]:
        out += ["", "Boards paused (each comes back by itself at its time): "
                + ", ".join(f"{x['name']} until {x['until']}" for x in f["paused"])]
    if f["onBeat"]:
        out += ["", "Boards on the beat (the beat prints each at the loops its number divides): "
                + ", ".join(f"{x['name']} every {x['loops']} loops" for x in f["onBeat"])]
    if f["boards"]:
        out += ["", f"Boards in every reply ({len(f['boards'])}), in this order:"]
        out += [board.render(d) for d in f["boards"]]
    return "\n".join(out)


def session_text(project, session=None, now=None):
    """The frame's text for a session start, never longer than LIMIT, or None when <records>/boards/ is absent
    (constraint 3). `session` is not read yet: the reply mode (a later work order) is per session, and the signature
    is fixed now."""
    try:
        if not board.folder(project).is_dir():
            return None
        t = text(project, now)
    except Exception as e:  # noqa: BLE001 - a notice never stops a session
        head, tail = "bakehouse frame: the reply frame could not be read (", "): run `bakehouse frame`"
        return head + repr(e)[:max(LIMIT - len(head) - len(tail), 0)] + tail
    if len(t) <= LIMIT:
        return t
    says = f"(cut at {LIMIT:,} characters of {len(t):,}: `bakehouse frame` prints the rest)"
    cut = t.rfind("\n", 0, max(LIMIT - len(says), 0))  # the last line end that leaves room for the says-so line
    return ((t[:cut] + "\n" if cut > 0 else "") + says)[:LIMIT]


def main(argv, root=None) -> int:
    import locator
    ap = argparse.ArgumentParser(prog="bakehouse frame", description="The reply frame and the boards in every reply.")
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
        print(f"bakehouse frame: {where}: no team here (no .team/binding.json)", file=sys.stderr)
        return locator.NO_TEAM
    sys.stdout.reconfigure(errors="surrogateescape")
    print(json.dumps({"format": 1, "team": True, "project": str(project.root), **frame(project)},
                     ensure_ascii=False, indent=2) if a.json else text(project))
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_frame.py is the `bakehouse frame` command: run it as bin/bakehouse frame ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse frame)", file=sys.stderr)
    sys.exit(2)
