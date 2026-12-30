#!/usr/bin/env python3
"""Compact support (BK89), for every project, with a team or without one. Standard library only, Python 3.9 or later.

  compact_support.py remind    the UserPromptSubmit hook: one line when the context of the session's last turn is at
                               or past the limit, else nothing.
  compact_support.py summary   the PreCompact hook: the fixed text Claude Code takes as instructions for the summary.

Each prints nothing when the user settings file wires its counterpart (COUNTERPARTS) and that file is on the disk.
Both exit 0 whatever happens: a hook's exit 2 would block a prompt or a compaction.

The order is read, decide, print. window() and reminder() decide, and read no file, no clock and no environment. The
fields of the session record are read by pm_base.py (size_row); the settings file's fields are read here.

Named limits: a counterpart wired in a project's settings file is not seen; with the other tool's reminder switched off
but still wired in, the reminder here stays silent too; a session started with --autocompact, or under managed settings
or a project's own settings file that sets a size, may compact before the reminder; with a window of 100,000 a session
that opens with many tools may be past 60,000 from its first turn; the reminder comes with the owner's next prompt, not
in the middle of a long turn.
"""
import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bakehouse_board  # noqa: E402
import locator  # noqa: E402
import pm_base  # noqa: E402

LIMIT = 250_000  # tokens: the limit with no setting
SHARE = 60  # percent of the window in force: the limit is at most this
SETTING = "compact-at"  # the setting's file, in the machine folder
NUMBER = re.compile(r"[0-9]{1,12}")
FULL, SMALL = 1_000_000, 200_000  # the two windows a model has
# shortcut: claude-opus-4-6 and claude-sonnet-4-6 can also run with 1,000,000 and the session record does not say which,
# so such a session is reminded early; upgrade when the record or the hook input names the window
SMALL_MODELS = ("claude-opus-4-6", "claude-sonnet-4-6", "claude-opus-4-5", "claude-opus-4-1", "claude-opus-4-2025",
                "claude-opus-4@", "claude-sonnet-4-5", "claude-sonnet-4-2025", "claude-sonnet-4@", "claude-haiku-4-5")
# for each of the two: the hook event, and how the path of the script that does the same job ends
COUNTERPARTS = {"remind": ("UserPromptSubmit", "/runtime/context-meter.sh"),
                "summary": ("PreCompact", "/runtime/pre-compact.sh")}
SUMMARY = """bakehouse: instructions for this summary.

Keep:
- the task in hand and its state;
- each open decision, and whose it is;
- branch names, commit ids and counts, as written;
- what the owner said to do or not to do.

List apart what was decided or done and is in no file yet.

Drop tool output and file contents."""


def number(text):
    """The whole number above 0 that text is, else None."""
    return int(text) or None if NUMBER.fullmatch(text) else None


def window(model, env, settings) -> int:
    """The window in force for a session on model: env is the process's variables, settings the object of the user
    settings file. The first size wins: the variable, the model's saved size, the saved size for every model."""
    off = str(env.get("CLAUDE_CODE_DISABLE_1M_CONTEXT", "")).strip().lower() in ("1", "true", "yes", "on")
    own = SMALL if off or model.startswith(SMALL_MODELS) else FULL
    saved = settings.get("modelSettings")
    mine = saved.get(model) if isinstance(saved, dict) else None
    for size in (number(env.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "")),
                 mine.get("autoCompactWindow") if isinstance(mine, dict) else None,
                 settings.get("autoCompactWindow")):
        if type(size) is int and size > 0:
            return min(size, own)
    return own


def reminder(size, window, setting, now, path):
    """The reminder's line, or None. size is the context and window the window in force, in tokens; setting is the line
    of the setting's file, None with no such file; now is a time in UTC; path is that file, as the line names it."""
    asked, unread = LIMIT, False
    if setting is not None:
        pause = re.fullmatch(r"paused until (\S+)", setting)
        until = bakehouse_board.when(pause.group(1)) if pause else None
        if until:
            if now < until:
                return None
        elif number(setting):
            asked = number(setting)
        else:
            unread = True
    limit = min(asked, window * SHARE // 100)
    if size < limit:
        return None
    line = (f"bakehouse: the context is {size:,} tokens, at or past the limit of {limit:,}. At the next natural break, "
            f"write down what is not yet in a file, then ask the owner to type /compact. The limit's setting, {path}, "
            f"takes a whole number of tokens, or `paused until <time>` (YYYY-MM-DD or YYYY-MM-DDTHH:MMZ).")
    return line + (" Its line does not read, so it counts as no setting." if unread else "")


def home(env) -> str:
    return env.get("HOME") or str(Path.home())


def user_settings(env) -> dict:
    """The object of the user settings file; empty when there is none or it does not read."""
    folder = env.get("CLAUDE_CONFIG_DIR") or os.path.join(home(env), ".claude")
    try:
        text, _ = bakehouse_board.file_text(os.path.join(folder, "settings.json"))
        got = json.loads(text)
    except (OSError, ValueError, TypeError, RecursionError):  # TypeError: not a regular file, so no text
        return {}
    return got if isinstance(got, dict) else {}


def words(command) -> list:
    """The words of a command's shell text, quotes taken off and `;`, `|` and `&` apart; none when it does not read."""
    if not isinstance(command, str):
        return []
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return []


def wired(settings, event, ending, home) -> bool:
    """Whether a command of the settings' hooks for event names a file on the disk whose path ends in ending, with `~`
    and `$HOME` read as home. The command is not run, and the file is looked for and not opened."""
    hooks = settings.get("hooks")
    groups = hooks.get(event) if isinstance(hooks, dict) else None
    for group in groups if isinstance(groups, list) else []:
        entries = group.get("hooks") if isinstance(group, dict) else None
        for entry in entries if isinstance(entries, list) else []:
            for word in words(entry.get("command") if isinstance(entry, dict) else None):
                path = re.sub(r"^~(?=/)|\$HOME\b|\$\{HOME\}", lambda _: home, word)
                if path.endswith(ending) and os.path.isfile(path):
                    return True
    return False


def setting_line(path):
    """The text of the setting's file; None when there is no such file, "" when it cannot be read."""
    try:
        text, why = bakehouse_board.file_text(path)
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        return ""
    return "" if why else text.strip()


def remind(env, stream, settings):
    """reminder() for the hook input on stream, or None."""
    row = pm_base.last_row(json.load(stream).get("transcript_path"), pm_base.size_row)
    if not row or row == pm_base.COMPACTED:
        return None
    model, size = row
    path = locator.machine_dir(env) / SETTING
    return reminder(size, window(model, env, settings), setting_line(path), datetime.now(timezone.utc), path)


def main(argv, env=os.environ, stream=sys.stdin):
    kind = argv[0]
    event, ending = COUNTERPARTS[kind]
    settings = user_settings(env)
    if wired(settings, event, ending, home(env)):
        return
    out = SUMMARY if kind == "summary" else remind(env, stream, settings)
    if out:
        print(out)
        sys.stdout.flush()


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as e:  # noqa: BLE001 - a prompt or a compaction is never held back
        print(f"bakehouse: compact support failed: {e!r}", file=sys.stderr)
    os._exit(0)  # not sys.exit: a reader that closed the output would make Python's own last flush exit 120
