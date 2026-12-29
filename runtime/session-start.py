#!/usr/bin/env python3
"""The plugin's SessionStart hook (design 05 §9, §10.1 item 8). Standard library only. Always exits 0: a
hook must never stop a session from starting.

1. Works on one git-hook launcher only: that of the clone of the folder below (its common git folder's
   bakehouse/git-hook, so a linked worktree's session works on its main clone's), never another project's, and
   only when $CLAUDE_PLUGIN_ROOT holds runtime/predict-gate.sh (BK26, amendments 1 and 2):
   a. A missing launcher is written, with $CLAUDE_PLUGIN_ROOT as its target, only when this project's hooks carry
      bakehouse's marker.
   b. An existing launcher's target moves to $CLAUDE_PLUGIN_ROOT only when the target is gone (its
      runtime/predict-gate.sh or runtime/ops-gap.sh is not executable), checked first; or when the target is a
      version folder beside $CLAUDE_PLUGIN_ROOT (the same plugin cache folder), both .claude-plugin/plugin.json
      versions read as X.Y.Z, and $CLAUDE_PLUGIN_ROOT's is strictly newer. Else it leaves it: an older or equal
      version, a local copy chosen with `bakehouse setup`, or a version it cannot read (only setup moves those).
   c. Move-over: hooks with bakehouse's marker that exec any other path (the machine folder's launcher, which older
      copies wrote, or an old path after the clone was moved or copied) are rewritten to exec the clone's launcher.
      A hook without the marker is untouched, and nothing is moved over under core.hooksPath, whose folder may be
      shared by other repositories: there, a hook that still runs the machine folder's git-hook (the line an older
      `bakehouse setup` printed) gets one line naming it, and nothing is written (BK26 fix2).
   The machine folder's git-hook is never written or deleted.
2. Finds the project through the locator, from the folder locator.hook_folder names ($CLAUDE_PROJECT_DIR,
   else the hook input's cwd, else the process cwd: after a compaction the process cwd is wherever the
   shell last was), and prints, for the session's context:
   nothing when there is no team; the locator's message when setup is needed; with a team and the role
   choice `pm`, one instruction to load the PM skill; nothing with `none`.
3. With a team whose binding names `mainFollows`: one line when the main clone's branch has engine commits (commits
   touching the code roots) that this checkout's HEAD does not have; nothing when it has none.
4. With a team in records format 2: the records sync (runtime/records_sync.py), within its bound; one line when it
   fails, naming why. It never stops the session.
5. With a team whose records hold a running mode (runtime/run_mode.py, BK39): one line, the mode, its decision and its
   dials, or why the mode written is not in force; nothing when none is set.
6. With a team, the role `pm` and an input that names the session's model (BK76): one line, what the team follows
   (the base runtime/pm_base.py reads, the adapter the dispatch hook uses) and whether the session is lowered. With
   no model in the input: no such line. The input is read once here (hook_input) and the same text is handed on to
   locator.hook_folder, which reads it only when $CLAUDE_PROJECT_DIR is not set.
7. With a team, the role `pm` and an input whose `source` is `compact` or `resume` (BK78): one line straight after
   the PM line, the version of the plugin whose hook runs ($CLAUDE_PLUGIN_ROOT) and where its PM skill and change
   command texts are, because the conversation may still hold an older version's. With a version that cannot be
   read, or any other source, or none: no such line. The source is read from the text hook_input read.
8. With a team, the role `pm` and a path `plan.md` at the top of the records (BK80): the project's plan, the last
   thing printed, at every source: one heading line, then the owner's aim, the measure and the tree, cut to 6,000
   characters (runtime/bakehouse_plan.py, session_text). With no such path: nothing, and nothing else changes. An
   output whose encoding cannot hold the tree's box characters gets the tree drawn in plain ASCII characters.

The role choice is the file `role` in the machine folder: `pm` or `none`. A missing file means `pm`; any
other content is read as `pm`, and one line says so.
"""
import io
import json
import os
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

PM = ("bakehouse: this project has a team. Be its PM: load the `bakehouse:pm` skill now and follow it "
      "for the whole session.")


