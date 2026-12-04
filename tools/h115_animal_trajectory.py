#!/usr/bin/env python3
"""Public Redroof v2 animal-navigation 2x2 pilot.
Fresh vanilla world, one normal AI sheep, ordinary stationary bait actor.
Console only establishes randomized experimental treatment and reads state.
One rep per cell; not a statistical qualification or a user gameplay claim.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from h108_pen_accessibility import start,wait_server,wait_source,PORT,PROTOCOL
from h108_redroof_v2_candidate import commands, SERVER_SHA256
from probe_named_place_visual_26_3 import build_barn_fixture,write_server_config,send
from smoke_vanilla_runtime import download_verified_server

BARRIERS=("closed","open_gate","gap1","gap3","clear_front")
CELLS=tuple(f"{barrier}-{bait}" for barrier in BARRIERS for bait in (0,1))
BOT="SupraCraftLure"
ANIMAL="@e[type=minecraft:sheep,tag=H114Animal]"
ONE=ANIMAL[:-1]+",limit=1]"
INFO=re.compile(r"^\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: \[Not Secure\] \[Server\] (.*)$")


def config(cell):
    if cell not in CELLS: raise ValueError("invalid cell")
    barrier,bait=cell.rsplit("-",1)
    return {"barrier":barrier,"bait":bait=="1"}


def treatment(cell):
    barrier=config(cell)["barrier"]
    if barrier=="closed": return []
    if barrier=="open_gate": return ["setblock -14 70 6 minecraft:oak_fence_gate[facing=south,open=true]"]
    if barrier=="gap1": return ["setblock -14 70 6 minecraft:air"]
    if barrier=="gap3": return ["fill -15 70 6 -13 70 6 minecraft:air"]
    return ["fill -18 70 6 -11 70 6 minecraft:air"]


def gate_condition(cell):
    barrier=config(cell)["barrier"]
    if barrier in ("closed","open_gate"):
        return "if block -14 70 6 minecraft:oak_fence_gate[open="+str(barrier=="open_gate").lower()+"]"
    low,high={"gap1":(-14,-14),"gap3":(-15,-13),"clear_front":(-18,-11)}[barrier]
    return " ".join(f"if block {x} 70 6 minecraft:air" for x in range(low,high+1))


def lure_condition(cell):
    return ("if" if config(cell)["bait"] else "unless")+" items entity "+BOT+" weapon.mainhand minecraft:wheat"


NUMBER=r"([-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)[dD]?"
POS=re.compile(r"^\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: (?:System chat: )?[^:\[\]\r\n]+ has the following entity data: \[\s*"+NUMBER+r",\s*"+NUMBER+r",\s*"+NUMBER+r"\s*\]$")


def snapshot(log,marker):
    rows=log.read_text(encoding="utf-8",errors="replace").splitlines()
    def indices(name):
        return [i for i,line in enumerate(rows) if (m:=INFO.fullmatch(line)) and m[1]==marker+"_"+name]
    begin,health,end=(indices(k) for k in ("BEGIN","HEALTH","END"))
    if any(len(v)!=1 for v in (begin,health,end)) or not begin[0]<health[0]<end[0]:
        raise ValueError("missing, duplicate or out-of-order sample envelope "+marker)
    observed=[m for line in rows[health[0]+1:end[0]] if (m:=POS.fullmatch(line))]
    if len(observed)!=1: raise ValueError("missing or duplicate position "+marker)
    p=[float(v) for v in observed[0].groups()]
    if not all(math.isfinite(v) and abs(v)<1000 for v in p):
        raise ValueError("unbounded position "+marker)
    return p


def wait_end(log,proc,marker,seconds=15):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        if proc.poll() is not None: raise RuntimeError("server exited")
        rows=[m[1] for l in log.read_text(encoding="utf-8",errors="replace").splitlines() if (m:=INFO.fullmatch(l))]
        if marker in rows: return
        time.sleep(.15)
    raise RuntimeError("missing official witness "+marker)


def sample(server,log,cell,index):
    marker=f"H115_ANIMAL_{cell.replace('-','_')}_{index:02}"
    health=("execute "+gate_condition(cell)+" "+lure_condition(cell)
            +" if entity @a[name="+BOT+",gamemode=survival,x=-14,y=69,z=8,dx=1,dy=3,dz=2] if entity "+ANIMAL)
    send(server,"say "+marker+"_BEGIN")
    send(server,health+" run say "+marker+"_HEALTH")
    send(server,"data get entity "+ONE+" Pos")
    send(server,"say "+marker+"_END")
    wait_end(log,server,marker+"_END")
    return snapshot(log,marker)


def run(cell,evidence,out):
    factors=config(cell);out.mkdir(parents=True,exist_ok=True)
    receipt={"schema":"h115-animal-trajectory-screen/v1","cell":cell,"factors":factors,
             "samples":[],"status":"FIRST_RED","gameplay_accepted":False,"animal_generalization":False}
    log=out/"server.log"
    try:
        version=evidence["artifact_version_json"]
        if version["id"]!="26.3" or version["protocol_version"]!=PROTOCOL:
            raise ValueError("version drift")
        with tempfile.TemporaryDirectory(prefix="h114-animal-"+cell+"-") as temp:
            root=Path(temp);jar=root/"server.jar"
            download_verified_server(evidence,jar)
            if hashlib.sha256(jar.read_bytes()).hexdigest()!=SERVER_SHA256: raise ValueError("jar drift")
            receipt["jar_sha256"]=SERVER_SHA256
            write_server_config(root)
            props=root/"server.properties"; raw=props.read_text()
            if "server-port=25571" not in raw or "max-players=4" not in raw: raise ValueError("config drift")
            props.write_text(raw.replace("server-port=25571",f"server-port={PORT}").replace("max-players=4","max-players=1")+"server-ip=127.0.0.1\n")
            server,stream=start(root,jar,log)
            bot=None;botlog=(out/"bot.log").open("x",encoding="utf-8")
            env=dict(os.environ,MC_PORT=str(PORT),H114_READY=str(root/"ready"),H114_DONE=str(root/"done"),H114_TRACE=str(out.resolve()/"packets.ndjson"))
            try:
                wait_server(server)
                build_barn_fixture(server)
                for command in commands(): send(server,command)
                bot=subprocess.Popen(["node",str(Path(__file__).with_name("h114_lure_client.js"))],
                                     env=env,stdout=botlog,stderr=subprocess.STDOUT)
                wait_source(root/"ready",bot,45)
                send(server,f"gamemode survival {BOT}")
                send(server,f"tp {BOT} -13.5 70 9.5 180 0")
                send(server,f"item replace entity {BOT} weapon.mainhand with minecraft:air")
                send(server,'summon minecraft:sheep -13.5 70 3.5 {Tags:["H114Animal"],Age:0,PersistenceRequired:1b}')
                # Initial state, normal AI sheep inside, no bait and closed gate.
                send(server,"execute if entity "+ANIMAL[:-1]+",x=-17,y=69,z=-6,dx=5,dy=3,dz=11] if block -14 70 6 minecraft:oak_fence_gate[open=false] run say H114_ANIMAL_INITIAL")
                wait_end(log,server,"H114_ANIMAL_INITIAL")
                receipt["initial_inside_closed"]=True
                for command in treatment(cell):
                    send(server,command)
                if factors["bait"]:
                    send(server,f"item replace entity {BOT} weapon.mainhand with minecraft:wheat")
                for i in range(20):
                    if bot.poll() is not None: raise RuntimeError("client exited")
                    pos=sample(server,log,cell,i)
                    receipt["samples"].append({"index":i,"position":pos,"outside":pos[2]>=7 and -18<=pos[0]<=-10})
                    time.sleep(.8)
                (root/"done").write_text("done\n")
                if bot.wait(timeout=10)!=0: raise RuntimeError("client exit failure")
                trace=[json.loads(line) for line in (out/"packets.ndjson").read_text().splitlines()]
                if any(p["name"] in ("chat","chat_command","block_place","use_item_on") for p in trace):
                    raise ValueError("unexpected client action")
                receipt["first_outside_sample"]=next((s["index"] for s in receipt["samples"] if s["outside"]),None)
                receipt["outside_observed"]=receipt["first_outside_sample"] is not None
                initial=(-13.5,70,3.5)
                receipt["max_displacement_blocks"]=round(max(math.dist(initial,s["position"]) for s in receipt["samples"]),3)
                receipt["max_z"]=max(s["position"][2] for s in receipt["samples"])
                send(server,"save-all flush");send(server,"stop")
                if server.wait(timeout=45)!=0: raise RuntimeError("server exit failure")
                if factors["barrier"]=="closed" and receipt["outside_observed"]:
                    raise ValueError("closed-pen containment counterexample")
                receipt["status"]="OBSERVATION_COMPLETE"
            finally:
                if bot is not None and bot.poll() is None: bot.kill();bot.wait(timeout=10)
                if server.poll() is None: server.kill();server.wait(timeout=10)
                stream.close();botlog.close()
        if b"/ERROR]:" in log.read_bytes(): raise ValueError("official server error")
    except Exception as exc:
        receipt.update(status="FIRST_RED",error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        if log.exists(): receipt["log_sha256"]=hashlib.sha256(log.read_bytes()).hexdigest()
        (out/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
        print(json.dumps(receipt,sort_keys=True))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cell",required=True,choices=CELLS)
    p.add_argument("--evidence",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    run(a.cell,json.loads(a.evidence.read_text()),a.out)


if __name__=="__main__":main()
