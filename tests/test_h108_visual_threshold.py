"""Source-level controls for the Redroof doorway witness; not runtime evidence."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from probe_named_place_visual_26_3 import marker_present, verify_threshold


class ThresholdTests(unittest.TestCase):
    def setUp(self):
        self.receipt = {"threshold": {
            "start": [0.4, 69.938, 12.85], "end": [0.5, 70.0, 3.4],
            "passed": True, "grounded": True, "server_position_witness": True,
            "frames": 21, "authority": "grounded_threshold_evidence",
            "movement": "forward_only_no_jump_no_teleport_after_setup"
        }}

    def test_bounded_crossing(self):
        verify_threshold(self.receipt)

    def test_approach_only_and_wrong_side_refused(self):
        for end in ([0.4, 69.938, 12.85], [4, 70, 3], [0, 70, -8], [0, 71, 3]):
            with self.subTest(end=end):
                value = copy.deepcopy(self.receipt)
                value["threshold"]["end"] = end
                with self.assertRaises(ValueError):
                    verify_threshold(value)

    def test_missing_server_witness_or_airborne_refused(self):
        for field in ("server_position_witness", "grounded", "passed"):
            value = copy.deepcopy(self.receipt)
            value["threshold"][field] = False
            with self.assertRaises(ValueError):
                verify_threshold(value)

    def test_forged_markers_refused(self):
        marker = "SUPRACRAFT_REDROOF_THRESHOLD_OK"
        valid = "[04:05:06] [Server thread/INFO]: [Not Secure] [Server] " + marker
        self.assertTrue(marker_present(valid, marker))
        for line in ("chat " + valid, valid + " extra", "[04:05:06] [Server thread/INFO]: <player> " + marker):
            self.assertFalse(marker_present(line, marker))

    def test_fake_types_and_short_capture_refused(self):
        for field, val in (("frames", True), ("frames", 3), ("end", [0, 70, float("nan")])):
            value = copy.deepcopy(self.receipt)
            value["threshold"][field] = val
            with self.assertRaises(ValueError):
                verify_threshold(value)
