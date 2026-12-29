# The schedule: what the beat prints, for whom and how often (an example)

Copy this file to `schedule.md` at the top of the records, and `boards/usage.md` into the records' `boards/`. From
then on this table says what bakehouse prints at each prompt (one prompt is one loop). With no such file it prints the
plan alone.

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
