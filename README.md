# bakehouse

A project team for Claude Code, for developers who want to decide what gets built and have agents build it.
You stay in charge. The team does the work and shows you what it did.

- **You are the owner.** You decide what to build, and you merge it.
- **Your Claude Code session is the PM** (project manager). It plans, hands out the work and checks what comes back.
- **Agents build and review.** The PM may build a small, low-risk change itself. An agent still reviews it.
- **Everything is written down.** Decisions, checks and agent runs are recorded on a separate branch of your repository.

## What you see

Your project's plan, as `bakehouse plan` prints it for a made-up bakery ([`templates/plan.md`](templates/plan.md)):

```
aim: every loaf out of the oven by six (the owner's words, 2026-03-01, d20260301-aaaaaa)
measure: 41 of 60 loaves by six; the second oven moved it (2026-03-09)
├─ the morning bake (serves: bread on the shelf at opening)
│  ├─ the dough (serves: not named)
│  │  ├─ mix the night before (serves: a shorter morning) <- the step in hand
│  │  └─ prove in the cold room (serves: not named)
│  └─ the ovens (serves: not named)
│     └─ a second oven (serves: not named)
└─ the counter (serves: not named)
   └─ a queue board (serves: not named)
```

With a [plan file](docs/PROJECT-TEAM.md#the-plan-one-tree-file-with-the-owners-aim-as-its-root) in your project, the
session is given the plan at each start and again with your prompts.

## How one piece of work goes

A **work order** is one change, written down before it starts: what must change, what must not, and how to tell.

```
you ask for a change -> the PM writes or reads the work order
  -> YOU DECIDE: go or not, with the cost stated
  -> the engineer agent predicts every output that will change
  -> YOU DECIDE: go on the prediction
  -> the change is built, and a script measures the outputs; a surprise stops the job
  -> a reviewer agent reads it, and faults are fixed
  -> the checks pass, and a pull request opens
  -> YOU MERGE
```

You decide three times, and the team does the rest. On a low-risk job your first go covers a matching prediction, and you
can turn predictions off. [Full steps](commands/change.md).

## Is it for you?

**A good fit:** a script can measure what your code puts out (API replies, files, prices), and you want to know that a
change moved what you meant it to move and nothing else. The more a wrong change costs you, the more the team pays off.
With nothing to measure, or for a small one-off change, Claude Code on its own is enough.

**Getting ready** takes a few small files. [Getting started](docs/GETTING-STARTED.md) takes you through each one.

**One team plugin per repository.** Does another project-team plugin already run the work? Install bakehouse in a
different repo instead. They compete for the same requests, and its rules may refuse bakehouse's branches.

## What it costs to run

**You control the cost.** Checks and records are scripts and cost no AI tokens. You pay for agents and the PM session. Each
work order's agents have a token ceiling: you are warned at 80% of it, the PM starts no more agents at 100%, and raising
it needs your decision. By default the team follows your session's model and effort: a lighter session, a lighter team.

For scale, one real project (one owner, a data pipeline), 27 Oct to 29 Nov 2026, agents only, as Claude Code counted them:

- 226 work orders used agents: 1,063 agent runs, 159.5M tokens, about 33M a week.
- Per work order: median 523k tokens, the middle half 274k to 823k, 1 in 10 above 1.2M; median 3 agent runs, 47 used one.
- Engineers took 45% of the tokens, reviewers 26%. Fix rounds took 30%: faults found and fixed before the merge.

## Status

Status: young and improving fast. Its author uses it every day on three projects. See the
[version](.claude-plugin/plugin.json) and the [changelog](CHANGELOG.md). It works for one person on
one machine; for a second machine or person, see [Getting started, section 10](docs/GETTING-STARTED.md#10-a-second-machine-or-a-second-developer).

## Docs

[Getting started](docs/GETTING-STARTED.md) (install to first job), [example project](examples/notes-app/README.md), [the
project team](docs/PROJECT-TEAM.md) (roles, records, settings, limits), [the predicted-moves gate](docs/PREDICT-GATE.md)
and [every script](docs/TOOLS.md).

## Install

New here? Try the [example project](examples/notes-app/README.md) first (needs Node.js 18 or later). For your own, in its main clone:

1. Install it for this project only. Without `--scope project` it is on in every repository.
   ```
   claude plugin install bakehouse --marketplace lotusboy/bakehouse --scope project
   ```
2. The install wrote `enabledPlugins` into `.claude/settings.json`. Add the marketplace beside it, so other machines
   know where to fetch the plugin. Commit the file.
   ```json
   { "extraKnownMarketplaces": { "bakehouse": { "source": { "source": "github", "repo": "lotusboy/bakehouse" } } },
     "enabledPlugins": { "bakehouse@bakehouse": true } }
   ```
3. Write your project's files, commit and push them: [Getting started, sections 2 to 6](docs/GETTING-STARTED.md#2-make-the-folders-the-binding-names).
4. Open a Claude Code session in the clone and ask it to run `bakehouse setup`.
5. Ask it to run `bakehouse run team-preflight.py change T1`, with your work order's id for `T1`. The last line reads
   `ok` when your files are right.
6. Type `/bakehouse:change T1 --dry-run` to try the job without changing anything. Then type `/bakehouse:change T1`.

Stuck on a step, or your remote asks for a login? See [Getting started, section 7](docs/GETTING-STARTED.md#7-commit-push-and-run-setup).

## Commands

Type a `/` command in a session. For a `bakehouse` command, ask the session to run it.

| To | Commands |
|---|---|
| Do work | `/bakehouse:change` (change or fix), `/bakehouse:refactor` (restructure, same outputs), `/bakehouse:health` (what is ready to refactor) |
| Get set up | `bakehouse setup` (ready this clone), `bakehouse run` (run one of the plugin's scripts) |
| See where things stand | `bakehouse status` (work orders and decisions), `bakehouse plan` (the aim and the steps), `bakehouse board` (your small status tables), `bakehouse frame` (the parts of a PM reply) |
| Control cost and care | `bakehouse usage` (what this session used), `bakehouse team` (what each role used), `bakehouse roles` (each role's model and effort), `bakehouse mode` (how much checking) |
| Prepare a work order | `bakehouse reserve` (next free id), `bakehouse door` (how much care it needs), `bakehouse ground` (recent work on the same files), `bakehouse scents` (signs that those files keep causing trouble) |
| Keep records | `bakehouse record` (commit them), `bakehouse sync` (share them between machines) |

## Requirements

Claude Code; Git 2.42 or later, with a remote called `origin`; Python 3.10 or later. The plugin's hooks still load under
the Python 3.9 that macOS ships ([how Python is found](docs/PROJECT-TEAM.md)).

Licence: GNU GPL v3. See [`LICENSE`](LICENSE).
