"""BK5: an agent's start-up (its tokens at its transcript's first usage record) is measured and kept. The agent-roles
hook keeps it at SubagentStop in the machine folder under the agent id; `spend.sh record` puts it on the agent's row;
`spend.sh report` gives each role's median start-up; at a dispatch, the hook compares the stop line with the role's
median start-up plus the prompt's `Predicted tokens:` and names both figures. A role with no measured start-up, and a
prompt with no predicted tokens, get today's note, word for word. Standard library only; every test builds a scratch
project (test_team_roles.Fixture)."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_team_roles as ttr  # noqa: E402

SPEND = ttr.RUNTIME / "spend.sh"
FIRST = ("why", "predicted", "predicted-tokens", "result", "outcome")


def usage(inp, cc=0, cr=0, out=0):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "x"}],
                                             "usage": {"input_tokens": inp, "cache_creation_input_tokens": cc,
                                                       "cache_read_input_tokens": cr, "output_tokens": out}}}


class StartUp(ttr.Fixture):
    def run_hook(self, d):
        p = subprocess.run(["python3", str(self.hook)], input=json.dumps(d), capture_output=True, text=True,
                           env=self.env())
        self.assertEqual(p.stderr, "")
        return p.stdout

    def stop(self, agent, *records):
        t = self.repo.parent / f"agent-{agent}.jsonl"
        first = {"type": "user", "message": {"role": "user", "content": "Do the work.\n"}}
        t.write_text("".join(json.dumps(r) + "\n" for r in (first,) + records))
        return self.run_hook({"hook_event_name": "SubagentStop", "agent_id": agent, "agent_type": "general-purpose",
                          "agent_transcript_path": str(t), "transcript_path": str(self.repo.parent / "s.jsonl"),
                          "session_id": "s1", "cwd": str(self.repo), "stop_hook_active": False})

    def record(self, agent, kind="engineer"):
        args = [str(SPEND), "record", "--agent", agent, "--label", f"job {agent}", "--tokens", "90000", "--kind", kind,
                "--no-ops"] + [x for f in FIRST for x in (f"--{f}", "as-predicted" if f == "outcome" else
                                                          "100" if f == "predicted-tokens" else "x")]
        p = subprocess.run(args, cwd=self.repo, capture_output=True, text=True, env=self.env())
        self.assertEqual(p.returncode, 0, p.stderr)
        return p

    def rows(self):
        f = self.records / "spend" / "ledger.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def seed(self, kind, *ups):
        """Spend rows of one kind with these start-ups, written as spend.sh record writes them."""
        f = self.records / "spend" / "ledger.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as out:
            for i, n in enumerate(ups):
                out.write(json.dumps({"ts": "2026-12-08T10:00:00+00:00", "event": "agent", "agent": f"{kind}-{i}",
                                      "label": "x", "tokens": 90000, "wave": None, "kind": kind,
                                      "source": "harness", "startUp": n}) + "\n")

    def report(self, *extra):
        p = subprocess.run([str(SPEND), "report", *extra], cwd=self.repo, capture_output=True, text=True,
                           env=self.env())
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def dispatch(self, prompt, st="role:engineer"):
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": str(self.repo), "session_id": "s1",
             "tool_input": {"subagent_type": st, "description": "x", "prompt": prompt}}
        out = self.run_hook(d)
        out = json.loads(out) if out.strip() else {}
        self.assertNotEqual((out.get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")
        return out.get("systemMessage", "")

    def test_the_subagent_stop_hook_writes_the_agents_start_up_keyed_by_its_id(self):
        without = self.stop("a0", {"type": "user", "message": {"role": "user", "content": "no usage"}})
        out = self.stop("a1", usage(3, cc=36_000, cr=1_000, out=509), usage(90_000))
        self.assertEqual(out, without)
        kept = json.loads((self.machine / "start-up" / "a1.json").read_text())
        self.assertEqual(kept["startUp"], 37_512)
        self.assertFalse((self.machine / "start-up" / "a0.json").exists())

    def test_a_subagent_in_a_folder_with_no_team_keeps_no_start_up(self):
        # review F6: the machine folder gets no file for a project that does not use bakehouse
        plain = self.repo.parent / "plain"
        plain.mkdir()
        t = self.repo.parent / "agent-p1.jsonl"
        t.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "Do."}}) + "\n"
                     + json.dumps(usage(37_512)) + "\n")
        self.run_hook({"hook_event_name": "SubagentStop", "agent_id": "p1", "agent_type": "general-purpose",
                       "agent_transcript_path": str(t), "transcript_path": str(self.repo.parent / "s.jsonl"),
                       "session_id": "s1", "cwd": str(plain), "stop_hook_active": False})
        self.assertFalse((self.machine / "start-up" / "p1.json").exists())

    def test_a_spend_record_keeps_the_agents_measured_start_up(self):
        self.stop("a1", usage(37_512), usage(90_000))
        self.record("a1")
        (row,) = self.rows()
        self.assertEqual(row["startUp"], 37_512)

    def test_a_spend_record_without_a_measured_start_up_has_no_start_up_field(self):
        self.record("a2")
        (row,) = self.rows()
        self.assertEqual(
            sorted(row),
            sorted(["ts", "event", "agent", "label", "tokens", "wave", "kind", "source", "task", "model", "note",
                    "corrects", "backfilled", "why", "predicted", "predictedTokens", "result", "outcome",
                    "steppedBack"]))

    def test_spend_report_gives_each_roles_median_start_up(self):
        self.seed("engineer", 40_000, 45_000, 50_000)
        self.seed("reviewer", 30_000, 34_000)
        text = self.report()
        self.assertIn("median start-up by kind", text)
        self.assertIn("45,000  engineer (3 agents)", text)
        self.assertIn("32,000  reviewer (2 agents)", text)
        self.assertEqual(json.loads(self.report("--json"))["startUp"],
                         {"engineer": {"median": 45_000, "agents": 3}, "reviewer": {"median": 32_000, "agents": 2}})
        # rows with no start-up: the report is as it was before BK5
        row = {"ts": "2026-12-08T10:00:00+00:00", "event": "agent", "agent": "x", "label": "x", "tokens": 5,
               "wave": None, "kind": "engineer", "source": "harness"}
        self.records.joinpath("spend", "ledger.jsonl").write_text(json.dumps(row) + "\n")
        text, got = self.report(), json.loads(self.report("--json"))
        self.assertNotIn("start-up", text)
        self.assertEqual(sorted(got), ["agents", "day", "kind", "since", "source", "stream", "total", "wave"])

    def test_the_report_gives_the_median_not_the_mean(self):
        # review F11: 10,000, 11,000 and 90,000: median 11,000, mean 37,000
        self.seed("engineer", 10_000, 11_000, 90_000)
        self.assertEqual(json.loads(self.report("--json"))["startUp"], {"engineer": {"median": 11_000, "agents": 3}})

    def test_a_dispatch_under_the_roles_median_start_up_plus_its_predicted_tokens_gets_a_note_naming_both(self):
        self.seed("engineer", 40_000, 45_000, 50_000)
        msg = self.dispatch("Build it.\nPredicted tokens: 60,000\nStop line: 90,000\n")
        self.assertIn("stop line, 90,000, is under 105,000", msg)
        self.assertIn("median start-up, 45,000", msg)
        self.assertIn("predicted tokens, 60,000", msg)
        self.assertIn("The dispatch goes ahead.", msg)

    def test_a_dispatch_at_or_over_that_figure_gets_no_note(self):
        self.seed("engineer", 40_000, 45_000, 50_000)
        for line in ("105,000", "120,000"):
            with self.subTest(line=line):
                msg = self.dispatch(f"Build it.\nPredicted tokens: 60,000\nStop line: {line}\n")
                self.assertNotIn("stop line", msg)

    def test_a_role_with_no_measured_start_up_falls_back_to_the_median_over_every_agent(self):
        # BK52: was START_LOAD; now the median over every agent's start-up in the ledger (owner's yes 17 Dec,
        # d20261217-4da184)
        self.seed("reviewer", 30_000)
        msg = self.dispatch("Build it.\nStop line: 50,000\n")
        self.assertIn(
            "bakehouse: the dispatch prompt's stop line, 50,000, is under 60,000: the median start-up of every agent "
            "in the spend ledger, 30,000 (measured on 1 agent; no engineer agent's start-up is measured yet) plus "
            "30,000 for the agent's own work. The agent may stop before it writes its records. The dispatch goes "
            "ahead.", msg)

    def test_with_an_empty_ledger_the_note_falls_back_to_start_load_and_its_date(self):  # BK52
        self.records.joinpath("spend").mkdir(parents=True, exist_ok=True)
        self.records.joinpath("spend", "ledger.jsonl").write_text("")
        msg = self.dispatch("Build it.\nStop line: 50,000\n")
        self.assertIn(
            "bakehouse: the dispatch prompt's stop line, 50,000, leaves about 17,400 tokens above an agent's start "
            "load (about 32,600: its instructions and tools), measured 2026-12-03. A line under 62,600 leaves less "
            "than 30,000 for the agent's own work, so it may stop before it writes its records. The dispatch goes "
            "ahead.", msg)


if __name__ == "__main__":
    unittest.main()
