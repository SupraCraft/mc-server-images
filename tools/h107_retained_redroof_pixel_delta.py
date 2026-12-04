#!/usr/bin/env python3
"""Real retained Minecraft 26.3 pixel QA: historical vs branch candidate.

Pillow is a pinned parsing dependency. This does not recognize structures,
prove playability or make an aesthetic PASS; flags need review by a human.
"""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import statistics
import sys

from PIL import Image, ImageChops, ImageStat

SCHEMA="supracraft.h107-retained-image-delta/v1"
BASE_COMMIT="33cec1ac88ab573c260a30d3cdfe50658e436448"
CANDIDATE_BASE="8469532176e7e83cef30ca80919c51d53651b9f5"
REL=Path("probes/named-place-visual/26.3-smoke")
# These are Git *blob* SHAs; actual bytes are verified before any decoding.
FRAMES=(
 ("01_approach.jpg","98c5c7eaf44c760d44dd13cda1f5ba178ba8685c","98c5c7eaf44c760d44dd13cda1f5ba178ba8685c","approach"),
 ("02_after_walk.jpg","06175dc1438a062ebaa2e4316125bb5449da44bc","5e023c5b6a59ec1350b2b63ac2090a3be7e541ec","threshold_after_walk"),
 ("03_three_quarter.jpg","dbeeaac353254650c079de24acdf2d830943ade8","dbeeaac353254650c079de24acdf2d830943ade8","three_quarter"),
 ("04_interior.jpg","dd117b118f8622ce0762d1c4285959ffb2cbd60d","dd117b118f8622ce0762d1c4285959ffb2cbd60d","interior"),
 ("04b_hay_storage.jpg","bda5b6296207e8bfae2b8eabdef0e2e34a8ae1f6","bda5b6296207e8bfae2b8eabdef0e2e34a8ae1f6","recognition_cue"),
 ("05_landmark_distance.jpg","48dee9ac8a91422ca2f4ccef1e891990c903369e","8e048d4dd2265b9324c77876db04754c4407bae9","landmark_distance"),
 ("06_terrain_probe.jpg","2c8e529168f9d52e573b928479a6c5a6fb6c038c","0b478ad16b9c6511a83da9f7f1e4a1c030485f83","terrain_context"),
)
EXPECTED_DIM=(640,360)
BASE_VISUAL_RECEIPT_BLOB="f1c9815e8f23c417f846142ce98503a629fa1327"
CAND_VISUAL_RECEIPT_BLOB="b8d6cdf085c18ed181454c78cb54ab8cd63c03e0"
VISUAL_RECEIPT_REL=REL/"visual-receipt.json"

# Second, independent comparison; never overwrite the historical H107 cohort.
CORRECTION_COMMIT="8e3f3018e906e322ecec39d766773875034c511e"
CORRECTION_RECEIPT_BLOB="81b7b1516263d54bfbc7728e9d09336998516932"
CORRECTION_FRAMES=(
 ("01_approach.jpg","98c5c7eaf44c760d44dd13cda1f5ba178ba8685c","ccd3a1d595e5052bf0023b170f24db3c9f72b874","approach"),
 ("02_after_walk.jpg","5e023c5b6a59ec1350b2b63ac2090a3be7e541ec","de09134509536f246619da27a2776458be7eeb6d","threshold_after_walk"),
 ("03_three_quarter.jpg","dbeeaac353254650c079de24acdf2d830943ade8","12795204749b1f87e276856a9229515ac0320c27","three_quarter"),
 ("04_interior.jpg","dd117b118f8622ce0762d1c4285959ffb2cbd60d","41100b8d6f06f8320b7296822f86b6aafee0d195","interior"),
 ("04b_hay_storage.jpg","bda5b6296207e8bfae2b8eabdef0e2e34a8ae1f6","7a4644226452629d4b64cf6b67aec8dc5aa78d57","recognition_cue"),
 ("05_landmark_distance.jpg","8e048d4dd2265b9324c77876db04754c4407bae9","9442ce97136535843d994c7f75d3555ca7f340c6","landmark_distance"),
 ("06_terrain_probe.jpg","0b478ad16b9c6511a83da9f7f1e4a1c030485f83","72180e16f9c5b0252943996849bb2d745b8240bf","terrain_context"),
)