def marked_hooks(folder):
    """{name: (path, text)} of this project's pre-commit and post-commit hooks that carry bakehouse's marker line
    (`bakehouse setup` wrote them). Nothing under core.hooksPath: that folder may be shared by other repositories, and
    setup does not write there either (BK26 fix1, F1)."""
    if bakehouse_setup.hooks_path_set(folder):
        return {}
    p = bakehouse_setup.git(folder, "rev-parse", "--path-format=absolute", "--git-path", "hooks")
    if p.returncode or not p.stdout.strip():
        return {}
    found = {}
    for name in ("pre-commit", "post-commit"):
        hook = Path(p.stdout.strip()) / name
        try:
            text = hook.read_text(errors="replace")
        except OSError:
            continue
        if bakehouse_setup.MARKER in text:
            found[name] = (hook, text)
    return found


def exec_path(text):
    """The path a hook's `exec <path> <name>` line names (bakehouse_setup.hook_stub), or None."""
    for line in text.splitlines():
        if line.startswith("exec "):
            try:
                words = shlex.split(line)
            except ValueError:
                return None
            return words[1] if len(words) > 1 else None
    return None


def moves(target, root) -> bool:
    """BK26 amendment 1 (4) and (5): a session start moves a launcher whose target is `target` to `root` only when
    the target is gone, checked first, or is a version folder beside root with an older X.Y.Z version."""
    if not target or not all(os.access(Path(target, "runtime", s), os.X_OK) for s in ("predict-gate.sh", "ops-gap.sh")):
        return True
    if Path(target).resolve().parent != Path(root).resolve().parent:
        return False
    old, new = bakehouse_setup.plugin_version(target), bakehouse_setup.plugin_version(root)
    return old is not None and new is not None and new > old


def retarget(env, folder):
    root = env.get("CLAUDE_PLUGIN_ROOT")
    if not root or not (Path(root) / "runtime" / "predict-gate.sh").is_file():
        return
    path = bakehouse_setup.launcher_path(folder)
    if path is None:
        return
    hooks = marked_hooks(folder)
    if path.is_file():  # an existing launcher keeps its target unless rules (4) and (5) move it (BK26 fix1, F2)
        target = bakehouse_setup.launcher_target(path)
        if target != root and moves(target, root):
            bakehouse_setup.write_launcher(root, folder)
    elif hooks:
        bakehouse_setup.write_launcher(root, folder)
    for name, (hook, text) in hooks.items():
        if exec_path(text) not in (None, str(path)):  # move-over (6): the machine launcher, or a moved clone's path
            bakehouse_setup.write_atomic(hook, bakehouse_setup.hook_stub(path, name))


def role(env):
    path = locator.machine_dir(env) / "role"
    try:
        text = path.read_text().strip()
    except FileNotFoundError:
        return "pm", None
    except OSError as e:
        return "pm", f"bakehouse: cannot read {path} ({e}); treating the role choice as `pm`."
    if text in ("pm", "none"):
        return text, None
    return "pm", f"bakehouse: {path} holds {text!r}, not `pm` or `none`; treating it as `pm`."


def hooks_path_notice(env, folder):
    """BK26 fix2: under core.hooksPath, the line naming the hooks there that still run the machine folder's git-hook,
    which no session start keeps current any more; or None. It writes nothing: that folder may be shared."""
    if not bakehouse_setup.hooks_path_set(folder):
        return None
    p = bakehouse_setup.git(folder, "rev-parse", "--path-format=absolute", "--git-path", "hooks")
    if p.returncode or not p.stdout.strip():
        return None
    machine = str(locator.machine_dir(env) / "git-hook")
    stale = {}
    for name in ("pre-commit", "post-commit"):
        hook = Path(p.stdout.strip()) / name
        try:
            if machine in hook.read_text(errors="replace"):
                stale[name] = str(hook)
        except OSError:
            pass
    if not stale:
        return None
    # fix3: setup prints a pre-commit line only with --pre-commit (bakehouse_setup.install_hooks)
    setup = "bakehouse setup --pre-commit" if "pre-commit" in stale else "bakehouse setup"
    return (f"bakehouse: {' and '.join(stale.values())} run{'s' if len(stale) == 1 else ''} the machine folder's "
            f"git-hook ({machine}), which bakehouse no longer keeps current. Run `{setup}` in this project and put "
            f"the line{'s' if len(stale) > 1 else ''} it prints in place of {'those' if len(stale) > 1 else 'that one'}.")


