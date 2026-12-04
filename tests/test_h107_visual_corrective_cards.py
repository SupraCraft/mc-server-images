"""H107 independent corrective-feedback admission falsifiers."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
MFILE=ROOT/"tools/h107_admit_visual_corrections.py"
spec=importlib.util.spec_from_file_location("h107admit",MFILE)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
LEDGER=ROOT/"spec/h107-redroof-visual-corrective-actions.json"


class CriticismSourceContracts(unittest.TestCase):
    def setUp(self):
        self.ledger=json.loads(LEDGER.read_text(encoding="utf-8"))

    def assertRefused(self,expr):
        with self.assertRaisesRegex(ValueError,expr):
            m.validate(self.ledger)

    def test_exact_five_source_linked_correction_cards(self):
        report=m.validate(self.ledger)
        self.assertEqual(report["corrective_action_count"],5)
        self.assertEqual(report["source_image_count"],6)
        self.assertFalse(report["stock_client_verified"])
        self.assertFalse(report["visual_design_revised"])
        self.assertFalse(report["actual_source_image_blobs_verified"])
        self.assertEqual({x["status"] for x in report["cards"]},
                         {"REVISE_AWAITING_NEW_AUTHORIZED_REALIZATION"})

    def test_forged_source_issue_rejected(self):
        self.ledger["authority"]["source_issue"]="https://example.invalid"
        self.assertRefused("CITATION_AND_SOURCE_IDENTITY_MISMATCH")

    def test_wrong_original_source_commit_rejected(self):
        self.ledger["authority"]["source_commit"]="0"*40
        self.assertRefused("CITATION_AND_SOURCE_IDENTITY_MISMATCH")

    def test_source_pretending_human_acceptance_rejected(self):
        self.ledger["authority"]["stock_client_hil_accepted"]=True
        self.assertRefused("UNAUTHORIZED_ACCEPTANCE")

    def test_claiming_changes_applied_rejected(self):
        self.ledger["authority"]["design_change_applied"]=True
        self.assertRefused("UNAUTHORIZED_ACCEPTANCE")

    def test_duplicate_action_is_refused(self):
        self.ledger["actions"][1]["id"]=self.ledger["actions"][0]["id"]
        self.assertRefused("DUPLICATE_OR_UNKNOWN_ACTION")

    def test_fabricated_image_blob_rejected(self):
        self.ledger["actions"][0]["evidence"][0]["git_blob"]="f"*40
        self.assertRefused("SOURCE_BLOB_NOT_EXACT")

    def test_missing_gameplay_oracle_rejected(self):
        self.ledger["actions"][0]["geometry_proof"]="Only texture brightness measurements are allowed here"
        self.assertRefused("GAMEPLAY_ORACLE_NOT_SPECIFIED")

    def test_pure_viewer_approval_not_human_signoff(self):
        self.ledger["actions"][0]["human_signoff_required"]=False
        self.assertRefused("HUMAN_REVIEW_NOT_REQUIRED")

    def test_missing_observed_correction_rejected(self):
        self.ledger["actions"][2]["corrective_change"]="better"
        self.assertRefused("EXECUTABLE_ACTION_FIELD_MISSING")

    def test_missing_source_data_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"SOURCE_IMAGE_UNAVAILABLE"):
                m.validate(self.ledger,d)

    def test_git_blob_integrity_is_byte_sensitive(self):
        self.assertNotEqual(m.source_blob(b"JPEG original"),m.source_blob(b"JPEG copy"))


class FrozenRealVisualActionEvidenceTests(unittest.TestCase):
    def test_actual_h106_camera_sources_five_cards_immutable(self):
        raw=(Path(__file__).resolve().parents[1]/"evidence/h107/redroof-first-source-linked-correction-cards.json").read_bytes()
        blob=b"blob "+str(len(raw)).encode()+b"\x00"+raw
        self.assertEqual(hashlib.sha1(blob).hexdigest(),"491d6a70b651165ad90c39ab7b93bbfa4154fe40")
        r=json.loads(raw)
        self.assertEqual(r["status"],"FIVE_EVIDENCE_LINKED_REVISE_CARDS_NO_PROMOTION")
        self.assertTrue(r["actual_source_image_blobs_verified"])
        self.assertEqual(r["corrective_action_count"],5)
        self.assertEqual(r["source_image_count"],6)
        self.assertEqual(len(r["cards"]),5)
        self.assertTrue(all(c["human_signoff_required"] for c in r["cards"]))
        self.assertTrue(all(c["source_observation_is_not_geometry_proof"] for c in r["cards"]))
        self.assertFalse(r["visual_design_revised"])
        self.assertFalse(r["stock_client_verified"])
        self.assertFalse(r["private_lantern_story_accepted"])


if __name__=="__main__":
    unittest.main()
