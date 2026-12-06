# Tracker

bakehouse's own work orders (dogfood trial, 2026-12). Ids are BK<n>; B1 is the only B id: old commit subjects already name B2 and B3. Each item has the fields commands/change.md names.

## B1: a Prediction-approved trailer needs a decision asked with --approves, from a cutoff date

id: B1
need: predict-gate refuses a `Prediction-approved:` trailer whose decision was asked without --approves when the ask was recorded on or after a cutoff date; an ask recorded before the cutoff keeps the agreed-true rule (the owner's D1 named limit).
evidence: runtime/predict-gate.py:802-823 `decision_refusal`: an ask with no approving option passes on an agreed answer, whatever was chosen, so an agreed "no" or "keep" approves a changed prediction. Revise and retire already refuse such an ask (predict-gate.py:2303-2306), and so do raise and over-ceiling close since 0.18.42; the trailer is the one place left. Found by the review of v0.18.34 (finding D1, predict-gate.py:809).
layer: runtime/predict-gate.py, `decision_refusal`, the plain-ask branch: it reads every ask as asked before --approves existed.
gates: unit, test-moves, suite, home-scan
expected: new tests for the cutoff, each a new key -> pass: an ask on or after the cutoff with no --approves refuses the trailer and names --approves; an ask before the cutoff with an agreed answer still approves (D1); an ask with --approves behaves as before.
mustNotMove: test_predict_gate.*, test_predict_gate_review_fixes.*, test_regression_decisions.*
decided: owner, 2026-12-05
serves: an exception to a sealed prediction is approved only by an answer that chose what approves it, for every new question, in the 2 projects that use bakehouse; 1 of 1 remaining place where a plain ask approves.
ground: "runtime/predict-gate.py" "runtime/tests/" "docs/PREDICT-GATE.md"
branch: fix/B1-trailer-cutoff
BASE: 53863b1
record folder: ~/workspaces/bakehouse.bakehouse-records/runs/2026-12-05-B1-step1-review
prediction: moves.prediction.json in the record folder, approved by the owner, 2026-12-05 (decision d20261205-b72f4a)
prediction fix1: moves.prediction.fix1.json in the record folder, approved by the owner, 2026-12-05 (decision d20261205-cf1d39)
prediction fix2: moves.prediction.fix2.json (no moves), the owner's decision d20261205-7be939
prediction fix3: moves.prediction.fix3.json, the owner's decision d20261205-a635ef
result: 1 branch of 1 function changed (decision_refusal's plain-ask branch; 1 of its 3 call sites reaches it) + 1 constant (APPROVES_FROM) + 2 doc passages; judged on 143 test keys: 8 moved as predicted, 0 unpredicted, 135 must-not-move unchanged. Live outputs moved: nothing (bakehouse's ledger holds 0 asks).
result files: moves.prediction.json, moves.baseline.json, moves.measured.json (sealed with measure-report.json), engineer-mutations.json, result.md, drivers/ in the record folder.
result gates: unit pass (4 files, 142 tests); test-moves pass (check: 8 predicted and happened, 0 missed, 0 unpredicted, 0 must-not-move moved); suite pass (110 files, 1999 tests, HOME and TMPDIR a new empty folder); home-scan pass (prints nothing). Mutation (engineer): 4 of 4 killed.
result commits: dbb0382 (code and docs, seal-code), 5756bc6 (tests), 1aa30a2 (measure-tests docstring), this tracker commit.
found-not-fixed: the binding's mutation block names only test_predict_gate.py for runtime/predict-gate.py, so test_trailer_cutoff.py guards no mutant there; the engineer batch used a scratch binding that adds it.
result fix rounds: fix1 (gate half of F1, F2, F3, F5): 2a505fb code (seal-code), ebbd36b tests, d9f3432 docs; 6 of 6 moves. fix2 (2 runtime/rules.json entries for fix1's change.md sentences): d67548d; no moves. fix3 (the latest answer decides; a backfilled latest answer never approves; F7, F8): c73059a code, 539de45 docs, 019b747 tests; 3 of 3 moves. Each: check PASS, 0 unpredicted, 0 must-not-move moved. Suite at 019b747: 110 files, 2,006 tests, 0 failed (HOME and TMPDIR a new empty folder); home-scan pass. Mutation: engineer 4 of 4 (fix1), 4 of 4 (fix3) killed.
moved to BK8: the writer half of F1 (DECISION_TS or DECISION_NOW without the flag), F10 (a backfilled answer with an unreadable stamp is dropped; present before B1), F11, F13, F14 (owner's decision d20261205-fd6aa3). Release waits for BK8.
disposition: disposition.md in the record folder.
pull request: https://github.com/lotusboy/bakehouse/pull/1
done: B1 done, 2026-12-05; closed, merged by pull request #1 (5af7a4f), close --merged passed 2026-12-05. Release waits for BK8.

## BK2: the PM turns a repeated or slipped routine into code that stops on failure

id: BK2
need: the PM skill gives the PM a habit: a routine done by hand twice, or a step that slipped once, becomes a script or hook that runs it and stops on failure, proposed to the owner with its cost and why it is safe; the same for routing events (who is told, and when).
evidence: 2026-12-05, the owner's own release routine: a history scan printed a hit and did not stop the push that followed, and a commit without its attribution line was caught only by hand before a push; both were steps retyped from the PM's memory. Turned into one script the same day, which refused all 4 planted faults. skills/pm/SKILL.md section 4 has "When findings repeat, build one mechanism" for review findings, and nothing for the PM's own routines.
layer: skills/pm/SKILL.md, section 4 ("During a session"), and its entry in runtime/rules.json.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: the PM skill states the habit (a routine done twice or a step that slipped once becomes code that stops on failure, proposed with its cost and safety reason, events included); the rules register holds its sentence.
mustNotMove: test_rules_register.*, test_team_roles.*
decided: owner, 2026-12-05
serves: every PM session in the 2 projects that use bakehouse, and in bakehouse itself, carries the habit, so a routine stops living in one session's memory; 1 of 1 PM skill.
ground: "skills/pm/SKILL.md" "runtime/rules.json" "runtime/tests/"

## BK3: a work-order id that older commits already name is refused

id: BK3
need: preflight for `change <id>` refuses a work-order id that commit subjects named before the id's tracker item first appeared, naming those commits; `bakehouse setup` notes a tracker id form that already matches commit subjects, so a project picks a clean prefix before its first work order.
evidence: 2026-12-05, bakehouse's own trial: the id form ^B[0-9]+$ matched old commit subjects that name B2 (6aad80d, a test class) and B3 (85d9765, a review finding); `bakehouse ground --not B1 runtime/tests/` counted "work orders B2, B3" that never existed, and a work order B2 would have adopted 6aad80d as its own. Found by hand; nothing in preflight or setup checks it. Today `team-preflight.py change` checks the id's form (check 2) and its reservation (check 7), not its history.
layer: runtime/team-preflight.py, the `change` checks (beside check 7, `reserve.preflight`); runtime/bakehouse_setup.py for the setup note.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: an id named by a commit subject older than its tracker item fails preflight and names the commit; an id named only by commits after its item passes; an id no commit names passes; setup notes an id form that matches commit subjects, with a count, and says nothing when none match.
mustNotMove: test_team_preflight.*, test_setup.*, test_lighter_setup.*, test_preflight_care_roots.*
decided: owner, 2026-12-05
serves: every project that uses bakehouse (the 2 projects and bakehouse itself) is stopped before a work order adopts commits that are not its own; 3 of 3 installs that run change.
ground: "runtime/team-preflight.py" "runtime/bakehouse_setup.py" "runtime/tests/" "docs/PROJECT-TEAM.md"

## BK4: a stop line raised by message reaches the stop-line hook

id: BK4
need: the stop-line hook takes a `Stop line: <tokens>` sent to a running or resumed agent in a later message from its parent (SendMessage), so the PM can raise or lower a line without starting a new agent; text the agent itself brings into its transcript (a tool result, a file it reads) never sets the line.
evidence: runtime/stop-line.py:220-224 `brief()` reads the line only from the transcript's first message, the dispatch prompt. 2026-12-04, the first project's field note: a raise sent by SendMessage did not reach the hook. 2026-12-05, bakehouse's own trial: work order B1's engineer was at 99,104 of its 120,000 line while waiting on its own suite and mutant jobs; the owner said to raise it, and no route existed but a fresh agent. 2026-12-05, the first project's updated note: the owner approved a raise for a running engineer, the PM resumed it with a higher `Stop line:` in its message, and the hook refused the first tool call on the dispatch line; the resume cost 3,683 tokens and the work needed a fresh agent (about 50,000 to start up).
layer: runtime/stop-line.py, `brief()` and the line it returns; the PM skill's "Put the stop line in the dispatch prompt" paragraph for the words.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a later parent message with a Stop line replaces the dispatch line, raised or lowered; the latest such message wins; a Stop line inside a tool result or other agent-side content is ignored; an agent with no line anywhere is not held, as today.
mustNotMove: test_stop_line_hook.*, test_stop_line_room.*, test_stop_line_closing_commit.*, test_stop_line_handover.*, test_stop_line_report_tools.*
decided: owner, 2026-12-05
serves: every PM in the 2 projects and in bakehouse can change a running agent's stop line on the owner's word instead of stopping it and starting another; 1 of 1 hook that holds the line.
ground: "runtime/stop-line.py" "runtime/tests/" "skills/pm/SKILL.md" "runtime/rules.json"

## BK5: a dispatch's stop line is checked against the role's measured start-up

id: BK5
need: bakehouse measures each agent's start-up (its tokens at its first usage record) and keeps it with the agent's spend row; the role hook compares a dispatch's `Stop line:` with that role's median start-up plus the brief's predicted tokens and warns when the line is below it; `spend.sh` reports each role's median start-up.
evidence: 2026-12-05, the first project's note (design inbox): 5 engineers in 2 days stopped at their line before finishing (123,728 against 120k; 125,853 against 120k after about one-third of the work; 171,714 against 170k; 204,796 after one raise); a role:engineer spends 45k to 64k before any work. The same day, bakehouse's own work order B1: its engineer was at 72,679 at the prediction stop and 99,104 while waiting on its jobs, against 120,000. runtime/agent-roles.py:1486 holds one fixed START_LOAD, 32,600, measured on 2026-12-03, for every role; spend rows hold an agent's total only, not its start-up (runtime/spend.py:446-453).
layer: runtime/agent-roles.py, the stop-line note at dispatch (START_LOAD, STOP_ROOM); runtime/spend.py for the start-up field and its report; the start-up read from the agent's transcript as runtime/stop-line.py reads usage.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a spend record keeps the agent's measured start-up; spend.sh reports each role's median start-up from its rows; a dispatch whose stop line is under that role's median start-up plus its predicted tokens gets a note naming both figures; a role with no measured start-up falls back to the fixed START_LOAD, as today.
mustNotMove: test_stop_line_room.*, test_stop_line_hook.*, test_spend_and_save_report.*, test_team_roles.*
decided: owner, 2026-12-05
serves: every PM in the 2 projects and in bakehouse sizes a stop line from its own measured start-up instead of by hand; 5 of 5 engineers stopped early in the first project's note, plus B1's.
ground: "runtime/agent-roles.py" "runtime/spend.py" "runtime/stop-line.py" "runtime/tests/" "docs/PROJECT-TEAM.md"

## BK6: an agent's candidate files live in its record folder, never in a scratch folder

id: BK6
need: the change and refactor brief templates send an engineer's candidate code and scripts to the record folder's drivers/, and name the scratch folder for throwaway output only; the stop-line hand-back lists any file the agent wrote outside the repository and its record folder.
evidence: 2026-12-05, the first project's note: a stopped engineer left its tested change in $TMPDIR, the PM session's scratch folder, which a reboot clears; its PM found it in the hand-back and copied it into the record folder by hand. commands/change.md:692 and commands/refactor.md:439 give the engineer a "Scratch dir" and say nothing about where candidate code goes; the PM skill (section 2) says "keep no unmerged work only in the session's scratch folder", for the PM, not for the agent.
layer: commands/change.md and commands/refactor.md, the engineer brief templates; runtime/stop-line.py, the hand-back reason text.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: both brief templates say candidate code goes in the record folder's drivers/ and the scratch folder holds throwaway output only; the stop-line hand-back text asks the agent to list files it left outside the repository and its record folder.
mustNotMove: test_stop_line_handover.*, test_stop_line_hook.*, test_rules_register.*
decided: owner, 2026-12-05
serves: a stopped agent's work survives a reboot in every project that uses bakehouse; 1 of 1 lost-candidate case reported, found by hand.
ground: "commands/change.md" "commands/refactor.md" "runtime/stop-line.py" "runtime/rules.json" "runtime/tests/"

## BK7: briefs and drivers name plugin scripts through `bakehouse run`, never a versioned path

id: BK7
need: the brief templates and the PM skill name plugin scripts as `bakehouse run <script>` (and `bakehouse` itself), not as a path into one version's plugin folder, and `bakehouse record commit` notes a committed driver that names a versioned plugin path.
evidence: 2026-12-05, the first project's note: lane 3's committed drivers/measure.sh calls .../bakehouse/0.18.37/runtime/heavy-run.sh; after the upgrade to 0.18.40 it still runs the old copy, and it breaks once that cache folder goes. The same day, bakehouse's own B1 brief names 0.18.42 paths for predict-gate.sh, mutate.sh, shadow-predict.sh and bin/bakehouse, because the templates and the PM skill expand ${CLAUDE_PLUGIN_ROOT} into a versioned path. `bakehouse run <script>` already exists for this (bin/bakehouse, "the stable way to name a plugin script, since the plugin folder changes on every update"); the templates do not use it.
layer: commands/change.md, commands/refactor.md and skills/pm/SKILL.md, where they name plugin scripts; runtime/bakehouse_record.py for the note at record commit.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: no brief template line names a script by a ${CLAUDE_PLUGIN_ROOT} path where `bakehouse run` serves; `bakehouse record commit` notes a driver that names a versioned plugin folder, with the file and the line, and commits it; a driver that uses `bakehouse run` gets no note.
mustNotMove: test_rules_register.*, test_team_roles.*
decided: owner, 2026-12-05
serves: committed drivers keep working across upgrades in every project that uses bakehouse; 1 of 1 pinned driver reported, and every brief bakehouse writes today.
ground: "commands/change.md" "commands/refactor.md" "skills/pm/SKILL.md" "runtime/bakehouse_record.py" "runtime/tests/"

## BK8: a decision's hand-set time stamp marks its row as backfilled

id: BK8
branch: fix/BK8-stamp-mark
BASE: 591d6f9
record folder: ~/workspaces/bakehouse.bakehouse-records/runs/2026-12-06-BK8-step1-review
prediction: moves.prediction.json (first round, 18 moves), approved by the owner, 2026-12-06 (decision d20261206-a524a8)
prediction fix1: moves.prediction.fix1.json (5 moves, by the PM), the owner's decision d20261206-734059
prediction fix2: moves.prediction.fix2.json (5 moves, by the PM), the owner's decision d20261206-775b83
prediction fix3: moves.prediction.fix3.json (2 moves, by the PM, from the owner's blind review), the owner's decision d20261206-968c35
need: decision.py marks every ask, answer and outcome row whose stamp was set by hand (DECISION_TS or DECISION_NOW) as backfilled, as spend.py already does for SPEND_TS; it refuses a DECISION_TS that does not read as a time; and an answer whose ask has an unreadable stamp no longer makes `decision.sh answer` exit 1 after writing its row.
evidence: 2026-12-05, B1's review and its altitude check (record folder runs/2026-12-05-B1-step1-review, architect.md): `stamp()` returns DECISION_TS whenever it is set, with or without DECISION_BACKFILL=1 (runtime/decision.py:91-92), and `now()` returns DECISION_NOW (:85-88), which no doc names; neither marks the row. A new plain ask stamped `DECISION_TS=2026-12-04T09:00:00+00:00` passes B1's cutoff. `DECISION_TS=2026-12-08T25:00:00+00:00` is written with a valid id. decision.sh:28 says DECISION_TS is for backfill only; nothing enforces it. spend.py:452 marks a hand-set SPEND_TS as backfilled. `age_days` (decision.py:871) raises on an unreadable ask stamp.
layer: runtime/decision.py `stamp()` and `now()`, the one writer of decision stamps (the altitude check found no other); decision.sh's header for the documented contract.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: an ask, an answer and an outcome written with DECISION_TS are marked backfilled; the same with DECISION_NOW; a DECISION_TS that does not read as a time is refused, with a new gate id (approved in decision d20261205-4ac00e) and its gate-table row; an answer to an ask with an unreadable stamp exits 0. The altitude check measured 0 failures in 239 existing tests with the mark (its variant C). Moved in from B1 (owner's decisions d20261205-fd6aa3 and, for F11, d20261206-ef351f: ledger order), each a new key -> pass: F10, an answer recorded before the commit whose stamp does not read as a time makes predict-gate refuse the decision; F11, a backfilled answer's place in the ledger, not its hand-set stamp, decides whether it is the latest answer, and a backfilled refusal counts whatever its stamp says (B1's driver cases: a real yes then a backfilled no stamped after the commit refuses; a real yes then a backfilled no written later but stamped before the yes refuses), while a real answer written after a backfilled one still decides; F13, two answers with the same second: the one written later in the ledger decides; F14, an answer both assumed and backfilled is refused with the assumed message. test_trailer_cutoff.* may move only where a test pins the stamp-order rule F11 replaces, each such key named in the prediction.
mustNotMove: test_decision_ledger.*, test_decision_hand_made_rows.*, test_regression_decisions.*, test_altitude_triggers.*, test_answer_options.*, test_confidence_why.*, test_outcome_prompt.*, test_status.*
decided: owner, 2026-12-05 (decision d20261205-4ac00e: the writer half of the fix for B1's review finding F1, released together with B1)
moved in from B1 (owner's decision d20261205-fd6aa3, record folder runs/2026-12-05-B1-step1-review, findings-fix3.md): F10, a backfilled answer whose stamp does not read as a time is dropped by predict-gate's `decision_refusal`, so an earlier "yes" approves although a later "no" was recorded (present before B1); the reader half: an answer before the commit whose stamp does not read as a time refuses the decision. F11, "latest" follows the hand-set stamp for a backfilled answer (the owner decides here whether ledger order or the stamp decides). F13, no test pins a same-second tie (mutant R3-1 survived). F14, no test pins that an answer both assumed and backfilled keeps the assumed message (mutant R3-3 survived). B1's release waits for this work order.
serves: only an owner's answer recorded at the real time can approve an exception, in the 2 projects that use bakehouse; 2 of 2 unmarked ways to set a decision's stamp by hand.
ground: "runtime/decision.py" "runtime/decision.sh" "runtime/predict-gate.py" "runtime/tests/" "docs/"
result: the writer (decision.py `stamp()`) marks every ask, answer and outcome row whose stamp is set by hand (DECISION_TS or DECISION_NOW) backfilled, and refuses a DECISION_TS that is not a full date and time with a numeric zone (new gate decision:stamp-not-a-time; `unattended stop` is always taken); the reader (predict-gate.py `decision_refusal`) takes the latest answer by the owner's rule (d20261206-ef351f, refined by d20261206-b1cfb4): real answers in stamp order, a hand-set answer overridden only by a real answer written later in the same writer's ledger file; an answer to an ask with an unreadable stamp exits 0. Judged on 383 test keys over 14 files: 30 moved as predicted (18 first round, 5 fix1, 5 fix2, 2 fix3), 0 unpredicted, 0 must-not-move moved. Live outputs moved: nothing (bakehouse's ledger: 47 of 47 stamps with a numeric zone, 0 backfilled, 0 unattended rows).
result files: moves.prediction.json, moves.prediction.fix1.json, moves.prediction.fix2.json, moves.baseline.json, moves.measured.json, moves.measured.fix1.json, moves.measured.fix2.json (each sealed with its measure report), engineer-mutations.json, engineer-mutations-fix2.json, mutations.json, mutations-fix1.json, result.md, findings.md, findings-fix1.md, drivers/ in the record folder.
result gates: unit pass (14 files); test-moves pass each round (fix3: 2 predicted and happened, 0 missed, 0 unpredicted, 0 must-not-move moved); suite pass at 525213b (112 files, 2034 tests, 0 failed, plain and with HOME and TMPDIR a new empty folder); home-scan pass. Mutation: engineer 8 (7 killed; BK8-M8 test-added in fix1), reviewer 13 (12 killed; RV-BK8-M8 test-added), re-check 11 (6 killed; 4 test-added in fix2, 1 accepted), the PM's fix2 re-run 5 of 5 killed, its fix3 re-run 4 of 4 killed.
result commits: ee4fcc4 (code, docs and tests, seal-code), 31e5508 (fix1, seal-code), 3e9afe9 (fix2, seal-code), 5bc8ca6 (tracker), 525213b (fix3, seal-code), this tracker commit.
result fix rounds: fix1 by the PM (F1, F2, F4 to F9 of the first review): 5 of 5 moves. fix2 by the PM (R1 to R7 of the re-check; the owner chose no reviewer, d20261206-effbe2): 5 of 5 moves, its evidence the mutant re-run. fix3 by the PM (the owner's blind review of pull request #2: F1 a test for DECISION_BACKFILL alone, F3 Z refused, F4 doc): 2 of 2 moves. Each: check PASS, 0 unpredicted, 0 must-not-move moved.
found-not-fixed: F3 (an unreadable DECISION_NOW ends in a traceback) and the blind review's F2 (DECISION_NOW with no zone) are work order BK17; spend.py's reader of the latest answer, with no backfilled check, is work order BK16; the stop hook's gate-path check reads the main checkout, not the reviewed commit (the re-check's note), to be logged as its own work order.
disposition: disposition.md in the record folder.

## BK9: one owner decision closes every over-ceiling wave its question names

id: BK9
need: an owner's decision whose ask names several waves approves an over-ceiling close of each of those waves, once each; a decision used for a wave its ask did not name is still refused.
evidence: 2026-12-05, the first project's updated note: the owner answered one question that named 4 finished waves and asked to close all 4 over their ceilings ("accept"); `spend.sh wave close <wave> --decision <id>` closed the first and refused the other 3 with "each needs its own decision" (runtime/spend.py:323-325, `owner_decision_problem`: a decision already used by any wave-raise or wave-close event is refused). The owner would have to answer the same question 3 more times, or 3 finished waves stay open.
layer: runtime/spend.py `owner_decision_problem`, the one-use rule for an over-ceiling close; runtime/decision.py `ask` for the field that names the waves.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: an ask that names waves a, b and c (for example `--waves a,b,c`) with an approving answer closes a, b and c over their ceilings; a fourth wave it did not name is refused; a second close of the same wave is refused; a raise still needs its own decision.
mustNotMove: test_spend_close_over_ceiling.*, test_spend_wave_raise.*, test_spend_waves.*, test_decision_ledger.*
decided: owner, 2026-12-05 (decision d20261205-3e000e)
serves: an owner closing finished work answers once per question, not once per wave, in the 2 projects that use bakehouse; 3 of the 4 waves in the reported case.
ground: "runtime/spend.py" "runtime/decision.py" "runtime/tests/" "docs/"

## BK10: a tool run under a Python older than 3.10 stops with one plain line

id: BK10
need: a bakehouse tool started under a Python older than 3.10 stops at once with one line that names the Python it found and the version it needs, instead of a TypeError partway in; the hooks keep loading under Python 3.9 as today.
evidence: 2026-12-05, the first project's updated note: an engineer ran `mutate.sh --help` from the 0.18.40 runtime and it stopped with a TypeError at runtime/mutate.py:229 (`def next_round(record) -> str | None`, evaluated at import on Python 3.9). The same runtime's mutate.sh ran a full batch for a reviewer the same day, so the failure depends on which python3 the call finds. README.md:115 says the tools need Python 3.10 or later. runtime/mutate.sh:14 runs `exec python3`, the first on PATH; 13 runtime/*.sh wrappers call python3; on the PM's machine /usr/bin/python3 is 3.9.6 and /opt/homebrew/bin/python3 is newer. 10 runtime/*.py files use `X | None` annotations with no `from __future__ import annotations`.
layer: the runtime/*.sh wrappers, where the interpreter is chosen; not each .py file.
gates: unit, test-moves, suite, home-scan
expected: new tests, each a new key -> pass: a wrapper run with a python3 older than 3.10 first on PATH exits non-zero with one line naming the version found and 3.10; the same wrapper with a 3.10 or later python3 runs as today.
mustNotMove: test_mutate.*, test_no_home_paths.*
decided: owner, 2026-12-05 (decision d20261205-3e000e)
serves: every agent and PM in the 2 projects and in bakehouse gets a plain stop instead of a crash when its PATH finds an old Python; 13 of 13 wrappers.
ground: "runtime/" "README.md"
