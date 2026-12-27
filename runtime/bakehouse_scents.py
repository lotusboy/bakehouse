"""`bakehouse scents` (BK70, smells step 3 work order A): each scent the records give and the reach a look should
start at. Standard library only. Run through bin/bakehouse. It reads the decision, ops and spend ledgers, the run
folders, git and the tracker file, by the decision ledger's, the door's and the ground's own helpers, called
unchanged; it writes nothing and uses no network.

  bakehouse scents [--json | --brief [N]] [--task <id> | <path>...] [--repo <folder>]

--task: that work order's scents. Paths: the scents of the work orders that changed them in the window (as
`bakehouse ground` gives them), and the paths' importers and area. Neither: every work order with a record (an ask,
an ops event, a run folder, a spend row) in the window. The window is the door's setting `days` (decision-config
"door", a project's own value first), ending now. A work order's scents read all its records, in the window or not.

Each work order listed gets its own scents and its area's (expected (2), the smells design's start rule step 1):
the scents of the other work orders in the window whose place overlaps its ground: line (a shared file, or a
file under a ground folder, matched by decision.outside_ground as chain_signals matches). BK71: a scent's place is
the path it sits on (a serious finding's Site file, an importer's file, chain_signals' outside-ground files, an
andon's path, a look's reach); a scent whose where is its work order's whole ground (rounds, fix-of-fix and
outside-ground from an ask, layer-out, two-owners, upstream-named, pm-cause, an andon with no path, a serious finding
with no Site, a look that falls back to the ground) has no place and enters no other work order's area. Each keeps
the task it came from (the text names it: "smell (from <task>)"); the start reach reads them all. A work order
without a readable ground gets no area scents.

A scent has six fields (the smells design): smell, task, where (paths; a Site as its file), points (here, up, down, out,
method, unknown; wider for look-did-not-settle), toward (a path or layer, or empty), evidence (the record). The 11
smells, each from the function or stored field named:
  rounds               decision.rounds (the round count) and the fix-round ops events; here, up from the project's
                       stepBackRound (default 3)
  fix-of-fix           the ask's fix-of-fix trigger, and decision.chain_signals now (fix round: the count + 1); here
  outside-ground       the ask's outside-ground trigger, and chain_signals now (outside_ground); out, toward the files
  layer-out            decision.fires(ask, "layer"); out, toward the ask's area (the layer named)
  two-owners           decision.fires(ask, "owners"): owners 2 or more; out
  upstream-named       the ask's upstream text; up, toward empty until smells step 6
  pm-cause             the ask's pmCause; method
  serious-finding      bakehouse_ground.folder_findings with SERIOUS (a closed work order: its close receipt's); here
  importer             bakehouse_door.importers on the work order's ground: line (today's tree); down, toward the
                       importer
  andon                andon ops events; points by the andon's kind (ANDON_POINTS)
  look-did-not-settle  look ops events (by task, or a reach that overlaps the work order's ground) and architect
                       spend rows (bakehouse_door.looks), then scents dated after the latest look in its reach; wider
BK71 adds a twelfth, same-file (shared): a tracked file under the code roots, not the tracker file, named in the
ground lines of 3 or more work orders the door's troubled() counts troubled in the window, with different ground
lines; here, where the file. A work order gets the same-file scents of the files in its ground (a file under a
ground folder too, as area() matches), and the paths form those of its paths; none enters another's area.

The proposed start reach (the smells design; the work order's expected (3)): R1 when every scent points here (or there
are none, or none has a toward); R2 on that side when a scent points up, down or out with a toward;
look-did-not-settle: one reach above that look's; look-did-not-settle at R3 or above: R4, offered. The highest one
applies. The rules whose smells come in work order B (many-layers, saturated, 3 or more work orders along one named
path) are not applied, and the output says so.

The earlier looks (BK72 expected (4)): each work order listed also gets `looks`, the looks look-did-not-settle reads
(looks_of), oldest first, each with id, date, level, verdict and report (the report's path in the records); an
architect spend row has a date and R1 only, and is left out when a look event of its work order is dated at or after
it (one look, recorded with --look-report, wrote both). The text prints each as "  earlier look ..." after the work
order's scents. The paths form's own entry (`paths`) has no `looks`.

Importer pairs (BK74 expected (1), (2)): a block holds each importer where/toward pair once (pairs()), however many
of the work orders gathered have it. Such a scent keeps its six fields and gains `from`, the work orders it comes
from, the block's own first; `task` is the first of `from` (the paths form's own pair has no task, and its `from`
names only the work orders it was gathered from). The header's count is the count of the scents held. The text ends
a pair line "; also from <ids>" when it has more sources than its task, and prints the pairs under a ground entry
that is a folder as one line (lines()); --json lists every pair, and `format` stays 1.

The brief block (BK74 expected (3)): `--brief [N]` with --task or paths prints one block of at most N lines
(BRIEF_LINES, 40, when N is not given; nothing is stored) for an architect look's brief, which the three prompt texts
ask a PM to paste as it is: `Reach:` (the level, its rule, the paths), `Scents:` (the full counts by smell, then one
line per scent) and `Earlier looks:` (the paths form: the looks of the work orders it lists). A scent on its work
order's whole ground prints `where the ground`. The bound is this view's alone: the scents held, the default text
and --json are never cut; brief() names the order kept and the `left out:` line.

The ground note (BK74 expected (6)): each work order listed gets `groundDropped`, the words of its ground: line
outside quotes, which the door's reader does not read as paths (a list, empty when none). The text prints one line
"  ground: <N> words outside quotes were not read as paths (<the first five>)" under the header, and the brief block
prints it as its second line. A line that names no quoted path gives the work order no ground (decision.ground_paths:
None), as a work order with no ground: line.

The door: each work order's route is replayed as `bakehouse door --json --task <id> --as-of <now>` (paths:
`bakehouse door --json --as-of <now> <paths>`), which records nothing and refuses nothing (bakehouse_door.py: a
replay is never to_record, and its importers refuse nothing). Its route and reasons are printed beside the scents;
none of the 11 smells is read from it.

Constraints this module keeps (what, why, where):
  1. The door is run only with --as-of: without it, --task appends a door event (bakehouse_door.py main, to_record)
     and can refuse with exit 2 (refused). BK70 expected (4).
  2. decision.architect_run is never called: it reads the global decision._PROJECT (decision.py architect_run),
     which only resolve_project sets.
  3. chain_signals is given a SimpleNamespace: it reads only a.task, a.fix_round and a.pm_cause (decision.py
     chain_signals). pm_cause is None, so the stored pmCause is the only pm-cause source.
  4. decision imports bakehouse_ground and bakehouse_door only inside functions (a cycle at import time
     otherwise); this module imports all three at its top, after them, as the door does.
  5. A closed work order's run folders are read from its close receipt (bakehouse_ground.kept_runs), as ground and
     the door read them; chain_signals then reads none of them (chain_findings skips a receipt's folder).
  6. Nothing is written: no ledger line, no file, no door event (BK70 mustNotMove; runtime/tests/test_scents.py).
  7. same-file's trouble is the door's: bakehouse_door.troubled and fix_rounds are called unchanged, with the rounds
     of the window's records only (the door's counted(), with no look reset), not decision.rounds over all records
     as the rounds smell reads them. BK71 expected (2) and the PM's answer 2.

Exit 0; 2 bad usage, or a binding without tracker.id or code roots; 3 no team here; 4 setup needed (as ground).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime, time as day_start
from pathlib import Path
from types import SimpleNamespace

import bakehouse_door as door
import bakehouse_ground as ground
import bakehouse_status
import decision

NOT_APPLIED = ("the rules of work order B are not applied: many-layers fired twice and 3 or more work orders along "
               "one named path (R3), saturated (R4); same-file is counted, as a here scent (BK71)")
# shortcut: the andon kinds' points, read from their names in commands/change.md (no code maps them); upgrade when
# smells step 6 or the owner names each kind's points
ANDON_POINTS = {"unpredicted-move": "here", "mustnotmove-moved": "here", "gate-cannot-pass": "method",
                "wrong-layer": "out", "brief-contradicts": "up", "need-not-shown": "up"}
SIDES = ("up", "down", "out")
BRIEF_LINES = 40  # BK74 expected (3): the brief block's bound; --brief N changes it for one run; nothing is stored


def scent(smell, task, where, points, toward, evidence, at=None, place=None) -> dict:
    """One scent's six fields; at (seconds since the epoch, or None) is when its record was written, for
    look-did-not-settle, and is not printed. place (BK71): the paths the scent sits on, which area() matches; None:
    its where; () for a scent whose where is its work order's whole ground, which has no place of its own. Not
    printed."""
    return {"smell": smell, "task": task, "where": list(where), "points": points, "toward": toward or "",
            "evidence": evidence, "_at": at, "_place": list(where) if place is None else list(place)}


def stamp(ts):
    t = decision.when(ts)
    return t.timestamp() if t is not None else None


class Records:
    """What every work order's scents read, read once."""

    def __init__(self, project, binding, rx, roots, memo=None):
        self.project, self.binding, self.rx, self.roots = project, binding, rx, roots
        self.memo = memo  # BK79: door.importers' memo for this run, made by main; None: every call reads afresh
        self.events = decision.read_events(project)
        self.asks = [e for e in self.events if isinstance(e, dict) and e.get("kind") == "ask"]
        self.ops = [e for f in project.read_files("ops_ledger") for e in bakehouse_status.ops_rows(f)
                    if isinstance(e, dict)]
        self.spent = decision.spend_rows(project)
        self.kept = ground.kept_runs(project, binding, rx)
        self.runs = ground.run_folders(project, binding, rx, self.kept)[0]  # as decision.run_folders_of reads them
        self.multi = decision.multi_step(self.runs, binding)
        self.rounds = decision.rounds(self.runs, self.events, self.spent, self.multi)
        self.step = decision.step_back_round(project)
        try:  # the files git tracks, as decision.chain_signals builds them for decision.site_path
            self.had = set(ground.git_out(project.root, "ls-files", "-z").decode("utf-8", "surrogateescape")
                           .split("\0"))
        except (OSError, ValueError, subprocess.CalledProcessError):
            self.had = set()

    def mine(self, rows, task):
        return [e for e in rows if str(e.get("task") or "").lower() == task.lower()]

    def tasks(self, start, end) -> list:
        """The work orders with a record dated in [start, end], in the order first seen."""
        out = {}
        for e in [*self.asks, *self.ops, *[r for r in self.spent if isinstance(r, dict)]]:
            t, w = stamp(e.get("ts")), e.get("task")
            if isinstance(w, str) and self.rx.fullmatch(w) and t is not None and start <= t <= end:
                out.setdefault(w.lower(), w)
        for wo, day, *_ in self.runs:
            t = datetime.combine(day, day_start()).timestamp()
            if isinstance(wo, str) and start <= t <= end:
                out.setdefault(wo.lower(), wo)
        return list(out.values())


