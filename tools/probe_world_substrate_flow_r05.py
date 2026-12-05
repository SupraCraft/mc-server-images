#!/usr/bin/env python3
"""R05 exact finite storage/backpressure and lock recovery, native Java 26.3."""
import argparse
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
from probe_world_substrate_flow_r04 import hash_file, hopper, inv

SEED=120505
PHASES=("BASE","TREAT","RELEASE","RECOVERY")

def design():
    rng=random.Random(SEED)
    cells=[]
    for block,offset in enumerate((0,16)):
        treatments=list(itertools.product(range(3),(False,True)))
        rng.shuffle(treatments)
        for (x,z),(capacity,locked) in zip(itertools.product((offset+3,offset+10),(3,8,13)),treatments):
            cells.append(dict(id=f"B{block}X{x}Z{z}",block=block,capacity=capacity,locked=locked,
              source=f"{x-1} 70 {z}",dest=f"{x} 70 {z}",power=f"{x-1} 70 {z+1}"))
    assert len({c[k] for c in cells for k in ("source","dest","power")})==36
    return cells

def counts(c,phase):
    initial=64-c["capacity"]
    moved=0 if c["locked"] else min(2,c["capacity"])
    held=2-moved
    consumed=initial+moved-62
    if phase=="BASE": return 0,initial,0,c["locked"]
    if phase=="TREAT": return held,initial+moved,0,c["locked"]
    if phase=="RELEASE":
        return (held,62,consumed,True) if c["locked"] else (0,62+held,consumed,False)
    if phase=="RECOVERY": return 0,62+held,consumed,False
    raise ValueError(phase)

def dest_pred(pos,n):
    # Explicit slot identities and cardinality, not only an existence test.
    terms=[f"if block {pos} minecraft:barrel",
           f'if data block {pos} Items[{{Slot:0b,id:"minecraft:iron_ingot",count:{n}}}]',
           f"if data block {pos} Items[26]",f"unless data block {pos} Items[27]"]
    terms.extend(f'if data block {pos} Items[{{Slot:{i}b,id:"minecraft:cobblestone",count:64}}}]' for i in range(1,27))
    return " ".join(terms)

def predicate(c,phase):
    src,dest,removed,locked=counts(c,phase)
    total=64-c["capacity"]+(0 if phase=="BASE" else 2)
    if src+dest+removed!=total: raise ValueError("conservation")
    return " ".join([hopper(c["source"],"east",not locked),
          f"if block {c['power']} minecraft:{'redstone_block' if locked else 'air'}",
          inv(c["source"],src),dest_pred(c["dest"],dest)])

def setup(c):
    cmds=[f"setblock {c['dest']} minecraft:barrel",
          f"setblock {c['source']} minecraft:hopper[facing=east]",
          f"item replace block {c['dest']} container.0 with minecraft:iron_ingot {64-c['capacity']}"]
    cmds.extend(f"item replace block {c['dest']} container.{i} with minecraft:cobblestone 64" for i in range(1,27))
    if c["locked"]:cmds.append(f"setblock {c['power']} minecraft:redstone_block")
    return cmds

def run(evidence,out):
    out.mkdir(parents=True,exist_ok=True);log=out/"server.log"
    cells=design()
    r=dict(schema="world-substrate.resource-flow.r05",result="RED",cells=cells,assignment_seed=SEED,
           world_seed=4242424242,commands=[],witnesses=[],limits=[
             "two spatial blocks in one flat save, endpoints loaded",
             "controlled inventory seeding and withdrawal, not ordinary player or automatic consumer",
             "two iron units, full cobblestone filler stacks, no throughput or timing inference",
             "no stock-client, human, restart, broader settlement or economy admission"])
    start=time.monotonic()
    try:
        ev=json.loads(evidence.read_text());info=ev["artifact_version_json"]
        assert (info["id"],info["protocol_version"],info["world_version"])==("26.3",777,5023)
        r["release"]=info
        with tempfile.TemporaryDirectory(prefix="substrate-r05-") as td:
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
                    for attempt in range(1,26):
                        marker=f"FLOW_R05_{label}_{attempt}"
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
                    for c in cells:
                        try: witness(c["id"]+"_"+p,predicate(c,p))
                        except Exception:
                            command(f"data get block {c['source']} Items")
                            command(f"data get block {c['dest']} Items")
                            time.sleep(.5)
                            raise
                try:
                    r["status"]=wait_server(server,777)
                    assert r["status"]["version"]["name"]=="26.3"
                    command("forceload add 0 0 31 15")
                    witness("READY","if loaded 3 70 3 if loaded 26 70 13")
                    command("fill 0 69 0 31 69 15 minecraft:stone")
                    command("fill 0 70 0 31 73 15 minecraft:air")
                    for c in cells:
                        for s in setup(c):command(s)
                    phase("BASE")
                    for c in cells:command(f"item replace block {c['source']} container.0 with minecraft:iron_ingot 2")
                    phase("TREAT")
                    for c in cells:
                        if counts(c,"RELEASE")[2]:
                            command(f"item replace block {c['dest']} container.0 with minecraft:iron_ingot 62")
                    phase("RELEASE")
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
        assert len(r["witnesses"])==49 and all(sum(l.endswith("[Server] "+v["marker"]) for l in lines)==1 for v in r["witnesses"])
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
