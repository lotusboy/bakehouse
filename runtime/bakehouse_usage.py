"""`bakehouse usage` (BK81, the cost formula, work order 1 of 4): what a PM session itself has used on one day, beside
its agents. Standard library only, Python 3.9 or later. Run through bin/bakehouse. It writes nothing.

  bakehouse usage [--day YYYY-MM-DD] [--transcript <path>]     one day (default today) of one session record
                                                               (default: this session's, by CLAUDE_CODE_SESSION_ID)
                                  A day is the UTC date, or with a weekly reset kept (`bakehouse team reading`) the 24
                                  hours from its clock time (team_readings.day_of).

calls() is the one reader of a session record's usage lines, and the one adapter to their form, which is Claude Code's
and can change without notice. fold() gives the figures of one day, shares() weighs them, text() is the print.

Constraints (each is why a line is where it is):
  1. One model call is one message id: a session record holds a line for each part of a message, and each repeats the
     call's usage. The last line of an id counts.
  2. calls() never raises, and never opens a path that is not a regular file: a FIFO's open waits for a writer.
  3. A session record can be hundreds of megabytes, so it is read a line at a time and only a line that holds
     `"usage"` is parsed.
  4. A figure that was not measured is never 0. A usage line whose fields do not read (one is absent, or not a whole
     number) is skipped and counted, as a line that is not JSON is; it is not a call of 0 tokens.
  5. The calls and the contexts print before any share: they are counts, and a share rests on the ratios chosen.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from team_readings import day_of, read_readings, readings_file, span

KINDS = {"input": "input_tokens", "read": "cache_read_input_tokens", "write": "cache_creation_input_tokens",
         "output": "output_tokens"}
# The API's price ratios, input as 1 ("write": the 5-minute kind, "hour": the 1-hour kind). They may not match how a
# subscription's limit counts.
RATIOS = {"input": 1, "read": 0.1, "write": 1.25, "hour": 2, "output": 5}
TIMED = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}")  # how a call's time starts; a day compares it


def call(r):
    """(the message id, the call) of one parsed line, or None when the line is no call. ValueError: the line is a
    call whose fields do not read (constraint 4). "hour" is the 1-hour part of "write"; with no `cache_creation` the
    whole write is the 5-minute kind."""
    m = r.get("message") if isinstance(r, dict) and r.get("type") == "assistant" else None
    u = m.get("usage") if isinstance(m, dict) else None
    if not isinstance(u, dict) or m.get("model") == "<synthetic>":
        return None
    parts = u.get("cache_creation")
    c = {"model": m.get("model"), "at": r.get("timestamp"), **{k: u.get(name) for k, name in KINDS.items()},
         "hour": parts.get("ephemeral_1h_input_tokens") if isinstance(parts, dict) else 0}
    if not all(isinstance(x, str) for x in (m.get("id"), c["model"], c["at"])) or \
            not TIMED.match(c["at"]) or not all(type(c[k]) is int for k in (*KINDS, "hour")):
        raise ValueError("a usage line that does not read")
    return m["id"], c


def calls(path) -> dict:
    """The model calls of one session record: "calls" (by message id), "skipped" (how many lines did not read) and
    "problem" (None, or one sentence that says why there are no calls). Never raises."""
    got = {"calls": {}, "skipped": 0, "problem": None}
    if not os.path.isfile(path):
        return {**got, "problem": f"{path} is not a regular file"}
    try:
        with open(path, "rb") as f:
            for line in f:
                if b'"usage"' not in line:
                    continue
                try:
                    one = call(json.loads(line))
                except (ValueError, RecursionError):  # not JSON, not UTF-8, nested too deep, or call()'s own
                    got["skipped"] += 1
                    continue
                if one:
                    got["calls"][one[0]] = one[1]
    except OSError as e:
        return {"calls": {}, "skipped": 0, "problem": f"{path} cannot be read ({e.__class__.__name__})"}
    return got


def folder(path) -> Path:
    """Where the records of the agents of the session whose record is `path` are."""
    return Path(str(path).removesuffix(".jsonl"), "subagents")


def agents(path) -> list:
    """What calls() gives for each of those agents."""
    return [calls(p) for p in sorted(folder(path).glob("*.jsonl"))]


def context(c) -> int:
    return c["input"] + c["read"] + c["write"]


def fold(by_id, day):
    """The figures of the calls (by message id) of one day (a date in UTC as YYYY-MM-DD, or the (start, end) that
    team_readings.day_of gives), or None when it has none: "models" (for each, its "calls", its "average" context and
    its tokens by kind), the context "now" (of the last call) and that call's "model", the "highest" context, both of
    any model, and the times of the "first" and the "last" call."""
    start, end = day_of(None, None, day) if isinstance(day, str) else day
    cs = sorted((c for c in by_id.values() if start <= c["at"][:16] < end), key=lambda c: c["at"])
    if not cs:
        return None
    models = {}
    for name in sorted({c["model"] for c in cs}):
        own = [c for c in cs if c["model"] == name]
        models[name] = {"calls": len(own), "average": round(sum(map(context, own)) / len(own)),
                        **{k: sum(c[k] for c in own) for k in (*KINDS, "hour")}}
    return {"models": models, "now": context(cs[-1]), "model": cs[-1]["model"], "highest": max(map(context, cs)),
            "first": cs[0]["at"], "last": cs[-1]["at"]}


def shares(pm, its) -> list:
    """The PM session's share of a model that both used, three ways in the order text() labels them: at RATIOS, at
    RATIOS with cache reads as nothing, and unweighted."""
    got = []
    for ratios in (RATIOS, {**RATIOS, "read": 0}, dict.fromkeys(RATIOS, 1)):
        a, b = (sum(ratios[k] * n for k, n in {**x, "write": x["write"] - x["hour"]}.items() if k in ratios)
                for x in (pm, its))
        got.append(f"{100 * a / (a + b):.0f}%" if a + b else "not measured (no tokens)")
    return got


def text(day, path) -> str:
    """The print for one day of the session whose record is `path`."""
    pm, its = calls(path), agents(path)
    own = fold(pm["calls"], day)
    their = fold({k: c for a in its for k, c in a["calls"].items()}, day)
    if isinstance(day, str):
        named, asked = f"{day}, one day in UTC", f"on {day}"
    else:
        named, asked = span(day), f"from {span(day)}"
    none = f"not measured: no calls {asked}"
    out = [f"bakehouse usage: {named}, of {path}"]

    def models(f):
        return [f"  {name}: calls {m['calls']:,}, average context {m['average']:,}; tokens: input {m['input']:,}, "
                f"cache read {m['read']:,}, cache write {m['write']:,} (1-hour part {m['hour']:,}), "
                f"output {m['output']:,}" for name, m in f["models"].items()]

    if own:  # with a reset kept (two ends) a day holds two dates, so each call's time names its own
        first, last = (t[11:19] if isinstance(day, str) else f"{t[:10]} {t[11:19]}"
                       for t in (own["first"], own["last"]))
        out += [f"the PM session: context now {own['now']:,} ({own['model']}), highest context "
                f"{own['highest']:,}, first call {first}, last call {last}", *models(own)]
    else:
        out.append("the PM session: " + (f"not measured: {pm['problem']}" if pm["problem"] else none))
    if their:
        out += ["its agents together:", *models(their)]
    else:
        out.append("its agents together: " + (none if its else f"not measured: no record in {folder(path)}"))
    both = [name for name in own["models"] if name in their["models"]] if own and their else []
    if both:
        out.append("the PM session's share of a model that both used:")
        for name in both:
            a, b, c = shares(own["models"][name], their["models"][name])
            out.append(f"  {name}: {a} at the API's price ratios, {b} at those ratios with cache reads counted as "
                       f"nothing, {c} unweighted")
    else:
        out.append("the PM session's share: not measured: no model that both used")
    out += [f"not counted: {a['problem']}" for a in its if a["problem"]]
    skipped = sum(x["skipped"] for x in (pm, *its))
    if skipped:
        out.append(f"not counted: {skipped:,} line(s) of these records, of any day, that are not JSON or whose usage "
                   "does not read")
    return "\n".join(out)


def find(projects, sid) -> tuple:
    """(the record of the session `sid`, None), or (None, why there is not exactly one). `projects` is the folder
    whose folders hold the session records."""
    if not sid:
        return None, "no CLAUDE_CODE_SESSION_ID in the environment"
    name = f"{sid}.jsonl"
    found = [p for p in Path(projects).glob("*/*.jsonl") if p.name == name]  # the id is never a pattern
    if len(found) == 1:
        return found[0], None
    return None, f"{len(found)} files {name} in the folders of {projects}" if found else \
        f"no file {name} in a folder of {projects}"


def main(argv, root=None) -> int:
    ap = argparse.ArgumentParser(prog="bakehouse usage",
                                 description="What the PM session itself has used on one day, beside its agents.")
    ap.add_argument("--day", type=lambda s: date.fromisoformat(s).isoformat(), metavar="YYYY-MM-DD",
                    help="the date the day starts on, at 00:00 UTC or a kept reset's time (default: the day now is in)")
    ap.add_argument("--transcript", metavar="<path>", help="the session record (default: this session's)")
    a = ap.parse_args(argv)
    path, why = (a.transcript, None) if a.transcript else \
        find(Path.home() / ".claude" / "projects", os.environ.get("CLAUDE_CODE_SESSION_ID"))
    if why:
        print(f"bakehouse usage: not measured: {why}; name the session record with --transcript <path>")
        return 0
    kept, broken = read_readings(readings_file())
    if kept:
        day = day_of(kept["resets"], datetime.now(timezone.utc), a.day)
    else:
        day = a.day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print("\n".join([text(day, path), *([f"problem: {broken}"] if broken else [])]))
    return 0


if __name__ == "__main__":  # run directly, it would print nothing: name the command that runs it (as 0.18.30)
    print("bakehouse_usage.py is the `bakehouse usage` command: run it as bin/bakehouse usage ... "
          "(in the plugin, ${CLAUDE_PLUGIN_ROOT}/bin/bakehouse usage)", file=sys.stderr)
    sys.exit(2)