def serious(rec, task) -> list:
    """[(the run folder's name, its date, a serious finding)] of task's run folders, as serious_findings reads them,
    with each finding's id (folder_findings)."""
    out = []
    mine = [r for r in rec.runs if str(r[0]).lower() == task.lower()]
    wanted = [oid for *_, files, disk in mine if files and disk is False for oid in files.values() if oid]
    blobs = ground.read_objects(rec.project.root, list(dict.fromkeys(wanted))) if wanted else {}
    for wo, day, folder, files, disk in mine:
        name = folder.rsplit("/", 1)[-1]
        if disk is None:  # read from its close receipt
            for fid, severity, where, origin in rec.kept[name]["serious"]:
                out.append((name, day, {"id": fid, "severity": severity, "site": where, "origin": origin}))
            continue
        walk = {at: dict.fromkeys(names) for at, _, names in os.walk(folder)} if disk else {}
        for (a, n), oid in (files or {}).items():
            walk.setdefault(f"{folder}/{a}" if a else folder, {})[n] = blobs.get(oid, b"")
        out += [(name, day, f) for f in ground.folder_findings(wo, walk).values() if f["severity"] in ground.SERIOUS]
    return out


def scents_of(rec, task) -> tuple:
    """(task's scents, its ground: paths or None, its earlier looks: looks_of)."""
    paths = decision.ground_paths(rec.project, task)
    where = paths or []
    asks, ops = rec.mine(rec.asks, task), rec.mine(rec.ops, task)
    out = []
    n = rec.rounds.get(task.lower(), 0)
    rounds_ev = [e for e in ops if e.get("kind") == "fix-round"]
    if n >= 1 or rounds_ev:
        last = max([t for e in rounds_ev if (t := stamp(e.get("ts"))) is not None], default=None)
        out.append(scent("rounds", task, where, "up" if n >= rec.step else "here", "",
                         f"round count {n} (decision.rounds; up from stepBackRound {rec.step}); "
                         f"{len(rounds_ev)} fix-round event{'s' if len(rounds_ev) != 1 else ''}", last, ()))
    for e in asks:
        at, did, trig = stamp(e.get("ts")), e.get("id"), e.get("triggers") or []
        if "fix-of-fix" in trig:
            out.append(scent("fix-of-fix", task, where, "here", "", f"ask {did}: trigger fix-of-fix", at, ()))
        if "outside-ground" in trig:
            out.append(scent("outside-ground", task, where, "out", "", f"ask {did}: trigger outside-ground", at, ()))
        if decision.fires(e, "layer"):
            out.append(scent("layer-out", task, where, "out", e.get("area") or "", f"ask {did}: layer out", at, ()))
        if decision.fires(e, "owners"):
            out.append(scent("two-owners", task, where, "out", "",
                             f"ask {did}: owners {e['owners']}" + (f" ({e['area']})" if e.get("area") else ""), at, ()))
        if isinstance(e.get("upstream"), str) and e["upstream"].strip():
            out.append(scent("upstream-named", task, where, "up", "", f"ask {did}: upstream: {e['upstream']}", at, ()))
        if isinstance(e.get("pmCause"), str) and e["pmCause"].strip():
            out.append(scent("pm-cause", task, where, "method", "", f"ask {did}: pmCause: {e['pmCause']}", at, ()))
    for name, _, what in decision.chain_signals(SimpleNamespace(task=task, fix_round=n + 1, pm_cause=None),
                                                rec.project, rec.runs):
        if name == "fix-of-fix":
            out.append(scent("fix-of-fix", task, where, "here", "", f"chain_signals now: {what}", place=()))
        elif name == "outside-ground":
            # shortcut: the files are read back from chain_signals' text (", " between them); upgrade when a file
            # name holds ", " or chain_signals returns the list
            out.append(scent("outside-ground", task, where, "out", what.split(": ", 1)[-1],
                             f"chain_signals now: {what}", place=what.split(": ", 1)[-1].split(", ")))
    for folder, day, f in serious(rec, task):
        cut = decision.site_path(f.get("site"), rec.had)  # the Site's file; prose or an untracked file: as written
        out.append(scent("serious-finding", task, [cut] if cut else [f["site"]] if f.get("site") else where, "here", "",
                         f"{folder}: {f['id']} ({f['severity']})", datetime.combine(day, day_start()).timestamp(),
                         None if cut or f.get("site") else ()))
    if paths:
        try:
            imps, _ = door.importers(rec.project.root, rec.roots, paths, rec.memo)
        except subprocess.CalledProcessError as e:
            print(f"bakehouse scents: {task}: git failed reading importers: {e}", file=sys.stderr)
            imps = {}
        out += [scent("importer", task, [g], "down", f, f"bakehouse door importers: {f} imports {g} (today's tree)")
                for g, fs in imps.items() for f in fs]
    for e in ops:
        if e.get("kind") == "andon":
            kind = e.get("andonKind")
            out.append(scent("andon", task, [e["path"]] if isinstance(e.get("path"), str) and e["path"] else where,
                             ANDON_POINTS.get(kind, "unknown"), "",
                             f"andon event {e.get('ts')}: {kind}, ask {e.get('ask')}", stamp(e.get("ts")),
                             None if isinstance(e.get("path"), str) and e["path"] else ()))
    looks = looks_of(rec, task, paths)
    settle = unsettled(task, looks, out)
    return out + ([settle] if settle else []), paths, looks


