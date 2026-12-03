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
     lost.

The check uses the last finished turn, so the turn that crosses the line finishes; the next tool call is the
first one denied. The main session (no agent_id) is never stopped. Fail-open: any error lets the call through.
"""

import json
import re
import sys
from pathlib import Path

STOP = re.compile(r"^\s*Stop line:\s*([0-9][0-9,_]*)\s*([kK])?\b", re.M)
FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
# The tools a stopped agent sends its report with (0.18.17): never denied, or the report is lost.
REPORT_TOOLS = ("SubagentHandback", "SendMessage")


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
    except Exception:  # fail open: a broken check never stops an agent
        return
    reason = (f"bakehouse stop-line: this agent has used {used:,} tokens, at or past the stop line of {limit:,} "
              f"in its dispatch prompt. Make no more tool calls except to send your report. Send your findings so far "
              f"now, with SubagentHandback if you have it, else as your final reply, and say that the work stopped "
              f"at the stop line and what is left undone.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
