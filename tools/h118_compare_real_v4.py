#!/usr/bin/env python3
"""H118 real Redroof v3-control vs v4 combined pixel source admission.

Same engine, exact common camera pose and target, independent official server
and actual grounded player witness. Descriptive image delta is NOT quality.
"""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image,ImageChops,ImageDraw

from h108_paired_camera_gate import paired
from h108_real_renderer_paired_qa import read_image,sha256
from h115_compare_flush_workbay import FRAMES
from h118_hay_husbandry_doe import treatment_v4

SCHEMA="supracraft-h118-original-matched-v3-v4-real-pixel/v1"


def compare(v3,v4,out):
    old,new,out=map(Path,(v3,v4,out))
    a=json.loads((old/"visual-receipt.json").read_text())
    b=json.loads((new/"visual-receipt.json").read_text())
    authority=paired(a,b)
    if a.get("h118_variant")!="00" or b.get("h118_variant")!="11":
        raise ValueError("H118_DOE_TREATMENT_LABELS_MISSING")
    if a.get("h118_overlay_schema")!="supracraft-h118-render-v4-source-overlay/v1" or b.get("h118_overlay_schema")!=a["h118_overlay_schema"]:
        raise ValueError("H118_WRAPPER_SOURCE_SCHEMA_MISMATCH")
    if not isinstance(a.get("renderer"),dict) or not a["renderer"] or not isinstance(b.get("renderer"),dict) or not b["renderer"]:
        raise ValueError("H118_RENDERER_IDENTITY_MISSING")
    if a.get("renderer")!=b.get("renderer"):
        raise ValueError("H118_RENDERER_IDENTITIES_UNEQUAL")
    required={"h118_"+x for x in ("hay","functional_husbandry",
                "same_aisle","same_workbay","same_threshold_and_gate")}
    for receipt,level in ((a,"00"),(b,"11")):
        expected_treatment_sha=hashlib.sha256(json.dumps(
            treatment_v4(level),separators=(",",":")
        ).encode()).hexdigest()
        if receipt.get("h118_overlay_command_sha256")!=expected_treatment_sha:
            raise ValueError("H118_ACTUAL_GAME_TREATMENT_DIGEST_MISMATCH")
        if receipt.get("h118_original_viewer_code_reused") is not True:
            raise ValueError("H118_RENDERER_SOURCE_PROVENANCE_MISSING")
        if receipt.get("official_server_verified") is not True or receipt.get("status_protocol")!=777:
            raise ValueError("H118_NO_ACTUAL_OFFICIAL_RUNTIME")
        v3_retained={"workstations","wayfinding","lighting","aisle_y69",
                     "aisle_y70","aisle_y71","preserved_gates"}
        if receipt.get("h118_v4_native_predicates_executed") is not True or set(receipt.get("h118_overlay_checked_official_groups",[]))!=required:
            raise ValueError("H118_NO_ACTUAL_NATIVE_V4_BOUNDS")
        if set(receipt.get("h118_original_v3_post_overlay_groups",[]))!=v3_retained:
            raise ValueError("H118_INHERITED_V3_AFTER_OVERLAY_NOT_PROVED")
        if receipt.get("h118_world_zip_deleted_due_to_early_provenance") is not True:
            raise ValueError("H118_HIL_WORLD_PROVENANCE_NOT_RESTRICTED")
    def index_views(receipt):
        views=receipt.get("views")
        if not isinstance(views,list) or any(
            not isinstance(view,dict) or not isinstance(view.get("name"),str)
            for view in views
        ):
            raise ValueError("H118_VIEW_RECORD_INVALID")
        result={view["name"]:view for view in views}
        if len(result)!=len(views):
            raise ValueError("H118_DUPLICATE_VIEW_NAME")
        return result
    amap=index_views(a)
    bmap=index_views(b)
    records=[]
    sheet=Image.new("RGB",(1280,360*len(FRAMES)))
    draw=ImageDraw.Draw(sheet)
    for i,(name,(cam,target)) in enumerate(FRAMES.items()):
        for bundle in (amap,bmap):
            if name not in bundle or bundle[name].get("camera_position")!=cam or bundle[name].get("camera_target")!=target or bundle[name].get("camera_authority")!="presentation_only":
                raise ValueError("H118_FIXED_VIEW_POSE_OR_AUTHORITY_DIFFERENT:"+name)
        img_a,hash_a=read_image(old,name)
        img_b,hash_b=read_image(new,name)
        sheet.paste(img_a,(0,i*360));sheet.paste(img_b,(640,i*360))
        draw.text((8,i*360+8),"v3 control: "+name,fill="yellow")
        draw.text((648,i*360+8),"v4 combined: "+name,fill="yellow")
        delta=ImageChops.difference(img_a,img_b)
        red,green,blue=delta.split()
        peak=ImageChops.lighter(ImageChops.lighter(red,green),blue)
        fraction=sum(peak.histogram()[13:])/(640*360)
        records.append({"view":name,"v3_sha256":hash_a,"v4_sha256":hash_b,
                        "pose_matched":True,"pixel_delta_fraction":round(fraction,5),
                        "aesthetic_improvement_proven":False})
    out.mkdir(parents=True,exist_ok=True)
    file=out/"v3-v4-actual-matched-pixel-contact.jpg"
    sheet.save(file,quality=88)
    # Share review-sized original derivation; no media generative fiction.
    preview=sheet.resize((640,720),Image.Resampling.LANCZOS)
    preview_file=out/"v3-v4-actual-preview.jpg"
    preview.save(preview_file,quality=83)
    return {
        "schema":SCHEMA,"status":"ACTUAL_MINECRAFT_V3_V4_PIXELS_READY_FOR_INDEPENDENT_DESIGN_REVIEW",
        "source_match":authority,"source_jar_sha256":"d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64",
        "version":"26.3","protocol":777,"actual_grounds_and_native_state_witnesses":True,
        "frames":records,"frame_count":len(records),
        "contact_sheet_sha256":sha256(file),"review_preview_sha256":sha256(preview_file),
        "pixel_delta_proves_aesthetic_quality":False,
        "actual_player_workbay_use_tested_in_this_render":False,
        "stock_client_verified":False,"human_visual_accepted":False,
        "private_lantern_accepted":False,
    }


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--control",required=True)
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    root=Path(args.out)
    try:
        report=compare(args.control,args.candidate,root)
    except (ValueError,OSError,TypeError) as exc:
        report={"schema":SCHEMA,"status":"VISUAL_SOURCE_RED","reason":str(exc)[:600],
                "stock_client_verified":False,"human_visual_accepted":False}
        root.mkdir(parents=True,exist_ok=True)
        (root/"comparison.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        raise
    (root/"comparison.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(json.dumps(report,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
