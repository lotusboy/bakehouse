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
- Have it printed at a rhythm: name it in `schedule.md`, at the top of the records. That file is one table with the
  columns `block`, `reader` (`owner` or `agent`), `every` (`<N> loops`; one prompt is one loop), `state` and `why`.
  The PM puts the owner's group into its reply as printed; the agent's group stays with the PM. After an hour away
  every row that is not paused is due. A row is paused with `paused until <time>` in `state`, and the pause ends by itself.
- Start a schedule: copy bakehouse's `templates/schedule.md` to `schedule.md`, and `usage.md` into this folder. With no
  `schedule.md` you get the plan alone, at every 1, 5 and 20 loops. Chat mode and a setup that writes them are not in
  this release.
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
