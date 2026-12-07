#!/usr/bin/env python3
"""Public unprivileged survival harvesting/crafting/placement fixture."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from probe_core_restoration_datapack_26_3 import send,stop_server,wait_file,wait_for_predicate
from qualify_vanilla_world_artifact_activation_263 import PORT,launch,server_config
from smoke_vanilla_runtime import download_verified_server

BOT="SupraCraftProbe"
SHA="d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"

def require(ok,label):
    if not ok: raise RuntimeError(label)

def verify(proc,log,predicate,label):
    wait_for_predicate(proc,log,predicate=predicate,marker="RDTE_"+label,timeout=20)

def inventory(proc,log,item,count,label):
    # Vanilla clear max-count zero is a read-only count, not removal.
    send(proc,"scoreboard players set #count rdte_inventory -1")
    send(proc,f"execute store result score #count rdte_inventory run clear {BOT} minecraft:{item} 0")
    verify(proc,log,f"execute if entity @a[name={BOT},gamemode=survival] if score #count rdte_inventory matches {count}",label)

def observe_dig_terminal(rendezvous,bot,witness,receipt,disposition):
    # Publish a complete disposition before opening the observation gate.
    require(disposition in ("AIR_CONFIRMED","LOG_RETAINED","UNKNOWN"),"BAD_ORACLE_DISPOSITION")
    marker=rendezvous/"dig.observed"
    require(not marker.exists() and not (rendezvous/"dig.observed.ready").exists(),"STALE_DIG_OBSERVATION")
    pending=rendezvous/"dig.observed.tmp"
    pending.write_text(disposition+"\n",encoding="utf-8")
    pending.replace(marker)
    wait_file(rendezvous/"dig.observed.ready",bot,15)
    snapshot=json.loads(witness.read_text())
    require(snapshot.get("native_oracle_disposition")==disposition,"DIG_OBSERVATION_DISPOSITION")
    initial=receipt["dig_witness"]
    for field in ("wire_dig","wire_feedback"):
        first=initial.get(field)
        last=snapshot.get(field)
        require(isinstance(first,list) and isinstance(last,list)
                and last[:len(first)]==first,"DIG_OBSERVATION_PREFIX")
    receipt["dig_post_oracle_witness"]=snapshot


def execute(evidence,arm,dig_face,receipt):
    info=evidence["artifact_version_json"]
    require(info["id"]=="26.3" and info["protocol_version"]==777,"VERSION")
    with tempfile.TemporaryDirectory(prefix="rdte-harvest-") as tmp:
        root=Path(tmp);home=root/"server";home.mkdir()
        jar=home/"server.jar";download_verified_server(evidence,jar)
        sha=hashlib.sha256(jar.read_bytes()).hexdigest()
        require(sha==SHA==evidence["server_artifact"]["sha256"],"ARTIFACT")
        receipt["server_sha256"]=sha
        server_config(home)
        with (home/"server.properties").open("a") as out:
            out.write("level-type=minecraft:flat\ngamemode=survival\ndifficulty=peaceful\npause-when-empty-seconds=-1\n")
        rendezvous=root/"handshake";rendezvous.mkdir()
        handles=[];bot=None
        witness=rendezvous/"bot.json"
        resource="oak_log" if arm=="present" else "air"
        expected="oak_planks" if arm=="present" else "air"
        try:
            receipt["stage"]="prepare"
            proc,log=launch(home,jar,evidence,"prepare",handles)
            send(proc,"forceload add -16 -16 16 16")
            verify(proc,log,"execute if loaded -14 69 -14 if loaded 14 69 14","LOADED")
            send(proc,"fill -14 69 -14 14 69 14 minecraft:stone")
            send(proc,"fill -14 70 -14 14 73 14 minecraft:air")
            send(proc,"setworldspawn 0 70 -4")
            send(proc,"gamerule minecraft:spawn_radius 0")
            send(proc,f"setblock 0 70 4 minecraft:{resource}")
            send(proc,"setblock 2 70 4 minecraft:air")
            send(proc,"scoreboard objectives add rdte_inventory dummy")
            verify(proc,log,f"execute if block 0 70 4 minecraft:{resource} if block 2 70 4 minecraft:air if block 0 69 -4 minecraft:stone","BASELINE")
            receipt["fixture_prepared"]=True
            receipt["stage"]="spawn"
            env=dict(os.environ,MC_PORT=str(PORT),RDTE_ARM=arm,RDTE_DIG_FACE=dig_face,RDTE_HANDSHAKE=str(rendezvous))
            with (root/"bot.log").open("w") as stream:
                bot=subprocess.Popen(["node",str(Path(__file__).with_suffix(".js"))],
                                     env=env,stdout=stream,stderr=subprocess.STDOUT,text=True)
                wait_file(rendezvous/"spawn.ready",bot,45)
                ops=home/"ops.json"
                require(not ops.exists() or not any(x.get("name","").lower()==BOT.lower()
                        for x in json.loads(ops.read_text())),"OPERATOR")
                receipt["bot_not_operator"]=True
                verify(proc,log,f"execute positioned 0.5 70 -3.5 if entity @a[name={BOT},gamemode=survival,distance=..16]","NATURAL_SPAWN")
                inventory(proc,log,"oak_log",0,"INITIAL_LOG")
                inventory(proc,log,"oak_planks",0,"INITIAL_PLANK")
                receipt["native_initial_inventory"]={"oak_log":0,"oak_planks":0}
                (rendezvous/"go").write_text("go\n")
                receipt["stage"]="approach"
                wait_file(rendezvous/"approach.ready",bot,45)
                verify(proc,log,f"execute positioned 0.5 70 2.5 if entity @a[name={BOT},distance=..1.1]","APPROACH")
                receipt["native_approach_verified"]=True
                (rendezvous/"inspect").write_text("inspect\n")
                if arm=="present":
                    receipt["stage"]="harvest"
                    wait_file(rendezvous/"dig.ready",bot,45)
                    receipt["dig_witness"]=json.loads(witness.read_text())
                    try:
                        verify(proc,log,"execute if block 0 70 4 minecraft:air","BROKEN")
                        receipt["native_break_disposition"]="AIR_CONFIRMED"
                    except RuntimeError:
                        try:
                            verify(proc,log,"execute if block 0 70 4 minecraft:oak_log","LOG_RETAINED")
                            receipt["native_break_disposition"]="LOG_RETAINED"
                        except RuntimeError:
                            receipt["native_break_disposition"]="UNKNOWN"
                        try:
                            observe_dig_terminal(rendezvous,bot,witness,receipt,receipt["native_break_disposition"])
                        except Exception as observation_error:
                            # Never replace the original native failure with a diagnostic error.
                            receipt["dig_post_oracle_error"]=type(observation_error).__name__
                        raise RuntimeError("NATIVE_BREAK_NOT_CONFIRMED")
                    observe_dig_terminal(rendezvous,bot,witness,receipt,receipt["native_break_disposition"])
                    (rendezvous/"pickup").write_text("pickup\n")
                    receipt["stage"]="pickup"
                    wait_file(rendezvous/"harvest.ready",bot,45)
                    inventory(proc,log,"oak_log",1,"PICKUP")
                    inventory(proc,log,"oak_planks",0,"PRE_CRAFT")
                    receipt["native_harvest_inventory"]={"oak_log":1,"oak_planks":0}
                    (rendezvous/"craft").write_text("craft\n")
                    receipt["stage"]="craft"
                    wait_file(rendezvous/"craft.ready",bot,45)
                    inventory(proc,log,"oak_log",0,"CRAFT_LOG")
                    inventory(proc,log,"oak_planks",4,"CRAFT_PLANK")
                    receipt["native_craft_inventory"]={"oak_log":0,"oak_planks":4}
                    (rendezvous/"place").write_text("place\n")
                    receipt["stage"]="place"
                    wait_file(rendezvous/"placed.ready",bot,45)
                    verify(proc,log,"execute if block 2 70 4 minecraft:oak_planks","PLACED")
                    inventory(proc,log,"oak_planks",3,"FINAL_PLANK")
                    inventory(proc,log,"oak_log",0,"FINAL_LOG")
                    receipt["native_final_inventory"]={"oak_log":0,"oak_planks":3}
                else:
                    receipt["stage"]="missing_resource"
                    wait_file(rendezvous/"refused.ready",bot,45)
                    verify(proc,log,"execute if block 0 70 4 minecraft:air if block 2 70 4 minecraft:air","ABSENT_UNCHANGED")
                    inventory(proc,log,"oak_log",0,"ABSENT_LOG")
                    inventory(proc,log,"oak_planks",0,"ABSENT_PLANK")
                    receipt["native_final_inventory"]={"oak_log":0,"oak_planks":0}
                (rendezvous/"finish").write_text("finish\n")
                require(bot.wait(timeout=15)==0,"BOT_EXIT")
                result=json.loads(witness.read_text());receipt["bot"]=result
                require(result.get("protocol_version")==777 and result.get("negotiated_version")=="26.3" and "error" not in result,"BOT_IDENTITY")
                require(result.get("initial_inventory")==[],"BOT_INITIAL_INVENTORY")
                if arm=="present":
                    require(result.get("stage")=="complete" and result.get("actions")==["dig","craft","place"] and result.get("harvested")==1 and result.get("crafted")==4 and result.get("final_inventory")==3,"BOT_CHAIN")
                else:
                    require(result.get("stage")=="refused_missing_resource" and result.get("actions")==[],"BOT_REFUSAL")
                receipt["client_native_agreement"]=True
            require(stop_server(proc)==0,"STOP")
            receipt["stage"]="restart"
            proc,log=launch(home,jar,evidence,"restart",handles)
            verify(proc,log,f"execute if block 0 70 4 minecraft:air if block 2 70 4 minecraft:{expected}","RESTART_EFFECT")
            require(stop_server(proc)==0,"RESTART_STOP")
            receipt["restart_verified"]=True
            receipt["classification"]="PASS_BOUNDED_SURVIVAL_CHAIN" if arm=="present" else "PASS_MISSING_RESOURCE_REFUSAL"
            receipt["stage"]="complete"
        finally:
            if witness.exists() and "bot" not in receipt:
                receipt["bot"]=json.loads(witness.read_text())
            if bot is not None and bot.poll() is None:
                bot.terminate()
                try:bot.wait(timeout=8)
                except subprocess.TimeoutExpired:bot.kill();bot.wait(timeout=8)
            for proc,stream in handles:
                try:
                    if proc.poll() is None:
                        proc.terminate()
                        try:proc.wait(timeout=8)
                        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=8)
                finally:stream.close()
            receipt["processes_cleaned"]=all(p.poll() is not None for p,_ in handles) and (bot is None or bot.poll() is not None)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--evidence",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--arm",choices=("present","absent"),required=True)
    parser.add_argument("--dig-face",choices=("auto","raycast"),default="auto")
    a=parser.parse_args()
    receipt={"classification":"FAILED_OR_INCOMPLETE","stage":"setup","arm":a.arm,"dig_face":a.dig_face,
             "minecraft_version":"26.3","protocol":777,"preauthored_resource_fixture":True,
             "admin_player_inventory_grant":False,"admin_player_teleport":False,
             "human_engagement_tested":False,"complete_story_claimed":False}
    try:execute(json.loads(a.evidence.read_text()),a.arm,a.dig_face,receipt)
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
