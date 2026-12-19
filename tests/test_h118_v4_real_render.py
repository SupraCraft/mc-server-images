"""H118 source-neutral v3/v4 overlay and matched screenshot falsifiers."""
import json
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import h118_v4_render_overlay as m
import h118_compare_real_v4 as compare
from h115_compare_flush_workbay import FRAMES


def source_receipt(label):
    pos=[0.5,69.938,14]
    target=[0,72.5,5]
    required=sorted("h118_"+k for k in m.h118.checks_v4(label))
    views=[{"name":"02b_fixed_threshold","camera_position":pos,"camera_target":target,
            "camera_authority":"presentation_only"}]
    for name,(cam,tgt) in FRAMES.items():
        if name=="02b_fixed_threshold":views[0]["camera_target"]=tgt;continue
        views.append({"name":name,"camera_position":cam,"camera_target":tgt,
                      "camera_authority":"presentation_only"})
    return {
      "schema":"supracraft.named-place-visual-smoke/v0.5",
      "minecraft":{"version":"26.3"},"candidate_variant":"v3",
      "h118_overlay_schema":m.SCHEMA,"h118_variant":label,
      "h118_original_viewer_code_reused":True,
      "h118_overlay_command_sha256":hashlib.sha256(json.dumps(
          m.h118.treatment_v4(label),separators=(",",":")
      ).encode()).hexdigest(),
      "official_server_verified":True,"status_protocol":777,
      "renderer":{"name":"prismarine-viewer-core","client_world_source":"mineflayer exact-26.3 connection"},
      "h118_v4_native_predicates_executed":True,
      "h118_overlay_checked_official_groups":required,
      "h118_original_v3_post_overlay_groups":sorted(m.PRIOR_CHECKS("111")),
      "h118_world_zip_deleted_due_to_early_provenance":True,
      "fixed_review_camera":{"frame":"02b_fixed_threshold","source":"authored_route_after_walk_position",
           "camera_position":pos,"camera_target":target,"presentation_only":True,
           "gameplay_authority":False,"new_control_without_historical_matched_source":True,
           "design_improvement_self_attested":False},
      "views":views,"threshold":{"authority":"grounded_threshold_evidence",
                                  "passed":True,"server_position_witness":True},
    }


class FixedVisualOverlayContracts(unittest.TestCase):
    def test_control_00_has_exact_111_workbay_only(self):
        p=m.compose_treatment(m.PRIOR_MAIN,"111","00")
        self.assertEqual(p,m.PRIOR_MAIN("111"))
        self.assertEqual(len(m.compose_checks(m.PRIOR_CHECKS,"111","00")),12)

    def test_combined_11_keeps_111_and_adds_eight_commands(self):
        p=m.compose_treatment(m.PRIOR_MAIN,"111","11")
        self.assertEqual(p[:len(m.PRIOR_MAIN("111"))],m.PRIOR_MAIN("111"))
        self.assertEqual(p[len(m.PRIOR_MAIN("111")):],m.h118.treatment_v4("11"))

    def test_unknown_renderer_cell_rejected(self):
        for bad in ("10","01","111",None):
            with self.assertRaisesRegex(ValueError,"H118_EXPECTS_EXACT"):
                m.compose_treatment(m.PRIOR_MAIN,"111",bad)
        with self.assertRaisesRegex(ValueError,"H118_EXPECTS_EXACT"):
            m.compose_checks(m.PRIOR_CHECKS,"000","11")

    def test_native_overlay_checks_separate_from_original_seven(self):
        proof=m.compose_checks(m.PRIOR_CHECKS,"111","11")
        self.assertEqual(len(proof),12)
        self.assertEqual(set(proof)-set(m.PRIOR_CHECKS("111")),
                         {"h118_"+k for k in m.h118.checks_v4("11")})

    def test_synthetic_comparison_required_camera_and_source(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base";candidate=Path(d)/"candidate";out=Path(d)/"out"
            for root,label,color in ((base,"00","#7d4a3e"),(candidate,"11","#ab653f")):
                root.mkdir(parents=True)
                (root/"visual-receipt.json").write_text(json.dumps(source_receipt(label)))
                for name in FRAMES:
                    img=Image.new("RGB",(640,360),"#5d819b")
                    ImageDraw.Draw(img).rectangle((130,90,460,310),fill=color)
                    img.save(root/(name+".jpg"),quality=90)
            r=compare.compare(base,candidate,out)
            self.assertEqual(r["frame_count"],4)
            self.assertEqual(len(r["frames"]),4)
            self.assertFalse(r["pixel_delta_proves_aesthetic_quality"])
            self.assertFalse(r["stock_client_verified"])
            self.assertTrue((out/"v3-v4-actual-matched-pixel-contact.jpg").is_file())
            data=json.loads((candidate/"visual-receipt.json").read_text())
            data["h118_overlay_checked_official_groups"].pop()
            (candidate/"visual-receipt.json").write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"H118_NO_ACTUAL_NATIVE_V4_BOUNDS"):
                compare.compare(base,candidate,out)

    def test_inherited_v3_wayfinding_missing_after_overlay_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base";candidate=Path(d)/"candidate";out=Path(d)/"out"
            for root,label in ((base,"00"),(candidate,"11")):
                root.mkdir(parents=True)
                (root/"visual-receipt.json").write_text(json.dumps(source_receipt(label)))
                for name in FRAMES:
                    Image.new("RGB",(640,360),"#5d819b").save(root/(name+".jpg"),quality=90)
            changed=json.loads((candidate/"visual-receipt.json").read_text())
            changed["h118_original_v3_post_overlay_groups"].remove("wayfinding")
            (candidate/"visual-receipt.json").write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError,"H118_INHERITED_V3_AFTER_OVERLAY_NOT_PROVED"):
                compare.compare(base,candidate,out)

    def test_forged_v4_treatment_receipt_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base";candidate=Path(d)/"candidate";out=Path(d)/"out"
            for root,label in ((base,"00"),(candidate,"11")):
                root.mkdir(parents=True)
                (root/"visual-receipt.json").write_text(json.dumps(source_receipt(label)))
                for name in FRAMES:
                    Image.new("RGB",(640,360),"#5d819b").save(root/(name+".jpg"),quality=90)
            changed=json.loads((candidate/"visual-receipt.json").read_text())
            changed["h118_overlay_command_sha256"]="0"*64
            (candidate/"visual-receipt.json").write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError,"H118_ACTUAL_GAME_TREATMENT_DIGEST_MISMATCH"):
                compare.compare(base,candidate,out)

    def test_no_v4_public_zip_may_claim_original_hil(self):
        txt=(ROOT/"tools/h118_v4_render_overlay.py").read_text()
        self.assertIn('p.unlink()',txt)
        self.assertIn('"h118_world_zip_deleted_due_to_early_provenance"',txt)
        self.assertIn('"human_visual_accepted":False',txt)

    def test_original_engine_unchanged(self):
        txt=(ROOT/"tools/h118_v4_render_overlay.py").read_text()
        self.assertIn("rc=core.main()",txt)
        self.assertIn("h115.treatment=planned",txt)
        self.assertIn("h115.checks=checked",txt)

    def test_original_appearance_not_a_self_promotion(self):
        txt=(ROOT/"tools/h118_compare_real_v4.py").read_text()
        self.assertIn('"pixel_delta_proves_aesthetic_quality":False',txt)
        self.assertIn('"private_lantern_accepted":False',txt)


