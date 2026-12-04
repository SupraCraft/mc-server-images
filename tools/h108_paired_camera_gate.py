#!/usr/bin/env python3
"""Source-neutral paired rendered-camera test with gameplay authority separated."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

SCHEMA="supracraft-h108-matched-camera-review/v1"
FRAME="02b_fixed_threshold"


def bounded_point(v):
    return isinstance(v,list) and len(v)==3 and all(
        type(n) in (float,int) and math.isfinite(n) and abs(n)<30_000_000 for n in v
    )


def read_control(obj):
    if not isinstance(obj,dict) or obj.get("schema")!="supracraft.named-place-visual-smoke/v0.5":
        raise ValueError("VISUAL_RECEIPT_SCHEMA_REFUSED")
    cam=obj.get("fixed_review_camera")
    if not isinstance(cam,dict) or cam.get("frame")!=FRAME:
        raise ValueError("SOURCE_AUTHORED_FIXED_VIEW_MISSING")
    if cam.get("source")!="authored_route_after_walk_position":
        raise ValueError("UNAUTHORIZED_CAMERA_SOURCE")
    if cam.get("presentation_only") is not True or cam.get("gameplay_authority") is not False:
        raise ValueError("PRESENTATION_CLAIM_FORGED")
    if cam.get("design_improvement_self_attested") is not False:
        raise ValueError("DESIGN_SELF_PROMOTION")
    if cam.get("new_control_without_historical_matched_source") is not True:
        raise ValueError("HISTORICAL_VIEW_FALSE_MATCH")
    if not bounded_point(cam.get("camera_position")) or not bounded_point(cam.get("camera_target")):
        raise ValueError("CAMERA_POSE_UNBOUNDED")
    matches=[v for v in obj.get("views",[]) if isinstance(v,dict) and v.get("name")==FRAME]
    if len(matches)!=1:
        raise ValueError("ACTUAL_FIXED_CAMERA_FRAME_MISSING_OR_DUPLICATED")
    v=matches[0]
    if not bounded_point(v.get("camera_position")) or v["camera_position"]!=cam["camera_position"]:
        raise ValueError("RENDERED_CAMERA_POSE_DIFFERS_FROM_AUTHORED")
    if v.get("camera_target")!=cam["camera_target"] or v.get("camera_authority")!="presentation_only":
        raise ValueError("RENDERED_CAMERA_AUTHORITY_OR_TARGET_MISMATCH")
    if obj.get("threshold",{}).get("authority")!="grounded_threshold_evidence":
        raise ValueError("REAL_THRESHOLD_WALK_REQUIRED_SEPARATELY")
    if obj["threshold"].get("passed") is not True or obj["threshold"].get("server_position_witness") is not True:
        raise ValueError("THRESHOLD_GAMEPLAY_NOT_VERIFIED")
    return cam


def paired(a,b):
    ca,cb=read_control(a),read_control(b)
    if a.get("minecraft",{}).get("version")!="26.3" or b.get("minecraft",{}).get("version")!="26.3":
        raise ValueError("SERVER_CLIENT_VERSION_DRIFT")
    if ca["camera_position"]!=cb["camera_position"] or ca["camera_target"]!=cb["camera_target"]:
        raise ValueError("UNMATCHED_CAMERA_NO_VISUAL_IMPROVEMENT_SCORE")
    return {
        "schema":SCHEMA,"status":"POSE_MATCHED_CANDIDATE_COMPARISON_REVIEW_REQUIRED",
        "camera_position":ca["camera_position"],"camera_target":ca["camera_target"],
        "same_authored_pose":True,"separate_grounded_threshold_gameplay_witnesses":True,
        "pixel_quality_improvement_verified":False,
        "human_visual_accepted":False,"stock_vanilla_client_verified":False,
        "private_lantern_accepted":False,
    }


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",required=True)
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    try:
        bb=Path(args.baseline).read_bytes()
        cb=Path(args.candidate).read_bytes()
        data=paired(json.loads(bb),json.loads(cb))
        data["baseline_receipt_sha256"]=hashlib.sha256(bb).hexdigest()
        data["candidate_receipt_sha256"]=hashlib.sha256(cb).hexdigest()
    except (ValueError,TypeError,OSError) as exc:
        print(json.dumps({"status":"REFUSED","reason":str(exc)}))
        return 1
    s=json.dumps(data,indent=2,sort_keys=True)+"\n"
    Path(args.out).write_text(s,encoding="utf-8")
    print(s,end="")
    return 0


if __name__=="__main__":
    sys.exit(main())
