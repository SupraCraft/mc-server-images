"""H107 independent image source and falsification tests, no model inference."""
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
import hashlib
import json
from unittest.mock import patch
from PIL import Image, ImageDraw

PATH=Path(__file__).resolve().parents[1]/"tools/h107_retained_redroof_pixel_delta.py"
spec=importlib.util.spec_from_file_location("h107pixel",PATH)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class ImageFalsifiers(unittest.TestCase):
    def make(self,color="grey"):
        im=Image.new("RGB",(640,360),color)
        ImageDraw.Draw(im).rectangle((130,100,430,310),fill="#ad583b")
        return im

    def test_explicit_canonical_image_source_pins(self):
        self.assertEqual(len(m.FRAMES),7)
        self.assertEqual(m.BASE_COMMIT,"33cec1ac88ab573c260a30d3cdfe50658e436448")
        self.assertEqual(m.CANDIDATE_BASE,"8469532176e7e83cef30ca80919c51d53651b9f5")
        self.assertEqual(sum(a!=b for _,a,b,_ in m.FRAMES),3)

    def test_synthetic_git_blob_identity_round_trip(self):
        raw=b"original synthetic only"
        h=m.blob_sha1(raw)
        self.assertEqual(len(h),40)
        self.assertNotEqual(h,m.blob_sha1(raw+b"tampered"))

    def test_image_metrics_observable_and_not_semantic(self):
        a=m.metrics(self.make())
        self.assertIn("near_black_fraction",a)
        self.assertIn("luma_stddev",a)
        self.assertIn("dhash_hex",a)
        self.assertNotIn("recognized_barn",a)

    def test_image_delta_catches_changed_source(self):
        first=self.make()
        second=first.copy()
        ImageDraw.Draw(second).rectangle((0,0,639,359),fill="black")
        self.assertGreater(m.difference(first,second),0.50)
        self.assertEqual(m.difference(first,first),0.0)

    def test_dhash_identical_invariant(self):
        a=self.make()
        self.assertEqual(m.dhash(a)^m.dhash(a.copy()),0)

    def test_missing_image_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"MISSING_OR_SYMLINK_IMAGE"):
                m.read_verified(d,"missing.jpg","a"*40)

    def test_exact_blob_mismatch_is_refused_before_decode(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/m.REL/"fixture.jpg"
            p.parent.mkdir(parents=True)
            self.make().save(p,format="JPEG")
            with self.assertRaisesRegex(ValueError,"IMAGE_GIT_BLOB_MISMATCH"):
                m.read_verified(d,"fixture.jpg","0"*40)

    def test_corrupt_valid_sha_is_refused_as_jpeg(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/m.REL/"fixture.jpg"
            p.parent.mkdir(parents=True)
            p.write_bytes(b"bad jpeg "*60)
            with self.assertRaisesRegex(ValueError,"UNDECODABLE_IMAGE"):
                m.read_verified(d,"fixture.jpg",m.blob_sha1(p.read_bytes()))

    def test_camera_displacement_invalidates_pixel_improvement(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base"
            cand=Path(d)/"cand"
            pb=base/m.REL/"fixture.jpg"
            pc=cand/m.REL/"fixture.jpg"
            pb.parent.mkdir(parents=True)
            pc.parent.mkdir(parents=True)
            self.make().save(pb,format="JPEG",quality=90)
            pc.write_bytes(pb.read_bytes())
            dig=m.blob_sha1(pb.read_bytes())
            with patch.object(m,"FRAMES",(("fixture.jpg",dig,dig,"approach"),)), \
                 patch.object(m,"camera_views",side_effect=[
                     {"fixture":[0.0,70.0,12.85]},{"fixture":[0.002,70.0,13.066]}
                 ]):
                receipt=m.audit(base,cand)
            item=receipt["cases"][0]
            self.assertFalse(item["camera_matched"])
            self.assertEqual(receipt["unmatched_camera_count"],1)
            self.assertAlmostEqual(item["camera_displacement_blocks"],0.21601,places=4)
            self.assertEqual(item["status"],"CAMERA_MOVED_NO_VALID_BEFORE_AFTER_DESIGN_COMPARISON")
            self.assertFalse(receipt["design_changes_verified_as_improvement"])

    def test_visual_camera_receipt_source_pins_frozen(self):
        self.assertEqual(m.BASE_VISUAL_RECEIPT_BLOB,"f1c9815e8f23c417f846142ce98503a629fa1327")
        self.assertEqual(m.CAND_VISUAL_RECEIPT_BLOB,"b8d6cdf085c18ed181454c78cb54ab8cd63c03e0")

    def test_correction_cohort_has_frozen_seven_changed_images(self):
        self.assertEqual(m.CORRECTION_COMMIT,"8e3f3018e906e322ecec39d766773875034c511e")
        self.assertEqual(m.CORRECTION_RECEIPT_BLOB,"81b7b1516263d54bfbc7728e9d09336998516932")
        self.assertEqual(len(m.CORRECTION_FRAMES),7)
        self.assertEqual(sum(a!=b for _,a,b,_ in m.CORRECTION_FRAMES),7)

    def test_verified_jpeg_bytes_are_not_reopened_after_path_replacement(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/m.REL/"fixture.jpg"
            p.parent.mkdir(parents=True)
            self.make().save(p,format="JPEG")
            raw=p.read_bytes()
            replacement=io.BytesIO()
            Image.new("RGB",(640,360),"black").save(replacement,format="JPEG")
            original_read=Path.read_bytes
            def swap(path):
                data=original_read(path)
                if path==p:
                    path.write_bytes(replacement.getvalue())
                return data
            with patch.object(Path,"read_bytes",swap):
                verified=m.read_verified(d,"fixture.jpg",m.blob_sha1(raw))
            self.assertGreater(verified.getpixel((0,0))[0],80)
            self.assertNotEqual(p.read_bytes(),raw)

    def test_synthetic_snapshot_stays_review_only(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"base"
            cand=Path(d)/"cand"
            pb=base/m.REL/"fixture.jpg"
            pc=cand/m.REL/"fixture.jpg"
            pb.parent.mkdir(parents=True)
            pc.parent.mkdir(parents=True)
            self.make().save(pb,format="JPEG",quality=90)
            pc.write_bytes(pb.read_bytes())
            dig=m.blob_sha1(pb.read_bytes())
            with patch.object(m,"FRAMES",(("fixture.jpg",dig,dig,"approach"),)), \
                 patch.object(m,"camera_views",return_value={"fixture":[0.0,0.0,0.0]}):
                receipt=m.audit(base,cand)
            self.assertEqual(receipt["unchanged_blob_count"],1)
            self.assertEqual(receipt["changed_blob_count"],0)
            self.assertTrue(receipt["cases"][0]["camera_matched"])
            self.assertEqual(receipt["cases"][0]["camera_match_scope"],"POSITION_ONLY")
            self.assertFalse(receipt["cases"][0]["full_camera_pose_verified"])
            self.assertEqual(receipt["full_camera_pose_verified_count"],0)
            self.assertFalse(receipt["camera_rotation_fov_lighting_equivalence_verified"])
            self.assertFalse(receipt["stock_client_verified"])
            self.assertFalse(receipt["design_changes_verified_as_improvement"])
            self.assertFalse(receipt["lantern_story_visual_accepted"])


class FrozenRealPixelEvidenceTests(unittest.TestCase):
    def test_actual_redroof_pixel_receipt_immutable(self):
        raw=(Path(__file__).resolve().parents[1]/"evidence/h107/redroof-first-real-pixel-delta.json").read_bytes()
        blob=b"blob "+str(len(raw)).encode()+b"\x00"+raw
        self.assertEqual(hashlib.sha1(blob).hexdigest(),"0e7cd674e0fbd9438142870dc8b827e7fb1a3e4b")
        r=json.loads(raw)
        self.assertEqual(r["status"],"SOURCE_PINNED_PIXEL_QA_REVIEW_REQUIRED")
        self.assertEqual(len(r["cases"]),7)
        self.assertEqual(r["changed_blob_count"],3)
        self.assertEqual(r["unchanged_blob_count"],4)
        after={x["frame"]:x for x in r["cases"]}
        self.assertGreater(after["02_after_walk.jpg"]["pixel_delta_fraction"],0.70)
        self.assertLess(after["05_landmark_distance.jpg"]["pixel_delta_fraction"],0.01)
        self.assertLess(after["06_terrain_probe.jpg"]["pixel_delta_fraction"],0.01)
        self.assertFalse(r["design_changes_verified_as_improvement"])
        self.assertFalse(r["stock_client_verified"])
        self.assertFalse(r["lantern_story_visual_accepted"])


class FrozenCorrectiveNativeEvidenceTests(unittest.TestCase):
    def test_corrected_native_source_log_snapshot_is_immutable(self):
        raw=(Path(__file__).resolve().parents[1]/"evidence/h108/redroof-native-correction-pixel-receipt.json").read_bytes()
        self.assertEqual(m.blob_sha1(raw),"db1cfd9df4957b535a109bc3f8273c89ab197627")
        r=json.loads(raw)
        self.assertEqual(r["comparison"],"H106_CORRECTION")
        self.assertEqual(r["candidate_source_commit"],m.CORRECTION_COMMIT)
        self.assertEqual(r["changed_blob_count"],7)
        self.assertEqual(r["unmatched_camera_count"],2)
        self.assertEqual(r["full_camera_pose_verified_count"],0)
        self.assertFalse(r["design_changes_verified_as_improvement"])

    def test_historical_workflow_pins_candidate_separate_from_comparator(self):
        workflow=(Path(__file__).resolve().parents[1]/".github/workflows/h107-retained-pixel-qa.yml").read_text()
        self.assertIn("ref: "+m.CANDIDATE_BASE+"\n          path: historical-candidate",workflow)
        self.assertIn("--baseline baseline --candidate historical-candidate",workflow)
        self.assertNotIn("--baseline baseline --candidate . ",workflow)


class FrozenRealCameraConfoundTests(unittest.TestCase):
    def test_exact_camera_receipt_proves_viewpoint_confound_not_improvement(self):
        raw=(Path(__file__).resolve().parents[1]/"evidence/h107/redroof-camera-confound-source-verified.json").read_bytes()
        blob=b"blob "+str(len(raw)).encode()+b"\x00"+raw
        self.assertEqual(hashlib.sha1(blob).hexdigest(),"48fb32ff93cddcf6fea20277d29258f48b1576d0")
        r=json.loads(raw)
        self.assertEqual(r["status"],"SOURCE_PINNED_PIXEL_QA_REVIEW_REQUIRED")
        self.assertEqual(r["unmatched_camera_count"],1)
        self.assertEqual(len(r["cases"]),7)
        after={x["frame"]:x for x in r["cases"]}
        moved=after["02_after_walk.jpg"]
        self.assertAlmostEqual(moved["camera_displacement_blocks"],0.21601,places=5)
        self.assertTrue(moved["camera_change_confounds_pixel_improvement"])
        self.assertEqual(moved["status"],"CAMERA_MOVED_NO_VALID_BEFORE_AFTER_DESIGN_COMPARISON")
        self.assertTrue(after["05_landmark_distance.jpg"]["camera_matched"])
        self.assertTrue(after["06_terrain_probe.jpg"]["camera_matched"])
        self.assertFalse(r["design_changes_verified_as_improvement"])
        self.assertFalse(r["stock_client_verified"])


if __name__=="__main__":
    unittest.main()
