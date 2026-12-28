# The reply frame and this project's boards

The reply frame is the shape of every reply the PM sends you. It is built into bakehouse. It is the same in every
project, and no copy of it is kept here. `bakehouse frame` prints it.

## Its parts, in order

1. headline: one line, the result or where things stand.
2. body: the PM's own answer. It ends where the first board starts.
3. boards: this project's boards, the files in this folder.
4. from you: two lines, "Here, now" and "Waiting on you elsewhere".
5. lanes: the lanes table.
6. question: the last paragraph, alone, when the PM asks you something.

Parts 1, 2, 4, 5 and 6 are bakehouse's. The boards are yours. A file `lanes.md` here with one line,
`columns: | <name> |`, adds your own columns to the lanes table.

## A board

A board is one file here, `<name>.md`: a header, `## Rules`, then `## Rows` as a table. `queue.md` and `temporary.md`
are examples with made-up rows; change or delete them. `bakehouse board` lists every board with its state, and
`bakehouse board <name>` prints one.

- Add a board: copy `queue.md` to a new name, and set `board:` to that name.
- Show it in every reply or only when asked: `shown: every reply` or `shown: on demand`.
- Put it on the beat: `shown: every <N> loops`, with N from 1 to 999. One prompt of a PM session is one loop. With
  `shown: every 10 loops` bakehouse prints the board at loops 10, 20, 30 and so on, and the PM puts it in that reply.
- Pause a board: set `state: paused` and `until:` to a date (`2026-12-31`) or a time (`2026-12-31T14:30Z`, UTC). A
  date alone means the start of that day, UTC. A pause needs one of these two: words do not pause a board.
- A temporary board: `state: until`, with `until:` saying when it ends: a date, a time or a condition in words.
- Remove a board: delete its file.
- Each change: set `changed:` to the date, `words:` to your own words, and `decision:` to the decision id, or `-`.

## Turning the boards off

Every off switch is timed. A pause with a date or a time ends by itself: at that time the board is in every reply
again, and you do not have to remember to turn it back on. A pause with no `until:`, or with an `until:` that is not a
date or a time in one of the two forms above, does not count: the board stays on, and bakehouse says why. To have a
chat without the boards, pause each one until a time a little ahead. This release has no single switch for all the
boards at once.

A line in a board that bakehouse cannot read never hides the board. It is shown, with one line saying what is wrong.
