#!/usr/bin/env bash
# BK37: whether the test suite must run for a commit, from the files it changes against its first parent.
#   tools/ci-changed-only.sh [<commit>]        (default HEAD; run inside the repository)
# Prints one line, "suite=run" or "suite=skip" (the form $GITHUB_OUTPUT takes), and why on stderr; exits 0 either way.
# The rule: the suite is skipped only when the read succeeded, the list is not empty, and every changed path is
# exactly docs/TRACKER.md, CHANGELOG.md or .claude-plugin/plugin.json (a path, never a file name: the example
# project's examples/notes-app/docs/TRACKER.md runs the suite). Anything else runs it.
# .claude-plugin/plugin.json counts only when its version is the one key that changed (fix1 F7: it also holds the
# name, the description and the author, and a plugin manifest can hold more); read with python3, and a failed read
# runs the suite.
# One rule, two readers: ci.yml's tests job runs it on its checkout (fetch-depth 2; on a pull request HEAD is GitHub's
# merge commit and HEAD^1 the base tip, on a push to main HEAD^1 is the first parent, as Lint's release-notes step
# reads it), and the release script's finish runs it on each commit it walks back over. Both run the copy held in the
# commit's first parent, never the commit's own (fix1 F1): a change to this rule is judged by the rule before it, so
# editing the rule alone cannot skip the suite. This guards against a mistaken edit, not a hostile one: a pull request
# runs its own ci.yml, which could drop this step altogether, as it could always drop the test step (fix2).
# --no-renames: a file renamed to one of the three would otherwise be listed under its new name only, and the file it
# came from would not count as changed.
set -u
c="${1:-HEAD}"
if ! files="$(git diff --no-renames --name-only "$c^1" "$c" 2> /dev/null)"; then
  echo "suite=run"
  echo "could not read the files $c changes against its first parent: the suite runs" >&2
  exit 0
fi
if [ -z "$files" ]; then
  echo "suite=run"
  echo "$c changes no file against its first parent: the suite runs" >&2
  exit 0
fi
while IFS= read -r f; do
  case "$f" in
    docs/TRACKER.md | CHANGELOG.md) ;;
    .claude-plugin/plugin.json)
      # -I: the standard modules, never a json.py or subprocess.py in the working folder (fix2). The manifests compare as
      # canonical JSON text, not by Python's ==, which counts 1, 1.0 and true as equal (fix2).
      if ! python3 -I - "$c" 2> /dev/null <<'PY'
import json, subprocess, sys
def manifest(rev):
    out = subprocess.run(["git", "show", rev + ":.claude-plugin/plugin.json"], capture_output=True, check=True)
    d = json.loads(out.stdout)
    d.pop("version")
    return json.dumps(d, sort_keys=True)
sys.exit(0 if manifest(sys.argv[1] + "^1") == manifest(sys.argv[1]) else 1)
PY
      then
        echo "suite=run"
        echo "$c changes .claude-plugin/plugin.json beyond its version (or it could not be read): the suite runs" >&2
        exit 0
      fi
      ;;
    *)
      echo "suite=run"
      echo "$c changes $f: the suite runs" >&2
      exit 0
      ;;
  esac
done <<< "$files"
echo "suite=skip"
echo "$c changes only release files ($(printf '%s' "$files" | tr '\n' ' ')): the suite is skipped" >&2
