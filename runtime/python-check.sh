# shellcheck shell=bash
# Sourced, never run, by each runtime/*.sh wrapper before it calls python3 (BK10), and by bin/bakehouse when it is
# started under a Python older than 3.10 (BK43). Sets _bakehouse_python to the Python the wrapper runs: the first
# Python 3.10 or later, the oldest Python the tools load under, from python3 on PATH, then python3.14 down to
# python3.10 on PATH, then /opt/homebrew/bin/python3 and /usr/local/bin/python3 (BK43: macOS's /usr/bin/python3 is
# 3.9 and can come first). When none is found it stops at once with one line naming each Python tried, exit 127.
# _bakehouse_python_search, read only here and set for tests only (never export it), replaces the candidates after
# python3 (tests give their own; empty: only python3). The Claude Code hooks do not come through here: they run
# python3 directly and still load under 3.9 (README, "Requirements"). The two git hooks do (predict-gate.sh hook,
# ops-gap.sh), and every hook's refusal starts ops-event.sh: a wrapper they start sets _bakehouse_hook=1 before
# sourcing this file, and then only python3's presence is checked and python3 is run, so a hook runs under 3.9 as
# before (BK25 review F2, F3; the owner's blind review F1).
_bakehouse_python=python3
if [ "${_bakehouse_hook:-}" = 1 ]; then
  command -v python3 >/dev/null 2>&1 || { echo "$(basename "$0"): python3 not found on PATH — this tool needs it (standard library only)." >&2; exit 127; }
  return 0
fi
_bakehouse_python="" _bakehouse_tried=""
# shortcut: a candidate path holding a space is not supported (the list splits on spaces); upgrade if one is needed.
for _bakehouse_c in python3 ${_bakehouse_python_search-python3.14 python3.13 python3.12 python3.11 python3.10 /opt/homebrew/bin/python3 /usr/local/bin/python3}; do
  _bakehouse_p="$(command -v "$_bakehouse_c" 2>/dev/null)" || continue
  case "$_bakehouse_tried" in "$_bakehouse_p is "* | *", $_bakehouse_p is "*) continue ;; esac  # one Python by two names: tried once (an exact match of a tried path)
  _bakehouse_py="$("$_bakehouse_p" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || true)"
  case "$_bakehouse_py" in
    "" | [0-2].* | 3.[0-9]) _bakehouse_tried="${_bakehouse_tried:+$_bakehouse_tried, }$_bakehouse_p is Python ${_bakehouse_py:-of an unknown version}" ;;
    *) _bakehouse_python="$_bakehouse_p"; break ;;
  esac
done
if [ -z "$_bakehouse_python" ]; then
  [ -n "$_bakehouse_tried" ] || { echo "$(basename "$0"): python3 not found on PATH — this tool needs it (standard library only)." >&2; exit 127; }
  echo "$(basename "$0"): $_bakehouse_tried; this tool needs Python 3.10 or later." >&2
  exit 127
fi
