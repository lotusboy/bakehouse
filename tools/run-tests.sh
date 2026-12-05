#!/usr/bin/env bash
# Run bakehouse test files as CI does: from runtime/tests, each file with its own HOME, git config and temp
# folder. Usage: tools/run-tests.sh [-v] runtime/tests/test_x.py ...  Exit 0 only when every file passes.
set -uo pipefail
top="$(cd "$(dirname "$0")/.." && pwd)"
verbose=""
if [ "${1:-}" = "-v" ]; then verbose="-v"; shift; fi
[ "$#" -gt 0 ] || { echo "run-tests: name one or more test files" >&2; exit 2; }
fail=0
for f in "$@"; do
  name="$(basename "$f" .py)"
  w="$(mktemp -d)"
  mkdir -p "$w/home/machine" "$w/tmp"
  printf '[user]\n\temail = ci@example.invalid\n\tname = CI\n[init]\n\tdefaultBranch = main\n' > "$w/home/.gitconfig"
  (cd "$top/runtime/tests" && HOME="$w/home" GIT_CONFIG_GLOBAL="$w/home/.gitconfig" TMPDIR="$w/tmp" \
    BAKEHOUSE_MACHINE_DIR="$w/home/machine" BAKEHOUSE_RULES_REGISTER=1 PYTHONDONTWRITEBYTECODE=1 \
    python3 -m unittest $verbose "$name") || fail=1
  rm -rf "${w:?}"
done
exit "$fail"
