"""Falsifiers for H110's narrowly defined synthetic reference, not model approval."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import temporal_event_primitives_h110 as p
import experiment_temporal_h110 as e


class AudioTests(unittest.TestCase):
    def test_unknown_boundary_no_midpoint(self):
        raw=e.pcm_fixture(((137,493,3000,440),))
        result=p.activity(raw,10)
        self.assertEqual(len(result),1)
        self.assertTrue(e.score_intervals(result,((137,493),))["correct"])

    def test_silence_weak_and_overlap_limits(self):
        self.assertEqual(p.activity(e.pcm_fixture(()),10),[])
        self.assertEqual(p.activity(e.pcm_fixture(((177,571,450,440),)),10),[])
        merged=p.activity(e.pcm_fixture(((215,823,2100,330),(547,1139,2200,880))),10)
        self.assertEqual(len(merged),1)  # energy union, not two recovered latent sources

    def test_malformed_and_undeclared_refused(self):
        for raw,window,enter,leave in ((b"x",10,700,350),(b"",10,700,350),
                (b"xx",17,700,350),(b"xx",20,600,350),(b"xx",10,700,0)):
            with self.subTest(raw=raw,window=window,enter=enter,leave=leave):
                with self.assertRaisesRegex(ValueError,"PCM_REFERENCE_DOMAIN"):
                    p.activity(raw,window,enter,leave)

    def test_receipt_source_roundtrip_and_negative_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            r=e.run("audio",root)
            self.assertEqual(len(r["cases"]),11)
            self.assertEqual(len(r["treatments"]),6)
            self.assertEqual(json.loads((root/"receipt.json").read_text())["lane"],"audio")
            self.assertFalse(r["independent_blind_holdout"])
            for c in r["cases"]:
                f=root/c["source"]
                self.assertEqual(p.sha(f.read_bytes()),c["wav_sha256"])
                with wave.open(str(f),"rb") as w:
                    self.assertEqual(w.getframerate(),p.RATE)
                    self.assertEqual(p.sha(w.readframes(w.getnframes())),c["pcm_sha256"])
            self.assertTrue(all("weak" in t["adverse_cases"] for t in r["treatments"]))
            self.assertTrue(all("loud_background" in t["adverse_cases"] for t in r["treatments"]))
            self.assertTrue(next(c for c in r["cases"] if c["id"]=="overlap")["source_multiplicity_unresolved"])


class VisualTests(unittest.TestCase):
    def test_counterfactual_same_pixels_different_time_order(self):
        cases={cid:frames for cid,frames,_ in e.visual_cases()}
        a,b=cases["forward"],cases["reversed"]
        self.assertEqual(sorted(p.sha(x) for _,x in a),sorted(p.sha(x) for _,x in b))
        self.assertNotEqual(p.frame_hashes(a)[1],p.frame_hashes(b)[1])
        self.assertEqual(p.visual_order(a)["label"],"forward")
        self.assertEqual(p.visual_order(b)["label"],"reverse")

    def test_pan_not_object_motion(self):
        cases={cid:frames for cid,frames,_ in e.visual_cases()}
        a=p.visual_order(cases["camera_only"])
        self.assertEqual(a["label"],"stationary")
        self.assertNotEqual(a["absolute_x"][0],a["absolute_x"][-1])
        self.assertEqual(p.visual_order(cases["camera_and_motion"])["label"],"forward")

    def test_incomplete_ambiguous_and_invalid(self):
        cases={cid:frames for cid,frames,_ in e.visual_cases()}
        self.assertEqual(p.visual_order(cases["missing_frame"])["label"],"incomplete")
        for cid in ("occluded","anchor_missing","ambiguous_distractor"):
            self.assertEqual(p.visual_order(cases[cid])["label"],"abstain")
        self.assertEqual(p.visual_order(cases["retimestamped_repeat"])["label"],"repeated_or_paused")
        with self.assertRaisesRegex(ValueError,"FRAME_TIME_NOT_STRICT"):
            p.visual_order(cases["duplicate_timestamp"])

    def test_artifact_byte_and_timestamp_binding(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            r=e.visual_experiment(root)
            self.assertEqual(r["correct"],r["total"])
            self.assertTrue(r["reverse_same_frame_multiset"])
            self.assertTrue(r["reverse_distinct_order_hash"])
            for c in r["cases"]:
                raw=(root/c["source"]).read_bytes()
                self.assertEqual(p.sha(raw),c["source_sha256"])
                frames=[(f["time_ms"],raw[i*p.FRAME_BYTES:(i+1)*p.FRAME_BYTES])
                        for i,f in enumerate(c["frames"])]
                self.assertEqual(p.frame_hashes(frames)[1],c["sequence_sha256"])
                self.assertEqual(p.sha((root/c["contact_sheet"]["path"]).read_bytes()),
                                 c["contact_sheet"]["sha256"])


class AVTests(unittest.TestCase):
    def test_inclusive_tolerance_and_signed_offset(self):
        frames=e.flashes((400,1000))
        def pcm(offset):
            return e.pcm_fixture(tuple((t+offset,t+offset+100,3000,440) for t in (400,1000)))
        self.assertEqual(p.av_relation(frames,pcm(50))["offsets_ms"],[50,50])
        self.assertEqual(p.av_relation(frames,pcm(50))["label"],"aligned")
        self.assertEqual(p.av_relation(frames,pcm(-120))["offsets_ms"],[-120,-120])
        self.assertEqual(p.av_relation(frames,pcm(60))["label"],"out_of_sync")

    def test_missing_and_silent_are_not_equivalent(self):
        frames=e.flashes((400,1000))
        self.assertEqual(p.av_relation(frames,None)["label"],"no_audio_track")
        self.assertEqual(p.av_relation(frames,e.pcm_fixture(()))["label"],"event_count_mismatch")
        self.assertEqual(p.av_relation(e.flashes(()),e.pcm_fixture(()))["label"],"no_joint_event")

    def test_clock_duration_and_missing_frame(self):
        with self.assertRaisesRegex(ValueError,"AV_CLOCK_DURATION_MISMATCH"):
            p.av_relation(e.flashes((400,)),b"xx")
        self.assertEqual(p.av_relation(e.flashes((400,),400),e.pcm_fixture(()))["label"],
                         "incomplete_visual_clock")

    def test_all_predeclared_cases_and_no_causal_authority(self):
        with tempfile.TemporaryDirectory() as td:
            r=e.run("av",Path(td))
            self.assertEqual(r["correct"],r["total"])
            self.assertEqual(r["total"],14)
            for field in ("causal_authority_verified","minecraft_gameplay_verified",
                          "model_promoted","stock_client_verified","human_accepted"):
                self.assertIs(r[field],False)
            for c in r["cases"]:
                if c["audio_source"]["present"]:
                    self.assertEqual(p.sha((Path(td)/c["audio_source"]["source"]).read_bytes()),
                                     c["audio_source"]["wav_sha256"])


if __name__=="__main__":
    unittest.main()