def camera_views(root,expected_blob):
    source=Path(root)/VISUAL_RECEIPT_REL
    if source.is_symlink() or not source.is_file() or source.stat().st_size>100_000:
        raise ValueError("CAMERA_RECEIPT_MISSING_OR_UNSAFE")
    data=source.read_bytes()
    if blob_sha1(data)!=expected_blob:
        raise ValueError("CAMERA_RECEIPT_PROVENANCE_MISMATCH")
    receipt=json.loads(data)
    if receipt.get("schema")!="supracraft.named-place-visual-smoke/v0.5":
        raise ValueError("CAMERA_RECEIPT_SCHEMA_MISMATCH")
    views=receipt.get("views")
    if not isinstance(views,list) or len(views)<7:
        raise ValueError("CAMERA_VIEW_SET_MISSING")
    found={}
    for v in views:
        if not isinstance(v,dict) or not isinstance(v.get("name"),str):
            raise ValueError("CAMERA_VIEW_ID_INVALID")
        pos=v.get("camera_position")
        if not isinstance(pos,list) or len(pos)!=3 or any(
            type(n) not in (int,float) or not math.isfinite(n) for n in pos
        ):
            raise ValueError("CAMERA_POSITION_NOT_FINITE")
        if v["name"] in found:
            raise ValueError("DUPLICATE_CAMERA_VIEW")
        found[v["name"]]=pos
    return found



def blob_sha1(data):
    h=hashlib.sha1()
    h.update(b"blob "+str(len(data)).encode()+b"\x00"+data)
    return h.hexdigest()


def read_verified(root,filename,expected):
    p=Path(root)/REL/filename
    if p.is_symlink() or not p.is_file():
        raise ValueError("MISSING_OR_SYMLINK_IMAGE:"+filename)
    if not 100 <= p.stat().st_size <= 2_000_000:
        raise ValueError("UNSAFE_IMAGE_BYTE_COUNT:"+filename)
    content=p.read_bytes()
    if not 100 <= len(content) <= 2_000_000:
        raise ValueError("UNSAFE_IMAGE_BYTE_COUNT:"+filename)
    if blob_sha1(content)!=expected:
        raise ValueError("IMAGE_GIT_BLOB_MISMATCH:"+filename)
    try:
        # Decode the exact verified bytes, never reopen a replaceable filename.
        with Image.open(io.BytesIO(content)) as im:
            if im.format!="JPEG":
                raise ValueError("IMAGE_CODEC_NOT_JPEG:"+filename)
            if im.size!=EXPECTED_DIM:
                raise ValueError("FRAME_DIMENSIONS_DIFFER:"+filename)
            im.load()
            rgb=im.convert("RGB")
    except (OSError,SyntaxError) as exc:
        raise ValueError("UNDECODABLE_IMAGE:"+filename) from exc
    return rgb


def dhash(img):
    pixels=list(img.convert("L").resize((9,8),Image.Resampling.BILINEAR).getdata())
    return sum((1 << (row*8+col)) if pixels[row*9+col]>pixels[row*9+col+1]
               else 0 for row in range(8) for col in range(8))


def metrics(img):
    lum=img.convert("L")
    vals=list(lum.getdata())
    stat=ImageStat.Stat(lum)
    black=sum(v<=12 for v in vals)/len(vals)
    white=sum(v>=244 for v in vals)/len(vals)
    # This is image-detail presence, not a proof of useful architecture.
    small=list(lum.resize((64,36),Image.Resampling.BILINEAR).getdata())
    edge=(sum(abs(small[y*64+x]-small[y*64+x+1]) for y in range(36) for x in range(63))+
          sum(abs(small[y*64+x]-small[(y+1)*64+x]) for y in range(35) for x in range(64)))/(36*63+35*64)
    return {"luma_mean":round(stat.mean[0],3),"luma_stddev":round(stat.stddev[0],3),
            "near_black_fraction":round(black,5),"near_white_fraction":round(white,5),
            "mean_neighbor_edge_delta":round(edge,3),
            "dhash_hex":f"{dhash(img):016x}"}


def difference(a,b):
    if a.size!=b.size:
        raise ValueError("CANDIDATE_CAMERA_DIMENSION_DRIFT")
    # Count pixels with meaningful RGB difference, rather than JPEG byte noise.
    diff=ImageChops.difference(a,b)
    changed=sum(max(rgb)>12 for rgb in diff.getdata())
    return round(changed/(a.size[0]*a.size[1]),5)


