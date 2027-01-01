# The schedule: what the beat prints, for whom and how often (an example)

`bakehouse setup` writes a `schedule.md` of its own in a new project (`templates/setup/schedule.md`). This one is another
example, with rows to copy; the last row needs `boards/usage.md` in the records' `boards/`. The table says what bakehouse
prints at each prompt (one prompt is one loop). With no `schedule.md` it prints the plan alone.

- block: `step`, `road` or `plan` is the plan at size 1, 2 or 3; any other name is a board in `boards/`.
- reader: `owner` goes into the PM's reply as printed; `agent` stays in the PM's context.
- every: `1 loop`, or `<N> loops` with N from 1 to 999. After an hour away, every row that is not paused is due.
- state: empty, or `paused until 2026-12-31` (or `2026-12-31T14:30Z`, UTC). A pause ends by itself at that time.

| block | reader | every | state | why |
|---|---|---|---|---|
| step | owner | 1 loop | | you see the step in hand in every reply |
| road | agent | 5 loops | | the agent is reminded of the plan around the step |
| plan | owner | 10 loops | | you see the whole plan, with the aim |
| plan | agent | 20 loops | | printed while the owner's `plan` row above is paused: the agent keeps the aim and the whole plan |
| usage | owner | 10 loops | | you see what the session has used today |