def ground_dropped(rec, task) -> list:
    """BK74 expected (6): the words of task's ground: line outside quotes, which are not read as paths (the door's
    item_ground_dropped, from the copy the paths came from); [] when it has none or cannot be read."""
    try:
        return door.ground_line(rec.project, rec.binding, task, read=door.item_ground_dropped)[0] or []
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError):
        return []


def ground_note(dropped) -> str:
    """The note line of the text and of the brief block for a ground: line with dropped words."""
    return (f"  ground: {len(dropped)} word{'s' if len(dropped) != 1 else ''} outside quotes were not read as paths "
            f"({', '.join(dropped[:5])}{' ...' if len(dropped) > 5 else ''})")


def area(task, paths, others) -> list:
    """The scents of the other work orders in the window (others: {task: its own scents}) whose place (BK71: the
    paths the scent sits on, scent()'s place) overlaps task's ground (paths): a shared file, or a file under a ground
    folder, matched as chain_signals matches a file against a ground (decision.outside_ground). A scent whose where is
    its work order's whole ground has no place and is never gathered (BK71 expected (1)). Each keeps the task it came
    from."""
    return [s for t, found in others.items() if t.lower() != task.lower() for s in found
            if paths and len(decision.outside_ground(paths, s["_place"])) < len(s["_place"])]


