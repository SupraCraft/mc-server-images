#!/usr/bin/env python3
"""Fail-closed source-anchored visual criticism -> executable correction cards.

An image/word description is advisory; no acceptance or game-state is inferred.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

SCHEMA="supracraft-h107-visual-correction-ledger/v1"
SOURCE_COMMIT="33cec1ac88ab573c260a30d3cdfe50658e436448"
SOURCE_ISSUE="https://github.com/SupraCraft/mc-server-images/issues/36#issuecomment-7400524458"
REL=Path("probes/named-place-visual/26.3-smoke")
IMAGES={
 "01_approach.jpg":"98c5c7eaf44c760d44dd13cda1f5ba178ba8685c",
 "02_after_walk.jpg":"06175dc1438a062ebaa2e4316125bb5449da44bc",
 "03_three_quarter.jpg":"dbeeaac353254650c079de24acdf2d830943ade8",
 "04_interior.jpg":"dd117b118f8622ce0762d1c4285959ffb2cbd60d",
 "04b_hay_storage.jpg":"bda5b6296207e8bfae2b8eabdef0e2e34a8ae1f6",
 "05_landmark_distance.jpg":"48dee9ac8a91422ca2f4ccef1e891990c903369e",
}
EXPECTED_ACTION_IDS={
 "V05-threshold-physical-readability",
 "V02-pens-usable-geometry",
 "V03-interior-functional-cues",
 "V01-silhouette-architecture",
 "V04-terrain-context-continuity",
}


def source_blob(data):
    h=hashlib.sha1()
    h.update(b"blob "+str(len(data)).encode()+b"\x00"+data)
    return h.hexdigest()


def validate(ledger,source_dir=None):
    if not isinstance(ledger,dict) or ledger.get("schema")!=SCHEMA:
        raise ValueError("LEDGER_SCHEMA_REFUSED")
    meta=ledger.get("authority")
    if not isinstance(meta,dict) or meta.get("source_commit")!=SOURCE_COMMIT or meta.get("source_issue")!=SOURCE_ISSUE:
        raise ValueError("CITATION_AND_SOURCE_IDENTITY_MISMATCH")
    if meta.get("subject_class")!="structure_exemplar" or meta.get("subject")!="redroof_husbandry_hall":
        raise ValueError("SUBJECT_MISCLASSIFIED")
    if any(meta.get(k) is not False for k in (
        "stock_client_hil_accepted","private_lantern_story_accepted","design_change_applied"
    )):
        raise ValueError("UNAUTHORIZED_ACCEPTANCE")
    if ledger.get("status")!="REVISE_PROPOSED_NOT_EXECUTED" or ledger.get("new_realization_required") is not True:
        raise ValueError("HISTORICAL_CHANGE_NOT_PROVED")
    invariants=ledger.get("global_invariants")
    if not isinstance(invariants,list) or len(invariants)<3 or len(set(invariants))!=len(invariants):
        raise ValueError("CORRECTIVE_INVARIANTS_MISSING")
    actions=ledger.get("actions")
    if not isinstance(actions,list) or len(actions)!=5:
        raise ValueError("ACTION_CARD_COUNT_INVALID")
    ids=set()
    all_images=set()
    output=[]
    for item in actions:
        if not isinstance(item,dict) or not isinstance(item.get("id"),str):
            raise ValueError("ACTION_NOT_TYPED")
        action_id=item["id"]
        if action_id in ids or action_id not in EXPECTED_ACTION_IDS:
            raise ValueError("DUPLICATE_OR_UNKNOWN_ACTION")
        ids.add(action_id)
        if item.get("priority") not in ("P1","P2") or item.get("scope") not in ("gameplay-affordance","presentation"):
            raise ValueError("ACTION_PRIORITY_SCOPE_INVALID")
        if item.get("human_signoff_required") is not True:
            raise ValueError("HUMAN_REVIEW_NOT_REQUIRED")
        evidence=item.get("evidence")
        if not isinstance(evidence,list) or not 1<=len(evidence)<=3:
            raise ValueError("SOURCE_VIEWS_REQUIRED")
        source_frames=[]
        for ref in evidence:
            if not isinstance(ref,dict):
                raise ValueError("SOURCE_REF_INVALID")
            name=ref.get("frame")
            if name not in IMAGES or ref.get("git_blob")!=IMAGES[name]:
                raise ValueError("SOURCE_BLOB_NOT_EXACT")
            all_images.add(name)
            source_frames.append(name)
        for field in ("observed","uncertainty","corrective_change","geometry_proof","pixel_proof","acceptance"):
            txt=item.get(field)
            if not isinstance(txt,str) or len(txt.strip())<34:
                raise ValueError("EXECUTABLE_ACTION_FIELD_MISSING:"+field)
        if item["scope"]=="gameplay-affordance" and not re.search(
            r"(walk|player|entity|path|clearance|travers|collision)",item["geometry_proof"],flags=re.I
        ):
            raise ValueError("GAMEPLAY_ORACLE_NOT_SPECIFIED")
        output.append({
            "id":action_id,"priority":item["priority"],"scope":item["scope"],
            "evidence_frames":source_frames,
            "status":"REVISE_AWAITING_NEW_AUTHORIZED_REALIZATION",
            "corrective_change":item["corrective_change"],
            "required_geometry_oracle":item["geometry_proof"],
            "required_matched_pixel_comparison":item["pixel_proof"],
            "human_signoff_required":True,
            "source_observation_is_not_geometry_proof":True,
        })
    if ids!=EXPECTED_ACTION_IDS or all_images!=set(IMAGES):
        raise ValueError("COMPLETE_H106_VISUAL_COVERAGE_REQUIRED")
    source_verified=False
    if source_dir is not None:
        root=Path(source_dir)
        for name,expected in IMAGES.items():
            f=root/REL/name
            if f.is_symlink() or not f.is_file() or not 100<=f.stat().st_size<=2_000_000:
                raise ValueError("SOURCE_IMAGE_UNAVAILABLE:"+name)
            if source_blob(f.read_bytes())!=expected:
                raise ValueError("SOURCE_IMAGE_CHANGED:"+name)
        source_verified=True
    return {
        "schema":"supracraft-h107-visual-action-audit/v1",
        "status":"FIVE_EVIDENCE_LINKED_REVISE_CARDS_NO_PROMOTION",
        "source_commit":SOURCE_COMMIT,
        "review_comment_url":SOURCE_ISSUE,
        "actual_source_image_blobs_verified":source_verified,
        "source_image_count":len(all_images),
        "corrective_action_count":len(output),
        "cards":output,
        "visual_design_revised":False,
        "critic_model_qualified":False,
        "stock_client_verified":False,
        "private_lantern_story_accepted":False,
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--ledger",required=True)
    p.add_argument("--source-dir")
    p.add_argument("--out",required=True)
    args=p.parse_args()
    try:
        raw=Path(args.ledger).read_bytes()
        result=validate(json.loads(raw),args.source_dir)
        result["ledger_sha256"]=hashlib.sha256(raw).hexdigest()
    except (ValueError,TypeError,OSError) as exc:
        print(json.dumps({"status":"REFUSED","reason":str(exc)}))
        return 1
    s=json.dumps(result,indent=2,sort_keys=True)+"\n"
    Path(args.out).parent.mkdir(parents=True,exist_ok=True)
    Path(args.out).write_text(s,encoding="utf-8")
    print(s,end="")
    return 0


if __name__=="__main__":
    sys.exit(main())
