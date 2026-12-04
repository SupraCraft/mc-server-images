#!/usr/bin/env python3
"""Compare two actual independently rendered Java26.3 Redroof captures.

Strict camera-pose/target/source geometry and real threshold checks first;
then only quantify pixels, never automatically approve design or gameplay.
"""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image,ImageChops,ImageDraw

from h108_paired_camera_gate import paired

SCHEMA="supracraft-h108-original-real-render-pixel-contrast/v1"
VIEWS=("01_approach","02_after_walk","02b_fixed_threshold",
       "03_three_quarter","04_interior","04b_hay_storage",
       "05_landmark_distance","06_terrain_probe")


def sha256(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as file:
        for chunk in iter(lambda:file.read(65536),b""):
            h.update(chunk)
    return h.hexdigest()


def read_image(root,name):
    f=Path(root)/(name+".jpg")
    if f.is_symlink() or not f.is_file() or not 5000<=f.stat().st_size<=2_000_000:
        raise ValueError("VIEW_MISSING_OR_UNSAFE:"+name)
    with Image.open(f) as im:
        if im.format!="JPEG" or im.size!=(640,360):
            raise ValueError("RENDER_FORMAT_OR_SIZE_DRIFT:"+name)
        im.load()
        return im.convert("RGB"),sha256(f)


def analyze(baseline,candidate,out_dir):
    a=Path(baseline);b=Path(candidate)
    ar=json.loads((a/"visual-receipt.json").read_text())
    br=json.loads((b/"visual-receipt.json").read_text())
    contract=paired(ar,br)
    if ar.get("candidate_variant")!="v1" or br.get("candidate_variant")!="v2":
        raise ValueError("REAL_RENDER_TREATMENT_LABELS_MISSING")
    if ar.get("official_server_verified") is not True or br.get("official_server_verified") is not True:
        raise ValueError("NO_OFFICIAL_SERVER_PROOF")
    if ar.get("status_protocol")!=777 or br.get("status_protocol")!=777:
        raise ValueError("WRONG_SERVER_PROTOCOL")
    am={v["name"]:v for v in ar.get("views",[])}
    bm={v["name"]:v for v in br.get("views",[])}
    if not set(VIEWS).issubset(am) or not set(VIEWS).issubset(bm):
        raise ValueError("REQUIRED_CAMERA_SET_MISSING")
    results=[]
    sheet=Image.new("RGB",(640*2,360*len(VIEWS)),(22,22,22))
    draw=ImageDraw.Draw(sheet)
    for i,name in enumerate(VIEWS):
        av,bv=am[name],bm[name]
        img_a,hash_a=read_image(a,name)
        img_b,hash_b=read_image(b,name)
        sheet.paste(img_a,(0,i*360));sheet.paste(img_b,(640,i*360))
        draw.text((8,i*360+8),"v1 "+name,fill="yellow")
        draw.text((648,i*360+8),"v2 "+name,fill="yellow")
        # Screenshots from the grounded bot legitimately have different end
        # positions; do not score them as same-camera aesthetic improvement.
        pose_matched=(
          av.get("camera_position")==bv.get("camera_position") and
          av.get("camera_target")==bv.get("camera_target") and
          av.get("camera_authority")==bv.get("camera_authority")
        )
        if name=="02_after_walk":
            review_status="GROUNDED_PLAYER_ENDPOINT_NO_MATCHED_CAMERA_SCORE"
        elif not pose_matched:
            review_status="REVIEW_POSE_MISMATCH_NO_VISUAL_SCORE"
        else:
            review_status="POSE_MATCHED_PIXEL_DELTA_REQUIRES_HUMAN_REVIEW"
        px=ImageChops.difference(img_a,img_b)
        fraction=sum(max(pixel)>12 for pixel in px.getdata())/(640*360)
        results.append({
            "frame":name,"source_baseline_sha256":hash_a,"source_v2_sha256":hash_b,
            "camera_pose_matched":pose_matched,
            "pixel_fraction_rgb_delta_gt12":round(fraction,5),
            "status":review_status,"design_improvement_proven":False,
        })
    output=Path(out_dir)
    output.mkdir(parents=True,exist_ok=True)
    sheet_path=output/"redroof-v1-v2-matched-camera-review.jpg"
    sheet.save(sheet_path,quality=88,optimize=True)
    return {
        "schema":SCHEMA,"status":"ACTUAL_V1_V2_RENDERED_SOURCE_PIXELS_REVIEW_REQUIRED",
        "source_compare":contract,
        "official_server_sources_verified":True,
        "same_engine_different_disposable_worlds":True,
        "shot_count":len(results),
        "frames":results,
        "contact_sheet_sha256":sha256(sheet_path),
        "contact_sheet_name":sheet_path.name,
        "corrections_proven_visually":False,
        "human_hil_acceptance":False,
        "stock_client_verified":False,
        "private_lantern_accepted":False,
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",required=True)
    p.add_argument("--candidate",required=True)
    p.add_argument("--out-dir",required=True)
    opts=p.parse_args()
    output=Path(opts.out_dir)
    try:
        result=analyze(opts.baseline,opts.candidate,output)
    except (OSError,ValueError,TypeError) as exc:
        result={"schema":SCHEMA,"status":"VISUAL_COMPARISON_RED","reason":str(exc)[:600],
                "human_hil_acceptance":False,"stock_client_verified":False}
        output.mkdir(parents=True,exist_ok=True)
        (output/"comparison.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
        raise
    (output/"comparison.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
