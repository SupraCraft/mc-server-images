"""Prevent routine PR CI from reexecuting model interviews or expired archive reads."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1] / ".github" / "workflows"
MANUAL_PUBLIC = "github.event_name == 'workflow_dispatch' && github.event.repository.private == false"


def job(text, name):
    m = re.search(r"^  " + re.escape(name) + r":\n(.*?)(?=^  [A-Za-z0-9_-]+:\s*$|\Z)",
                  text.split("jobs:\n", 1)[1], re.MULTILINE | re.DOTALL)
    if not m:
        raise AssertionError("Missing job: " + name)
    return m.group(1)


class ModelDispatchTests(unittest.TestCase):
    def test_siglip_manual_only_public(self):
        source = (ROOT / "siglip-candidate-interview.yml").read_text(encoding="utf-8")
        self.assertIn("  workflow_dispatch:", source)
        self.assertIn("if: " + MANUAL_PUBLIC, job(source, "independent-siglip"))

    def test_pr_has_cheap_policy_gate(self):
        source = (ROOT / "siglip-candidate-interview.yml").read_text(encoding="utf-8")
        self.assertIn("  pull_request:", source)
        self.assertIn("'tests/test_critic_model_dispatch.py'", source)
        policy = job(source, "dispatch-policy")
        self.assertIn("test_critic_model_dispatch.py", policy)
        self.assertNotIn("pip install", policy)
        self.assertNotIn("interview_siglip_cpu.py", policy)

    def test_existing_manual_boundaries_preserved(self):
        media = (ROOT / "multimodal-critic-interview.yml").read_text(encoding="utf-8")
        replay = (ROOT / "h99-real-clap-artifact-replay.yml").read_text(encoding="utf-8")
        self.assertIn("if: " + MANUAL_PUBLIC, job(media, "cpu-vlm-interview"))
        self.assertIn("if: " + MANUAL_PUBLIC, job(replay, "real-archive-independent-replay"))