def pairs(found) -> list:
    """BK74 expected (1): found with each importer where/toward pair held once, where it first stands: an importer
    scent is a fact about today's tree, and area() gathers it again from every work order whose ground holds the
    file. The pair is the first one's six fields and gains `from`, the work orders it comes from in found's order
    (the block's own first: its own scents come first); `task` is the first of `from`. The paths form's own pair has
    no task (None), and its `from` holds only the work orders the pair was gathered from. Every other scent is
    passed on as it is; no scent given is changed (others' are shared between blocks). Lossless: reach() reads the
    same from found and from this."""
    out, at = [], {}
    for s in found:
        if s["smell"] != "importer":
            out.append(s)
            continue
        key = (tuple(s["where"]), s["toward"])
        if key not in at:
            at[key] = {**s, "from": []}
            out.append(at[key])
        if s["task"] and s["task"] not in at[key]["from"]:
            at[key]["from"].append(s["task"])
    return out


def shared(rec, window, own, start, end) -> dict:
    """same-file (BK71 expected (2)): {file: the troubled work orders in the window whose ground: line names it}, for
    each file named in the ground lines of 3 or more of them with different ground lines. Troubled as the door's
    troubled() counts it (bakehouse_door.py troubled, called unchanged): fix rounds of the window's asks, run folders
    and spend rows (as the door's counted() reads them) 2 or more, or a serious finding in a run folder dated on or
    after the window's first day. A file: git tracks it (rec.had: a folder is out), it is not the binding's
    tracker.file, and it is under the binding's code roots."""
    first = date.fromtimestamp(start)
    asked = [e for e in rec.asks if e.get("task") and (t := stamp(e.get("ts"))) is not None and t >= start]
    spent = [r for r in rec.spent if isinstance(r, dict) and (t := stamp(r.get("ts"))) is not None
             and start <= t <= end]
    rounds = door.fix_rounds([r for r in rec.runs if r[1] >= first], asked, spent, rec.multi)
    trouble = door.troubled(window, rounds, [(t, day) for t in window for _, day, _ in serious(rec, t)], first)
    tracker = (rec.binding.get("tracker") or {}).get("file")
    roots = [os.path.normpath(r) for r in rec.roots]
    names, lines = {}, {}
    for t in trouble:
        paths = own[t.lower()][1] or []
        for f in paths:
            if f in rec.had and f != tracker and any(ground.under(f, r) for r in roots):
                names.setdefault(f, []).append(t)
                lines.setdefault(f, set()).add(tuple(paths))
    return {f: wos for f, wos in names.items() if len(lines[f]) >= 3}


