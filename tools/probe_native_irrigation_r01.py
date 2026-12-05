#!/usr/bin/env python3
"""Public-safe native irrigation experiment: compare concealment and vertical/range limits.
Controller setup/interventions only. No fictional corpus, player, crop yield or product claim.
"""
import argparse
import hashlib
import json
import random
import re
import subprocess
import tempfile
import time
from pathlib import Path
from probe_physical_presence_chain_26_3 import PORT, send, wait_server
from smoke_vanilla_runtime import download_verified_server

MODES=("open_near","covered_near","below","far","absent")
SEED=120503
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def design():
    rng=random.Random(SEED)
    cells=[]
    for row,z in enumerate((4,20)):
        modes=list(MODES);rng.shuffle(modes)
        for col,mode in enumerate(modes):
            x=4+16*col
            dx=5 if mode=="far" else 2
            y=69 if mode=="below" else 70
            cells.append(dict(id=f"R{row}C{col}",row=row,mode=mode,x=x,z=z,
                farm=f"{x} 70 {z}",crop=f"{x} 71 {z}",water=f"{x+dx} {y} {z}",
                top=f"{x+dx} 71 {z}",wet=mode in ("open_near","covered_near")))
    return cells

def validate(cells):
    if len(cells)!=10 or len({c["id"] for c in cells})!=10:
        raise ValueError("cell count")
    for row in (0,1):
        if {c["mode"] for c in cells if c["row"]==row}!=set(MODES):
            raise ValueError("treatment coverage")
    for c in cells:
        if c["x"]%16!=4 or c["z"]%16!=4 or c["x"]<4 or c["x"]>68 or c["z"] not in (4,20):
            raise ValueError("cell separation")
    return cells

def exact(proc,log,predicate,label,receipt,timeout=22):
    start=time.monotonic()
    for attempt in range(1,1+int(timeout/0.55)):
        marker=f"IRR_R01_{label}_{attempt}"
        command=f"execute {predicate} run say {marker}"
        send(proc,command)
        end=time.monotonic()+0.55
        while time.monotonic()<end:
            if proc.poll() is not None:
                raise RuntimeError("native process exited")
            lines=log.read_text(encoding="utf-8",errors="replace").splitlines()
            count=sum(bool(re.search(r"\[Server\] "+re.escape(marker)+r"$",l)) for l in lines)
            if count==1:
                receipt["witnesses"].append(dict(label=label,marker=marker,predicate=predicate,
                    command=command,attempt=attempt,elapsed_seconds=round(time.monotonic()-start,3)))
                return
            if count>1:
                raise RuntimeError("duplicate exact witness "+marker)
            time.sleep(.1)
        if time.monotonic()-start>=timeout:
            break
    raise RuntimeError("missing exact predicate "+label+": "+predicate)

def pred(c,phase):
    wet=phase=="BASE" or (phase in ("SUPPLIED","RESTORED") and c["wet"])
    supplied=phase in ("SUPPLIED","RESTORED") and c["mode"]!="absent"
    block="water[level=0]" if supplied else "stone"
    top="stone" if c["mode"]=="covered_near" else "air"
    return (f"if block {c['farm']} minecraft:farmland[moisture={7 if wet else 0}] "
            f"if block {c['crop']} minecraft:wheat[age=7] "
            f"if block {c['water']} minecraft:{block} "
            f"if block {c['top']} minecraft:{top}")

