#!/usr/bin/env python3
"""H108 physical usable pen: ordinary real client opens gate and crosses it.

Only fresh public 26.3 disposable-world source. Does not prove animal pathing
or stock vanilla-client/HIL, human visual design, or the private Lantern story.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
import subprocess
import tempfile
import time

from probe_named_place_visual_26_3 import (
    build_barn_fixture,write_server_config,send,
)
from h108_redroof_v2_candidate import (
    commands,SERVER_SHA256,
)
from smoke_vanilla_runtime import download_verified_server,status_query

PORT=25581
PROTOCOL=777
SCHEMA="supracraft-h108-real-pen-player/v1"
BOT="SupraCraftPen"
MARKER="H108_LEFT_GATE_PLAYER_INSIDE"


def start(root,jar,logpath):
    h=logpath.open("w+",encoding="utf-8")
    proc=subprocess.Popen(
        ["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],
        cwd=root,stdin=subprocess.PIPE,stdout=h,stderr=subprocess.STDOUT,text=True,
    )
    return proc,h


def wait_server(proc,timeout=140):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if proc.poll() is not None:
            raise RuntimeError("OFFICIAL_SERVER_EXITED_EARLY:"+str(proc.returncode))
        try:
            status=status_query("127.0.0.1",PORT,PROTOCOL)
            if int(status.get("version",{}).get("protocol",-1))==PROTOCOL:
                return
        except (OSError,ValueError,EOFError):
            pass
        time.sleep(0.5)
    raise RuntimeError("OFFICIAL_SERVER_READINESS_EXPIRED")


def wait_source(path,proc,timeout=35):
    start=time.monotonic()
    while time.monotonic()-start<timeout:
        if path.is_file():
            return
        if proc.poll() is not None:
            raise RuntimeError("CLIENT_EXITED_BEFORE_EXPECTED_SOURCE:"+path.name+":"+str(proc.returncode))
        time.sleep(0.25)
    raise RuntimeError("CLIENT_SOURCE_WITNESS_TIMEOUT:"+path.name)


def exact_marker(log, marker):
    prefix = r"\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: \[Not Secure\] \[Server\] "
    return any(re.fullmatch(prefix + re.escape(marker), line) for line in log.splitlines())


def wait_marker(logpath, proc, marker, predicate, timeout=14):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        send(proc, predicate + " run say " + marker)
        time.sleep(0.5)
        if exact_marker(logpath.read_text(encoding="utf-8", errors="replace"), marker):
            return round(time.monotonic() - start, 3)
    raise RuntimeError("OFFICIAL_MARKER_MISSING:" + marker)


def verify_result(data, rc, packets, official_closed, official_inside):
    if not isinstance(data,dict) or data.get("schema")!="supracraft-h108-pen-player/v1":
        raise ValueError("CLIENT_SCHEMA_UNTRUSTED")
    if data.get("requested_version")!="26.3" or data.get("negotiated_version")!="26.3" or data.get("protocol")!=PROTOCOL:
        raise ValueError("CLIENT_VERSION_OR_PROTOCOL_CHANGED")
    if data.get("player") != BOT or data.get("connected") is not True:
        raise ValueError("CLIENT_IDENTITY_OR_CONNECTION_MISSING")
    if data.get("mode")!="unprivileged_real_client_gate_activation" or data.get("placed_or_teleported_by_bot") is not False:
        raise ValueError("CLIENT_ACTOR_AUTHORITY_FORGED")
    if rc!=0 or data.get("error") or data.get("kicked"):
        raise ValueError("CLIENT_SOURCE_INTERACTION_ERROR")
    if data.get("gate_before") is not False or data.get("gate_after") is not True:
        raise ValueError("NO_PLAYER_GATE_TRANSITION")
    if data.get("inside") is not True or data.get("server_position_witness") is not True:
        raise ValueError("NO_REAL_PLAYER_INSIDE_OFFICIAL_WITNESS")
    if data.get("stock_client") is not False or data.get("private_lantern") is not False:
        raise ValueError("IMPROPER_STOCK_OR_STORY_SELF_PROMOTION")
    if official_closed is not True or official_inside is not True:
        raise ValueError("OFFICIAL_WITNESS_MISSING")
    start, end = data.get("start"), data.get("end")
    for pos in (start, end):
        if not (isinstance(pos, list) and len(pos) == 3 and
                all(type(v) in (int,float) and -1000 < v < 1000 for v in pos)):
            raise ValueError("INVALID_PLAYER_POSITION")
    if not (abs(start[0]+13.5) <= .35 and 7 <= start[2] <= 11 and
            abs(end[0]+13.5) < .8 and 1 <= end[2] < 5 and
            69.8 <= start[1] <= 71 and 69.8 <= end[1] <= 71 and
            abs(end[1]-start[1]) <= .5):
        raise ValueError("PLAYER_POSITION_NOT_BOUNDED_PEN_ENTRY")
    if not isinstance(packets,list) or any(p.get("name") in {"chat","chat_command"} for p in packets):
        raise ValueError("CLIENT_COMMAND_OR_TRACE_INVALID")
    activations = [p for p in packets if p.get("name") in {"block_place","use_item_on"}
                   and p.get("data",{}).get("location")=={"x":-14,"y":70,"z":6}]
    if len(activations)!=1:
        raise ValueError("EXPECTED_ONE_REAL_GATE_ACTIVATION_PACKET")
    # Derived from verified pre/post client states and separate official predicates.
    return {"start":start,"end":end,
            "gate_transition":data["gate_before"] is False and data["gate_after"] is True,
            "actual_open_after":data["gate_after"],
            "activation_packets":len(activations),"server_witness":True}


def run(evidence, raw_dir):
    v=evidence.get("artifact_version_json",{})
    if v.get("id")!="26.3" or int(v.get("protocol_version",-1))!=PROTOCOL:
        raise RuntimeError("EXACT_RELEASE_PROTOCOL_REQUIRED")
    with tempfile.TemporaryDirectory(prefix="h108-pen-player-") as tmp:
        root=Path(tmp)
        jar=root/"server.jar"
        download_verified_server(evidence,jar)
        if hashlib.sha256(jar.read_bytes()).hexdigest()!=SERVER_SHA256:
            raise RuntimeError("OFFICIAL_JAR_SHA256_DIFFERENT")
        write_server_config(root)
        properties=root/"server.properties"
        old=properties.read_text()
        if "server-port=25571" not in old or "online-mode=false" not in old:
            raise RuntimeError("UNEXPECTED_BASELINE_SERVER_CONFIG")
        properties.write_text(old.replace("server-port=25571",f"server-port={PORT}")
                              .replace("max-players=4","max-players=1")
                              .replace("server-ip=127.0.0.1\n","")+"server-ip=127.0.0.1\n")
        logpath=root/"server.log"
        server,stream=start(root,jar,logpath)
        env=dict(os.environ)
        files={name:root/(name+".json") for name in
               ("ready","setup","position","verified","result","packets")}
        env.update({
            "MC_PORT":str(PORT),
            "BOT_READY_FILE":str(files["ready"]),
            "BOT_SETUP_FILE":str(files["setup"]),
            "BOT_POSITION_FILE":str(files["position"]),
            "BOT_WITNESS_FILE":str(files["verified"]),
            "BOT_RESULT_FILE":str(files["result"]),
            "BOT_TRACE_FILE":str(files["packets"]),
        })
        bot=None
        try:
            wait_server(server)
            build_barn_fixture(server)
            for cmd in commands():
                send(server,cmd)
            time.sleep(1)
            pre=wait_marker(logpath,server,"H108_LEFT_PEN_CLOSED_READY",
                "execute if block -14 70 6 minecraft:oak_fence_gate[open=false] "
                "if block -14 70 5 minecraft:air "
                "if block -16 70 -4 minecraft:water_cauldron")
            worker=Path(__file__).with_name("h108_pen_player.js")
            bot=subprocess.Popen(["node",str(worker)],
                cwd=Path(__file__).resolve().parents[1],env=env,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
            )
            wait_source(files["ready"],bot,45)
            send(server,f"gamemode survival {BOT}")
            send(server,f"tp {BOT} -13.5 70 9.5 180 0")
            time.sleep(1)
            outside=wait_marker(logpath,server,"H110_PLAYER_OUTSIDE_CLOSED",
                f"execute if entity @a[name={BOT},gamemode=survival,x=-14,y=69,z=8,dx=1,dy=2,dz=2] "
                "if block -14 70 6 minecraft:oak_fence_gate[open=false]")
            files["setup"].write_text("initialized\n")
            wait_source(files["position"],bot,75)
            auth=wait_marker(logpath,server,MARKER,
                f"execute if entity @a[name={BOT},gamemode=survival,"
                "x=-17,y=69,z=-6,dx=5,dy=3,dz=11] "
                "if block -14 70 6 minecraft:oak_fence_gate[open=true]",15)
            files["verified"].write_text("verified\n")
            try:
                bot_out,_=bot.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                bot.kill()
                bot_out,_=bot.communicate(timeout=10)
                raise RuntimeError("WITNESSED_PLAYER_DID_NOT_CLEANLY_EXIT")
            result=json.loads(files["result"].read_text())
            trace=[json.loads(line) for line in files["packets"].read_text().splitlines()]
            current_log=logpath.read_text(encoding="utf-8",errors="replace")
            validated=verify_result(result,bot.returncode,trace,
                exact_marker(current_log,"H110_PLAYER_OUTSIDE_CLOSED"),
                exact_marker(current_log,MARKER))
            send(server,"save-all flush")
            time.sleep(1)
            send(server,"stop")
            code=server.wait(timeout=45)
            stream.flush()
        finally:
            if bot is not None and bot.poll() is None:
                bot.kill();bot.wait(timeout=10)
            if server.poll() is None:
                server.kill();server.wait(timeout=10)
            stream.close()
            # Preserve public synthetic source evidence on first failure too.
            raw_dir.mkdir(parents=True,exist_ok=True)
            if logpath.is_file():
                shutil.copyfile(logpath,raw_dir/"server.log")
            for key in ("result","packets","position"):
                if files[key].is_file():
                    shutil.copyfile(files[key],raw_dir/(key+".json"))
        if code!=0:
            raise RuntimeError("OFFICIAL_SERVER_NONZERO_EXIT")
        if any("/ERROR]:" in line for line in logpath.read_text().splitlines()):
            raise RuntimeError("OFFICIAL_SERVER_ERROR_LOG")
        return {
            "schema":SCHEMA,
            "status":"NEW_REDROOF_V2_REAL_PLAYER_GATE_AND_ENTRY_ACCEPTED_BOUNDED",
            "source_server_sha256":SERVER_SHA256,
            "protocol":PROTOCOL,
            "world":"new_public_disposable_v2",
            "original_baseline_source_preserved":True,
            "unprivileged_offline_player":BOT,
            "actual_player_client_gate_activation":True,
            "official_server_inside_gate_state_witness":True,
            "original_player_positions":validated,
            "source_predicate_latencies":{"closed":pre,"outside":outside,"player_inside":auth},
            "animal_entity_traversal_verified":False,
            "stock_vanilla_client_verified":False,
            "human_visual_accepted":False,
            "private_lantern_accepted":False,
        }


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--evidence",required=True)
    parser.add_argument("--out",required=True)
    opts=parser.parse_args()
    try:
        r=run(json.loads(Path(opts.evidence).read_text()),Path(opts.out).parent/"raw")
    except Exception as exc:
        r={"schema":SCHEMA,"status":"FIRST_REAL_PLAYER_GATE_RED",
           "error_type":type(exc).__name__,"reason":str(exc)[:650],
           "human_visual_accepted":False,"private_lantern_accepted":False}
        Path(opts.out).parent.mkdir(parents=True,exist_ok=True)
        Path(opts.out).write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
        raise
    Path(opts.out).parent.mkdir(parents=True,exist_ok=True)
    Path(opts.out).write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print(json.dumps(r,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
