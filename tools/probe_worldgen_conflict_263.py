#!/usr/bin/env python3
"""Public disposable worldgen and concurrent-intervention experiments, Java 26.3."""
from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import hashlib
import json
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from minecraft_rcon_lifecycle import exchange
from minecraft_world_agent import tree_hash
from probe_core_restoration_datapack_26_3 import send, stop_server, wait_for_predicate
from qualify_vanilla_world_artifact_activation_263 import PORT, launch, server_config
from smoke_vanilla_runtime import download_verified_server

VERSION = "26.3"
PROTOCOL = 777
SERVER_HASH = "d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
FOOTPRINT = [(x,z) for x in range(2,7) for z in range(2,7)]
CONTROL = [(x,z) for x in (0,16,32) for z in (0,16,32)]
MODES = ("normal", "flat")
SEEDS = (4242424242, 8675309)
POLICIES = ("unguarded", "value", "epoch")


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


class Rcon:
    def __init__(self, port, secret):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=15)
        self.seq = 1
        rid, typ, _ = exchange(self.socket, self.seq, 3, secret)
        if rid != self.seq or typ != 2:
            self.socket.close()
            raise RuntimeError("RCON_AUTH")
    def call(self, cmd):
        self.seq += 1
        rid, typ, reply = exchange(self.socket, self.seq, 2, cmd)
        require(rid == self.seq and typ == 0, "RCON_RESPONSE")
        return reply
    def close(self):
        self.socket.close()


@contextlib.contextmanager
def rcon(port, secret):
    client = Rcon(port, secret)
    try:
        yield client
    finally:
        client.close()


def reserve_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port = s.getsockname()[1]
    require(port != PORT, "PORT_COLLISION")
    return port


def server_setup(home, evidence, seed, mode):
    info = evidence["artifact_version_json"]
    require(info["id"] == VERSION and info["protocol_version"] == PROTOCOL, "VERSION")
    jar = home / "server.jar"
    download_verified_server(evidence, jar)
    digest = hashlib.sha256(jar.read_bytes()).hexdigest()
    require(digest == SERVER_HASH == evidence["server_artifact"]["sha256"], "ARTIFACT")
    server_config(home)
    port, secret = reserve_port(), secrets.token_hex(24)
    props = dict(line.split("=",1) for line in (home/"server.properties").read_text().splitlines() if "=" in line)
    props.update({"online-mode":"true","white-list":"true","enable-rcon":"true",
                  "rcon.port":str(port),"rcon.password":secret,"level-type":"minecraft:"+mode,
                  "level-seed":str(seed),"pause-when-empty-seconds":"-1"})
    (home/"server.properties").write_text("".join(f"{k}={v}\n" for k,v in props.items()))
    return jar, port, secret, digest


def verify(proc, log, predicate, marker):
    wait_for_predicate(proc,log,predicate=predicate,marker="RDTE_"+marker,timeout=25)


def read_score(client, name, obj):
    reply = client.call(f"scoreboard players get {name} {obj}")
    match = re.search(re.escape(name)+r" has (-?\d+) \["+re.escape(obj)+r"\]", reply)
    require(match is not None, "SCORE_READBACK")
    return int(match.group(1))


def height_profile(client, coords, label, receipt):
    # Native heightmap -> native marker position -> data command -> scoreboard.
    # No terrain approximation or offline dependency.
    points = []
    for i,(x,z) in enumerate(coords):
        tag = f"rdte_h_{i}"
        name = f"#h{i}"
        client.call(f"scoreboard players set {name} rdte_h -999")
        client.call(f"execute positioned {x} 0 {z} positioned over motion_blocking run summon minecraft:marker ~ ~ ~ {{Tags:[\"{tag}\"]}}")
        client.call(f"execute store result score {name} rdte_h run data get entity @e[type=minecraft:marker,tag={tag},limit=1] Pos[1] 1")
        height = read_score(client,name,"rdte_h")
        require(-64 <= height <= 320, "HEIGHT_RANGE")
        client.call(f"kill @e[type=minecraft:marker,tag={tag}]")
        points.append([x,z,height])
    receipt.setdefault("height_profiles",{})[label] = points
    return points


def verify_cells(proc, log, rows, label):
    for i in range(0,len(rows),10):
        pred = "execute "+" ".join(f"if block {x} {y} {z} minecraft:{block}"
                    for x,y,z,block in rows[i:i+10])
        verify(proc,log,pred,f"{label}_{i}")


