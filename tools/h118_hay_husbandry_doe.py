#!/usr/bin/env python3
"""H118 Redroof v4 2×2 source-safe hay-mass × husbandry-cue DOE.

Reuses the H115 exact working and traversable v3 (111), no v2/v3 mutation.
Actual native official block-state qualification; no new images or animal claims.
"""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from h115_redroof_flush_workbay import treatment,checks,observe,block,SERVER_SHA256
from h108_redroof_v2_candidate import commands as baseline_commands
from probe_named_place_visual_26_3 import build_barn_fixture,write_server_config,wait_server,send
from smoke_vanilla_runtime import download_verified_server

SCHEMA="supracraft-h118-redroof-v4-hay-workspace-doe/v1"
CELLS=("00","01","10","11")
FACTOR_NAMES=("compact_hay","working_zone_partition")
PROTOCOL=777
VERSION="26.3"
SERVER_PORT=25571


def decode_cell(cell):
    if not isinstance(cell,str) or cell not in CELLS:
        raise ValueError("H118_EXPECTS_EXACT_TWO_FACTOR_CELL")
    return int(cell[0]),int(cell[1])


def treatment_v4(cell):
    compact,zone=decode_cell(cell)
    plan=[]
    if compact:
        # Original v3 has 3×3×3 = 27 hay blocks per bay (54 total).
        # Keep recognizability but reduce each bay to 2×2×2 (16 total).
        plan.extend([
            "fill -6 70 3 -4 72 5 minecraft:air",
            "fill 4 70 3 6 72 5 minecraft:air",
            "fill -6 70 4 -5 71 5 minecraft:hay_block",
            "fill 5 70 4 6 71 5 minecraft:hay_block",
        ])
    if zone:
        # Semi-open feed prep side dividers and troughs, never x=-2..2 aisle.
        plan.extend([
            "fill -4 70 -4 -4 70 -2 minecraft:oak_fence",
            "fill 4 70 -4 4 70 -2 minecraft:oak_fence",
            "setblock -7 70 1 minecraft:water_cauldron[level=3]",
            "setblock 7 70 1 minecraft:water_cauldron[level=3]",
        ])
    return plan


def checks_v4(cell):
    compact,zone=decode_cell(cell)
    result={
      "hay":(
        [block(-5,70,4,"hay_block"),block(5,70,4,"hay_block"),
         block(-5,72,3,"air" if compact else "hay_block"),
         block(5,72,3,"air" if compact else "hay_block")]),
      "functional_husbandry":(
        [block(-4,70,-3,"oak_fence" if zone else "air"),
         block(4,70,-3,"oak_fence" if zone else "air"),
         block(-7,70,1,"water_cauldron[level=3]" if zone else "air"),
         block(7,70,1,"water_cauldron[level=3]" if zone else "air")]),
      "same_aisle":(
        [block(x,y,z,"dark_oak_planks" if y==69 else "air")
         for x in range(-2,3) for y in (69,70,71) for z in range(-4,5)]),
      "same_workbay":(
        [block(-6,70,-1,"barrel"),block(6,70,-1,"barrel"),
         block(-6,70,-3,"composter[level=3]"),block(6,70,-3,"composter[level=3]"),
         block(-6,70,-5,"crafting_table"),block(6,70,-5,"crafting_table"),
         block(-5,73,0,"lantern[hanging=true]"),
         block(5,73,0,"lantern[hanging=true]")]),
      "same_threshold_and_gate":(
        [block(0,69,6,"dark_oak_planks"),block(0,70,6,"air"),
         block(-14,70,6,"oak_fence_gate"),block(14,70,6,"oak_fence_gate")]),
    }
    return result


