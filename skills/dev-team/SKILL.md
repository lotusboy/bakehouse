---
name: dev-team
description: How to run a piece of work as a team rather than alone — whether to do it yourself, hand it to one agent or to several, which model, and which checker to pass before a finding or a change ships. Use when starting a substantial piece of work (a refactor, an investigation, a build spanning several files), when about to report a finding or a number as fact, or when about to change something other code depends on. Also triggers on "use the dev team", "spin up agents for this", "who should do this", and on any request to fan work out across agents.
---

# Running work as a team

You are the one talking to the owner. You do not hand that over. Everything below is about **which
work leaves your hands**, **who takes it**, and **which checks it passes on the way out**.

The owner decides *what* is done. You decide *who does it*, and say so. A project's own rules
(branches, isolation, review gates) live in that project's instructions and win over anything here.
bakehouse's team — its roles, its agents and the jobs that use them — is described in
`docs/PROJECT-TEAM.md`.

## The rule that matters most

**An agent is for a unit of work you could hand to a person. Not for a step.**

Measured in September 2026: two subagents each cost **206k and 269k tokens** for one task apiece,
against a weekly limit. A `grep` costs nothing. Delegating a step burns a task's budget on a step.

The reverse error is real too. The most valuable findings of that week — a circular check, a positional
reference scheme, a hidden field in a document — all came from **tight loops**: run a command, read the
output, adjust, in seconds. An agent round-trip breaks that loop and the finding never happens.

## Who does it: yourself, one agent, or several

- **Yourself.** A known file or fact, one small edit, one command, a question whose answer fits in a
  line, diagnosis that needs iteration, or a decision. Also anything small enough that delegating costs
  more than doing.
- **One agent.** A coherent task that reads several files or produces bulky output, where you need the
  conclusion and not the contents. A fresh agent reads what the task needs and nothing else, and your
  context grows only by its report. `Explore` exists for wide read-only searches.
- **Several agents.** Only when the parts are genuinely independent: no two agents edit the same file,
  and no agent needs another's output. Otherwise one agent, or a sequence.
- **Follow-ups go to the same agent** (`SendMessage`), which keeps its context. A new agent starts cold.

Two cases always justify an agent, and are the most neglected:

- **Fresh eyes on your own output.** You cannot check your own blind spot; an agent with no shared
  context can.
- **A second opinion that must be independent.** Judgement where agreement is the evidence — and then
  the readers must differ genuinely (see *Independence* below).

**The brief is the lever.** A thin brief gives a confident wrong answer. Every brief carries the goal and
what "done" means; what is already known; where to start; what must not change and how to check it;
what the agent must not do (commit, push, start further agents); and the shape of the report. The PM
role (the `bakehouse:pm` skill, §2) adds what a brief for new or changed code carries.

**An agent's report is a claim, not a result.** A subagent's report is input to the PM. The PM checks at its
source each claim the owner will act on (a finding behind a decision, a number in a reply, a pass or fail behind a
merge or release) and passes the rest on as the agent's words, labelled so.

## The checks

Three checker agents ship with bakehouse. Each is `sonnet`, each is called at a gate and watches
nothing, and each answers one mechanical question about an artefact. Each costs a fresh agent's
start-up, so use one where a fresh context adds evidence you lack: the claim will be acted on
without being re-checked (the owner's decision, a released document, anything a customer or another
team will see), and you have not already checked it the way the checker would. A claim you checked
yourself in the session, with a search shown able to find the thing, a second independent count, or a
list of consumers, goes out with that check named; a checker on it adds cost, not evidence.

| checker | run it before | the one question |
|---|---|---|
| `absence-check` | reporting that something is not there | was the search shown capable of finding it? |
| `count-check` | a number goes in a reply, a commit message, a ticket or a client document | was it counted a second, independent way? |
| `blast-radius` | changing a producer, a format, a key scheme, or anything other code or documents depend on | who consumes this, and does the change hold for them? |

Dispatch them by role (`subagent_type: "role:blast-radius"`, and so on), as the PM role describes:
`runtime/agent-roles.json` says which installed agent fills each role and how it must run.

**An expert reading, when a decision turns on meaning.** When the question is what a document means, or
how the field works in practice — the kind of question that would otherwise go to the owner as the
domain expert — dispatch `role:expert` (the `human-expert` agent). The project names the expertise: put
its expert role in the brief, with the question, the real source and the owner's own rulings. Never give
it your recommendation; it reads blind. It is costly: one question per call, and never for anything a
search or a count would answer.

Each checker was written from real failures, and each names them. Read the agent file before deciding a
check does not apply — the failure it catches is usually more specific than it sounds. **A check that
finds nothing is a good result**, and the common one. It is not evidence the check was unnecessary.

## Choosing a model

- **`sonnet`** — the default for a delegated task, and for mechanical work: searches, sizing, the three
  checkers. Applying a positive control, counting a second way and listing consumers do not need a
  bigger model.
- **`opus`** — design, debugging, an unfamiliar reader or input, work needing judgement across a large
  surface, or code whose correctness is hard to test.
