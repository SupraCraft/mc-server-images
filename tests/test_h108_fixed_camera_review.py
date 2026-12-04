"""H108 physical/player proof versus fixed spectator camera authority."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("h108gate",ROOT/"tools/h108_paired_camera_gate.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def receipt():
    target=[0,72.5,5]
    pos=[0.5,69.938,14]
    return {
        "schema":"supracraft.named-place-visual-smoke/v0.5",
        "minecraft":{"version":"26.3"},
        "fixed_review_camera":{
          "frame":"02b_fixed_threshold","source":"authored_route_after_walk_position",
          "camera_position":pos,"camera_target":target,
          "presentation_only":True,
          "new_control_without_historical_matched_source":True,
          "gameplay_authority":False,"design_improvement_self_attested":False,
        },
        "views":[{"name":"02b_fixed_threshold","camera_position":pos,
                  "camera_target":target,"camera_authority":"presentation_only"},
                 {"name":"02_after_walk","camera_position":[0.391,69.938,13.066],
                  "camera_target":None,"camera_authority":"grounded_client"}],
        "threshold":{"authority":"grounded_threshold_evidence",
                     "passed":True,"server_position_witness":True},
    }


class FixedPoseAndPhysicalWitTests(unittest.TestCase):
    def setUp(self):
        self.a=receipt()
        self.b=receipt()

    def test_matched_route_camera_does_not_claim_image_improvement(self):
        got=m.paired(self.a,self.b)
        self.assertTrue(got["same_authored_pose"])
        self.assertFalse(got["pixel_quality_improvement_verified"])
        self.assertFalse(got["stock_vanilla_client_verified"])

    def test_actual_walk_endpoint_can_vary_without_changing_review_pose(self):
        self.b["views"][1]["camera_position"]=[0.42,69.938,12.76]
        got=m.paired(self.a,self.b)
        self.assertTrue(got["same_authored_pose"])

    def test_moved_fixed_camera_is_not_matched(self):
        self.b["fixed_review_camera"]["camera_position"]=[0.5,69.938,13.8]
        self.b["views"][0]["camera_position"]=[0.5,69.938,13.8]
        with self.assertRaisesRegex(ValueError,"UNMATCHED_CAMERA"):
            m.paired(self.a,self.b)

    def test_moved_camera_target_refused(self):
        self.b["fixed_review_camera"]["camera_target"]=[0,73.0,5]
        self.b["views"][0]["camera_target"]=[0,73.0,5]
        with self.assertRaisesRegex(ValueError,"UNMATCHED_CAMERA"):
            m.paired(self.a,self.b)

    def test_cam_claim_without_actual_matching_render_refused(self):
        self.a["views"][0]["camera_position"]=[0.25,69.938,14]
        with self.assertRaisesRegex(ValueError,"RENDERED_CAMERA_POSE_DIFFERS"):
            m.paired(self.a,self.b)

    def test_camera_is_presentation_only(self):
        self.a["fixed_review_camera"]["gameplay_authority"]=True
        with self.assertRaisesRegex(ValueError,"PRESENTATION_CLAIM_FORGED"):
            m.paired(self.a,self.b)

    def test_absent_real_threshold_server_witness_rejected(self):
        self.a["threshold"]["server_position_witness"]=False
        with self.assertRaisesRegex(ValueError,"THRESHOLD_GAMEPLAY_NOT_VERIFIED"):
            m.paired(self.a,self.b)

    def test_false_claim_about_historic_camera_baseline_refused(self):
        self.a["fixed_review_camera"]["new_control_without_historical_matched_source"]=False
        with self.assertRaisesRegex(ValueError,"HISTORICAL_VIEW_FALSE_MATCH"):
            m.paired(self.a,self.b)

    def test_nan_camera_refused(self):
        self.a["fixed_review_camera"]["camera_position"]=[float("nan"),70,14]
        with self.assertRaisesRegex(ValueError,"CAMERA_POSE_UNBOUNDED"):
            m.paired(self.a,self.b)

    def test_older_receipt_without_fixed_control_rejected(self):
        self.a.pop("fixed_review_camera")
        with self.assertRaisesRegex(ValueError,"SOURCE_AUTHORED_FIXED_VIEW_MISSING"):
            m.paired(self.a,self.b)

    def test_source_js_preserves_actual_player_threshold(self):
        js=(ROOT/"tools/probe_named_place_visual.js").read_text()
        self.assertIn("await captureGroundedThreshold(visualSession)",js)
        self.assertIn("02_after_walk",js)
        self.assertIn("02b_fixed_threshold",js)
        self.assertIn("fixedThresholdTarget",js)
        self.assertIn("server_position_witness",js)
        self.assertIn("new_control_without_historical_matched_source: true",js)

    def test_exact_v02_visual_route_hardhold(self):
        route=json.loads((ROOT/"probes/named-place-visual/redroof-route.json").read_text())
        self.assertEqual(route["schema"],"supracraft.visual-route/v0.2")
        view=next(z for z in route["authored_views"] if z["id"]=="after_walk")
        self.assertEqual(view["role"],"approach_progress")
        self.assertEqual(view["position"],[0.5,69.938,14])


if __name__=="__main__":
    unittest.main()
