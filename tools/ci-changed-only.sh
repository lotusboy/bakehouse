#!/usr/bin/env bash
# BK37: whether the test suite must run for a commit, from the files it changes against its first parent.
#   tools/ci-changed-only.sh [<commit>]        (default HEAD; run inside the repository)
# Prints one line, "suite=run" or "suite=skip" (the form $GITHUB_OUTPUT takes), and why on stderr; exits 0 either way.
# The rule: the suite is skipped only when the read succeeded, the list is not empty, and every changed path is
# exactly docs/TRACKER.md, CHANGELOG.md or .claude-plugin/plugin.json (a path, never a file name: the example
# project's examples/notes-app/docs/TRACKER.md runs the suite). Anything else runs it.
# One rule, two readers: ci.yml's tests job runs it on its checkout (fetch-depth 2; on a pull request HEAD is GitHub's
# merge commit and HEAD^1 the base tip, on a push to main HEAD^1 is the first parent, as Lint's release-notes step
# reads it), and the release script's finish runs the copy in the merge commit on each commit it walks back over.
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
    docs/TRACKER.md | CHANGELOG.md | .claude-plugin/plugin.json) ;;
    *)
      echo "suite=run"
      echo "$c changes $f: the suite runs" >&2
      exit 0
      ;;
  esac
done <<< "$files"
echo "suite=skip"
echo "$c changes only release files ($(printf '%s' "$files" | tr '\n' ' ')): the suite is skipped" >&2
