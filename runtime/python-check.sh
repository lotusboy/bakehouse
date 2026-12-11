# shellcheck shell=bash
# Sourced, never run, by each runtime/*.sh wrapper before it calls python3 (BK10): stops at once with one line when
# the first python3 on PATH is missing or older than 3.10, the oldest Python the tools load under. The Claude Code hooks
# do not come through here: they run python3 directly and still load under 3.9 (README, "Requirements"). The two git
# hooks do (predict-gate.sh hook, ops-gap.sh), and every hook's refusal starts ops-event.sh: a wrapper they start sets
# _bakehouse_hook=1 before sourcing this file, and then only python3's presence is checked, so a hook runs under 3.9
# as before (BK25 review F2, F3; the owner's blind review F1).
command -v python3 >/dev/null 2>&1 || { echo "$(basename "$0"): python3 not found on PATH — this tool needs it (standard library only)." >&2; exit 127; }
[ "${_bakehouse_hook:-}" = 1 ] && return 0
_bakehouse_py="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || true)"
case "$_bakehouse_py" in
  "" | [0-2].* | 3.[0-9]) echo "$(basename "$0"): $(command -v python3) is Python ${_bakehouse_py:-of an unknown version}; this tool needs Python 3.10 or later." >&2; exit 127 ;;
esac
