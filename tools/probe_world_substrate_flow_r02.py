#!/usr/bin/env python3
"""R02: controlled supply/lock persistence across a loaded chunk boundary.

Two distinct disposable flat saves; eight cells per save, two sequential
processes per save. Controller interventions only, no player/economy claim.
"""
import argparse
import hashlib
import itertools
import json
import random
import re
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from probe_physical_presence_chain_26_3 import PORT, send, wait_server
from smoke_vanilla_runtime import download_verified_server
from probe_world_substrate_flow_r01 import inv

SEEDS = (4242424242, 8675309)
ASSIGNMENT_SEED = 120502
PHASES = ("BASE", "TREAT", "RESTART", "RECOVERY")

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def design(seed):
    rng = random.Random(ASSIGNMENT_SEED ^ seed)
    cells = []
    for x in (10, 15):
        treatments = list(itertools.product((False, True), repeat=2))
        rng.shuffle(treatments)
        for z, (present, locked) in zip((2, 6, 10, 14), treatments):
            cells.append(dict(id=f"X{x}Z{z}", boundary=x==15, present=present,
                              locked=locked, hopper=f"{x} 71 {z}",
                              barrel=f"{x+1} 71 {z}", power=f"{x} 71 {z+1}"))
    return cells

def validate_design(cells):
    assert len(cells) == 8
    assert len({c["id"] for c in cells}) == 8
    assert len({c[k] for c in cells for k in ("hopper","barrel","power")}) == 24
    assert {(c["boundary"],c["present"],c["locked"]) for c in cells} == set(itertools.product((False,True),repeat=3))
    for c in cells:
        h, b = [list(map(int,c[k].split())) for k in ("hopper","barrel")]
        assert c["boundary"] == (h[0]//16 != b[0]//16)
        assert b == [h[0]+1,h[1],h[2]]

def predicate(c, phase):
    locked = c["locked"] and phase != "RECOVERY"
    supplied = c["present"] and phase != "BASE"
    return (f"if block {c['hopper']} minecraft:hopper[facing=east,enabled={str(not locked).lower()}] "
            f"if block {c['barrel']} minecraft:barrel "
            f"if block {c['power']} minecraft:{'redstone_block' if locked else 'air'} "
            + inv(c["hopper"], supplied and locked) + " " + inv(c["barrel"], supplied and not locked))

def port_free():
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1",PORT)) == 0:
            raise RuntimeError("port unexpectedly already listening")

def snapshot(world):
    paths = [world/"level.dat"] + sorted(world.rglob("*.mca"))
    if not paths[0].is_file() or len(paths)<2:
        raise RuntimeError("missing persisted level/region files")
    return {str(p.relative_to(world)):digest(p) for p in paths}

def run_world(root, jar, out, seed, record):
    root.mkdir()
    (root/"eula.txt").write_text("eula=true\n")
    (root/"server.properties").write_text("\n".join([
        "online-mode=false", "server-ip=127.0.0.1", f"server-port={PORT}",
        "level-name=world", "level-type=minecraft:flat", f"level-seed={seed}",
        'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}',
        "view-distance=3", "simulation-distance=3", "generate-structures=false",
        "pause-when-empty-seconds=-1", "enable-rcon=false", "enable-query=false",
        "sync-chunk-writes=true", "max-players=1", "spawn-protection=0", ""]))
    cells=design(seed)
    validate_design(cells)
    identity=seed % 2147483647
    record.update(seed=seed,identity=identity,cells=cells,boots=[],witnesses=[],commands=[])
    for boot in (1,2):
        port_free()
        if boot == 2:
            record["before_restart"]=snapshot(root/"world")
            if record["after_stop"]!=record["before_restart"]:
                raise RuntimeError("stopped save changed before restart")
        name=f"world-{seed}-boot-{boot}.log"
        logfile=out/name
        br=dict(boot=boot,log=name,port=PORT)
        record["boots"].append(br)
        with logfile.open("w",encoding="utf-8") as log:
            proc=subprocess.Popen(["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],
                                  cwd=root,stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,text=True)
            br["pid"]=proc.pid
            def command(cmd):
                record["commands"].append(dict(boot=boot,ordinal=len(record["commands"])+1,command=cmd))
                send(proc,cmd)
            def witness(pred,label):
                start=time.monotonic()
                for attempt in range(1,21):
                    marker=f"FLOW_R02_{seed}_{boot}_{label}_{attempt}"
                    cmd=f"execute {pred} run say {marker}"
                    command(cmd)
                    until=time.monotonic()+0.6
                    while time.monotonic()<until:
                        if proc.poll() is not None:
                            raise RuntimeError("server exited before "+marker)
                        lines=logfile.read_text(encoding="utf-8",errors="replace").splitlines()
                        matches=[l for l in lines if re.search(r"\[Server\] "+re.escape(marker)+r"$",l)]
                        if len(matches)==1:
                            record["witnesses"].append(dict(boot=boot,label=label,marker=marker,
                                predicate=pred,ordinal=len(record["commands"]),attempt=attempt,
                                elapsed_seconds=round(time.monotonic()-start,3)))
                            return
                        if len(matches)>1:
                            raise RuntimeError("duplicate marker "+marker)
                        time.sleep(0.1)
                raise RuntimeError("missing native predicate "+label+": "+pred)
            def phase(p):
                for c in cells:
                    witness(predicate(c,p),c["id"]+"_"+p)
            try:
                status=wait_server(proc,777)
                if status.get("version",{}).get("name")!="26.3":
                    raise RuntimeError("wrong release")
                br["status"]=status
                if boot==1:
                    command("forceload add 0 0 31 15")
                witness("if loaded 10 71 2 if loaded 16 71 2","CHUNKS_READY")
                if boot==1:
                    command("scoreboard objectives add r02_world dummy")
                    command(f"scoreboard players set #world r02_world {identity}")
                witness(f"if score #world r02_world matches {identity}","WORLD_ID")
                if boot==1:
                    command("fill 0 70 0 31 70 15 minecraft:stone")
                    command("fill 0 71 0 31 73 15 minecraft:air")
                    for c in cells:
                        command(f"setblock {c['barrel']} minecraft:barrel")
                        command(f"setblock {c['hopper']} minecraft:hopper[facing=east]")
                        if c["locked"]:
                            command(f"setblock {c['power']} minecraft:redstone_block")
                    phase("BASE")
                    for c in cells:
                        if c["present"]:
                            command(f"item replace block {c['hopper']} container.0 with minecraft:iron_ingot 1")
                    phase("TREAT")
                else:
                    # No setup/restore/forceload/score write after restart; inspect original save.
                    phase("RESTART")
                    for c in cells:
                        if c["locked"]:
                            command(f"setblock {c['power']} minecraft:air")
                    phase("RECOVERY")
                command("save-all flush")
                command("stop")
                br["exit_code"]=proc.wait(timeout=45)
                if br["exit_code"]!=0:
                    raise RuntimeError("nonzero shutdown")
            finally:
                if proc.poll() is None:
                    try:
                        send(proc,"stop")
                        proc.wait(timeout=20)
                    except Exception:
                        proc.kill()
                        proc.wait(timeout=10)
        br["sha256"]=digest(logfile)
        br["error_lines"]=[l for l in logfile.read_text(errors="replace").splitlines() if "/ERROR]" in l]
        if br["error_lines"]:
            raise RuntimeError("server ERROR log")
        port_free()
        if boot==1:
            record["after_stop"]=snapshot(root/"world")
    if len(record["witnesses"])!=36:
        raise RuntimeError("expected 32 state and 4 readiness/identity witnesses")
    record["result"]="PASS_BOUNDED"

def run(evidence,out):
    out.mkdir(parents=True,exist_ok=True)
    receipt=dict(schema="world-substrate.resource-flow.r02",worlds=[],result="NOT_RUN",
                 assignment_seed=ASSIGNMENT_SEED,limitations=[
                     "horizontal east-facing hopper, both endpoint chunks force-loaded",
                     "two flat save seeds, not broad terrain or unloaded-chunk inference",
                     "controller supplies/interrupts/recovers; no embodied or economy acceptance"])
    start=time.monotonic()
    try:
        ev=json.loads(evidence.read_text())
        info=ev["artifact_version_json"]
        if (info["id"],info["protocol_version"],info["world_version"])!=("26.3",777,5023):
            raise RuntimeError("wrong version identity")
        receipt["release"]=info
        with tempfile.TemporaryDirectory(prefix="substrate-flow-r02-") as td:
            root=Path(td)
            jar=root/"server.jar"
            download_verified_server(ev,jar)
            receipt["server_sha256"]=digest(jar)
            if receipt["server_sha256"]!=ev["server_artifact"]["sha256"]:
                raise RuntimeError("server hash mismatch")
            for seed in SEEDS:
                rec=dict(result="RED")
                receipt["worlds"].append(rec)
                run_world(root/f"w-{seed}",jar,out,seed,rec)
        receipt["result"]="PASS_BOUNDED"
    except Exception as exc:
        receipt["result"]="RED"
        receipt["error"]=repr(exc)
        raise
    finally:
        receipt["elapsed_seconds"]=round(time.monotonic()-start,3)
        (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.evidence,a.out)
