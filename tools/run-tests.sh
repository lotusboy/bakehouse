#!/usr/bin/env bash
# Run bakehouse test files as CI does: from runtime/tests, each file with its own HOME, git config and temp
# folder. Usage: tools/run-tests.sh [-v] [-j N] runtime/tests/test_x.py ...  Exit 0 only when every file passes.
# -j N (BK32): N files at once, each still with its own HOME, git config, temp folder and machine folder; each
# file's output is kept and printed whole when it ends, never interleaved, then one line naming the file and its
# result. Nothing is retried: a failing timing test is re-run alone (without -j), and that re-run logged.
# With no -j, one file at a time, its output as it runs.
set -uo pipefail
top="$(cd "$(dirname "$0")/.." && pwd)"
verbose=""
jobs=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -v) verbose="-v"; shift ;;
    -j) case "${2:-}" in
          [1-9]|[1-9][0-9]|[1-9][0-9][0-9]) jobs="$2"; shift 2 ;;
          *) echo "run-tests: -j takes how many files run at once, 1 to 999" >&2; exit 2 ;;
        esac ;;
    *) break ;;
  esac
done
[ "$#" -gt 0 ] || { echo "run-tests: name one or more test files" >&2; exit 2; }
one() {  # one test file, with its own HOME, git config, temp folder and machine folder
  local f="$1" name w rc=0
  name="$(basename "$f" .py)"
  w="$(mktemp -d -t "$name.XXXXXX")"  # BK92: the file's name in the path, as CI's folders have (ci.yml)
  mkdir -p "$w/home/machine" "$w/tmp"
  printf '[user]\n\temail = ci@example.invalid\n\tname = CI\n[init]\n\tdefaultBranch = main\n' > "$w/home/.gitconfig"
  (cd "$top/runtime/tests" && HOME="$w/home" GIT_CONFIG_GLOBAL="$w/home/.gitconfig" TMPDIR="$w/tmp" \
    BAKEHOUSE_MACHINE_DIR="$w/home/machine" BAKEHOUSE_RULES_REGISTER=1 PYTHONDONTWRITEBYTECODE=1 \
    python3 -m unittest $verbose "$name") || rc=1
  rm -rf "${w:?}"
  return "$rc"
}
if [ -z "$jobs" ]; then
  fail=0
  for f in "$@"; do
    one "$f" || fail=1
  done
  exit "$fail"
fi
kept() {  # -j: one file; its output kept, then printed whole under the print lock
  local log rc=0
  log="$(mktemp "$out/log.XXXXXX")"
  one "$1" > "$log" 2>&1 || rc=1
  # shortcut: a worker killed while it holds the lock (one cat and two echoes) leaves the others waiting; upgrade to
  # a lock with a stale check if that is ever seen
  # BK38: the lock is a file bash itself creates with noclobber (an exclusive create, which the kernel makes atomic).
  # It was a folder made by the mkdir command, and on Linux CI runners several mkdir calls at the same instant all
  # succeeded, so two files' output was printed interleaved.
  until (set -o noclobber; : > "$out/print.lock") 2>/dev/null; do sleep 0.1; done
  cat "$log"
  if [ "$rc" = 0 ]; then echo "run-tests: ok $1"; else echo "run-tests: FAILED $1"; echo "$1" >> "$out/failed"; fi
  echo "$1" >> "$out/ran"
  rm "$out/print.lock"
  return 0  # the result is in $out/failed; xargs exits non-zero only when a worker was stopped
}
out="$(mktemp -d)"
trap 'rm -rf "${out:?}"' EXIT
export top verbose out
export -f one kept
touch "$out/ran" "$out/failed"
xrc=0
printf '%s\0' "$@" | xargs -0 -n 1 -P "$jobs" bash -c 'kept "$1"' _ || xrc=$?
ran="$(wc -l < "$out/ran" | tr -d ' ')"
if [ "$xrc" != 0 ] || [ "$ran" != "$#" ]; then  # a worker was killed or xargs stopped: files may not have run
  echo "run-tests: only $ran of $# files ran to the end (xargs exit $xrc): the run fails"
  exit 1
fi
if [ -s "$out/failed" ]; then
  echo "run-tests: $(wc -l < "$out/failed" | tr -d ' ') of $# files failed: $(tr '\n' ' ' < "$out/failed")"
  exit 1
fi
exit 0
