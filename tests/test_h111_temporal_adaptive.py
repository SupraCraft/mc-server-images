"""Structural falsifiers; measured REDs in stress matrices are not waived."""
from fractions import Fraction as F
import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import experiment_temporal_h111 as e
import temporal_acoustic_h111 as a
import temporal_visual_h111 as v
import temporal_clock_h111 as c


class AudioTests(unittest.TestCase):
    def test_domain_and_silence(self):
        for raw,method in ((b"x","adaptive10"),(b"","fixed10"),(b"xx","unknown")):
            with self.assertRaisesRegex(ValueError,"AUDIO_REFERENCE_DOMAIN"):
                a.detect(raw,method)
        self.assertTrue(all(not a.detect(e.pcm_fixture(()),m)["intervals_ms"] for m in a.TREATMENTS))

    def test_known_weak_signal_and_retained_fixed_failure(self):
        raw=e.pcm_fixture(((177,571,450,440),))
        self.assertEqual(a.detect(raw,"fixed10")["intervals_ms"],[])
        self.assertTrue(e.score_intervals(a.detect(raw,"adaptive10")["intervals_ms"],((177,571),))["correct"])

    def test_exact_frozen_replay_and_artifact_binding(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            r=e.acoustic(root)
            self.assertEqual(len(r["cases"]),19)
            self.assertEqual(len(r["treatments"]),8)
            replay=[x for x in r["cases"] if x["group"]=="replay"]
            for i,(row,case) in enumerate(zip(replay,e.AUDIO_CASES)):
                cid,events,noise,_=case
                self.assertEqual(row["pcm_sha256"],e.sha(e.pcm_fixture(events,noise,e.SEED+i)))
            self.assertEqual(r["treatments"][0]["correct"],8)
            for row in r["cases"]:
                f=root/row["path"]
                self.assertEqual(e.sha(f.read_bytes()),row["wav_sha256"])
                with wave.open(str(f),"rb") as wav:
                    self.assertEqual(e.sha(wav.readframes(wav.getnframes())),row["pcm_sha256"])
            self.assertTrue(next(x for x in r["cases"] if x["id"]=="stress_overlap_tones")["source_multiplicity_unresolved"])


class VisualTests(unittest.TestCase):
    def test_local_coordinate_geometry(self):
        x,y=v.local((10,20),(10,10),(10,30))
        self.assertEqual((x,y),(.5,0))
        with self.assertRaisesRegex(ValueError,"DEGENERATE"):
            v.local((0,0),(0,0),(0,0))

    def test_observability_and_transform_gate(self):
        cases={cid:frames for cid,frames,_ in e.visual_cases()}
        for cid in ("occlusion","duplicate_target","missing_anchor","duplicate_anchor","shear","anisotropy","color_shift"):
            self.assertEqual(v.track(cases[cid],"similarity")["label"],"abstain",cid)
        self.assertEqual(v.track(cases["forward"],"similarity")["label"],"forward")
        self.assertEqual(v.track(cases["reverse"],"similarity")["label"],"reverse")

    def test_pixel_receipts_bound(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            r=e.imagery(root)
            self.assertEqual(len(r["cases"]),15)
            for row in r["cases"]:
                self.assertEqual(e.sha((root/row["rgb_path"]).read_bytes()),row["rgb_sha256"])
                self.assertEqual(e.sha((root/row["ppm_path"]).read_bytes()),row["ppm_sha256"])


class ClockTests(unittest.TestCase):
    def test_exact_bound_and_jitter(self):
        r=c.event_bounds(e.anchors(offset=400),(3000,0,3350,0))
        self.assertEqual(r["offset_interval_exact"],["50","50"])
        self.assertEqual(r["label"],"aligned")
        r=c.event_bounds(e.anchors(offset=400,error=5),(3000,2,3350,2))
        self.assertEqual(r["label"],"uncertain")
        self.assertLess(float(r["offset_interval_ms"][0]),50)
        self.assertGreater(float(r["offset_interval_ms"][1]),50)

    def test_no_extrapolation_or_inconsistent_clock(self):
        cases={cid:(cal,event) for cid,cal,event,_ in e.clock_cases()}
        for key in ("inconsistent","reset","duplicate_id","duplicate_tick","sparse","short_span","extrapolation","false_clock_relation"):
            self.assertEqual(c.evaluate(*cases[key],"affine_bounded")["label"],"refused",key)

    def test_calibration_bias_not_observable(self):
        cal=e.anchors(offset=100)
        self.assertEqual(c.event_bounds(cal,(3000,0,3100,0))["label"],"aligned")
        with tempfile.TemporaryDirectory() as td:
            r=e.run("clock",Path(td))
            self.assertFalse(r["causal_authority_verified"])
            self.assertFalse(r["independent_blind_holdout"])
            row=next(x for x in r["cases"] if x["id"]=="coherent_but_biased_calibration")
            self.assertNotEqual(row["actual"]["affine_bounded"]["label"],row["expected"])
            self.assertTrue(row["unobservable_calibration_bias"])


if __name__=="__main__":
    unittest.main()
