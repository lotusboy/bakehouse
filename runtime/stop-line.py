#!/usr/bin/env python3
"""bakehouse stop-line: a PreToolUse hook on every tool that holds an agent to the stop line in its dispatch prompt.

An agent cannot see its own token use, so a stop line in its brief was a guess on its side and did not hold
(the first and second projects: 99,935 against 90,000; 220,190 against 200,000; 49,025 against 30,000).
The agent's transcript records its usage after every turn. The last record's input + cache creation +
cache read + output tokens equals the figure the harness reports when the agent finishes (6 of 6 agents
measured, 2026-12-03).

What it does, for a tool call made inside a subagent (the input has agent_id):
  1. Finds the agent's transcript: agent_transcript_path when the input gives it, else
     <transcript_path without .jsonl>/subagents/agent-<agent_id>.jsonl.
  2. Reads the dispatch prompt (the transcript's first record: the Agent call's prompt, not a brief file it
     points to) for a line `Stop line: <tokens>` ("90,000", "90000", "90k"; a word after the number is
     allowed). A prompt with no such line is never stopped.
  3. Reads the total from the transcript's last usage record. At or past the stop line, the tool call is
     denied, and the reason tells the agent to send its findings now. The tools that send a report
     (SubagentHandback, SendMessage) are never denied: 0.18.16 denied them, and a stopped agent's report was
     lost. One closing commit of work already staged is let through, once per agent (0.18.33): a plain
     `git [-C <dir>] commit -m ...`, or `predict-gate.sh seal-code ... -- -m ...`, with no shell operator.

The check uses the last finished turn, so the turn that crosses the line finishes; the next tool call is the
first one denied. The main session (no agent_id) is never stopped. Fail-open: any error lets the call through.
"""

import json
import os
import re
import shlex
import sys
from pathlib import Path

STOP = re.compile(r"^\s*Stop line:\s*([0-9][0-9,_]*)\s*([kK])?\b", re.M)
FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
# The tools a stopped agent sends its report with (0.18.17): never denied, or the report is lost.
REPORT_TOOLS = ("SubagentHandback", "SendMessage")


# 0.18.33: past the line, one closing commit of work already staged is let through, once per agent, so an agent
# stopped between staging and committing leaves no work half-done (the first project, 3 Dec note 4)
OPERATORS = re.compile(r"[;&|`$()<>\n]")
GIT_COMMIT_VALUE = ("-m", "--message", "--trailer")  # options of git commit that take a value
GIT_COMMIT_FLAGS = ("-q", "--quiet", "-s", "--signoff")


def commit_args_ok(args):
    """args after `commit`: only a message, trailers and quiet or signoff; no -a, --all, pathspec, --amend, -F."""
    i = 0
    while i < len(args):
        x = args[i]
        if x in GIT_COMMIT_VALUE and i + 1 < len(args):
            i += 2
        elif x.startswith(("--message=", "--trailer=")) or (x.startswith("-m") and len(x) > 2) or x in GIT_COMMIT_FLAGS:
            i += 1
        else:
            return False
    return True


def closing_commit(d):
    """True when the tool call only commits work already staged: `git [-C <dir>] commit <message args>`, or
    `<...>/predict-gate.sh seal-code <work order> <round> [--repo <dir>] -- <message args>`, with no shell operator."""
    if d.get("tool_name") != "Bash":
        return False
    cmd = (d.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str):
        return False
    cmd = cmd.replace("${CLAUDE_PLUGIN_ROOT}", "PLUGIN_ROOT")
    if OPERATORS.search(cmd):
        return False
    try:
        t = shlex.split(cmd)
    except ValueError:
        return False
    if t[:1] == ["git"]:
        t = t[1:]
        while t[:1] == ["-C"] and len(t) > 1:
            t = t[2:]
        return t[:1] == ["commit"] and commit_args_ok(t[1:])
    if t and t[0].endswith("/predict-gate.sh") and t[1:2] == ["seal-code"] and "--" in t:
        head, tail = t[2:t.index("--")], t[t.index("--") + 1:]
        if len(head) == 4 and head[2] == "--repo":
            head = head[:2]
        return len(head) == 2 and commit_args_ok(tail)
    return False


def spend_closing_commit(d):
    """Mark this agent's one closing commit as used; False when it was used already or cannot be marked."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import locator
        mark = locator.machine_dir(os.environ) / "stop-line-commit" / re.sub(r"[^\w.-]", "_", str(d["agent_id"]))
        mark.parent.mkdir(parents=True, exist_ok=True)
        with open(mark, "x", encoding="utf-8") as f:  # "x": a second call finds it and is denied
            f.write(str((d.get("tool_input") or {}).get("command")) + "\n")
        return True
    except (OSError, KeyError, ImportError):
        return False


def transcript(d):
    p = d.get("agent_transcript_path")
    if p:
        return Path(p)
    main = Path(d["transcript_path"])
    return main.with_suffix("") / "subagents" / f"agent-{d['agent_id']}.jsonl"


def stop_line(text):
    m = STOP.search(text)
    if not m:
        return None
    n = int(m.group(1).replace(",", "").replace("_", ""))
    return n * 1000 if m.group(2) else n


def brief(lines):
    c = json.loads(lines[0])["message"]["content"]
    if isinstance(c, list):
        c = "\n".join(b.get("text", "") for b in c if isinstance(b, dict))
    return c if isinstance(c, str) else ""


def spent(lines):
    for line in reversed(lines):
        if b'"usage"' not in line:
            continue
        try:
            u = json.loads(line)["message"]["usage"]
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(u, dict):
            return sum(int(u.get(k) or 0) for k in FIELDS)
    return None


def main():
    try:
        d = json.loads(sys.stdin.read())
        if not d.get("agent_id") or d.get("tool_name") in REPORT_TOOLS:
            return
        lines = transcript(d).read_bytes().splitlines()
        limit = stop_line(brief(lines))
        if limit is None:
            return
        used = spent(lines[1:])
        if used is None or used < limit:
            return
        if closing_commit(d) and spend_closing_commit(d):
            return
    except Exception:  # fail open: a broken check never stops an agent
        return
    reason = (f"bakehouse stop-line: this agent has used {used:,} tokens, at or past the stop line of {limit:,} "
              f"in its dispatch prompt. Make no more tool calls except to send your report, and one closing commit of work "
              f"already staged (a plain git commit -m, or predict-gate.sh seal-code), once. Send your findings so far "
              f"now, with SubagentHandback if you have it, else as your final reply, and say that the work stopped "
              f"at the stop line and what is left undone. If a job you started is still running (a measurement, a mutant "
              f"batch), list each one in the report: its pid or output file, and the commands to run when it ends.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
