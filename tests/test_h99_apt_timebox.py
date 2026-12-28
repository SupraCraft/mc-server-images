"""Source-only FFmpeg installer and shared-runner failure-isolation guard."""
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "multimodal-critic-interview.yml"


class AptTimeboxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = PATH.read_text(encoding="utf-8")
        cls.media = cls.workflow.split("  media:\n", 1)[1].split("  cpu-vlm-interview:\n", 1)[0]

    def test_one_shared_install_with_bounded_stages(self):
        for seconds in (70, 110, 65):
            self.assertEqual(self.workflow.count(f"timeout -k 5s {seconds}s sudo apt-get"), 1)
        self.assertEqual(self.workflow.count("if ! command -v ffmpeg"), 1)
        self.assertEqual(self.media.count("runs-on: ubuntu-24.04"), 1)
        self.assertIn("timeout-minutes: 8", self.media)

    def test_no_unbounded_apt_remains(self):
        self.assertEqual(self.workflow.count("sudo apt-get"), 3)
        self.assertEqual(self.workflow.count("Acquire::Retries=0"), 3)
        self.assertEqual(self.workflow.count("Acquire::http::Timeout=15"), 3)
        self.assertEqual(self.workflow.count("Acquire::https::Timeout=15"), 3)

    def test_download_then_install_without_network(self):
        self.assertEqual(self.workflow.count("--download-only install"), 1)
        self.assertEqual(self.workflow.count("--no-download install"), 1)
        self.assertLess(self.media.index("FFMPEG_APT_UPDATE_OK"), self.media.index("--download-only install"))
        self.assertLess(self.media.index("FFMPEG_APT_DOWNLOAD_OK"), self.media.index("--no-download install"))
        self.assertLess(self.media.index("--no-download install"), self.media.index("FFMPEG_APT_INSTALL_OK"))

    def test_media_treatments_independent_after_shared_setup(self):
        condition = "if: ${{ !cancelled() && steps.ffmpeg.outcome == 'success' }}"
        self.assertEqual(self.media.count(condition), 2)
        for step in ("image_video", "audio"):
            self.assertIn(f"id: {step}\n        {condition}", self.media)
            self.assertIn(f"steps.{step}.outcome == 'success'", self.media)
        self.assertNotIn("continue-on-error", self.media)
        self.assertEqual(self.media.count("set -euo pipefail"), 3)
        self.assertIn("critic-image-video/*.json", self.media)
        self.assertIn("critic-audio/*.json", self.media)
        self.assertIn("if-no-files-found: error", self.media)

    def test_no_api_model_or_security_fallback(self):
        self.assertIn("github.event.repository.private == false", self.workflow)
        self.assertIn("contents: read", self.workflow)
        self.assertIn("if: github.event_name == 'workflow_dispatch'", self.workflow)
        self.assertNotIn("curl | sh", self.workflow)

    def test_preserve_not_yet_qualified_canonical_probe(self):
        self.assertIn("tools/critic_media_probe.py --kind image", self.media)
        self.assertIn("tools/critic_media_probe.py --kind video", self.media)
        self.assertIn("tools/critic_acoustic_preflight.py --media", self.media)
        self.assertIn("Audio signal/refusal differential PASS", self.media)
        self.assertIn("tests -p 'test_critic_*.py'", self.workflow)


if __name__ == "__main__":
    unittest.main()
