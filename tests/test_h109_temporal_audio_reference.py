"""Frozen audio-reference regression, negative controls and authority separation."""
import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import temporal_audio_reference_h109 as m


@unittest.skipUnless(importlib.util.find_spec("numpy"), "NumPy pinned in dedicated public H109 job")
class TemporalAudioReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = m.ORIGINAL.read_bytes()
        cls.receipt = m.experiment(cls.raw)

    def test_exact_frozen_inputs_and_original_red(self):
        self.assertEqual(self.receipt["verified_input_count"], 8)
        self.assertEqual(self.receipt["original_clap"], {"correct": 3, "complete_pairs": 0})
        with self.assertRaisesRegex(ValueError, "ORIGINAL_FIRST_RED_BLOB_MISMATCH"):
            m.experiment(self.raw + b" ")

    def test_preserve_first_treatment_and_boundary_ablation(self):
        expected = [(4, 2), (4, 2), (4, 2), (4, 2), (4, 2), (8, 4)]
        self.assertEqual([(t["correct"], t["complete_pairs"]) for t in self.receipt["treatments"]], expected)
        self.assertEqual(self.receipt["treatments"][0]["abstentions"], 4)

    def test_counterfactual_labels_and_half_open_anchors(self):
        rows = self.receipt["treatments"][-1]["rows"]
        for a, b in zip(rows[::2], rows[1::2]):
            self.assertNotEqual(a["input_sha256"], b["input_sha256"])
            self.assertEqual(a["pair_id"], b["pair_id"])
            self.assertEqual([s["label"] for s in a["segments"]],
                             [s["label"] for s in b["segments"]][::-1])
            self.assertEqual([(s["start_ms"], s["end_ms_exclusive"]) for s in a["segments"]],
                             [(0, 2000), (2000, 4000)])

    def test_controls_preserve_mixed_signal_limitation(self):
        c = self.receipt["negative_controls"]
        self.assertEqual(c["phase_shifted_beeps_17ms"]["label"], "abstain")
        self.assertEqual(c["out_of_band_1200hz"]["label"], "abstain")
        # A known adverse control: zero-crossing proxy cannot separate an overlapping tone.
        self.assertEqual(c["mixed_noise_and_tone"]["label"], "noise")
        self.assertFalse(c["repeated_tone"]["distinct_order_observed"])

    def test_invalid_or_nonfinite_pcm_refused(self):
        import numpy as np
        with self.assertRaisesRegex(ValueError, "PCM_REFERENCE_LENGTH"):
            m.chronology(b"bad", 20, .02)
        x = m.signals()["tone"]
        x[0] = np.nan
        with self.assertRaisesRegex(ValueError, "SEGMENT_OUTSIDE_REFERENCE_DOMAIN"):
            m.segment(x, 20, .02)
        with self.assertRaisesRegex(ValueError, "UNDECLARED_TREATMENT"):
            m.segment(m.signals()["tone"], 25, .02)

    def test_no_authority_promotion(self):
        for key in ("held_out_qualification", "model_inference_performed", "model_promoted",
                    "minecraft_audio_verified", "stock_client_verified", "human_accepted"):
            self.assertIs(self.receipt[key], False)


if __name__ == "__main__":
    unittest.main()
