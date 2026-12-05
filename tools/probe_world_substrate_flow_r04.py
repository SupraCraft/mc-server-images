#!/usr/bin/env python3
"""R04 two native hopper topologies, fixed supply allocation and lock recovery."""
import argparse
import hashlib
import itertools
import json
import random
import re
import subprocess
import tempfile
import time
from pathlib import Path
from probe_physical_presence_chain_26_3 import PORT, send, wait_server
from smoke_vanilla_runtime import download_verified_server

SEED=120504
PHASES=("BASE","TREAT","RECOVERY")

def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def design():
    rng=random.Random(SEED); cells=[]
    for block,x in enumerate((5,12)):
        treatments=list(itertools.product((False,True),repeat=2));rng.shuffle(treatments)
        for z,(parallel,locked) in zip((2,6,10,14),treatments):
            cells.append(dict(id=f"B{block}Z{z}",block=block,x=x,z=z,parallel=parallel,locked=locked,
              left_up=f"{x-2} 70 {z}",left_down=f"{x-1} 70 {z}",right_up=f"{x+2} 70 {z}",
              right_down=f"{x+1} 70 {z}",dest=f"{x} 70 {z}",power=f"{x-1} 70 {z+1}"))
    assert len({c[k] for c in cells for k in ("left_up","left_down","right_up","right_down","dest","power")})==48
    return cells

def inv(pos,n):
    if n: return f'if data block {pos} Items[{{id:"minecraft:iron_ingot",count:{n}}}] unless data block {pos} Items[1]'
    return f"unless data block {pos} Items[0]"

def hopper(pos,facing,enabled=True):
    return f"if block {pos} minecraft:hopper[facing={facing},enabled={str(enabled).lower()}]"

def target(c,phase):
    locked=c["locked"] and phase!="RECOVERY"
    held=(1 if c["parallel"] else 2) if locked and phase=="TREAT" else 0
    dest=0 if phase=="BASE" else 2-held
    return (0,held,0,0,dest)

def predicate(c,phase):
    locked=c["locked"] and phase!="RECOVERY"
    a,b,d,e,f=target(c,phase)
    terms=[hopper(c["left_up"],"east"),hopper(c["left_down"],"east",not locked),
           f"if block {c['dest']} minecraft:barrel",f"if block {c['power']} minecraft:{'redstone_block' if locked else 'air'}",
           inv(c["left_up"],a),inv(c["left_down"],b),inv(c["dest"],f)]
    if c["parallel"]:
        terms.extend([hopper(c["right_up"],"west"),hopper(c["right_down"],"west"),
                      inv(c["right_up"],d),inv(c["right_down"],e)])
    else:
        terms.extend([f"if block {c['right_up']} minecraft:air",f"if block {c['right_down']} minecraft:air"])
    return " ".join(terms)

def setup(c):
    cmds=[f"setblock {c['dest']} minecraft:barrel",f"setblock {c['left_up']} minecraft:hopper[facing=east]",
          f"setblock {c['left_down']} minecraft:hopper[facing=east]"]
    if c["parallel"]:
        cmds += [f"setblock {c['right_up']} minecraft:hopper[facing=west]",f"setblock {c['right_down']} minecraft:hopper[facing=west]"]
    if c["locked"]:cmds.append(f"setblock {c['power']} minecraft:redstone_block")
    return cmds

def supply(c):
    s=[f"item replace block {c['left_up']} container.0 with minecraft:iron_ingot {1 if c['parallel'] else 2}"]
    if c["parallel"]:s.append(f"item replace block {c['right_up']} container.0 with minecraft:iron_ingot 1")
    return s

