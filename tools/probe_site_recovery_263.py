#!/usr/bin/env python3
"""Held-out terrain site selection and durable bounded intervention recovery."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from minecraft_world_agent import tree_hash
from probe_core_restoration_datapack_26_3 import stop_server
from probe_worldgen_conflict_263 import (
    VERSION, PROTOCOL, launch, rcon, require, server_setup, verify,
    height_profile, verify_cells, read_score,
)

SEEDS = (130071, 725931)
ORIGINS = (2, 18, 34)
SITES = [[(x,z) for x in range(origin,origin+5) for z in range(2,7)]
         for origin in ORIGINS]
CONTROL = [(x,z) for x in (0,16,32,48) for z in (0,16)]
POLICIES = ("fixed", "min_fill")
CUTS = ("before_write", "after_first", "before_ack", "external_drift")
COORDS = ((0,70,0),(1,70,0))
SOURCE = ("stone","stone")
TARGET = ("gold_block","diamond_block")


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def metrics(points):
    heights = [r[2] for r in points]
    top = max(heights)
    return {"top":top,"relief":top-min(heights),
            "fill":sum(top-h+1 for h in heights)}


def site_selection(home,jar,port,secret,evidence,handles,receipt,seed,policy):
    receipt["stage"]="sample"
    proc,log=launch(home,jar,evidence,"terrain",handles)
    with rcon(port,secret) as c:
        require(re.search(r"(?<!\d)"+str(seed)+r"(?!\d)",c.call("seed")) is not None,"SEED")
        c.call("forceload add 0 0 48 16")
        for x,z in [(0,0),(16,0),(32,0),(48,16)]:
            verify(proc,log,f"execute if loaded {x} 70 {z}",f"LOAD_{x}_{z}")
        c.call("scoreboard objectives add rdte_h dummy")
        points=height_profile(c,[p for site in SITES for p in site]+CONTROL,"initial",receipt)
        sites=[points[i*25:(i+1)*25] for i in range(len(SITES))]
        control=points[75:]
        candidates=[{"site":i,**metrics(p)} for i,p in enumerate(sites)]
        receipt["candidates"]=candidates
        eligible=[x for x in candidates if -63<=x["top"]<=316 and x["fill"]<=1600]
        require(bool(eligible),"NO_ELIGIBLE_SITE")
        selected=(candidates[0] if policy=="fixed" else
                  min(eligible,key=lambda x:(x["fill"],x["relief"],x["site"])))
        require(selected in eligible,"FIXED_SITE_OUT_OF_BUDGET")
        receipt["selected"]=selected
        receipt["native_seed_verified"]=True
        receipt["stage"]="materialize"
        top=selected["top"]
        chosen=sites[selected["site"]]
        rows=[]
        for x,z,h in chosen:
            c.call(f"fill {x} {h} {z} {x} {top} {z} minecraft:stone")
            rows += [[x,y,z,"stone"] for y in range(h,top+1)]
        x=ORIGINS[selected["site"]]+2
        features=[[x,top+1,4,"sea_lantern"],[x-1,top+1,3,"stone_bricks"]]
        for x,y,z,block in features:
            c.call(f"setblock {x} {y} {z} minecraft:{block}")
        rows+=features
        verify_cells(proc,log,rows,"SITE_BUILT")
        receipt["native_cells_verified"]=len(rows)
        other=[p for i,site in enumerate(sites) if i!=selected["site"] for p in site]+control
        coords=[(x,z) for x,z,_ in other]
        require(height_profile(c,coords,"unselected_after",receipt)==other,"UNSELECTED_CHANGED")
        receipt["unselected_height_preserved"]=True
    require(stop_server(proc)==0,"STOP")
    receipt["stopped_world_hash"]=tree_hash(home/"world")
    receipt["stage"]="restart"
    proc,log=launch(home,jar,evidence,"restart",handles)
    verify_cells(proc,log,rows,"SITE_RESTART")
    with rcon(port,secret) as c:
        require(height_profile(c,coords,"unselected_restart",receipt)==other,"UNSELECTED_RESTART_CHANGED")
    require(stop_server(proc)==0,"RESTART_STOP")
    receipt["restart_verified"]=True
    receipt["classification"]="PASS_BOUNDED_SITE_SELECTION"


def write_journal(path,plan):
    # Local, self-owned durable intent file; no general cross-process lock claim.
    with path.open("x",encoding="utf-8") as out:
        json.dump(plan,out,sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    fd=os.open(path.parent,os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)


def block_value(c,coord):
    for block in ("stone","gold_block","diamond_block","obsidian"):
        c.call("scoreboard players set #probe rdte_recovery 0")
        c.call("execute if block %d %d %d minecraft:%s run scoreboard players set #probe rdte_recovery 1" % (*coord,block))
        if read_score(c,"#probe","rdte_recovery")==1:
            return block
    return "UNKNOWN"


def observe(c):
    return {"blocks":[block_value(c,x) for x in COORDS],
            "writes":read_score(c,"#writes","rdte_recovery"),
            "ack":read_score(c,"#ack","rdte_recovery"),
            "epoch":read_score(c,"#epoch","rdte_recovery")}


def apply_write(c,index):
    # Deliberately separate command and counter: cuts tested BETWEEN completed
    # steps only. Do not claim atomicity or crash safety inside this sequence.
    c.call("setblock %d %d %d minecraft:%s" % (*COORDS[index],TARGET[index]))
    require(block_value(c,COORDS[index])==TARGET[index],"WRITE_EFFECT")
    c.call("scoreboard players add #writes rdte_recovery 1")


def reconcile(c,plan):
    initial=observe(c)
    if initial["epoch"]!=plan["epoch"]:
        return "REFUSED_STALE_EPOCH",initial,observe(c)
    valid=[list(SOURCE),[TARGET[0],SOURCE[1]],list(TARGET)]
    if initial["blocks"] not in valid:
        return "REFUSED_UNEXPECTED_STATE",initial,observe(c)
    prefix=valid.index(initial["blocks"])
    if initial["writes"]!=prefix or initial["ack"] not in (0,1):
        return "REFUSED_INCONSISTENT_WITNESS",initial,observe(c)
    if initial["ack"]==1:
        require(prefix==2,"ACK_WITHOUT_EFFECT")
        return "ALREADY_COMMITTED",initial,observe(c)
    for i in range(prefix,2):
        apply_write(c,i)
    require(observe(c)["blocks"]==list(TARGET),"TARGET_EFFECT")
    c.call("scoreboard players set #ack rdte_recovery 1")
    return "COMPLETED",initial,observe(c)


def recovery(home,jar,port,secret,evidence,handles,receipt,cut):
    receipt["stage"]="prepare"
    proc,log=launch(home,jar,evidence,"prepare",handles)
    journal=home/"intent.json"
    plan={"operation":"two-cell-fixture","epoch":42,"coords":[list(x) for x in COORDS],
          "expected":list(SOURCE),"target":list(TARGET)}
    plan_hash=digest(plan)
    write_journal(journal,plan)
    receipt["intent_digest"]=plan_hash
    with rcon(port,secret) as c:
        c.call("forceload add 0 0")
        verify(proc,log,"execute if loaded 0 70 0","RECOVERY_LOADED")
        c.call("scoreboard objectives add rdte_recovery dummy")
        for key,value in (("writes",0),("ack",0),("epoch",42),("probe",0)):
            c.call(f"scoreboard players set #{key} rdte_recovery {value}")
        for coord in COORDS:
            c.call("setblock %d %d %d minecraft:stone"%coord)
        c.call("setblock 2 70 0 minecraft:emerald_block")
        require(observe(c)=={"blocks":list(SOURCE),"writes":0,"ack":0,"epoch":42},"BASELINE")
        if cut in ("after_first","before_ack","external_drift"):
            apply_write(c,0)
        if cut=="before_ack":
            apply_write(c,1)
        if cut=="external_drift":
            c.call("setblock 1 70 0 minecraft:obsidian")
            # Deliberately uncoordinated writer: same epoch, changed value.
        receipt["before_interruption"]=observe(c)
        verify(proc,log,"execute if block 2 70 0 minecraft:emerald_block","RECOVERY_SENTINEL")
    require(stop_server(proc)==0,"CONTROLLED_STOP")
    receipt["interruption"]="graceful_stop_between_completed_steps"
    receipt["stage"]="reconcile"
    proc,log=launch(home,jar,evidence,"reconcile",handles)
    recovered=json.loads(journal.read_text())
    require(digest(recovered)==plan_hash and recovered==plan,"JOURNAL_DRIFT")
    receipt["journal_readback_verified"]=True
    with rcon(port,secret) as c:
        require(observe(c)==receipt["before_interruption"],"INTERRUPTION_STATE_DRIFT")
        disposition,before,after=reconcile(c,recovered)
        disposition2,before2,after2=reconcile(c,recovered)
        receipt["recovery"]={"disposition":disposition,"before":before,"after":after,
                             "retry_disposition":disposition2,"retry_before":before2,"retry_after":after2}
        if cut=="external_drift":
            require(disposition==disposition2=="REFUSED_UNEXPECTED_STATE" and before==after==before2==after2,"DRIFT_NOT_REFUSED")
        else:
            require(disposition=="COMPLETED" and disposition2=="ALREADY_COMMITTED","RECOVERY_DISPOSITION")
            require(after=={"blocks":list(TARGET),"writes":2,"ack":1,"epoch":42} and before2==after2==after,"RECOVERY_EFFECT")
        verify(proc,log,"execute if block 2 70 0 minecraft:emerald_block","RECOVERY_FINAL_SENTINEL")
    require(stop_server(proc)==0,"RECONCILE_STOP")
    receipt["stage"]="restart_verify"
    proc,log=launch(home,jar,evidence,"verify",handles)
    with rcon(port,secret) as c:
        require(observe(c)==after,"RECOVERY_RESTART_DRIFT")
        verify(proc,log,"execute if block 2 70 0 minecraft:emerald_block","RECOVERY_RESTART_SENTINEL")
    require(stop_server(proc)==0,"VERIFY_STOP")
    receipt["restart_verified"]=True
    receipt["classification"]="PASS_BOUNDED_RECOVERY_POLICY"


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--evidence",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--lane",choices=("site","recovery"),required=True)
    parser.add_argument("--seed",type=int,choices=SEEDS,default=SEEDS[0])
    parser.add_argument("--policy",choices=POLICIES,default="fixed")
    parser.add_argument("--cut",choices=CUTS,default="before_write")
    a=parser.parse_args()
    receipt={"classification":"FAILED_OR_INCOMPLETE","stage":"setup","lane":a.lane,
             "seed":a.seed,"policy":a.policy,"cut":a.cut,"minecraft_version":VERSION,
             "protocol":PROTOCOL,"production_deployment":False,"general_atomicity_claimed":False,
             "hard_crash_tested":False,"human_engagement_tested":False}
    handles=[]
    try:
        evidence=json.loads(a.evidence.read_text())
        with tempfile.TemporaryDirectory(prefix="rdte-site-recovery-") as tmp:
            home=Path(tmp)
            try:
                jar,port,secret,sha=server_setup(home,evidence,a.seed,"normal" if a.lane=="site" else "flat")
                receipt["server_sha256"]=sha
                if a.lane=="site":
                    site_selection(home,jar,port,secret,evidence,handles,receipt,a.seed,a.policy)
                else:
                    recovery(home,jar,port,secret,evidence,handles,receipt,a.cut)
                receipt["stage"]="complete"
            finally:
                for proc,stream in handles:
                    try:
                        if proc.poll() is None:
                            proc.terminate()
                            try: proc.wait(timeout=10)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                                proc.wait(timeout=10)
                    finally:
                        stream.close()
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
