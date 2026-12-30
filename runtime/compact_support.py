#!/usr/bin/env python3
"""Compact support (BK89), for every project, with a team or without one. Standard library only, Python 3.9 or later.

  compact_support.py remind    the UserPromptSubmit hook: one line when the context of the session's last turn is at
                               or past the limit, else nothing.

The order is read, decide, print. window() and reminder() decide, and read no file, no clock and no environment. The
fields of the session record are read by pm_base.py (size_row); the settings file's fields are read here.

Named limits: a session started with --autocompact, or under managed settings or a project's own settings file that
sets a size, may compact before the reminder; with a window of 100,000 a session that opens with many tools may be past
60,000 from its first turn; the reminder comes with the owner's next prompt, not in the middle of a long turn.
"""
import json
import os
import re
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


def user_settings(env) -> dict:
    """The object of the user settings file; empty when there is none or it does not read."""
    folder = env.get("CLAUDE_CONFIG_DIR") or os.path.join(env.get("HOME") or str(Path.home()), ".claude")
    try:
        text, _ = bakehouse_board.file_text(os.path.join(folder, "settings.json"))
        got = json.loads(text)
    except (OSError, ValueError, TypeError, RecursionError):  # TypeError: not a regular file, so no text
        return {}
    return got if isinstance(got, dict) else {}


def setting_line(path):
    """The text of the setting's file; None when there is no such file, "" when it cannot be read."""
    try:
        text, why = bakehouse_board.file_text(path)
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        return ""
    return "" if why else text.strip()


def remind(env, stream):
    """reminder() for the hook input on stream, or None."""
    row = pm_base.last_row(json.load(stream).get("transcript_path"), pm_base.size_row)
    if not row or row == pm_base.COMPACTED:
        return None
    model, size = row
    path = locator.machine_dir(env) / SETTING
    return reminder(size, window(model, env, user_settings(env)), setting_line(path), datetime.now(timezone.utc), path)


def main(argv, env=os.environ, stream=sys.stdin):
    out = {"remind": remind}[argv[0]](env, stream)
    if out:
        print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
