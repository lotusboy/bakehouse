# Start here: your plan, your boards and Claude's replies

bakehouse keeps Claude on track. At each message you send, it shows the step in hand, the questions that wait for you
and the queue. `bakehouse setup` wrote the files for that. They are yours to change.

**On the first day** the plan is empty. Say what this project is for: Claude drafts the plan in your words and asks you once if it is right.

| File | What it is |
|---|---|
| `../plan.md` | what the project is for, and the steps |
| `../schedule.md` | what is shown, to whom and how often; each pause goes here |
| `waiting.md` | questions to you that have no answer yet |
| `queue.md` | what is being done and what comes next |
| `upkeep.md` | Claude's reminder to keep these files true |
| `frame.md` | Claude's reminder of the shape of a reply |

## Change, pause, take away

You can just tell Claude: "pause the queue until Monday", "show the plan every 5 prompts", "add a board for bugs".
By hand:

- **Change** a file: edit it.
- **Pause** for a time: in `schedule.md`, write `paused until <date>` in the row's `state`, with the date as YYYY-MM-DD.
  Each pause has an end, and the row comes back by itself. To pause everything, do it in each row.
- **Take away** for good: delete the row in `schedule.md`, then the board's file. Setup does not bring it back.
- **Add** a board: copy `queue.md` to a new name, put that name on its `board:` line, and give it a row in `schedule.md`.

## The reply frame

The reply frame is the shape of Claude's replies, so that you find each thing in the same place. Its parts, in order:

1. **headline**: one line, the result or where things stand.
2. **answer**: what Claude has to say.
3. **boards**: the step, the questions and the queue, as `schedule.md` says.
4. **from you**: what Claude needs from you, here and elsewhere.
5. **lanes**: who works on what now. "main" is this conversation.
6. **question**: the one question for you, last and alone, when there is one.

An example from a made-up bakery:

```
The second oven works: 52 of 60 loaves were out by six.

I moved the rye to the back shelf, where it bakes evenly.

**Queue**
| State | What | Waits for |
|---|---|---|
| ⏳ | bake the rye in the second oven | - |
| ⬜ | order more flour | your yes |

**From you:**
- Here, now: the flour order, below
- Waiting on you elsewhere: nothing

| Lane | Item | State | ETA |
|---|---|---|---|
| main | the rye | baking | 6:00 |

Shall I order 40 kg of flour for next week?
```

**Turn the frame off for a time:** pause the row `frame` in `schedule.md`. To leave the boards out of the replies too,
pause the rows for `owner`. **A shape of your own:** tell Claude what you want, and Claude writes it in `frame.md`.

## A filled-in plan

The same bakery. Two spaces more is one level deeper, and ` <- in hand` marks the step in hand.

```
# The plan
aim: every loaf out of the oven by six
said: 2026-03-01
decision: asked in chat
measure: 41 of 60 loaves by six
measured: 2026-03-09

## Tree
- the morning bake
  serves: bread on the shelf at opening
  - mix the night before <- in hand
    serves: a shorter morning
  - a second oven
    serves: more loaves by six
```

More: ask Claude to read "The reply frame and its boards" in bakehouse's `docs/PROJECT-TEAM.md`.