- **`haiku`** — bulk mechanical reads where the answer is a list.
- **`fable`** — the most expensive model. Use it only when the owner explicitly asks, or a role table
  gives it: the shipped `expert` role is one step above the session that dispatches (`pm+1`), by the owner's
  choice, because its whole job is judgement. So it runs on fable when that session is on opus or on fable.
  The role hook ranks it above `opus` (haiku, sonnet, opus, fable), so a role's `nested_model` ceiling
  lowers a fable spawn as it lowers an opus one.

**A dispatch by role follows the session that dispatches.** The list above is for a task you hand over by a plain
agent name. For a dispatch by role, the role table sets the model and the effort, by one formula. The base is the
model and the effort of the session that dispatches. In a role's entry, `pm` means the base's own level, and `pm-N`
or `pm+N` means N steps below or above it on the ladder (models: haiku, sonnet, opus, fable; efforts: low, medium,
high, xhigh, max). A ladder word is a fixed level. The shipped table: the engineer, the reviewer, the architect and
the two design roles are `pm` for both; the three checkers and `code-review` are `pm-1` for both; `expert` is `pm+1`
for the model and `pm` for the effort. So when the session that dispatches is on opus at high, a checker runs on
sonnet at medium. To lower the whole team, lower the model or the effort of the session that dispatches. While a base is
held for the team (`bakehouse roles normal`), that moves the PM alone: a change of the session's level
does not move the team, and `bakehouse roles normal --as <model> <effort>` lowers or raises it. To pin one
role, write a fixed name for it in the binding's `roles`. `bakehouse roles` prints what each role gets. The
`bakehouse:pm` skill says the rest, under "Dispatch by role".

**Effort is set per agent type**, in the `effort:` line of its definition (`agents/<name>.md`), for a dispatch that no
role table sets. A dispatch by role gets its effort from the role table, as above. The Agent tool (Claude Code version
2.1.292 or later) takes an effort per dispatch; on a dispatch by a plain agent name, set it only when the owner or a
skill asks for it.

## Independence, when agreement is the evidence

If the point of running several agents is that they agree, they must be able to disagree.

Measured in September 2026: the same model, in the same mode, on the same document, run twice, returned
**24 of 28 identical verdicts** — 85%, with four borderline items flipping. And two readers from one
model family agreed on a conclusion that a different family overturned.

So: **two runs of one model are one reader.** Where independence is the point, reach for different model
families. Where the owner has another family available at no cost, use it; never spend the owner's usage
limit on a second reader of the same family for a judgement pass.

## Fanning out

For several independent units, start them **in one message** so they run at the same time. Say in one
line what you have delegated and why, so the owner can interject.

**Never poll a running agent.** Reading its output file writes the whole transcript into your context.
The completion notification arrives on its own.

For deterministic multi-stage orchestration — phases, a pipeline, a controller that manages its own
agents — the `Workflow` tool exists, and it needs the owner's explicit opt-in every time. Do not reach
for it because a task merely looks parallel.

**When a chain of agents starts to strain** — a third agent on one item, a fix round that produces a new
finding of the same kind, an estimate overrunning twice — stop and use the `step-back` skill before
dispatching anything more.

## Before spending

The spend rule is the PM role's (the `bakehouse:pm` skill, §2): Inside an approved work order and within its
wave's ceiling, the PM dispatches the agents the route calls for, stating each cost in one line. The owner's
go is needed for more than one agent at once, for a dispatch that could pass the ceiling, and for agents
outside an approved work order beyond one bounded task. One agent for a bounded task outside a work order: say
so and go, unless the owner has asked to approve every one. **A yes to the work is not a yes to the fan-out.**
Never retry a failed fan-out automatically. The owner's usage limit is usually the binding constraint, not money.

## Writing a new agent

Four properties make the shipped checkers work. Copy them.

1. **One question, mechanically answerable.** Not "review this".
2. **No shared context.** It reads artefacts and never asks how the work is going — that returns the
   author's own account of itself, which is the thing already known not to work.
3. **The cheapest model that can answer it.**
4. **An explicit refusal to broaden.** State that it must not comment on the work, the author or the
   session, and that finding nothing is a good outcome.

**Then check the frontmatter parses before you ship it.** A `description` containing a colon and a space
reads as a nested mapping, and the file silently fails to load — which happened to all three checkers in
September 2026, written in one sitting from the same broken template. Either quote the description or
use a `>-` block, and prove it (standard library only):

```
python3 -c 'import re,sys,pathlib
fm = re.match(r"^---\n(.*?)\n---", pathlib.Path(sys.argv[1]).read_text(), re.S)
d = re.search(r"^description:[ ]*(.*)$", fm.group(1) if fm else "", re.M)
ok = bool(d) and (d.group(1)[:1] in "\x22\x27" or d.group(1).startswith(">") or ": " not in d.group(1))
print("parses" if ok else "BROKEN: quote the description or use a >- block")' <file>
```

Ground it in failures that actually happened, quoted. An agent built from imagined failure modes catches
imagined failures.