def same_file(task, paths, files, days) -> list:
    """The same-file scents of the files in paths (a work order's ground, or the paths form's paths): a shared file,
    or a file under a ground folder, as area() matches. task: the work order that gets them (None: the paths form)."""
    return [scent("same-file", task, [f], "here", "", f"the ground lines of {len(wos)} troubled work orders in the "
                  f"last {days} days name it: {', '.join(wos)}") for f, wos in files.items()
            if paths and not decision.outside_ground(paths, [f])]


def look_level(e) -> int:
    """A look's reach as 1 to 4: a look event's reachLevel (BK72: `spend.sh record --look-level` writes it).
    shortcut: a look event without one (the flag is optional) and an architect spend row, which records no reach,
    read as R1 (the smells design: today's architect reads R1); upgrade when every look records its level."""
    r = e.get("reachLevel") if isinstance(e, dict) else None
    return int(r[1]) if isinstance(r, str) and r in ("R1", "R2", "R3", "R4") else 1


def looks_of(rec, task, paths) -> list:
    """The earlier looks on task (BK72 expected (4); the list unsettled() built, moved here), in the records' order: a
    look event with its task, or with a reach that overlaps its ground; then the task's latest architect spend row,
    as the door's looks reads it. Each is {id, date, level, verdict, report}: a spend row has no id, verdict or
    report. What unsettled() reads is beside them and not printed (_at, _level, _reach, _what, _placed). _shown is
    False for the spend row when a look event of task is dated at or after it: a look recorded with --look-report
    wrote both, and is listed once, by its event."""
    looks, mine = [], []
    for e in rec.ops:
        if e.get("kind") != "look" or (t := stamp(e.get("ts"))) is None:
            continue
        reach = [p for p in e.get("reach") or [] if isinstance(p, str)]
        own = str(e.get("task") or "").lower() == task.lower()
        if own or any(ground.under(p, r) or ground.under(r, p) for p in paths or [] for r in reach):
            mine += [t] if own else []
            looks.append({"id": e.get("look"), "date": e.get("ts"), "level": f"R{look_level(e)}",
                          "verdict": e.get("verdict"), "report": e.get("report"), "_at": t, "_level": look_level(e),
                          "_reach": reach or paths, "_what": f"look {e.get('look')} ({e.get('ts')})",
                          "_placed": bool(reach), "_shown": True})
    arch = door.looks(rec.project, [task], 0, None)
    if arch:
        t = arch[task]
        when = datetime.fromtimestamp(t).astimezone().isoformat(timespec='seconds')
        looks.append({"id": None, "date": when, "level": "R1", "verdict": None, "report": None, "_at": t, "_level": 1,
                      "_reach": paths, "_what": f"architect run of {task} ({when})", "_placed": False,
                      "_shown": not any(m >= t for m in mine)})
    return looks


def unsettled(task, looks, found):
    """look-did-not-settle: the latest look on task (looks_of: a look event with its task, or with a reach that
    overlaps its ground; an architect spend row as the door's looks reads it), then scents of task dated after it, in
    its reach."""
    if not looks:
        return None
    t, level, reach, what, placed = (max(looks, key=lambda x: x["_at"])[k]
                                     for k in ("_at", "_level", "_reach", "_what", "_placed"))
    after = [s for s in found if s["_at"] is not None and s["_at"] > t
             and (not reach or any(ground.under(w, r) for w in s["where"] for r in reach))]
    if not after:
        return None
    return scent("look-did-not-settle", task, reach or [], "wider", "",
                 f"{what}, R{level}; then {len(after)} scent{'s' if len(after) != 1 else ''} in its reach: "
                 + "; ".join(f"{s['smell']} ({s['evidence']})" for s in after[:3]) + (" ..." if len(after) > 3 else ""),
                 t, None if placed else ()) | {"_level": level}