def main_follows_notice(project):
    """The line saying the main clone's mainFollows branch has N > 0 engine commits this checkout's HEAD lacks, a
    line saying the binding's code roots stop the count, or None (the switch off, none missing, or anything git
    cannot answer)."""
    try:
        binding = json.loads(project.binding.read_text())
        branch = locator.main_follows(binding)
        tip = locator.main_tip(project, branch) if branch else None
        if not tip:
            return None
        try:
            roots = locator.code_roots(binding)
        except locator.BadCodeRoots as e:  # 0.18.35: say why, never drop the notice with no word
            return f"bakehouse: cannot count {branch}'s engine commits this branch lacks: {e}"
        n = locator.missing_engine_commits(project, tip, "HEAD", roots)
    except Exception:  # noqa: BLE001 - a notice never stops a session
        return None
    if not n:
        return None
    return (f"bakehouse: {branch} has {n} engine commit{'s' if n != 1 else ''} this branch does not have: merge it "
            "in before the next work order's baseline")


class Handed(io.StringIO):
    """BK76: the input's text, handed on as a stream locator.hook_folder reads. It asks select() whether the stream is
    ready, which needs a file number, and an io.StringIO has none: this one answers with the real stream's, which is
    ready because it was read to its end. The number is taken before the read (hook_input), so that a stream that
    gives none after it loses no text."""

    def __init__(self, text, number):
        super().__init__(text)
        self.number = number

    def fileno(self):
        return self.number


def hook_input(stream):
    """BK76: (the hook input's text, the stream to hand on to locator.hook_folder). The text is read once, under
    locator.hook_folder's own conditions (not a terminal, and something to read within half a second); with none
    read, (None, None), and the locator judges as it does with no stream."""
    try:
        import select
        if stream is not None and not stream.isatty() and select.select([stream], [], [], 0.5)[0]:
            number = stream.fileno()
            text = stream.read()
            return text, Handed(text, number)
    except (OSError, ValueError, AttributeError):
        pass
    return None, None


def session_base(text):
    """pm_base.read's base when the input (text) names the session's model; else None. The base is read and not kept:
    only a dispatch writes pm-base.json, which the view calls the last base a dispatch read."""
    import pm_base
    try:
        base = pm_base.read(json.loads(text or "{}"), write=False)
    except ValueError:
        return None
    return base if base["modelSource"] == "input" else None


def follows_line(text):
    """BK76: what the team follows, in one line, when the input (text) names the session's model; else None. The
    base is session_base's and the lowered values role_levels.lowered's: this line holds no rule of its own."""
    import role_levels
    base = session_base(text)
    if not base:
        return None
    low = role_levels.lowered((base["model"], base["effort"]))
    return (f"bakehouse: the team follows this session: {base['model']} ({base['id']}), "
            + ("its effort is read at each dispatch" if base["effortSource"] == "default" else f"at {base['effort']}")
            + ": each role's model and effort are worked out from it."
            + (f" This session is lowered (its {' and its '.join(low)} below {' at '.join(role_levels.FULL)}), and "
               "every role that follows it is lowered with it." if low else ""))


def held_lines(text, records, follows):
    """BK87: follows (follows_line's answer) with what is held for the team whose records folder is records: a held
    base takes its place, settings with no held base add a line after it, and a file that does not read is named
    before it. With no held file on the computer: [follows]."""
    import team_levels
    if not team_levels.any_held():
        return [follows]
    state, unread = team_levels.read(records)
    if unread:
        return [f"bakehouse: {unread}, so nothing is held (`bakehouse roles normal` makes it new, `bakehouse roles "
                "follow` clears it).", follows]
    if not state:
        return [follows]
    import bakehouse_roles
    own, base = bakehouse_roles.own_settings(state), state.get("base")
    if not base:
        return [follows, f"bakehouse: roles held on a level of their own: {own}."]
    now, session = session_base(text), ""
    if now:
        effort = "" if now["effortSource"] == "default" else f", at {now['effort']}"
        session = f"this session is {now['model']} ({now['id']}){effort}, and does not move them; "
    return [f"bakehouse: the team's levels are held at {base['model']} at {base['effort']}, set {base['time'][:10]}; "
            f"{session}set on their own: {own or 'none'}. `bakehouse roles normal` takes this session's level for the "
            "team, `bakehouse roles follow` lets the team follow the session again."]