def run(evidence,out):
    out.mkdir(parents=True,exist_ok=True);log=out/"server.log"
    cells=design()
    r=dict(schema="world-substrate.resource-flow.r04",result="RED",cells=cells,assignment_seed=SEED,
           world_seed=4242424242,commands=[],witnesses=[],limits=[
               "one loaded chunk, two spatial blocks, one flat save",
               "controller setup/injection/interruption; no embodied or autonomous rerouting proof",
               "fixed split source allocation; two vs four hoppers, not equal material cost or throughput",
               "no stock-client, human, restart or economy qualification"])
    start=time.monotonic()
    try:
        ev=json.loads(evidence.read_text());info=ev["artifact_version_json"]
        assert (info["id"],info["protocol_version"],info["world_version"])==("26.3",777,5023)
        r["release"]=info
        with tempfile.TemporaryDirectory(prefix="substrate-r04-") as td:
            root=Path(td);jar=root/"server.jar";download_verified_server(ev,jar)
            r["server_sha256"]=hash_file(jar)
            assert r["server_sha256"]==ev["server_artifact"]["sha256"]
            (root/"eula.txt").write_text("eula=true\n")
            (root/"server.properties").write_text("\n".join([
                "online-mode=false","white-list=false","enforce-whitelist=false","server-ip=127.0.0.1",
                f"server-port={PORT}","level-type=minecraft:flat","level-seed=4242424242",
                'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}',
                "view-distance=3","simulation-distance=3","generate-structures=false","pause-when-empty-seconds=-1",
                "enable-rcon=false","enable-query=false","sync-chunk-writes=true","max-players=1","spawn-protection=0",""]))
            with log.open("w",encoding="utf-8") as stream:
                server=subprocess.Popen(["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],cwd=root,stdin=subprocess.PIPE,stdout=stream,stderr=subprocess.STDOUT,text=True)
                def command(s):
                    r["commands"].append(s);send(server,s)
                def witness(label,pred):
                    for attempt in range(1,21):
                        marker=f"FLOW_R04_{label}_{attempt}"
                        command(f"execute {pred} run say {marker}")
                        until=time.monotonic()+.6
                        while time.monotonic()<until:
                            lines=log.read_text(errors="replace").splitlines()
                            n=sum(bool(re.search(r"\[Server\] "+re.escape(marker)+r"$",line)) for line in lines)
                            if n==1:
                                r["witnesses"].append(dict(label=label,predicate=pred,marker=marker,attempt=attempt,ordinal=len(r["commands"])))
                                return
                            if n>1 or server.poll() is not None:raise RuntimeError("duplicate or dead server "+marker)
                            time.sleep(.1)
                    raise RuntimeError("missing native predicate "+label+" "+pred)
                def phase(p):
                    for c in cells:witness(c["id"]+"_"+p,predicate(c,p))
                try:
                    r["status"]=wait_server(server,777)
                    assert r["status"]["version"]["name"]=="26.3"
                    command("forceload add 0 0 15 15")
                    witness("READY","if loaded 5 70 2 if loaded 12 70 14")
                    command("fill 0 69 0 15 69 15 minecraft:stone")
                    command("fill 0 70 0 15 73 15 minecraft:air")
                    for c in cells:
                        for s in setup(c):command(s)
                    phase("BASE")
                    for c in cells:
                        for s in supply(c):command(s)
                    phase("TREAT")
                    for c in cells:
                        if c["locked"]:command(f"setblock {c['power']} minecraft:air")
                    phase("RECOVERY")
                    command("save-all flush");command("stop")
                    r["exit_code"]=server.wait(timeout=45)
                    assert r["exit_code"]==0
                finally:
                    if server.poll() is None:
                        try:send(server,"stop");server.wait(timeout=20)
                        except Exception:server.kill();server.wait(timeout=10)
        lines=log.read_text(errors="replace").splitlines()
        assert len(r["witnesses"])==25 and all(sum(l.endswith("[Server] "+v["marker"]) for l in lines)==1 for v in r["witnesses"])
        assert not any("/ERROR]" in l for l in lines)
        assert sum("Saved the game" in l for l in lines)==sum("Stopping server" in l for l in lines)==1
        r["result"]="PASS_BOUNDED"
    except Exception as e:
        r["error"]=repr(e);raise
    finally:
        r["elapsed_seconds"]=round(time.monotonic()-start,3)
        if log.exists():r["server_log_sha256"]=hash_file(log)
        (out/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
        print(json.dumps({k:v for k,v in r.items() if k not in ("commands","witnesses","cells")},sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.evidence,a.out)