def reach(found) -> dict:
    """The proposed start reach by the rule (expected (3)): {reach, rule, side}."""
    best = (1, "R1: every scent points here, or none points up, down or out with a toward", [])
    sides = sorted({s["points"] for s in found if s["points"] in SIDES and s["toward"]})
    if sides:
        best = (2, f"R2 on the {', '.join(sides)} side: a scent points {', '.join(sides)} with a toward", sides)
    for s in found:
        if s["smell"] == "look-did-not-settle":
            level = s.get("_level", 1)
            got = (4, f"R4, offered: look-did-not-settle at R{level}", []) if level >= 3 else \
                (level + 1, f"R{level + 1}: look-did-not-settle on the area, one reach above that look's R{level}", [])
            if got[0] > best[0]:
                best = got
    return {"reach": f"R{best[0]}", "rule": best[1], "side": best[2], "notApplied": NOT_APPLIED}


def replay(project, as_of, task=None, paths=()) -> dict:
    """The door's route as a replay (--as-of: it records nothing and refuses nothing): {asOf, route, reasons} or
    {asOf, route: None, error}."""
    cmd = [sys.executable, str(Path(__file__).resolve().parents[1] / "bin" / "bakehouse"), "door", "--json",
           *(["--task", task] if task else []), "--as-of", as_of, "--repo", str(project.root), *paths]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return {"asOf": as_of, "route": None, "error": "the door replay timed out after 600 s"}
    try:
        out = json.loads(p.stdout)
        return {"asOf": as_of, "route": out["route"], "reasons": [r["rule"] for r in out["reasons"]]}
    except (ValueError, KeyError, TypeError):
        lines = p.stderr.strip().splitlines()
        return {"asOf": as_of, "route": None, "error": lines[-1] if lines else f"exit {p.returncode}"}


def line(s, task=None) -> str:
    """One scent as text; another work order's (an area scent) names the task it came from. Ids compare without
    regard to case, as main() reads them."""
    return (f"  {s['smell']}" + (f" (from {s['task']})" if s["task"] and s["task"].lower() != (task or "").lower()
                                 else "")
            + f": points {s['points']}" + (f" toward {s['toward']}" if s["toward"] else "")
            + f"; where {', '.join(s['where']) or '-'}; {s['evidence']}"
            + (f"; also from {', '.join(more)}" if (more := [t for t in s.get("from", []) if t != s["task"]]) else ""))


def lines(o) -> list:
    """A block's scents as text (BK74 expected (2)): line() for each, but the importer pairs under a ground entry that
    is a folder (a paths form's path too) print as one line, where the first of them stands: the pairs, the files
    in the folder they name, the files that import them and how many of those are outside the folder (a pair
    gathered from another work order can have its importer inside it), and the three most imported. --json lists
    each pair. An importer's where is one .py file, so an entry that holds it and is not it is a folder."""
    out, at = [], {}
    for s in o["scents"]:
        g = next((g for g in (o.get("ground") or o.get("paths") or []) if s["smell"] == "importer"
                  and os.path.normpath(g) != s["where"][0] and ground.under(s["where"][0], os.path.normpath(g))),
                 None)
        if g is None:
            out.append(line(s, o.get("task")))
        elif g in at:
            at[g].append(s)
        else:
            at[g] = [s]
            out.append((g, at[g]))
    for i, x in enumerate(out):
        if not isinstance(x, str):
            g, found = x
            files = {}
            for s in found:
                files[s["where"][0]] = files.get(s["where"][0], 0) + 1
            top = sorted(files, key=lambda f: (-files[f], f))[:3]
            by = {s["toward"] for s in found}  # fix round 1, F3: every importer, then how many are outside
            outside = {f for f in by if not ground.under(f, os.path.normpath(g))}
            out[i] = (f"  importer: points down; where {g} (a ground folder): {len(found)} pair"
                      f"{'s' if len(found) != 1 else ''}, {len(files)} file{'s' if len(files) != 1 else ''} in it "
                      f"imported by {len(by)} file{'s' if len(by) != 1 else ''}, {len(outside)} of them outside it; "
                      "most imported: "
                      + ", ".join(f"{f} ({files[f]})" for f in top) + "; --json lists each pair")
    return out


def look_line(x) -> str:
    """One earlier look as text (BK72), in the default text and in the brief block."""
    return (f"  earlier look {x['id'] or '(an architect spend row)'} ({x['date']}): {x['level']}, "
            f"verdict {x['verdict'] or '-'}, report {x['report'] or '-'}")


