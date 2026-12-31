#!/usr/bin/env python3
"""Compact support (BK89), for every project, with a team or without one. Standard library only, Python 3.9 or later.

  compact_support.py remind    the UserPromptSubmit hook: one line when the context of the session's last turn is at
                               or past the limit, else nothing.
  compact_support.py summary   the PreCompact hook: the fixed text Claude Code takes as instructions for the summary.

Each prints nothing when the user settings file wires its counterpart (COUNTERPARTS) and that file is on the disk.
Both exit 0 whatever happens: a hook's exit 2 would block a prompt or a compaction.

The order is read, decide, print. window() and reminder() decide, and read no file, no clock and no environment. The
fields of the session record are read by pm_base.py (size_row); the settings files' fields are read here.
Which settings file counts, and where it stands, is as Claude Code 2.1.330 was measured to do (BK94, `/autocompact`).

Named limits: a counterpart wired in a project's settings file is not seen; with the other tool's reminder switched off
but still wired in, the reminder here stays silent too; a session started with --autocompact, or under managed settings
that set a size, may compact before the reminder; [1m] given or left out by --model alone is not seen; a model newer
than the Claude Code that runs it is taken as one it knows; with a window of 100,000 a session that opens with many
tools may be past 60,000 from its first turn; the reminder comes with the owner's next prompt, not in the middle of a
long turn.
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
VARIABLE_LEAST = 100_000  # Claude Code raises a smaller size in the variable to this; a saved size is not raised
BUFFER = 33_000  # this many tokens before the window is full Claude Code compacts, or with that off takes no prompt
TUNED = 400_000  # the window of a TUNED_MODELS session with no size saved, from TUNED_SINCE on
TUNED_SINCE = (2, 1, 334)
TUNED_MODELS = re.compile(r"claude-(fable-|opus-4-[789]|(opus|sonnet|haiku)-[5-9])")
ON = ("1", "true", "yes", "on")  # the values that switch a variable on
WITH_1M = ("claude-opus-4-6", "claude-sonnet-4-6")  # small, and 1,000,000 when chosen as <name>[1m]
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


def bare(name):
    """A model's name without a trailing [1m] and a trailing date (`-` or `@` and eight digits)."""
    return re.sub(r"([-@][0-9]{8})?(\[1m\])?$", "", name)


def variable_size(text):
    """The size CLAUDE_CODE_AUTO_COMPACT_WINDOW gives: a whole number above 0, alone or with k or M in either case,
    and at least VARIABLE_LEAST, as Claude Code takes it; None for any other text."""
    found = re.fullmatch(r"([0-9]{1,12})([kKmM]?)", text)
    size = found and int(found[1]) * {"": 1, "k": 1_000, "m": 1_000_000}[found[2].lower()]
    return max(size, VARIABLE_LEAST) if size else None


def saved_size(model, settings):
    """What the settings file saves as model's own size, None when it saves nothing. The names are compared bare, and
    the key Claude Code saves under, the bare one, comes first."""
    saved = settings.get("modelSettings")
    mine = bare(model)
    for name, entry in sorted(saved.items() if isinstance(saved, dict) else (), key=lambda x: x[0] != mine):
        if bare(name) == mine and isinstance(entry, dict) and "autoCompactWindow" in entry:
            return entry["autoCompactWindow"]
    return None


def chosen(env, scopes) -> str:
    """The model a session starts on, as it was set: the variable, else the first settings file that names one. An alias
    is read through its own variable. Empty when none is set."""
    saved = [x["model"] for x in scopes if isinstance(x.get("model"), str)]
    name = (env.get("ANTHROPIC_MODEL") or (saved[0] if saved else env.get("ANTHROPIC_DEFAULT_MODEL", ""))).lower()
    alias = re.fullmatch(r"(opus|sonnet)(\[1m\])?", name)
    pinned = alias and env.get(f"ANTHROPIC_DEFAULT_{alias[1].upper()}_MODEL")
    return pinned.lower() + (alias[2] or "") if pinned else name


def switched(env, name) -> bool:
    return str(env.get(name, "")).strip().lower() in ON


def own_window(model, env, scopes) -> int:
    """The window model itself has in this session."""
    name = chosen(env, scopes)
    wide = model.startswith(WITH_1M) and (model.endswith("[1m]") or name.endswith("[1m]") and bare(name) == bare(model))
    small = switched(env, "CLAUDE_CODE_DISABLE_1M_CONTEXT") or model.startswith(SMALL_MODELS) and not wide
    return SMALL if small else FULL


def compaction_off(env, scopes, beside) -> bool:
    """Whether auto-compaction is off: by a variable, else by the first file that says on or off. beside is the object
    of .claude.json, which comes last."""
    said = [x["autoCompactEnabled"] for x in (*scopes, beside) if type(x.get("autoCompactEnabled")) is bool]
    return switched(env, "DISABLE_AUTO_COMPACT") or switched(env, "DISABLE_COMPACT") or said[:1] == [False]


