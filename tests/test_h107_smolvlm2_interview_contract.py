"""Frozen original image interview identity, negative controls and admission flags."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

path=Path(__file__).resolve().parents[1]/"tools/h107_smolvlm2_real_redroof_interview.py"
spec=importlib.util.spec_from_file_location("h107vlm",path)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class FirstImageCriticInterviewContracts(unittest.TestCase):
    def test_exact_frozen_source_and_candidate_pins(self):
        self.assertEqual(m.SOURCE_COMMIT,"8469532176e7e83cef30ca80919c51d53651b9f5")
        self.assertEqual(m.MODEL_REVISION,"4d176c0088bd75e5e9291c3c3569f3d8ebbf836b")
        self.assertEqual(m.MODEL_LICENSE,"apache-2.0")
        self.assertEqual(len(m.TASKS),3)

    def test_true_original_image_blobs_are_not_guesses(self):
        self.assertEqual(m.TASKS[0][2],"dbeeaac353254650c079de24acdf2d830943ade8")
        self.assertEqual(m.TASKS[1][2],"bda5b6296207e8bfae2b8eabdef0e2e34a8ae1f6")

    def test_prompt_plan_hash_is_stable(self):
        self.assertEqual(m.prompt_digest(),m.prompt_digest())
        self.assertEqual(len(m.prompt_digest()),64)

    def test_no_model_output_may_claim_game_hil(self):
        result=m.serialize_observation(m.TASKS[0],"fence visible; gate unclear",1.3)
        self.assertFalse(result["pixel_model_verified"])
        self.assertFalse(result["correction_proposal_admitted"])
        self.assertEqual(result["status"],"ADVISORY_NOT_GROUNDED_GAMEPLAY_FACT")

    def test_negative_yes_is_flagged_not_hidden(self):
        result=m.serialize_observation(m.TASKS[2],"YES",1.0)
        self.assertTrue(result["clearly_false_positive"])
        self.assertTrue(result["negative_result_requires_human_review"])

    def test_negative_no_is_not_false_positive(self):
        result=m.serialize_observation(m.TASKS[2],"NO",1.0)
        self.assertFalse(result["clearly_false_positive"])

    def test_empty_response_is_first_red(self):
        with self.assertRaisesRegex(ValueError,"MODEL_RESPONSE_MISSING_OR_UNBOUNDED"):
            m.serialize_observation(m.TASKS[0],"",1.0)

    def test_tampered_source_media_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            media=Path(d)/"frame.jpg"
            media.write_bytes(b"synthetic-image-sentinel"*100)
            with self.assertRaisesRegex(ValueError,"ORIGINAL_GAME_IMAGE_GIT_BLOB_MISMATCH"):
                m.verify_image(media,"0"*40)

    def test_no_private_or_lantern_media_in_task_plan(self):
        for task,path,blob,prompt in m.TASKS:
            self.assertTrue(path in ("03_three_quarter.jpg","04b_hay_storage.jpg"))
            self.assertNotIn("Lantern",prompt)
            self.assertNotIn("password",prompt)
            self.assertTrue(len(blob)==40)


if __name__=="__main__":
    unittest.main()