def worldgen(home, jar, port, secret, evidence, handles, receipt, seed, mode):
    receipt["stage"] = "generate"
    proc,log = launch(home,jar,evidence,"generate",handles)
    with rcon(port,secret) as c:
        seed_reply = c.call("seed")
        require(re.search(r"(?<!\d)"+str(seed)+r"(?!\d)",seed_reply) is not None,"SEED_READBACK")
        receipt["native_seed_verified"] = True
        c.call("forceload add 0 0 32 32")
        verify(proc,log,"execute if loaded 2 70 2 if loaded 32 70 32","TERRAIN_LOADED")
        c.call("scoreboard objectives add rdte_h dummy")
        points = height_profile(c,FOOTPRINT+CONTROL,"initial",receipt)
        heights = points[:len(FOOTPRINT)]
        controls = points[len(FOOTPRINT):]
        top = max(p[2] for p in heights)
        volume = sum(top-h+1 for _,_,h in heights)
        require(-63 <= top <= 316 and volume <= 1600,"TERRAIN_BUDGET")
        receipt.update({"platform_y":top,"foundation_volume":volume,
                        "sample_height_min":min(p[2] for p in points),
                        "sample_height_max":max(p[2] for p in points)})
        receipt["stage"] = "materialize"
        for x,z,h in heights:
            c.call(f"fill {x} {h} {z} {x} {top} {z} minecraft:stone")
        rows = [[x,top,z,"stone"] for x,z in FOOTPRINT]
        features = [[4,top+1,4,"sea_lantern"],[3,top+1,3,"stone_bricks"]]
        for x,y,z,block in features:
            c.call(f"setblock {x} {y} {z} minecraft:{block}")
        rows += features
        # Verify the full generated vertical foundation, not only its top.
        rows += [[x,y,z,"stone"] for x,z,h in heights for y in range(h,top)]
        verify_cells(proc,log,rows,"BUILT")
        receipt["native_cells_verified"] = len(rows)
        require(height_profile(c,CONTROL,"post_build_control",receipt)==controls,"CONTROL_SURFACE_CHANGED")
        receipt["control_surface_preserved"] = True
    require(stop_server(proc)==0,"STOP")
    receipt["initial_stopped_hash"] = tree_hash(home/"world")
    receipt["stage"] = "restart"
    proc,log = launch(home,jar,evidence,"restart",handles)
    verify_cells(proc,log,rows,"RESTART")
    with rcon(port,secret) as c:
        require(height_profile(c,CONTROL,"restart_control",receipt)==controls,"RESTART_CONTROL_CHANGED")
    require(stop_server(proc)==0,"RESTART_STOP")
    receipt["restart_verified"] = True
    receipt["classification"] = "PASS_BOUNDED_TERRAIN_ADAPTATION"


def write_conflict_pack(home):
    pack = home/"world/datapacks/rdte_conflict"
    fn = pack/"data/rdte_conflict/function"
    fn.mkdir(parents=True)
    (pack/"pack.mcmeta").write_text(json.dumps({"pack":{"description":"Public conflict fixture","min_format":[121,0],"max_format":[121,0]}}))
    for actor,block in (("a","gold_block"),("b","diamond_block")):
        (fn/f"{actor}.mcfunction").write_text(
            f"setblock 0 70 0 minecraft:{block}\nscoreboard players add #epoch rdte_c 1\nscoreboard players set #{actor} rdte_c 1\n")


def intent(policy, actor, epoch):
    fn = f"function rdte_conflict:{actor}"
    if policy == "unguarded":
        return fn
    if policy == "value":
        return "execute if block 0 70 0 minecraft:stone run "+fn
    return f"execute if score #epoch rdte_c matches {epoch} if block 0 70 0 minecraft:stone run "+fn


