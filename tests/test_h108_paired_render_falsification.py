"""H108 rendered-pair fail-closed synthetic media/pose proof; no native game authority."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
spec=importlib.util.spec_from_file_location("h108render",ROOT/"tools/h108_real_renderer_paired_qa.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def receipt(kind):
    fixed_pos=[0.5,69.938,14]
    fixed_target=[0,72.5,5]
    views=[]
    for name in m.VIEWS:
        pose=fixed_pos if name=="02b_fixed_threshold" else [16,75,16]
        target=fixed_target if name=="02b_fixed_threshold" else [0,76,0]
        if name=="02_after_walk":
            pose=[0.389 if kind=="v1" else 0.391,69.938,12.85 if kind=="v1" else 13.066]
            target=None
        views.append({"name":name,"camera_position":pose,"camera_target":target,
                      "camera_authority":"grounded_client" if name=="02_after_walk" else "presentation_only"})
    return {
        "schema":"supracraft.named-place-visual-smoke/v0.5",
        "minecraft":{"version":"26.3"},
        "candidate_variant":kind,"official_server_verified":True,"status_protocol":777,
        "fixed_review_camera":{"frame":"02b_fixed_threshold",
                               "source":"authored_route_after_walk_position",
                               "camera_position":fixed_pos,"camera_target":fixed_target,
                               "presentation_only":True,"gameplay_authority":False,
                               "new_control_without_historical_matched_source":True,
                               "design_improvement_self_attested":False},
        "threshold":{"passed":True,"authority":"grounded_threshold_evidence",
                     "server_position_witness":True},
        "views":views,
    }


class PairedSourceOnlyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.a=Path(self.temp.name)/"baseline"
        self.b=Path(self.temp.name)/"candidate"
        self.out=Path(self.temp.name)/"out"
        self.a.mkdir();self.b.mkdir()
        (self.a/"visual-receipt.json").write_text(json.dumps(receipt("v1")))
        (self.b/"visual-receipt.json").write_text(json.dumps(receipt("v2")))
        for root,color in ((self.a,"#ae583f"),(self.b,"#bd4a3f")):
            for name in m.VIEWS:
                im=Image.new("RGB",(640,360),"#5d85a0")
                ImageDraw.Draw(im).rectangle((130,100,430,330),fill=color)
                im.save(root/(name+".jpg"),quality=90)

    def tearDown(self):
        self.temp.cleanup()

    def edit(self,root,edit):
        p=root/"visual-receipt.json"
        data=json.loads(p.read_text())
        edit(data)
        p.write_text(json.dumps(data))

    def test_synthetic_pixels_produce_review_not_automatic_improvement(self):
        r=m.analyze(self.a,self.b,self.out)
        self.assertEqual(r["status"],"ACTUAL_V1_V2_RENDERED_SOURCE_PIXELS_REVIEW_REQUIRED")
        self.assertEqual(r["shot_count"],8)
        self.assertTrue((self.out/"redroof-v1-v2-matched-camera-review.jpg").is_file())
        self.assertFalse(r["corrections_proven_visually"])
        self.assertFalse(r["human_hil_acceptance"])
        self.assertFalse(r["private_lantern_accepted"])
        views={v["frame"]:v for v in r["frames"]}
        self.assertTrue(views["02b_fixed_threshold"]["camera_pose_matched"])
        self.assertEqual(views["02_after_walk"]["status"],"GROUNDED_PLAYER_ENDPOINT_NO_MATCHED_CAMERA_SCORE")
        self.assertGreater(views["03_three_quarter"]["pixel_fraction_rgb_delta_gt12"],0)

    def test_wrong_version_rejected(self):
        self.edit(self.b,lambda d:d["minecraft"].update(version="26.2"))
        with self.assertRaisesRegex(ValueError,"SERVER_CLIENT_VERSION_DRIFT"):
            m.analyze(self.a,self.b,self.out)

    def test_official_server_absence_rejected(self):
        self.edit(self.b,lambda d:d.update(official_server_verified=False))
        with self.assertRaisesRegex(ValueError,"NO_OFFICIAL_SERVER_PROOF"):
            m.analyze(self.a,self.b,self.out)

    def test_protocol_mismatch_rejected(self):
        self.edit(self.a,lambda d:d.update(status_protocol=766))
        with self.assertRaisesRegex(ValueError,"WRONG_SERVER_PROTOCOL"):
            m.analyze(self.a,self.b,self.out)

    def test_missing_image_rejected(self):
        (self.b/"03_three_quarter.jpg").unlink()
        with self.assertRaisesRegex(ValueError,"VIEW_MISSING_OR_UNSAFE"):
            m.analyze(self.a,self.b,self.out)

    def test_wrong_variant_identity_rejected(self):
        self.edit(self.b,lambda d:d.update(candidate_variant="v1"))
        with self.assertRaisesRegex(ValueError,"REAL_RENDER_TREATMENT_LABELS_MISSING"):
            m.analyze(self.a,self.b,self.out)

    def test_camera_target_confounded_rejected(self):
        def change(d):
            d["fixed_review_camera"]["camera_target"]=[0,73.5,5]
            next(v for v in d["views"] if v["name"]=="02b_fixed_threshold")["camera_target"]=[0,73.5,5]
        self.edit(self.b,change)
        with self.assertRaisesRegex(ValueError,"UNMATCHED_CAMERA"):
            m.analyze(self.a,self.b,self.out)

    def test_forged_threshold_rejected(self):
        self.edit(self.b,lambda d:d["threshold"].update(server_position_witness=False))
        with self.assertRaisesRegex(ValueError,"THRESHOLD_GAMEPLAY_NOT_VERIFIED"):
            m.analyze(self.a,self.b,self.out)


class FrozenFirstRealRenderedPairTests(unittest.TestCase):
    def test_authentic_original_github_result_is_immutable_and_not_human_accepted(self):
        import hashlib
        f=ROOT/"evidence/h108/redroof-v1-v2-first-real-camera-qa.json"
        raw=f.read_bytes()
        blob=b"blob "+str(len(raw)).encode()+b"\x00"+raw
        self.assertEqual(hashlib.sha1(blob).hexdigest(),
                         "4a815a4336e97407a7fb3744a4dfca579083f39a")
        data=json.loads(raw)
        self.assertEqual(data["status"],"ACTUAL_V1_V2_RENDERED_SOURCE_PIXELS_REVIEW_REQUIRED")
        self.assertEqual(data["shot_count"],8)
        self.assertEqual(data["contact_sheet_sha256"],
                         "fa456c8cd2ff2266bc0d8c92c97832d8eaac21eed2091210a1f2609997413faa")
        by={x["frame"]:x for x in data["frames"]}
        self.assertEqual(by["02_after_walk"]["status"],
                         "GROUNDED_PLAYER_ENDPOINT_NO_MATCHED_CAMERA_SCORE")
        self.assertTrue(by["02b_fixed_threshold"]["camera_pose_matched"])
        self.assertAlmostEqual(by["02b_fixed_threshold"]["pixel_fraction_rgb_delta_gt12"],0.19631,places=5)
        self.assertAlmostEqual(by["03_three_quarter"]["pixel_fraction_rgb_delta_gt12"],0.11193,places=5)
        self.assertFalse(data["human_hil_acceptance"])
        self.assertFalse(data["stock_client_verified"])
        self.assertFalse(data["corrections_proven_visually"])
        self.assertFalse(data["private_lantern_accepted"])


if __name__=="__main__":
    unittest.main()