def version_line(env, text):
    """BK78: for a session that starts again after a compaction or a resume (the input's `source`, in text), the
    line naming the version of the plugin whose hook runs ($CLAUDE_PLUGIN_ROOT, as team_roles.stale_hooks reads it)
    and where its skill and command texts are; else None. None too when the version cannot be read."""
    try:
        source = json.loads(text or "{}").get("source")
    except (ValueError, AttributeError):
        return None
    root = env.get("CLAUDE_PLUGIN_ROOT")
    if not root or source not in ("compact", "resume"):
        return None
    version = bakehouse_setup.plugin_version(root)
    if version is None:
        return None
    return (f"bakehouse: plugin {'.'.join(map(str, version))} runs here. Skill or command text in this conversation "
            "from another version's folder is old: call the skill again, and if the answer is the earlier text, read "
            f"{Path(root, 'skills', 'pm', 'SKILL.md')} and {Path(root, 'commands', 'change.md')}.")


def main(env=os.environ, stream=sys.stdin):
    text, handed = hook_input(stream)
    folder = locator.hook_folder(env, handed)
    try:
        retarget(env, folder)
    except Exception as e:
        print(f"bakehouse: could not retarget the git-hook launcher: {e}", file=sys.stderr)
    try:
        notice = hooks_path_notice(env, folder)
    except Exception:  # noqa: BLE001 - a notice never stops a session
        notice = None
    if notice:
        print(notice)
    try:
        project = locator.find(folder, env)
    except locator.SetupNeeded as e:
        print(f"bakehouse: {e}")
        return
    if project is None:
        return
    choice, note = role(env)
    if note:
        print(note)
    if choice == "pm":
        print(PM)
        try:  # BK78: after a compaction or a resume, the plugin version that runs, straight after the PM line
            line = version_line(env, text)
        except Exception:  # noqa: BLE001 - a notice never stops a session
            line = None
        if line:
            print(line)
    notice = main_follows_notice(project)
    if notice:
        print(notice)
    try:
        import records_sync
        line = records_sync.quiet(project.records)
    except Exception as e:  # noqa: BLE001 - a sync never stops a session
        line = f"bakehouse sync: failed: {e!r}"
    if line:
        print(line)
    try:  # BK39: the running mode in one line, after the sync (which may bring a newer one); none set: nothing
        import run_mode
        line = run_mode.line(project)
    except Exception as e:  # noqa: BLE001 - a notice never stops a session
        line = f"Running mode: unreadable ({e!r})"
    if line:
        print(f"bakehouse: {line}")
    if choice == "pm":
        try:  # BK76: what the team follows, after the running mode line; an input that names no model: nothing
            line = follows_line(text)
        except Exception:  # noqa: BLE001 - a notice never stops a session
            line = None
        try:  # BK87: what is held for the team goes in that line's place, or beside it
            lines = held_lines(text, project.records, line)
        except Exception:  # noqa: BLE001 - a notice never stops a session
            lines = [line]
        for line in filter(None, lines):
            print(line)
        try:  # BK80: the project's plan, last, after the sync (which may bring a newer one); no plan file: nothing
            import bakehouse_plan
            line = bakehouse_plan.for_output(sys.stdout, lambda plain: bakehouse_plan.session_text(project,
                                                                                                    plain=plain))
            if line:
                print(line)
        except Exception:  # noqa: BLE001 - a notice never stops a session
            pass


if __name__ == "__main__":
    try:
        import bakehouse_setup  # noqa: E402 - inside the try: a failed import must not stop the session
        import locator  # noqa: E402
        main()
    except Exception as e:
        print(f"bakehouse: session-start failed: {e!r}", file=sys.stderr)
    sys.exit(0)