def compete(port, secret, policy, epoch):
    gate = threading.Barrier(2, timeout=10)
    def worker(actor):
        with rcon(port,secret) as c:
            gate.wait()
            start = time.monotonic_ns()
            response = c.call(intent(policy,actor,epoch))
            end = time.monotonic_ns()
            return {"actor":actor,"start_ns":start,"end_ns":end,"response":response[:500]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        a,b = pool.submit(worker,"a"),pool.submit(worker,"b")
        return [a.result(timeout=30),b.result(timeout=30)]


def conflict(home, jar, port, secret, evidence, handles, receipt, policy):
    write_conflict_pack(home)
    receipt["stage"] = "conflict"
    proc,log = launch(home,jar,evidence,"conflict",handles)
    trials = []
    receipt["trials"] = trials
    with rcon(port,secret) as c:
        c.call("forceload add 0 0")
        verify(proc,log,"execute if loaded 0 70 0","CONFLICT_LOADED")
        c.call("scoreboard objectives add rdte_c dummy")
        c.call("setblock 1 70 0 minecraft:emerald_block")
        for i in range(6):
            epoch = 100+10*i
            for cmd in ("setblock 0 70 0 minecraft:stone",f"scoreboard players set #epoch rdte_c {epoch}",
                        "scoreboard players set #a rdte_c 0","scoreboard players set #b rdte_c 0"):
                c.call(cmd)
            verify(proc,log,"execute if block 0 70 0 minecraft:stone if block 1 70 0 minecraft:emerald_block",f"BASE_{i}")
            responses = compete(port,secret,policy,epoch)
            a,b = read_score(c,"#a","rdte_c"),read_score(c,"#b","rdte_c")
            after = read_score(c,"#epoch","rdte_c")
            expected = 2 if policy == "unguarded" else 1
            require(a in (0,1) and b in (0,1) and a+b==expected and after==epoch+expected,"CONCURRENT_OUTCOME")
            if expected==1:
                winner = "gold_block" if a else "diamond_block"
                verify(proc,log,f"execute if block 0 70 0 minecraft:{winner}",f"WIN_{i}")
            else:
                # Final state must be one of the two proposed values.
                winner = None
                for block in ("gold_block","diamond_block"):
                    c.call("scoreboard players set #winner rdte_c 0")
                    c.call(f"execute if block 0 70 0 minecraft:{block} run scoreboard players set #winner rdte_c 1")
                    if read_score(c,"#winner","rdte_c")==1:
                        winner=block
                        break
                require(winner is not None,"UNGUARDED_TARGET")
            verify(proc,log,"execute if block 1 70 0 minecraft:emerald_block",f"SENTINEL_{i}")
            trials.append({"trial":i,"epoch_before":epoch,"epoch_after":after,"ack_a":a,"ack_b":b,
                           "final_block":winner,"concurrent_requests":responses})
        # ABA: an independent controller returned the value to its old state,
        # but the intervention generation has advanced. Replay old intent.
        old_epoch=1000
        for cmd in ("setblock 0 70 0 minecraft:stone",f"scoreboard players set #epoch rdte_c {old_epoch}",
                    "setblock 0 70 0 minecraft:diamond_block","scoreboard players add #epoch rdte_c 1",
                    "setblock 0 70 0 minecraft:stone","scoreboard players add #epoch rdte_c 1",
                    "scoreboard players set #a rdte_c 0"):
            c.call(cmd)
        verify(proc,log,"execute if block 0 70 0 minecraft:stone","ABA_BASE")
        c.call(intent(policy,"a",old_epoch))
        replay = read_score(c,"#a","rdte_c")
        after = read_score(c,"#epoch","rdte_c")
        accepted = policy != "epoch"
        require(replay==int(accepted) and after==old_epoch+2+int(accepted),"ABA_OUTCOME")
        block = "gold_block" if accepted else "stone"
        verify(proc,log,f"execute if block 0 70 0 minecraft:{block} if block 1 70 0 minecraft:emerald_block","ABA_FINAL")
        receipt["aba"]={"old_epoch":old_epoch,"current_epoch_before_replay":old_epoch+2,
                        "replay_ack":replay,"epoch_after":after,"final_block":block,
                        "stale_replay_accepted":accepted}
    require(stop_server(proc)==0,"STOP")
    receipt["stage"]="restart"
    proc,log=launch(home,jar,evidence,"restart",handles)
    verify(proc,log,f"execute if block 0 70 0 minecraft:{block} if block 1 70 0 minecraft:emerald_block","RESTART_CONFLICT")
    with rcon(port,secret) as c:
        require(read_score(c,"#epoch","rdte_c")==after,"RESTART_EPOCH")
    require(stop_server(proc)==0,"RESTART_STOP")
    receipt["restart_verified"]=True
    receipt["classification"]="PASS_BOUNDED_CONFLICT_POLICY"


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--evidence",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--lane",choices=("worldgen","conflict"),required=True)
    parser.add_argument("--seed",type=int,choices=SEEDS,default=SEEDS[0])
    parser.add_argument("--mode",choices=MODES,default="flat")
    parser.add_argument("--policy",choices=POLICIES,default="epoch")
    a=parser.parse_args()
    receipt={"classification":"FAILED_OR_INCOMPLETE","stage":"setup","lane":a.lane,
             "minecraft_version":VERSION,"protocol":PROTOCOL,"seed":a.seed,"mode":a.mode,
             "policy":a.policy,"production_deployment":False,"human_engagement_tested":False,
             "general_atomicity_claimed":False}
    handles=[]
    try:
        evidence=json.loads(a.evidence.read_text())
        with tempfile.TemporaryDirectory(prefix="rdte-worldgen-conflict-") as tmp:
            home=Path(tmp)
            try:
                jar,port,secret,digest=server_setup(home,evidence,a.seed,a.mode)
                receipt["server_sha256"]=digest
                if a.lane=="worldgen":
                    worldgen(home,jar,port,secret,evidence,handles,receipt,a.seed,a.mode)
                else:
                    conflict(home,jar,port,secret,evidence,handles,receipt,a.policy)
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
