# Queue (empty when nothing is queued)
board: queue
source: records
from: this file
shown: every reply
state: on
until: -
changed: 2026-12-31
words: none yet, bakehouse setup wrote this board
decision: -
columns: | State | What | Waits for |

## Rules
- What it is: the work that is being done, then the work that comes next, in order.
- State is ⏳ being done, ⬜ next or ✅ done. Claude takes a done row out after you have seen it once.
- Change it: tell Claude, or edit this file.
- Pause it for a time: write `paused until <date>` in its row of `schedule.md`. It comes back by itself.

## Rows
| State | What | Waits for |
|---|---|---|