def run(evidence,out):
    out.mkdir(parents=True,exist_ok=True)
    logfile=out/"native-console.log"
    cells=validate(design())
    r=dict(schema="native-irrigation-r01",result="NOT_RUN",cells=cells,assignment_seed=SEED,
           world_seed=4242424242,witnesses=[],interventions=[],limitations=[
             "two spatial blocks in one forced-loaded flat world, not independent saves",
             "controlled mature wheat retention and hydration; no crop growth or water conservation claim",
             "accelerated random ticks, controller setup; no ordinary player or persistence proof"])
    start=time.monotonic()
    try:
        ev=json.loads(evidence.read_text())
        info=ev["artifact_version_json"]
        if (info["id"],info["protocol_version"],info["world_version"])!=("26.3",777,5023):
            raise ValueError("version identity")
        r["release"]=info
        with tempfile.TemporaryDirectory(prefix="native-irrigation-r01-") as td:
            root=Path(td);jar=root/"server.jar"
            download_verified_server(ev,jar)
            r["server_sha256"]=sha(jar)
            if r["server_sha256"]!=ev["server_artifact"]["sha256"]:
                raise RuntimeError("server hash")
            (root/"eula.txt").write_text("eula=true\n")
            (root/"server.properties").write_text("\n".join([
                "online-mode=false","server-ip=127.0.0.1",f"server-port={PORT}",
                "level-type=minecraft:flat","level-seed=4242424242",
                'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}',
                "view-distance=3","simulation-distance=3","generate-structures=false",
                "pause-when-empty-seconds=-1","enable-rcon=false","enable-query=false",
                "sync-chunk-writes=true","max-players=1","spawn-protection=0",""]))
            with logfile.open("w",encoding="utf-8") as log:
                proc=subprocess.Popen(["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],
                    cwd=root,stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,text=True)
                def command(s):
                    r["interventions"].append(s)
                    send(proc,s)
                def w(p,l):
                    exact(proc,logfile,p,l,r)
                def phase(p):
                    # Dry controls first: they start at 7 and must actually lose hydration.
                    for c in sorted(cells,key=lambda c:c["wet"]):
                        w(pred(c,p),c["id"]+"_"+p)
                def speed(n,label):
                    command(f"gamerule random_tick_speed {n}")
                    command("execute store result score #speed irr_r01 run gamerule random_tick_speed")
                    w(f"if score #speed irr_r01 matches {n}","SPEED_"+label)
                try:
                    r["status"]=wait_server(proc,777)
                    if r["status"]["version"]["name"]!="26.3":raise RuntimeError("wrong runtime")
                    command("forceload add 0 0 79 31")
                    for c in cells:w("if loaded "+c["farm"],c["id"]+"_LOADED")
                    command("scoreboard objectives add irr_r01 dummy")
                    speed(0,"FROZEN")
                    command("weather clear 1000000")
                    for c in cells:
                        x,z=c["x"],c["z"]
                        command(f"fill {x-3} 68 {z-3} {x+7} 70 {z+3} minecraft:stone")
                        command(f"fill {x-3} 71 {z-3} {x+7} 73 {z+3} minecraft:air")
                        command(f"setblock {c['farm']} minecraft:farmland[moisture=7]")
                        command(f"setblock {c['crop']} minecraft:wheat[age=7]")
                        if c["mode"]=="covered_near":command(f"setblock {c['top']} minecraft:stone")
                    phase("BASE")
                    for c in cells:
                        if c["mode"]!="absent":command(f"setblock {c['water']} minecraft:water[level=0]")
                    speed(512,"ACCELERATED")
                    phase("SUPPLIED")
                    # Intervene on the water ONLY, never directly write moisture after BASE.
                    for c in cells:
                        if c["mode"]!="absent":command(f"setblock {c['water']} minecraft:stone")
                    phase("INTERRUPTED")
                    for c in cells:
                        if c["mode"]!="absent":command(f"setblock {c['water']} minecraft:water[level=0]")
                    # Require wet controls actually rehydrate; dry controls remain dry.
                    for c in sorted(cells,key=lambda c:not c["wet"]):
                        w(pred(c,"RESTORED"),c["id"]+"_RESTORED")
                    speed(3,"DEFAULT")
                    command("stop")
                    if proc.wait(timeout=45)!=0:raise RuntimeError("nonzero stop")
                finally:
                    if proc.poll() is None:
                        try:send(proc,"stop");proc.wait(timeout=20)
                        except Exception:proc.kill();proc.wait(timeout=10)
        lines=logfile.read_text(errors="replace").splitlines()
        r["server_errors"]=[l for l in lines if "/ERROR]" in l]
        if r["server_errors"] or len(r["witnesses"])!=53:
            raise RuntimeError("server errors or missing witnesses")
        if not any("Stopping server" in l for l in lines):raise RuntimeError("missing stop")
        for v in r["witnesses"]:
            if sum(l.endswith("[Server] "+v["marker"]) for l in lines)!=1:
                raise RuntimeError("missing/duplicate selected raw marker")
        r["result"]="PASS_BOUNDED"
    except Exception as exc:
        r["result"]="RED";r["error"]=repr(exc)
        raise
    finally:
        r["elapsed_seconds"]=round(time.monotonic()-start,3)
        if logfile.exists():r["console_sha256"]=sha(logfile)
        (out/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
        print(json.dumps({k:v for k,v in r.items() if k not in ("witnesses","interventions")},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.evidence,a.out)
