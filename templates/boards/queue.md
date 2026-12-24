# Queue (an example)
board: queue
source: tracker
from: the tracker
shown: every reply
state: on
until: -
changed: 2026-12-24
words: an example board that comes with bakehouse
decision: -
columns: | | # | Item | What | Waits for |

## Rules
- This is an example with made-up rows. The reply frame is built into bakehouse; this board is yours to change.
- The first cell is ✅ done, ⏳ running or ⬜ queued. Rows go in that order.
- Waits for names a thing, such as "your yes" or "EX-2 merged".

## Rows
| | # | Item | What | Waits for |
|---|---|---|---|---|
| ✅ | 1 | EX-1 | Write the first page | - |
| ⏳ | 2 | EX-2 | Review the first page | the reviewer |
| ⬜ | 3 | EX-3 | Publish it | EX-2 merged |
