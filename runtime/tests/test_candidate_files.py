"""BK6: an engineer's candidate code lives in its record folder, never only in a scratch folder. The change and
refactor brief templates send candidate code and scripts to the record folder's drivers/ and name the scratch dir
for throwaway output only; the stop-line hand-back asks the agent to list each file it wrote outside the repository
and its record folder. Standard library only."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def flat(path):
    """The file's text with each run of white space as one space, so a sentence wrapped over lines reads whole."""
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


class CandidateFiles(unittest.TestCase):
    SAID = ("Candidate code (a change you try out before it goes in the repository) goes in that drivers/ folder "
            "too, so it survives a reboot; the scratch dir holds throwaway output only, which a reboot can clear.")

    def brief_part(self, path):
        """The engineer brief's scratch-dir and drivers lines, from "Scratch dir:" to the next template line."""
        text = flat(path)
        i = text.index("Scratch dir: [PM: a folder under the system temp directory")
        return text[i:i + 1200]

    def test_the_change_template_sends_candidate_code_to_drivers_and_scratch_is_throwaway_only(self):
        part = self.brief_part("commands/change.md")
        self.assertIn("Drivers (the scripts you write to measure, compare or check the change): in drivers/", part)
        self.assertIn(self.SAID, part)

    def test_the_refactor_template_sends_candidate_code_to_drivers_and_scratch_is_throwaway_only(self):
        part = self.brief_part("commands/refactor.md")
        self.assertIn("Drivers (the scripts you write to measure, compare or check the step): in drivers/", part)
        self.assertIn(self.SAID, part)

    def test_the_hand_back_asks_for_files_left_outside_the_repository_and_record_folder(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        sub = tmp / "agent-a1.jsonl"
        recs = [{"type": "user", "message": {"role": "user", "content": "Stop line: 1,000\n"}},
                {"type": "assistant", "message": {"role": "assistant", "content": [],
                                                  "usage": {"input_tokens": 2_000, "output_tokens": 0}}}]
        sub.write_text("".join(json.dumps(r) + "\n" for r in recs))
        d = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
             "agent_id": "a1", "agent_transcript_path": str(sub), "transcript_path": str(tmp / "s.jsonl"),
             "cwd": str(tmp)}
        p = subprocess.run([sys.executable, str(ROOT / "runtime" / "stop-line.py")], input=json.dumps(d),
                           capture_output=True, text=True, timeout=20)
        reason = json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("List in the report each file you wrote outside the repository and your record folder (a "
                      "scratch or temporary folder), with its full path, so the work in it is not lost.", reason)


if __name__ == "__main__":
    unittest.main()
