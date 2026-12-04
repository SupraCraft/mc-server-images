#!/usr/bin/env python3
"""Actual v2/v3 pixel evidence, not automated visual acceptance."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw

from h108_paired_camera_gate import paired
from h108_real_renderer_paired_qa import read_image, sha256

FRAMES={
 "02b_fixed_threshold":([0.5,69.938,14],[0,72.5,5]),
 "08_workbay_east":([0,70,-1],[6,71.2,-2]),
 "09_workbay_west":([0,70,2],[-6,71.2,-3]),
 "10_workbay_aisle":([0,70,-4],[0,71.5,5]),
}


def analyze(a,b,out):
    a,b,out=map(Path,(a,b,out))
    ar=json.loads((a/"visual-receipt.json").read_text())
    br=json.loads((b/"visual-receipt.json").read_text())
    paired(ar,br)
    expected_checks={"workstations","wayfinding","lighting","aisle_y69","aisle_y70","aisle_y71","preserved_gates"}
    for record,label,cell in ((ar,"v2","000"),(br,"v3","111")):
        if record.get("candidate_variant")!=label or record.get("workbay_doe_cell")!=cell or record.get("workbay_floor_y")!=69:
            raise ValueError("wrong treatment identity")
        if record.get("official_server_verified") is not True or record.get("status_protocol")!=777:
            raise ValueError("missing official runtime")
        if set(record.get("workbay_native_checks",[]))!=expected_checks:
            raise ValueError("missing native workbay checks")
    if ar.get("renderer")!=br.get("renderer"):
        raise ValueError("renderer changed across treatments")
    results=[]
    sheet=Image.new("RGB",(1280,360*len(FRAMES)))
    draw=ImageDraw.Draw(sheet)
    for i,(name,(pos,target)) in enumerate(FRAMES.items()):
        for record in (ar,br):
            matches=[v for v in record["views"] if v["name"]==name]
            if len(matches)!=1 or matches[0].get("camera_position")!=pos or matches[0].get("camera_target")!=target or matches[0].get("camera_authority")!="presentation_only":
                raise ValueError("fixed view missing or mismatched: "+name)
        ia,ha=read_image(a,name); ib,hb=read_image(b,name)
        sheet.paste(ia,(0,i*360));sheet.paste(ib,(640,i*360))
        draw.text((8,i*360+8),"v2 "+name,fill="yellow")
        draw.text((648,i*360+8),"v3 "+name,fill="yellow")
        diff=ImageChops.difference(ia,ib)
        results.append({"name":name,"v2_sha256":ha,"v3_sha256":hb,"matched_pose":True,
                        "fraction_rgb_delta_gt12":round(sum(max(v)>12 for v in diff.getdata())/(640*360),5)})
    out.mkdir(parents=True,exist_ok=True)
    file=out/"workbay-v2-v3-contact.jpg";sheet.save(file,quality=90)
    preview=sheet.resize((640,720),Image.Resampling.LANCZOS)
    preview_path=out/"workbay-review-preview.jpg";preview.save(preview_path,quality=80,optimize=True)
    data={"schema":"h115-real-flush-workbay-visual-pair/v1","status":"ACTUAL_PIXELS_REVIEW_REQUIRED",
          "frames":results,"renderer":ar["renderer"],"grounded_threshold_witnesses":True,
          "source_native_checks":True,"visual_accepted":False,"human_accepted":False,
          "contact_sha256":sha256(file),"review_preview_sha256":sha256(preview_path)}
    (out/"comparison.json").write_text(json.dumps(data,indent=2,sort_keys=True)+"\n")
    print(json.dumps(data,sort_keys=True))
    # Compact original-render review preview, retained separately as full-quality
    # source artifacts. Chunked stdout enables independent pixel readback.
    encoded=base64.b64encode(preview_path.read_bytes()).decode()
    for i in range(0,len(encoded),1000):
        print(f"H115_PREVIEW {i//1000:04d} {encoded[i:i+1000]}")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",required=True)
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    analyze(args.baseline,args.candidate,args.out)


if __name__=="__main__":
    main()