def brief(o, looks, as_of, bound) -> list:
    """BK74 expected (3): the lines of one block for an architect look's brief, from a block o whose scents still
    hold `_at`: the `Reach:` line (the level, its rule, the paths), the ground note when words of the ground: line
    were dropped, the `Scents:` line (the full counts by smell, the
    command and its time) with one line per scent, as lines() gives them, and the `Earlier looks:` lines (looks). A
    scent of the block's own work order whose where is its whole ground prints `where the ground`. The bound is a
    view's, and it holds for every bound from 5 (fix round 1, F1): when the scent lines and the look lines do not
    all fit, one `left out:` line stands above `Earlier looks:`. The newest looks are kept first, as many as fit;
    then the scent lines, in this order: the work order's own scents, other work orders' newest first, the importer
    pairs. The `left out:` line counts what it left out, the scent lines by smell and the look lines, never a 0, and
    names the command that prints them all. The `Scents:` and `Earlier looks:` lines keep the full counts."""
    task = o.get("task")
    named = f"--task {task}" if task else " ".join(o["paths"])
    level, _, why = o["reach"]["rule"].partition(": ")
    count = {}
    for s in o["scents"]:
        count[s["smell"]] = count.get(s["smell"], 0) + 1
    n = len(o["scents"])
    top = [f"Reach: {level} ({why}), on {', '.join(o.get('ground') or o.get('paths') or []) or 'no ground: line'}.",
           (f"Scents: {n} scent{'s' if n != 1 else ''} ({', '.join(f'{k} {v}' for k, v in count.items())})" if n
            else "Scents: none") + f"; bakehouse scents {named}, as of {as_of}."]
    if o.get("groundDropped"):  # BK74 (6): the block's second line, inside the bound
        top.insert(1, ground_note(o["groundDropped"]))
    head = "Earlier looks: " + (f"{len(looks)}." if looks else "none.")

    def own(s):
        return (s["task"] or "").lower() == (task or "").lower()
    found = [{**s, "where": ["the ground"]} if task and own(s) and s["where"] and s["where"] == o.get("ground") else s
             for s in o["scents"]]
    body, room = lines({**o, "scents": found}), bound - len(top) - 1
    if len(body) + len(looks) <= room:
        return top + body + [head, *map(look_line, looks)]
    full = len(top) + len(body) + 1 + len(looks)
    found.sort(key=lambda s: (2, 0) if s["smell"] == "importer" else (0, 0) if own(s) else (1, -(s["_at"] or 0)))
    body = lines({**o, "scents": found})
    shown = looks[max(len(looks) - (room - 1), 0):]  # looks is oldest first: the newest that fit, one line kept back
    kept, left = body[:room - 1 - len(shown)], {}
    for x in body[len(kept):]:
        smell = x[2:].split(":", 1)[0].split(" (", 1)[0]
        left[smell] = left.get(smell, 0) + 1
    n, m = len(body) - len(kept), len(looks) - len(shown)
    out = ([f"{n} scent line{'s' if n != 1 else ''} ({', '.join(f'{k} {v}' for k, v in left.items())})"] if n else []) \
        + ([f"{m} earlier look line{'s' if m != 1 else ''}"] if m else [])
    return top + kept + [f"  left out: {' and '.join(out)}: this block is bounded at {bound} lines; bakehouse scents "
                         f"--brief {full} {named} prints them all, and --json lists every scent",
                         head, *map(look_line, shown)]


