#!/usr/bin/env python3
"""Qualify conservative dry-surface site eligibility on separated native footprints."""
from __future__ import annotations
import argparse, json, re, subprocess, tempfile
from pathlib import Path
from probe_worldgen_conflict_263 import (
    VERSION, PROTOCOL, launch, rcon, require, server_setup, verify,
    height_profile, verify_cells, read_score,
)
from probe_site_recovery_263 import metrics
from probe_core_restoration_datapack_26_3 import stop_server

SEEDS=(4242424242,130071,725931)
ORIGINS=((2,2),(130,130),(-254,258),(258,-254))
DRY=("grass_block","dirt","coarse_dirt","podzol","stone","sand","gravel",
     "deepslate","red_sand","snow_block")
SITES=[[(x,z) for x in range(a,a+5) for z in range(b,b+5)] for a,b in ORIGINS]

def surface(c,x,z,h):
    if not -63<=h<=316:return "outside_budget"
    c.call("scoreboard players set #surface rdte_surface 0")
    for material,code in (("water",1),("lava",2)):
        c.call(f"execute if block {x} {h-1} {z} minecraft:{material} run scoreboard players set #surface rdte_surface {code}")
    for material in DRY:
        c.call(f"execute if block {x} {h-1} {z} minecraft:{material} if block {x} {h} {z} minecraft:air if block {x} {h+1} {z} minecraft:air run scoreboard players set #surface rdte_surface 3")
    result=read_score(c,"#surface","rdte_surface")
    require(result in (0,1,2,3),"SURFACE_CLASS")
    return ("other_or_obstructed","water","lava","dry_whitelist_clear")[result]

def execute(home,evidence,seed,receipt,handles):
    jar,port,secret,sha=server_setup(home,evidence,seed,"normal")
    receipt["server_sha256"]=sha
    proc,log=launch(home,jar,evidence,"survey",handles)
    receipt["stage"]="survey"
    with rcon(port,secret) as c:
        require(re.search(r"(?<!\d)"+str(seed)+r"(?!\d)",c.call("seed")) is not None,"SEED")
        c.call("scoreboard objectives add rdte_h dummy")
        c.call("scoreboard objectives add rdte_surface dummy")
        for a,b in ORIGINS:
            c.call(f"forceload add {a} {b} {a+4} {b+4}")
            verify(proc,log,f"execute if loaded {a} 70 {b} if loaded {a+4} 70 {b+4}",f"LOAD_{a}_{b}")
        sites=[]
        for i,coords in enumerate(SITES):
            points=height_profile(c,coords,f"site_{i}",receipt)
            types=[surface(c,x,z,h) for x,z,h in points]
            m=metrics(points)
            eligibility=(all(x=="dry_whitelist_clear" for x in types) and
                         m["relief"]<=8 and m["fill"]<=225 and -63<=m["top"]<=316)
            sites.append({"site":i,"origin":list(ORIGINS[i]),**m,"surface_classes":types,
                          "eligible":eligibility})
        receipt["sites"]=sites
        receipt["native_seed_verified"]=True
        eligible=[x for x in sites if x["eligible"]]
        selected=min(eligible,key=lambda x:(x["fill"],x["relief"],x["site"])) if eligible else None
        receipt["selected_site"]=selected["site"] if selected else None
        receipt["fixed_site_eligible"]=sites[0]["eligible"]
        receipt["stage"]="materialize_or_refuse"
        rows=[]
        if selected:
            i=selected["site"];top=selected["top"]
            for x,z,h in receipt["height_profiles"][f"site_{i}"]:
                c.call(f"fill {x} {h} {z} {x} {top} {z} minecraft:stone")
                rows += [[x,y,z,"stone"] for y in range(h,top+1)]
            verify_cells(proc,log,rows,"LAND_BUILT")
        receipt["native_cells_verified"]=len(rows)
        other=[p for i in range(len(SITES)) if not selected or i!=selected["site"]
               for p in receipt["height_profiles"][f"site_{i}"]]
        coords=[(x,z) for x,z,_ in other]
        require(height_profile(c,coords,"unselected_after",receipt)==other,"UNSELECTED_CHANGED")
        receipt["unselected_height_preserved"]=True
    require(stop_server(proc)==0,"STOP")
    receipt["stage"]="restart"
    proc,log=launch(home,jar,evidence,"restart",handles)
    if rows:verify_cells(proc,log,rows,"LAND_RESTART")
    with rcon(port,secret) as c:
        require(height_profile(c,coords,"unselected_restart",receipt)==other,"UNSELECTED_RESTART_CHANGED")
    require(stop_server(proc)==0,"RESTART_STOP")
    receipt["restart_verified"]=True
    receipt["classification"]="PASS_BOUNDED_ELIGIBLE_SITE" if selected else "PASS_NO_ELIGIBLE_SITE_REFUSAL"
    receipt["stage"]="complete"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--evidence",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--seed",type=int,choices=SEEDS,required=True)
    a=parser.parse_args()
    receipt={"classification":"FAILED_OR_INCOMPLETE","stage":"setup","seed":a.seed,
             "minecraft_version":VERSION,"protocol":PROTOCOL,
             "production_deployment":False,"general_land_suitability_claimed":False,
             "calibration_seed":a.seed==SEEDS[0]}
    handles=[]
    try:
        evidence=json.loads(a.evidence.read_text())
        with tempfile.TemporaryDirectory(prefix="rdte-land-eligibility-") as tmp:
            try:execute(Path(tmp),evidence,a.seed,receipt,handles)
            finally:
                for proc,stream in handles:
                    try:
                        if proc.poll() is None:
                            proc.terminate()
                            try:proc.wait(timeout=10)
                            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
                    finally:stream.close()
                receipt["processes_cleaned"]=all(p.poll() is not None for p,_ in handles)
    except Exception as exc:
        receipt["failure_type"]=type(exc).__name__
        if isinstance(exc,RuntimeError) and str(exc).replace("_","").isalnum() and len(str(exc))<120:
            receipt["failure_label"]=str(exc)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(json.dumps(receipt,sort_keys=True))
    return 0 if receipt["classification"].startswith("PASS_") and receipt.get("processes_cleaned") is True else 1

if __name__=="__main__":
    raise SystemExit(main())