class FrozenFirstActualV3V4Images(unittest.TestCase):
    def test_exact_original_real_renderer_receipt_blob_and_corrected_qualifiers(self):
        raw=(ROOT/"evidence/h118/v3-v4-first-real-pixels.json").read_bytes()
        header=b"blob "+str(len(raw)).encode()+b"\x00"
        self.assertEqual(hashlib.sha1(header+raw).hexdigest(),
                         "a7b886cab0e2d94850e44d723ff7e429481e33fe")
        r=json.loads(raw)
        self.assertEqual(r["status"],"ACTUAL_MINECRAFT_V3_V4_PIXELS_READY_FOR_INDEPENDENT_DESIGN_REVIEW")
        self.assertEqual(r["frame_count"],4)
        self.assertTrue(r["actual_grounds_and_native_state_witnesses"])
        self.assertEqual(r["source_jar_sha256"],m.h118.SERVER_SHA256)
        self.assertEqual(r["contact_sheet_sha256"],
                         "63028b1f2478a4a65d983446b0c6167f5cf58e293f184a0e5914c1d0a51bf1d0")
        expected={
           "02b_fixed_threshold":0.00213,
           "08_workbay_east":0.11075,
           "09_workbay_west":0.09197,
           "10_workbay_aisle":0.14968,
        }
        self.assertEqual({x["view"] for x in r["frames"]},set(expected))
        for frame in r["frames"]:
            self.assertTrue(frame["pose_matched"])
            self.assertAlmostEqual(frame["pixel_delta_fraction"],
                                   expected[frame["view"]],places=5)
            self.assertFalse(frame["aesthetic_improvement_proven"])
        self.assertFalse(r["pixel_delta_proves_aesthetic_quality"])
        self.assertFalse(r["actual_player_workbay_use_tested_in_this_render"])
        self.assertFalse(r["stock_client_verified"])
        self.assertFalse(r["human_visual_accepted"])
        self.assertFalse(r["private_lantern_accepted"])


class CameraIdentityRegressionTests(unittest.TestCase):
    def assert_refused(self, mutate, reason):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base"; candidate=Path(d)/"candidate"
            for root,label in ((base,"00"),(candidate,"11")):
                root.mkdir(parents=True)
                receipt=source_receipt(label)
                mutate(receipt)
                (root/"visual-receipt.json").write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError,reason):
                compare.compare(base,candidate,Path(d)/"out")

    def test_missing_renderer_identity(self):
        self.assert_refused(lambda r:r.pop("renderer"),"H118_RENDERER_IDENTITY_MISSING")

    def test_empty_renderer_identity(self):
        self.assert_refused(lambda r:r.update(renderer={}),"H118_RENDERER_IDENTITY_MISSING")

    def test_duplicate_non_threshold_view(self):
        def duplicate(r):
            r["views"].append(dict(name="08_workbay_east",camera_position=[999,70,0],
                                   camera_target=[0,0,0],camera_authority="presentation_only"))
        self.assert_refused(duplicate,"H118_DUPLICATE_VIEW_NAME")


if __name__=="__main__":
    unittest.main()