def window(model, env, scopes, own, unset) -> int:
    """The window in force for a session on model: env is the process's variables, scopes the objects of the settings
    files, the one that wins first and the user's last. The variable's size wins; then the first file with a size, in it
    the model's own before the one for every model. own is the most it can be;
    with no size, or "auto" saved for the model, it is unset."""
    given = variable_size(env.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW", ""))
    if given:
        return min(given, own)
    for settings in scopes:
        least = 1 if settings is scopes[-1] else VARIABLE_LEAST  # Claude Code passes over a smaller size in a file
        for size in (saved_size(model, settings), settings.get("autoCompactWindow")):
            if type(size) is int and size >= least:
                return min(size, own)
            if size == "auto" and size == saved_size(model, settings):
                return unset
    return unset


def reminder(size, window, setting, now, path, off):
    """The reminder's line, or None. size is the context and window the window in force, in tokens; setting is the line
    of the setting's file, None with no such file; now is a time in UTC; path is that file, as the line names it.
    off is whether auto-compaction is off."""
    end = max(window - BUFFER, 0)
    asked, unread, late = None, False, False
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
    limit = min(asked or LIMIT, window * SHARE // 100)
    if asked and asked > limit:
        late = asked > end
        limit = limit if late else asked
    if size < limit:
        return None
    line = (f"bakehouse: the context is {size:,} tokens, at or past the limit of {limit:,}. At the next natural break, "
            f"write down what is not yet in a file, then ask the owner to type /compact. The limit's setting, {path}, "
            f"takes a whole number of tokens, or `paused until <time>` (YYYY-MM-DD or YYYY-MM-DDTHH:MMZ).")
    if late:
        first = "auto-compaction is off and the session is full first" if off else "Claude Code compacts first"
        line += (f" Its {asked:,} cannot work here: {first}, at about {end:,} of a window of {window:,}, so the limit "
                 f"is {SHARE} percent of the window.")
    return line + (" Its line does not read, so it counts as no setting." if unread else "")


def home(env) -> str:
    return env.get("HOME") or str(Path.home())


def settings_in(folder, name="settings.json") -> dict:
    """The object of a settings file; empty when there is none or it does not read."""
    try:
        text, _ = bakehouse_board.file_text(os.path.join(folder, name))
        got = json.loads(text)
    except (OSError, ValueError, TypeError, RecursionError):  # TypeError: not a regular file, so no text
        return {}
    return got if isinstance(got, dict) else {}


def version_row(line):
    """The version of Claude Code that wrote a row of the session record, as three numbers, else None."""
    try:
        r = json.loads(line)
    except ValueError:
        return None
    version = str(r.get("version")) if isinstance(r, dict) else ""
    found = re.match(r"([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})", version)
    return found and tuple(map(int, found.groups()))


def main_checkout(folder):
    """The top folder of the repository folder is in, for a linked worktree its main checkout's; None outside one. Read
    from the disk: a git call at every prompt costs more."""
    for top in (folder, *folder.parents):
        git = top / ".git"
        if git.is_dir():
            return top
        if git.is_file():
            try:
                own = top / git.read_text(encoding="utf-8").partition("gitdir:")[2].strip()
                return (own / (own / "commondir").read_text(encoding="utf-8").strip()).resolve().parent
            except (OSError, ValueError):  # no commondir: a submodule
                return top
    return None


def project_settings(env, cwd) -> list:
    """The objects of the project's settings files, the one that wins first: the local file at the repository's top (but
    not in the home folder), the local file where the session started, the shared file there."""
    start = env.get("CLAUDE_PROJECT_DIR") or cwd
    if not isinstance(start, str) or not start:
        return []
    try:
        start = Path(start).resolve()
        top = main_checkout(start)
        tops = [top] if top and top != Path(home(env)).resolve() else []
    except (OSError, ValueError, RuntimeError):
        return []
    local = [settings_in(folder / ".claude", "settings.local.json") for folder in (*tops, start)]
    return [*local, settings_in(start / ".claude")]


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
    given = json.load(stream)
    row = pm_base.last_row(given.get("transcript_path"), pm_base.size_row)
    if not row or row == pm_base.COMPACTED:
        return None
    model, size = row
    path = locator.machine_dir(env) / SETTING
    scopes = [*project_settings(env, given.get("cwd")), settings]
    beside = settings_in(env.get("CLAUDE_CONFIG_DIR") or home(env), ".claude.json")
    own = own_window(model, env, scopes)
    off = compaction_off(env, scopes, beside)
    # past 400,000 the session runs in a larger window (a resumed one does); with the percent the default is the model's
    tuned = (own == FULL and size <= TUNED and not off and TUNED_MODELS.match(model)
             and not env.get("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE")
             and (pm_base.last_row(given.get("transcript_path"), version_row) or ()) >= TUNED_SINCE)
    # with auto-compaction off no size counts: a session goes on past a saved one, and past the variable's
    in_force = own if off else window(model, env, scopes, own, TUNED if tuned else own)
    return reminder(size, in_force, setting_line(path), datetime.now(timezone.utc), path, off)


def main(argv, env=os.environ, stream=sys.stdin):
    kind = argv[0]
    event, ending = COUNTERPARTS[kind]
    settings = settings_in(env.get("CLAUDE_CONFIG_DIR") or os.path.join(home(env), ".claude"))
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
