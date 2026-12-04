#!/usr/bin/env python3
"""H116 public sheep-clearance DOE: gate state x stationary lure distance.
Each runner block contains every treatment; fresh world, one adult sheep.
Clearance is an inference from official positions and exact-version registry width,
not an independent native AABB measurement or population qualification.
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

BARRIERS=("closed","open_gate")
DISTANCES={"near":9.5,"far":11.5}
CELLS=tuple(f"{barrier}-{distance}" for barrier in BARRIERS for distance in DISTANCES)
GATE_EDGE_Z=7.0
CLEARANCE_MARGIN=.05
BOT="SupraCraftLure"
ANIMAL="@e[type=minecraft:sheep,tag=H114Animal]"
ONE=ANIMAL[:-1]+",limit=1]"
INFO=re.compile(r"^\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: \[Not Secure\] \[Server\] (.*)$")


def config(cell):
    if cell not in CELLS: raise ValueError("invalid cell")
    barrier,distance=cell.rsplit("-",1)
    return {"barrier":barrier,"distance":distance,"lure_z":DISTANCES[distance],"bait":True}


def treatment(cell):
    return [] if config(cell)["barrier"]=="closed" else ["setblock -14 70 6 minecraft:oak_fence_gate[facing=south,open=true]"]


def gate_condition(cell):
    return "if block -14 70 6 minecraft:oak_fence_gate[open="+str(config(cell)["barrier"]=="open_gate").lower()+"]"


def width_evidence():
    # Independent exact-version data from the pinned client stack, not a
    # native server AABB measurement. Do not silently substitute another version.
    code="""const d=require('minecraft-data')('26.3'); const e=d.entitiesByName.sheep;
console.log(JSON.stringify({version:d.version.minecraftVersion,protocol:d.version.version,
name:e.name,width:e.width,height:e.height}));"""
    value=json.loads(subprocess.check_output(["node","-e",code],text=True,timeout=20))
    if value.get("version")!="26.3" or value.get("protocol")!=777 or value.get("name")!="sheep":
        raise ValueError("registry identity mismatch")
    for key in ("width","height"):
        if type(value.get(key)) not in (int,float) or not math.isfinite(value[key]) or not 0<value[key]<3:
            raise ValueError("registry dimensions unavailable")
    return value


def clearance(pos,width):
    # Complete front-edge clearance proxy. Width is the full horizontal width.
    # Require the animal center to remain in the one-block gate's X corridor.
    return (pos[2]>=GATE_EDGE_Z+width/2+CLEARANCE_MARGIN
            and -14<=pos[0]<=-13 and 69.8<=pos[1]<=70.2)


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
    marker=f"H116_ANIMAL_{cell.replace('-','_')}_{index:02}"
    z=config(cell)["lure_z"]
    health=("execute "+gate_condition(cell)+" if items entity "+BOT+" weapon.mainhand minecraft:wheat"
            +f" if entity @a[name={BOT},gamemode=survival,x=-14,y=69,z={int(z)},dx=1,dy=3,dz=1] if entity "+ANIMAL)
    send(server,"say "+marker+"_BEGIN")
    send(server,health+" run say "+marker+"_HEALTH")
    send(server,"data get entity "+ONE+" Pos")
    send(server,"say "+marker+"_END")
    wait_end(log,server,marker+"_END")
    return snapshot(log,marker)


def run(cell,evidence,out,block):
    factors=config(cell);out.mkdir(parents=True,exist_ok=True)
    receipt={"schema":"h116-animal-clearance-doe/v1","cell":cell,"block":block,"factors":factors,
             "samples":[],"status":"FIRST_RED","gameplay_accepted":False,"animal_generalization":False}
    log=out/"server.log"
    try:
        dims=width_evidence()
        receipt["registry_dimensions"]=dims
        receipt["required_center_z"]=GATE_EDGE_Z+dims["width"]/2+CLEARANCE_MARGIN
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
                send(server,f"tp {BOT} -13.5 70 {factors['lure_z']} 180 0")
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
                    receipt["samples"].append({"index":i,"position":pos,"outside":pos[2]>=7 and -18<=pos[0]<=-10,
                        "clearance_proxy":clearance(pos,dims["width"])})
                    time.sleep(.8)
                (root/"done").write_text("done\n")
                if bot.wait(timeout=10)!=0: raise RuntimeError("client exit failure")
                trace=[json.loads(line) for line in (out/"packets.ndjson").read_text().splitlines()]
                if any(p["name"] in ("chat","chat_command","block_place","use_item_on") for p in trace):
                    raise ValueError("unexpected client action")
                receipt["first_outside_sample"]=next((s["index"] for s in receipt["samples"] if s["outside"]),None)
                receipt["outside_observed"]=receipt["first_outside_sample"] is not None
                receipt["first_clearance_proxy_sample"]=next((s["index"] for s in receipt["samples"] if s["clearance_proxy"]),None)
                receipt["clearance_proxy_observed"]=receipt["first_clearance_proxy_sample"] is not None
                receipt["native_aabb_measured"]=False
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
    p.add_argument("--block",required=True,choices=(0,1),type=int)
    a=p.parse_args()
    run(a.cell,json.loads(a.evidence.read_text()),a.out,a.block)


if __name__=="__main__":main()
