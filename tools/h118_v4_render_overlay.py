#!/usr/bin/env python3
"""H118 source-composed v3/v4 actual Redroof renderer, NO source-engine fork.

Wrap only the qualified H115 *treatment/check factories*: inject v4 overlay
commands and native predicates on a disposable v3 world. The old renderer and
grounded client walk/threshold remain exactly as authored. Human visual
acceptance stays separate. Original v3 world ZIP provenance is not promoted.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import h115_redroof_flush_workbay as h115
import h118_hay_husbandry_doe as h118
import probe_named_place_visual_26_3 as core

SCHEMA="supracraft-h118-render-v4-source-overlay/v1"
PRIOR_MAIN=h115.treatment
PRIOR_CHECKS=h115.checks


def compose_treatment(original,cell,variant):
    if cell!="111" or variant not in ("00","11"):
        raise ValueError("H118_EXPECTS_EXACT_V3_111_WITH_V4_OVERLAY")
    return list(original(cell))+h118.treatment_v4(variant)


def compose_checks(original,cell,variant):
    if cell!="111" or variant not in ("00","11"):
        raise ValueError("H118_EXPECTS_EXACT_V3_111_WITH_V4_OVERLAY")
    base=dict(original(cell))
    for k,v in h118.checks_v4(variant).items():
        name="h118_"+k
        if name in base:raise ValueError("H118_NATIVE_WITNESS_NAME_COLLISION")
        base[name]=v
    return base


def run(variant,evidence,out):
    if variant not in ("00","11"):
        raise ValueError("H118_RENDER_ONLY_PRE_REGISTERED_CONTROL_AND_COMPOSED")
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    evidence=Path(evidence)
    original_argv=sys.argv
    original_t,original_checks=h115.treatment,h115.checks
    def planned(cell):
        return compose_treatment(original_t,cell,variant)
    def checked(cell):
        return compose_checks(original_checks,cell,variant)
    try:
        # The underlying main owns its original official server setup, 26.3
        # exact renderer and ordinary client HIL; no variant-specific fork.
        h115.treatment=planned
        h115.checks=checked
        sys.argv=["h118-wrapped-original-renderer","--candidate","v3",
                  "--evidence",str(evidence),"--output-dir",str(out)]
        rc=core.main()
    finally:
        h115.treatment,h115.checks=original_t,original_checks
        sys.argv=original_argv
    if rc!=0:
        raise RuntimeError("ORIGINAL_VIEWER_FAILED")

    receipt_file=out/"visual-receipt.json"
    receipt=json.loads(receipt_file.read_text())
    if receipt.get("candidate_variant")!="v3" or receipt.get("status_protocol")!=777 or receipt.get("official_server_verified") is not True:
        raise ValueError("ORIGINAL_RENDERER_OFFICIAL_SOURCE_NOT_ADMITTED")
    if receipt.get("threshold",{}).get("server_position_witness") is not True or receipt["threshold"].get("passed") is not True:
        raise ValueError("H118_NO_ACTUAL_GROUNDED_THRESHOLD_CLIENT_PROOF")
    names=receipt.get("workbay_native_checks",[])
    required={"h118_"+x for x in h118.checks_v4(variant)}
    original_required=set(original_checks("111"))
    if not required.issubset(names) or not original_required.issubset(names) or len(names)!=(len(required)+len(original_required)) or len(names)!=len(set(names)):
        raise ValueError("H118_NATIVE_V4_AND_ORIGINAL_V3_PREDICATES_MISSING")
    if not receipt.get("views"):
        raise ValueError("H118_NO_REAL_RENDERED_JPEG_FRAMES")
    receipt.update({
        "h118_overlay_schema":SCHEMA,
        "h118_variant":variant,
        "h118_original_v3_doe_cell":"111",
        "h118_overlay_command_sha256":hashlib.sha256(
            json.dumps(h118.treatment_v4(variant),separators=(",",":")).encode()
        ).hexdigest(),
        "h118_overlay_checked_official_groups":sorted(required),
        "h118_original_v3_post_overlay_groups":sorted(original_required),
        "h118_v4_native_predicates_executed":True,
        "h118_original_viewer_code_reused":True,
        "h118_new_world_not_historical_v3":True,
        "h118_aesthetic_improved":False,
        "human_visual_accepted":False,
        "stock_client_verified":False,
        "private_lantern_accepted":False,
    })
    # The unmodified original renderer's HIL ZIP was packaged before this
    # wrapper re-labeled its v4 overlay; its provenance is therefore unsafe.
    # Explicitly delete *only* this output-directory transient ZIP. No world
    # or historical source tree is ever modified or exported as v4 HIL.
    for p in out.glob("*.zip"):
        if not p.is_file() or p.is_symlink():raise ValueError("UNSAFE_V4_HIL_OUTPUT")
        p.unlink()
    receipt["h118_world_zip_deleted_due_to_early_provenance"] = True
    receipt_file.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(json.dumps({"h118_schema":SCHEMA,"variant":variant,
          "status":"ACTUAL_OFFICIAL_RENDERED_V3_PLUS_V4_BOUNDED",
          "overlay_sha256":receipt["h118_overlay_command_sha256"],
          "source_view_count":len(receipt["views"]),
          "actual_server_predicates":sorted(required),
          "human_visual_accepted":False,
          "stock_client_verified":False},sort_keys=True))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--variant",choices=("00","11"),required=True)
    parser.add_argument("--evidence",required=True)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    run(args.variant,args.evidence,args.out)


if __name__=="__main__":
    main()