def run_cell(cell,jar,out):
    decode_cell(cell)
    out.mkdir(parents=True,exist_ok=True)
    receipt={
      "schema":SCHEMA,"cell":cell,"status":"FIRST_NATIVE_RED",
      "factor_levels":dict(zip(FACTOR_NAMES,decode_cell(cell))),
      "official_jar_sha256":SERVER_SHA256,
      "new_v4_world":True,"visual_accepted":False,
      "ordinary_player_accepted":False,"animal_clearance_accepted":False,
      "stock_client_verified":False,"private_lantern_accepted":False,
    }
    log=out/"server.log"
    try:
        with tempfile.TemporaryDirectory(prefix="supracraft-h118-v4-"+cell+"-") as root_s:
            root=Path(root_s)
            shutil.copyfile(jar,root/"server.jar")
            write_server_config(root)
            prop=root/"server.properties"
            prop.write_text(prop.read_text()+"server-ip=127.0.0.1\n")
            with log.open("x",encoding="utf-8") as file:
                server=subprocess.Popen(
                    ["java","-Xms512M","-Xmx1536M","-jar",str(root/"server.jar"),"nogui"],
                    cwd=root,stdin=subprocess.PIPE,stdout=file,stderr=subprocess.STDOUT,text=True,
                )
                try:
                    wait_server(server,PROTOCOL,180)
                    build_barn_fixture(server)
                    for cmd in baseline_commands()+treatment("111"):
                        send(server,cmd)
                    # Prove the same source v3 current floor/aisle, no older
                    # H114 raised-floor approximation; protect functional B.
                    for name,predicates in checks("111").items():
                        observe(server,log,"H118_"+cell+"_BASE_"+name.upper(),predicates)
                    receipt["v3_preserved_groups"]=sorted(checks("111"))
                    plan=treatment_v4(cell)
                    receipt["treatment_sha256"]=hashlib.sha256(json.dumps(plan,separators=(",",":")).encode()).hexdigest()
                    for cmd in plan:send(server,cmd)
                    for name,predicates in checks_v4(cell).items():
                        observe(server,log,"H118_"+cell+"_"+name.upper(),predicates)
                    receipt["new_group_witnesses"]=sorted(checks_v4(cell))
                    # H118 first native 4/4 source PASS had a masking bug: it
                    # checked inherited H115 groups before, not after overlay.
                    # Prove exact same v3 wayfinding/workstation/lighting and
                    # central aisle state AFTER the new divider treatment too.
                    for name,predicates in checks("111").items():
                        observe(server,log,"H118_"+cell+"_RETAINED_"+name.upper(),predicates)
                    receipt["v3_post_overlay_retained_groups"]=sorted(checks("111"))
                    send(server,"save-all flush")
                    send(server,"stop")
                    if server.wait(timeout=45)!=0:
                        raise RuntimeError("H118_NATIVE_NONZERO_SERVER_EXIT")
                finally:
                    if server.poll() is None:server.kill();server.wait(timeout=10)
        raw=log.read_bytes()
        receipt["official_server_log_sha256"]=hashlib.sha256(raw).hexdigest()
        if b"/ERROR]:" in raw:
            raise RuntimeError("H118_NATIVE_SERVER_LOG_ERRORS")
        receipt["status"]="V4_HAY_FUNCTIONAL_NATIVE_CANDIDATE_ACCEPTED_BOUNDED"
    except Exception as exc:
        receipt["error"]=type(exc).__name__+": "+str(exc)[:650]
        if log.exists():receipt["official_server_log_sha256"]=hashlib.sha256(log.read_bytes()).hexdigest()
        raise
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print(json.dumps(receipt,sort_keys=True))
    return receipt


def run(cells,evidence,out):
    version=evidence.get("artifact_version_json",{})
    if version.get("id")!=VERSION or int(version.get("protocol_version",-1))!=PROTOCOL:
        raise ValueError("H118_PINNED_VERSION_REQUIRED")
    if evidence.get("server_artifact",{}).get("sha256")!=SERVER_SHA256:
        raise ValueError("H118_PINNED_SERVER_SHA256_REQUIRED")
    if len(cells)!=2 or len(set(cells))!=2 or not all(c in CELLS for c in cells):
        raise ValueError("H118_TWO_UNIQUE_CELLS_PER_JOB_REQUIRED")
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="h118-one-jar-") as tmp:
        jar=Path(tmp)/"server.jar"
        download_verified_server(evidence,jar)
        if hashlib.sha256(jar.read_bytes()).hexdigest()!=SERVER_SHA256:
            raise ValueError("H118_ACTUAL_OFFICIAL_JAR_MISMATCH")
        results=[run_cell(cell,jar,out/cell) for cell in cells]
    all_receipts={"schema":SCHEMA,"status":"TWO_INDEPENDENT_FRESH_WORLDS_SCREENED",
                  "cells":results,"native_source":True,"human_visual_accepted":False,
                  "private_lantern_accepted":False}
    (out/"job-receipt.json").write_text(json.dumps(all_receipts,sort_keys=True,indent=2)+"\n")
    return all_receipts


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--cells",nargs=2,required=True)
    parser.add_argument("--evidence",required=True)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    run(args.cells,json.loads(Path(args.evidence).read_text()),Path(args.out))


if __name__=="__main__":
    main()