def main(argv, root) -> int:
    ap = argparse.ArgumentParser(prog="bakehouse scents", allow_abbrev=False,
                                 description="The scents the records give and the reach a look should start at. "
                                 "A run with no --task or paths starts one door replay (bakehouse door --as-of) per "
                                 "work order in the window, each allowed 600 s.")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--brief", nargs="?", type=int, const=BRIEF_LINES, metavar="N",
                    help="one block for an architect look's brief (its Reach:, Scents: and Earlier looks: lines), at "
                    f"most N lines, {BRIEF_LINES} when N is not given; with --task or paths")
    ap.add_argument("--task", dest="leave_out", metavar="WORK_ORDER", help="this work order's scents")
    ap.add_argument("--repo", help="default: the current folder")
    ap.add_argument("paths", nargs="*", metavar="path", help="relative to the repository root")
    # BK74: --brief takes N only when a number follows it, so `--brief <paths>` reads the paths as paths
    argv = [f"--brief={BRIEF_LINES}" if x == "--brief" and not (argv[i + 1:i + 2] and argv[i + 1].isdigit()) else x
            for i, x in enumerate(argv)]
    a = ap.parse_intermixed_args(argv)
    if a.leave_out and a.paths:
        ap.error("give --task <work order> or paths, not both")
    if a.brief is not None and (a.json or a.brief < 5 or not (a.leave_out or a.paths)):
        ap.error("--brief [N] prints one text block of at most N lines (5 or more) for --task <work order> or for "
                 "paths; it is not given with --json")
    found = ground.prepare(ap, a, "--task", "bakehouse scents")
    if isinstance(found, int):
        return found
    project, binding, rx, roots, paths = found
    try:
        days = door.settings(project)["days"]
    except (OSError, ValueError, AttributeError) as e:
        print(f"bakehouse scents: the door settings ({project.decision_config} over the defaults): {e}",
              file=sys.stderr)
        return 2
    now = datetime.now()
    as_of = now.isoformat(timespec="seconds")  # no offset: the door reads it as local time
    memo = {}  # BK79: one for the run, so door.importers scans the code roots once for all its calls
    rec = Records(project, binding, rx, roots, memo)
    window = rec.tasks(now.timestamp() - days * 86400, now.timestamp())
    if a.leave_out:
        tasks = [a.leave_out]
    elif paths:
        try:
            s = ground.gather(*found, days, None)[0]
        except subprocess.CalledProcessError as e:
            print(f"bakehouse scents: git log failed: {e}", file=sys.stderr)
            return 1
        tasks = list(dict.fromkeys(wo for p in s["paths"] for wo in p.get("workOrders", [])))
    else:
        tasks = window
    own = {}  # {task, lower case: (its own scents, its ground, its earlier looks)}, each read once
    for task in [*window, *tasks]:
        if task.lower() not in own:
            own[task.lower()] = scents_of(rec, task)
    others = {t: own[t.lower()][0] for t in window}
    files = shared(rec, window, own, now.timestamp() - days * 86400, now.timestamp())
    orders = []
    for task in tasks:
        mine, ground_, seen = own[task.lower()]
        found_ = pairs(mine + area(task, ground_, others) + same_file(task, ground_, files, days))  # BK74 (1)
        orders.append({"task": task, "ground": ground_, "groundDropped": ground_dropped(rec, task),  # BK74 (6)
                       "scents": found_, "reach": reach(found_),
                       "looks": [{k: v for k, v in x.items() if not k.startswith("_")}  # BK72: oldest first
                                 for x in sorted(seen, key=lambda x: x["_at"]) if x["_shown"]],
                       "door": replay(project, as_of, task=task)})
    extra = None
    if paths:  # the paths' own importers, the area's scents on them, and the route
        try:
            imps, _ = door.importers(project.root, roots, paths, memo)
        except subprocess.CalledProcessError as e:
            print(f"bakehouse scents: git failed reading importers: {e}", file=sys.stderr)
            imps = {}
        extra = {"paths": paths, "scents": pairs(  # BK74 (1)
                    [scent("importer", None, [g], "down", f,
                           f"bakehouse door importers: {f} imports {g} (today's tree)")
                     for g, fs in imps.items() for f in fs] + area("", paths, others)
                    + same_file(None, paths, files, days)),
                 "door": replay(project, as_of, paths=paths)}
        extra["reach"] = reach(extra["scents"])
    if a.brief is not None:  # BK74 (3): one block, the paths' own or the work order's; no door line, no last line
        o = extra or orders[0]
        seen = {(x["id"], x["date"]): x for w in orders for x in w["looks"]}  # the paths form: its work orders' looks
        sys.stdout.reconfigure(errors="surrogateescape")
        print("\n".join(brief(o, sorted(seen.values(), key=lambda x: stamp(x["date"]) or 0), as_of, a.brief)))
        return 0
    for o in orders + ([extra] if extra else []):
        o["scents"] = [{k: v for k, v in s.items() if not k.startswith("_")} for s in o["scents"]]
    out = {"format": 1, "team": True, "project": str(project.root), "asOf": as_of, "days": days,
           "workOrders": orders, "paths": extra, "notApplied": NOT_APPLIED}
    sys.stdout.reconfigure(errors="surrogateescape")
    if a.json:
        print(json.dumps(out, indent=2))
        return 0
    for o in orders + ([extra] if extra else []):
        name = o.get("task") or " ".join(o["paths"])
        d = o["door"]
        print(f"scents: {name}: {len(o['scents'])} scent{'s' if len(o['scents']) != 1 else ''}; start reach "
              f"{o['reach']['reach']} ({o['reach']['rule']})")
        if o.get("groundDropped"):  # BK74 (6): under the header
            print(ground_note(o["groundDropped"]))
        for x in lines(o):  # BK74 (2)
            print(x)
        for x in o.get("looks", []):  # BK72: a work order's earlier looks; the paths form has none of its own
            print(look_line(x))
        print(f"  door replay as of {d['asOf']}: " + (f"{d['route']} ({', '.join(d['reasons'])})" if d["route"]
                                                      else f"not replayed: {d['error']}"))
    if not orders and not extra:
        print(f"scents: no work order with a record in the last {days} days")
    print(f"scents: {NOT_APPLIED}")
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_scents.py is the `bakehouse scents` command: run it as bin/bakehouse scents ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse scents)", file=sys.stderr)
    sys.exit(2)