def audit(baseline,candidate,*,correction=False):
    if not Path(baseline).is_dir() or not Path(candidate).is_dir():
        raise ValueError("SOURCE_TREES_REQUIRED")
    base_commit=CANDIDATE_BASE if correction else BASE_COMMIT
    candidate_commit=CORRECTION_COMMIT if correction else CANDIDATE_BASE
    base_blob=CAND_VISUAL_RECEIPT_BLOB if correction else BASE_VISUAL_RECEIPT_BLOB
    candidate_blob=CORRECTION_RECEIPT_BLOB if correction else CAND_VISUAL_RECEIPT_BLOB
    base_camera=camera_views(baseline,base_blob)
    new_camera=camera_views(candidate,candidate_blob)
    cases=[]
    hashes=[]
    for name,old,new,role in (CORRECTION_FRAMES if correction else FRAMES):
        before=read_verified(baseline,name,old)
        after=read_verified(candidate,name,new)
        b=metrics(before)
        a=metrics(after)
        delta=difference(before,after)
        view_id=name.rsplit(".",1)[0]
        if view_id not in base_camera or view_id not in new_camera:
            raise ValueError("CANDIDATE_CAMERA_VIEW_NOT_IN_RECEIPT")
        camera_distance=math.dist(base_camera[view_id],new_camera[view_id])
        camera_matched=camera_distance<=0.00001
        caveats=[]
        if a["near_black_fraction"]>0.35:
            caveats.append("SEVERE_DARK_PIXEL_COVERAGE_REVIEW")
        if a["near_white_fraction"]>0.35:
            caveats.append("SEVERE_BRIGHT_PIXEL_COVERAGE_REVIEW")
        if a["luma_stddev"]<14:
            caveats.append("LOW_CONTRAST_REVIEW")
        if a["mean_neighbor_edge_delta"]<1.6:
            caveats.append("LOW_DETAIL_REVIEW")
        cases.append({
            "frame":name,"role":role,
            "old_git_blob":old,"candidate_git_blob":new,
            "same_media_bytes":old==new,"pixel_delta_fraction":delta,
            # Legacy camera_matched denotes position only. Never equate it
            # with a matched optical pose: these receipts omit yaw/pitch/FOV.
            "camera_matched":camera_matched,
            "camera_match_scope":"POSITION_ONLY",
            "full_camera_pose_verified":False,
            "camera_displacement_blocks":round(camera_distance,5),
            "camera_change_confounds_pixel_improvement":(not camera_matched),
            "comparison_limit":("POSITION_CHANGED" if not camera_matched else
                                "POSITION_MATCH_ONLY_FULL_POSE_UNVERIFIED"),
            "baseline":b,"candidate":a,
            "caveats":caveats,
            "status":("CAMERA_MOVED_NO_VALID_BEFORE_AFTER_DESIGN_COMPARISON" if not camera_matched else
                      "VISUAL_REVIEW_REQUIRED" if (old!=new or caveats) else
                      "UNCHANGED_PRIOR_REVIEW_CARRIES"),
        })
        hashes.append((name,dhash(after)))
    dupes=[]
    for i in range(len(hashes)):
        for j in range(i+1,len(hashes)):
            distance=(hashes[i][1]^hashes[j][1]).bit_count()
            if distance<=3:
                dupes.append({"left":hashes[i][0],"right":hashes[j][0],
                              "hamming":distance,
                              "note":"similar global structure; manual camera-coverage check"})
    return {
        "schema":SCHEMA,"status":"SOURCE_PINNED_PIXEL_QA_REVIEW_REQUIRED",
        "source_baseline_commit":base_commit,
        "candidate_source_commit":candidate_commit,
        "comparison":"H106_CORRECTION" if correction else "H107_HISTORICAL",
        "cases":cases,
        "unchanged_blob_count":sum(c["same_media_bytes"] for c in cases),
        "changed_blob_count":sum(not c["same_media_bytes"] for c in cases),
        "similar_view_pairs":dupes,
        "baseline_camera_receipt_blob":base_blob,
        "candidate_camera_receipt_blob":candidate_blob,
        "unmatched_camera_count":sum(not c["camera_matched"] for c in cases),
        "full_camera_pose_verified_count":0,
        "camera_match_scope":"POSITION_ONLY_LEGACY_RECEIPTS",
        "camera_rotation_fov_lighting_equivalence_verified":False,
        "source_files_authenticated_by_git_blob":True,
        "raw_images_decoded":True,
        "design_changes_verified_as_improvement":False,
        "qualified_visual_critic":False,
        "stock_client_verified":False,
        "lantern_story_visual_accepted":False,
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",required=True)
    p.add_argument("--candidate",required=True)
    p.add_argument("--out",required=True)
    p.add_argument("--comparison",choices=("historical","h106-correction"),default="historical")
    a=p.parse_args()
    try:
        result=audit(a.baseline,a.candidate,correction=a.comparison=="h106-correction")
    except (ValueError,OSError) as exc:
        result={"schema":SCHEMA,"status":"SOURCE_OR_MEDIA_RED","reason":str(exc)[:500],
                "stock_client_verified":False,"lantern_story_visual_accepted":False}
        Path(a.out).parent.mkdir(parents=True,exist_ok=True)
        Path(a.out).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
        raise
    Path(a.out).parent.mkdir(parents=True,exist_ok=True)
    Path(a.out).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
