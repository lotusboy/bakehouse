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
     allowed). A later message from the agent's parent (SendMessage) with such a line replaces it, the latest one
     winning (BK4): a line of type "user" or a queued_command attachment (F3), string text, origin.kind "coordinator". Text the
     agent itself brings in (a tool result, a task notification, anything without that origin) never sets the
     line; when the agent is stopped, a later user line naming a stop line under an origin kind other than
     coordinator, peer or task-notification (or none) is named in the reason (BK25). line() is the one reader;
     agent-roles.py's past_stop_line calls it too. An agent with no line in its dispatch prompt or any parent
     message is never stopped.
  3. Reads the total from the transcript's last usage record. At or past the stop line, the tool call is
     denied, and the reason tells the agent to send its findings now. The tools that send a report
     (SubagentHandback, SendMessage) are never denied: 0.18.16 denied them, and a stopped agent's report was
     lost. One closing commit of work already staged is let through, once per agent (0.18.33): a plain
     `git [-C <dir>] commit -m ...`, or bakehouse's own `predict-gate.sh seal-code ... -- -m ...`, judged as
     the shell will run it (0.18.35): no shell operator, and nothing the shell expands, outside quotes. The
     once is spent when the commit moves HEAD: a commit that failed leaves it for the retry.
  4. Below the stop line, from 80% of it, tells the agent once how much is left (BK27): one line of text through
     PreToolUse hookSpecificOutput.additionalContext, with no permissionDecision key, so the call goes on as it
     would have (a permissionDecision "allow" would skip the user's permission prompt). Once per stop line
     given: one mark per agent, line and count of the parent's messages that set a line,
     stop-line-notice/<agent id>-<line>-<count> in the machine folder, opened with "x" as the closing commit's is
     and never rewritten, so two calls at once give one notice, and a raised or lowered line, even one lowered back
     to a value noticed before, gives a new one. A mark that cannot be written gives no notice. The report tools get none. The denial at the line says the parent can continue the agent.

The check uses the last finished turn, so the turn that crosses the line finishes; the next tool call is the
first one denied. The main session (no agent_id) is never stopped. Fail-open: any error lets the call through.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

# only a clean number: "90,000", "90000", "90k", then a space or the line's end (0.18.36: "1.5k" read as 1)
LOOSE = re.compile(r"^\s*Stop line:.*$", re.M)  # any line that names a stop line, read or not
STOP = re.compile(r"^\s*Stop line:\s*([0-9][0-9,_]*)(?:\s*([kK]))?(?=\s*(?:$|[^\s0-9.,_]))", re.M)
STOP_LABEL = re.compile(r"^\W*Stop line\W*:", re.M)  # a line that means to be one, read or not
# BK5: a dispatch's own size, read as the stop line is read: `Predicted tokens: 60,000` on a line of its own
PREDICTED = re.compile(STOP.pattern.replace("Stop line", "Predicted tokens"), re.M)
FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
# The tools a stopped agent sends its report with (0.18.17): never denied, or the report is lost.
REPORT_TOOLS = ("SubagentHandback", "SendMessage")
# BK27: one notice from 80% of the line, and the continue words in the denial at the line (amendment 1's texts).
# Neither holds "origin kind": test_stop_line_origin counts that clause once in a reason.
NOTICE_FROM = 0.8
NOTICE = ("bakehouse stop-line: this agent has used {used:,} of its stop line of {limit:,} tokens; {left:,} are left. "
          "Finish the check in hand, write your record, and send your report before the line; at the line every tool "
          "call except the report, and one closing commit of work already staged, is denied.")
CONTINUE = ("Your parent can continue you with a higher stop line: name in your report what is left undone and what "
            "you would do next.")


# 0.18.33: past the line, one closing commit of work already staged is let through, once per agent, so an agent
# stopped between staging and committing leaves no work half-done (the first project, 3 Dec note 4)
# 0.18.35 (review of v0.18.34): the command is judged as the shell will run it. shlex expands nothing, so a brace,
# glob, tilde or backslash outside quotes passed the check and the shell then made other words of it.
OUTSIDE_QUOTES = set(";&|`$()<>\n{}*?[]~\\#")  # operators, and what the shell expands, outside quotes
IN_DOUBLE_QUOTES = set("$`\\")  # what double quotes still expand
GIT_COMMIT_VALUE = ("-m", "--message", "--trailer")  # options of git commit that take a value
GIT_COMMIT_FLAGS = ("-q", "--quiet", "-s", "--signoff")
PREDICT_GATE = Path(__file__).resolve().parent / "predict-gate.sh"
PLUGIN_ROOT_VAR = "${CLAUDE_PLUGIN_ROOT}"
SHAPE = ("A closing commit is one command with nothing before git or predict-gate.sh, and a message (-m): no shell "
         "operator and no { } * ? [ ] ~ \\ # outside quotes, and no $ ` \\ inside double quotes; the message in "
         "quotes may hold any other text.")


def expand_plugin_root(cmd):
    """cmd with ${CLAUDE_PLUGIN_ROOT} replaced by this plugin's folder where the shell expands it: outside single
    quotes (0.18.36: a single-quoted one is literal text, and so is the bare word PLUGIN_ROOT)."""
    root, out, quote, i = str(Path(__file__).resolve().parent.parent), [], None, 0
    while i < len(cmd):
        if quote != "'" and cmd.startswith(PLUGIN_ROOT_VAR, i):
            out.append(root)
            i += len(PLUGIN_ROOT_VAR)
            continue
        c = cmd[i]
        if quote:
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        out.append(c)
        i += 1
    return "".join(out)


def plain_words(cmd):
    """The command's words when the shell runs them as written (one command, nothing expanded), else None."""
    quote = None
    for c in cmd:
        if quote == "'":
            quote = None if c == "'" else quote
        elif quote == '"':
            if c in IN_DOUBLE_QUOTES:
                return None
            quote = None if c == '"' else quote
        elif c in "'\"":
            quote = c
        elif c in OUTSIDE_QUOTES:
            return None
    if quote:
        return None
    try:
        return shlex.split(cmd)
    except ValueError:
        return None


def commit_args_ok(args):
    """args after `commit`: a message, and only trailers and quiet or signoff besides; no -a, --all, pathspec,
    --amend, -F."""
    i, message = 0, False
    while i < len(args):
        x = args[i]
        if x in GIT_COMMIT_VALUE and i + 1 < len(args):
            message = message or x != "--trailer"
            i += 2
        elif x.startswith("--message=") or (x.startswith("-m") and len(x) > 2):
            message = True
            i += 1
        elif x.startswith("--trailer=") or x in GIT_COMMIT_FLAGS:
            i += 1
        else:
            return False
    return message


def seal_code_repo(head):
    """seal-code's words before `--`: two positionals and --repo where argparse takes it. ("", repo or None), or
    None when they are anything else."""
    pos, repo, i = [], None, 0
    while i < len(head):
        x = head[i]
        if x == "--repo" and i + 1 < len(head):
            repo, i = head[i + 1], i + 2
        elif x.startswith("--repo=") and len(x) > 7:
            repo, i = x[7:], i + 1
        elif x.startswith("-"):
            return None
        else:
            pos.append(x)
            i += 1
    return ("", repo) if len(pos) == 2 else None


def closing_commit(d):
    """The repository the call commits in (a Path, or None when it cannot be told) when the tool call only commits
    work already staged: `git [-C <dir>] commit <message args>`, or bakehouse's own
    `predict-gate.sh seal-code <work order> <round> [--repo <dir>] -- <message args>`, named by its full path or as
    `bakehouse run predict-gate.sh seal-code ...` (the brief's form, BK24); False otherwise."""
    if d.get("tool_name") != "Bash":
        return False
    cmd = (d.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str):
        return False
    t = plain_words(expand_plugin_root(cmd))
    if not t:
        return False
    cwd = Path(d["cwd"]) if d.get("cwd") else None
    if t[0] == "git":
        t, where = t[1:], cwd
        while t[:1] == ["-C"] and len(t) > 1:
            where = Path(t[1]) if os.path.isabs(t[1]) else (where / t[1] if where else None)
            t = t[2:]
        return where if t[:1] == ["commit"] and commit_args_ok(t[1:]) else False
    if t[:3] == ["bakehouse", "run", "predict-gate.sh"]:  # blind review F1: `bakehouse run` runs the same script
        t = [str(PREDICT_GATE)] + t[3:]
    ours = os.path.isabs(t[0]) and Path(t[0]).resolve() == PREDICT_GATE
    if ours and t[1:2] == ["seal-code"] and "--" in t:
        if seal_code_repo(t[2:t.index("--")]) is None or not commit_args_ok(t[t.index("--") + 1:]):
            return False
        return cwd  # seal-code commits in the working folder's repository; --repo picks the project (0.18.36)
    return False


def head_of(repo):
    """The repository's HEAD commit, or None when it cannot be read."""
    if repo is None:
        return None
    try:
        p = subprocess.run(["git", "-C", str(repo), "rev-parse", "-q", "--verify", "HEAD"], capture_output=True,
                           text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout.strip() if p.returncode == 0 and p.stdout.strip() else None


def spend_closing_commit(d, repo):
    """Mark this agent's one closing commit as used; False when it was used already or cannot be marked. A mark
    whose repository's HEAD has not moved since is a commit that failed: the retry is let through (0.18.35)."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import locator
        mark = locator.machine_dir(os.environ) / "stop-line-commit" / re.sub(r"[^\w.-]", "_", str(d["agent_id"]))
        mark.parent.mkdir(parents=True, exist_ok=True)
        head = head_of(repo)
        row = json.dumps({"command": (d.get("tool_input") or {}).get("command"), "repo": str(repo) if repo else None,
                          "head": head}) + "\n"
        try:
            with open(mark, "x", encoding="utf-8") as f:  # "x": a second call finds it
                f.write(row)
            return True
        except FileExistsError:
            try:
                old = json.loads(mark.read_text(encoding="utf-8"))
            except ValueError:
                return False  # a 0.18.33 mark, or a damaged one: the once was used
            if old.get("repo") and old.get("head") == head_of(Path(old["repo"])):  # no commit yet counts (0.18.36)
                mark.write_text(row, encoding="utf-8")
                return True
            return False
    except (OSError, KeyError, ImportError):
        return False


def notice_due(d, limit, given):
    """Mark that this agent has had its notice for the stop line `limit`, the `given`-th line its parent set (0: the
    dispatch prompt's); True when it had none for that line yet, False when it had, or the mark cannot be written
    (BK27: no notice then). One mark per agent, line and count, opened with "x" and never rewritten: the file's name
    carries both, so two hook processes at once never read a half-written mark (BK27 review F1), and a raised or
    lowered line, even back to a value noticed before, gives a new notice (blind review F1). Modelled on
    spend_closing_commit's mark."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import locator
        agent = re.sub(r"[^\w.-]", "_", str(d["agent_id"]))
        mark = locator.machine_dir(os.environ) / "stop-line-notice" / f"{agent}-{limit}-{given}"
        mark.parent.mkdir(parents=True, exist_ok=True)
        try:
            open(mark, "x").close()  # "x": exactly one call creates it; the name holds the line
            return True
        except FileExistsError:
            return False
    except (OSError, KeyError, ImportError):
        return False


def transcript(d):
    p = d.get("agent_transcript_path")
    if p:
        return Path(p)
    main = Path(d["transcript_path"])
    return main.with_suffix("") / "subagents" / f"agent-{d['agent_id']}.jsonl"


def stop_line(text, pattern=STOP):
    m = pattern.search(text)
    if not m:
        return None
    n = int(m.group(1).replace(",", "").replace("_", ""))
    return n * 1000 if m.group(2) else n


def prompt_at(lines):
    """The index in `lines` of the dispatch prompt: the first record of type "user" whose message has content (a
    record with no type, as tests write line 1, counts as "user"); records of any other type before it are skipped,
    such as the harness's "attachment" records (queued_command) that can open a transcript (BK42). A record with a
    top-level "isMeta": true or a toolUseResult key is never the prompt (BK52). None when there is no such record."""
    for i, raw in enumerate(lines):
        try:
            r = json.loads(raw)
            if r.get("isMeta") is True or "toolUseResult" in r:
                continue
            if r.get("type", "user") == "user" and r["message"]["content"]:
                return i
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def brief(lines):
    i = prompt_at(lines)
    if i is None:
        raise LookupError("no dispatch prompt")  # as before BK42: the hook fails open
    c = json.loads(lines[i])["message"]["content"]
    if isinstance(c, list):
        c = "\n".join(b.get("text", "") for b in c if isinstance(b, dict))
    return c if isinstance(c, str) else ""


def line(lines):
    """The stop line in force for the transcript `lines`: the latest parent message's, else the dispatch prompt's;
    None when neither has one. The origin.kind "coordinator" field is the harness's own, and undocumented (measured
    on 49 of 49 parent messages in 141 transcripts, 2026-12-08); a line without it keeps the dispatch line."""
    limit = stop_line(brief(lines))
    for c in parent_texts(lines):
        n = stop_line(c)
        if n is not None:
            limit = n
    return limit


def message(r):
    """(text, origin kind) of a transcript record that carries a message to the agent: a record of type "user"
    (message.content, origin.kind), or an attachment of type "queued_command" (attachment.prompt,
    attachment.origin.kind), the shape a parent's later message can come in instead (review F3: 10 of 63 parent
    messages after a prompt, measured by the PM, 2026-12-16). None for any other record. The kind is None when
    there is no origin or no kind."""
    if r.get("type") == "user":
        return r["message"]["content"], (r.get("origin") or {}).get("kind")
    if r.get("type") == "attachment" and r["attachment"].get("type") == "queued_command":
        return r["attachment"]["prompt"], (r["attachment"].get("origin") or {}).get("kind")
    return None


def parent_messages(lines):
    """(index in lines, record, text) of each later message from the agent's parent, in transcript order: a record
    with string text and origin.kind "coordinator" (BK4), of type "user" or a queued_command attachment (review F3;
    message()), after the dispatch prompt (BK42)."""
    first = (prompt_at(lines) or 0) + 1
    for i, raw in enumerate(lines[first:], first):
        if b'"coordinator"' not in raw:  # most lines: no parse
            continue
        try:
            r = json.loads(raw)
            m = message(r)
            if m is None or m[1] != "coordinator":
                continue
            c = m[0]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if isinstance(c, str):
            yield i, r, c


def parent_texts(lines):
    """The text of each later message from the agent's parent (parent_messages)."""
    for _, _, c in parent_messages(lines):
        yield c


def handed_back(lines):
    """The timestamp of the last hand-back in lines, or None: an assistant record with a SubagentHandback tool_use.
    One that a stop hook blocked (its tool result says "success":false) did not reach the parent, and does not count."""
    at = call = None
    for raw in lines:
        if call and call in raw and b'"tool_result"' in raw and b'\\"success\\":false' in raw:
            at = call = None
        elif b'"SubagentHandback"' in raw:
            try:
                r = json.loads(raw)
                ids = [b.get("id") for b in r["message"]["content"]
                       if b.get("type") == "tool_use" and b.get("name") == "SubagentHandback"]
                if r["type"] == "assistant" and ids and r["timestamp"]:
                    at, call = r["timestamp"], str(ids[-1] or "").encode()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return at


def round_start(lines):
    """When the agent's round began (BK98), in seconds since the epoch: the first parent message after the latest
    hand-back that a parent message followed. None for an agent never continued after a hand-back. A parent message
    in the middle of a round begins none."""
    from datetime import datetime
    start, at = None, 0
    for i, r, _ in parent_messages(lines):
        back = handed_back(lines[at:i])
        if back:  # a message queued while the agent was handing back can carry an earlier time than the hand-back
            start = max(back, r.get("timestamp") or back)
        at = i
    return datetime.fromisoformat(start.replace("Z", "+00:00")).timestamp() if start else None


def unread(lines):
    """The `Stop line:` text of the parent's latest message that names one, when it does not read as a number of
    tokens; None when it reads, or no message names one (review F9: a mistyped change is named, not ignored)."""
    found = None
    for c in parent_texts(lines):
        if stop_line(c) is not None:
            found = None
        elif m := LOOSE.search(c):
            found = m.group(0).strip()
    return found


KNOWN_ORIGINS = ("coordinator", "peer", "task-notification")  # the kinds measured; only coordinator sets the line


def unknown_origin(lines):
    """The origin kind of the latest later user line or queued_command attachment (message(), review F3) whose
    string text names a stop line under a kind this hook does not know (not coordinator, peer or task-notification);
    "none" when the line has no origin or no kind. None when there is no such line (BK25, BK4's field: origin.kind
    is undocumented, so a renamed kind is named, not ignored)."""
    found = None
    for raw in lines[(prompt_at(lines) or 0) + 1:]:  # after the dispatch prompt (BK42)
        if b"Stop line" not in raw:  # most lines: no parse
            continue
        try:
            m = message(json.loads(raw))
            if m is None:
                continue
            c, kind = m
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if isinstance(c, str) and STOP_LABEL.search(c) and kind not in KNOWN_ORIGINS:
            found = str(kind) if kind else "none"
    return found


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


def start_up(lines):
    """An agent's start-up (BK5): the total at its transcript's first usage record, its tokens before any work of its
    own (instructions, tools, the dispatch prompt); None when it has none."""
    for raw in lines:
        if b'"usage"' not in raw:
            continue
        try:
            u = json.loads(raw)["message"]["usage"]
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(u, dict):
            return sum(int(u.get(k) or 0) for k in FIELDS)
    return None


def main():
    bad = None
    try:
        d = json.loads(sys.stdin.read())
        if not d.get("agent_id") or d.get("tool_name") in REPORT_TOOLS:
            return
        lines = transcript(d).read_bytes().splitlines()
        limit = line(lines)
        if limit is None:
            return
        used = spent(lines[1:])
        if used is None:
            return
        if used < limit:
            given = sum(1 for c in parent_texts(lines) if stop_line(c) is not None)
            if used >= NOTICE_FROM * limit and notice_due(d, limit, given):
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext":
                                                         NOTICE.format(used=used, limit=limit, left=limit - used)}}))
            return
        repo = closing_commit(d)
        if repo is not False and spend_closing_commit(d, repo):
            return
        bad = unread(lines)
        odd = unknown_origin(lines)
    except Exception:  # fail open: a broken check never stops an agent
        return
    reason = (f"bakehouse stop-line: this agent has used {used:,} tokens, at or past the stop line of {limit:,} "
              f"in its dispatch prompt or its parent's latest message. Make no more tool calls except to send your report, and one closing commit of work "
              f"already staged (a plain git commit -m, or predict-gate.sh seal-code), once. Send your findings so far "
              f"now, with SubagentHandback if you have it, else as your final reply, and say that the work stopped "
              f"at the stop line and what is left undone. {CONTINUE} If a job you started is still running (a measurement, a mutant "
              f"batch), list each one in the report: its pid or output file, and the commands to run when it ends. "
              f"List in the report each file you wrote outside the repository and your record folder (a scratch or "
              f"temporary folder), with its full path, so the work in it is not lost. "
              f"{SHAPE}")
    if bad:
        reason += (f" Your parent's later '{bad}' was not read as a number of tokens, so the line above holds: say so "
                   f"in your report.")
    if odd:
        reason += (f" A later message naming a stop line came with origin kind '{odd}', which this hook does not read "
                   f"as your parent's, so it did not change the line above: say so in your report.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
