#!/usr/bin/env python3
"""H108 Redroof v2 *new* public structure candidate, never rewrite v1 fixture.

Works as deterministic vanilla commands over an independently built v1 world.
The historic Redroof renderer evidence remains immutable; this candidate
does not by itself prove usable animal movement, stock client, or Lantern.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

from probe_named_place_visual_26_3 import (
    build_barn_fixture, write_server_config, wait_server, send, PORT,
)
from smoke_vanilla_runtime import download_verified_server

SCHEMA="supracraft-h108-redroof-v2-geometry/v1"
VERSION="26.3"
PROTOCOL=777
SERVER_SHA256="d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"

# This deliberately produces a new v2 *treatment*, not an edit of v1 evidence.
# Each intervention maps directly to H106/H107 source-anchored corrective IDs.
INTERVENTIONS={
 "V02-pens-usable-geometry":(
    # Remove old narrow rails and expose two spacious, interior-open pens.
    "fill -18 70 -8 -9 72 8 minecraft:air",
    "fill 9 70 -8 18 72 8 minecraft:air",
    "fill -18 70 -7 -11 70 -7 minecraft:oak_fence",
    "fill -18 70 6 -11 70 6 minecraft:oak_fence",
    "fill -18 70 -7 -18 70 6 minecraft:oak_fence",
    "fill -11 70 -7 -11 70 6 minecraft:oak_fence",
    "setblock -14 70 6 minecraft:oak_fence_gate[facing=south]",
    "fill 11 70 -7 18 70 -7 minecraft:oak_fence",
    "fill 11 70 6 18 70 6 minecraft:oak_fence",
    "fill 11 70 -7 11 70 6 minecraft:oak_fence",
    "fill 18 70 -7 18 70 6 minecraft:oak_fence",
    "setblock 14 70 6 minecraft:oak_fence_gate[facing=south]",
    # Working trough is in a pen corner, away from central clear circulation.
    "setblock -16 70 -4 minecraft:water_cauldron[level=3]",
    "setblock 16 70 -4 minecraft:water_cauldron[level=3]",
 ),
 "V03-interior-functional-cues":(
    # Keep a 5-block central aisle: x=-2..2 remains free at y70/71.
    "setblock -6 70 -1 minecraft:barrel",
    "setblock 6 70 -1 minecraft:barrel",
    "setblock -6 70 -3 minecraft:composter[level=3]",
    "setblock 6 70 -3 minecraft:composter[level=3]",
    "setblock -6 70 1 minecraft:lantern",
    "setblock 6 70 1 minecraft:lantern",
 ),
 "V01-silhouette-architecture":(
    # Beams articulate previously unbroken brick faces.
    "fill -7 70 6 -7 76 6 minecraft:spruce_log",
    "fill -3 70 6 -3 76 6 minecraft:spruce_log",
    "fill 3 70 6 3 76 6 minecraft:spruce_log",
    "fill 7 70 6 7 76 6 minecraft:spruce_log",
    "fill -7 70 -6 -7 76 -6 minecraft:spruce_log",
    "fill 7 70 -6 7 76 -6 minecraft:spruce_log",
    # v1 cupola was a solid near-featureless 5x5 box.
    "fill -2 84 -2 2 88 2 minecraft:air",
    "fill -2 85 -2 2 88 2 minecraft:dark_oak_log hollow",
    "setblock -2 86 0 minecraft:glass_pane",
    "setblock 2 86 0 minecraft:glass_pane",
    "setblock 0 86 -2 minecraft:glass_pane",
    "setblock 0 86 2 minecraft:glass_pane",
    "fill -3 89 -3 3 89 3 minecraft:red_terracotta",
    "setblock 0 90 0 minecraft:lantern",
 ),
 "V04-terrain-context-continuity":(
    # Diagnostic material swatches belong to source-lab fixture, not exhibit.
    "fill 20 69 8 27 69 24 minecraft:grass_block",
    "fill -27 69 8 -20 69 24 minecraft:grass_block",
    # Continue beyond the original abrupt path termination and link pen gates.
    "fill -2 69 7 2 69 42 minecraft:dirt_path",
    "fill -14 69 11 14 69 11 minecraft:dirt_path",
    "fill -14 69 7 -14 69 10 minecraft:dirt_path",
    "fill 14 69 7 14 69 10 minecraft:dirt_path",
    "fill -15 69 12 -11 69 14 minecraft:grass_block",
    "fill 11 69 12 15 69 14 minecraft:grass_block",
    # Two low-height landscape cues safely outside the visitor route.
    "setblock -23 70 28 minecraft:oak_leaves[persistent=true]",
    "setblock 23 70 28 minecraft:oak_leaves[persistent=true]",
 ),
 "V05-threshold-physical-readability":(
    # Keep continuous identical floor block states outside and inside. Do not
    # infer passage clearance from static pixels; that needs a client probe.
    "fill -2 69 5 2 69 8 minecraft:dark_oak_planks",
    "fill -2 70 5 2 72 8 minecraft:air",
 ),
}


def commands():
    values=[]
    for group in INTERVENTIONS.values():
        values.extend(group)
    return values


def plan():
    return {
        "schema":SCHEMA,
        "type":"new_redroof_v2_candidate_over_historical_v1_generator",
        "game_version":VERSION,
        "protocol":PROTOCOL,
        "source_fixture_preserved":True,
        "corrections":list(INTERVENTIONS),
        "commands":commands(),
        "command_count":len(commands()),
        "gameplay_admission":False,
        "human_visual_acceptance":False,
    }


def wait_marker(log_path,proc,marker,predicate,timeout=14):
    start=time.monotonic()
    while time.monotonic()-start<timeout:
        send(proc,predicate+" run say "+marker)
        time.sleep(0.5)
        raw=log_path.read_text(encoding="utf-8",errors="replace")
        if any("[Server thread/INFO]: [Not Secure] [Server] "+marker in line
               for line in raw.splitlines()):
            return round(time.monotonic()-start,3)
    raise RuntimeError("OFFICIAL_MARKER_MISSING:"+marker+":"+raw[-1200:])


def run(evidence):
    v=evidence.get("artifact_version_json",{})
    if v.get("id")!=VERSION or int(v.get("protocol_version",-1))!=PROTOCOL:
        raise ValueError("REQUIRES_PINNED_OFFICIAL_26_3_PROTOCOL_777")
    with tempfile.TemporaryDirectory(prefix="h108-redroof-v2-") as tmp:
        root=Path(tmp)
        jar=root/"server.jar"
        download_verified_server(evidence,jar)
        if hashlib.sha256(jar.read_bytes()).hexdigest()!=SERVER_SHA256:
            raise RuntimeError("OFFICIAL_SERVER_JAR_DIGEST_MISMATCH")
        write_server_config(root)
        props=root/"server.properties"
        props.write_text(props.read_text()+"server-ip=127.0.0.1\n")
        log_path=root/"server.log"
        with log_path.open("w+",encoding="utf-8") as log:
            proc=subprocess.Popen(
                ["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],
                cwd=root,stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,text=True,
            )
            try:
                status=wait_server(proc,PROTOCOL,180)
                build_barn_fixture(proc)
                # The baseline intentionally contains the ugly narrow pens and
                # swatches; prove we did not silently bypass its original source.
                before=wait_marker(log_path,proc,"H108_BASELINE_ACCEPTED",
                    "execute if block -14 70 0 minecraft:oak_fence "
                    "if block 22 69 18 minecraft:dirt "
                    "if block 0 85 0 minecraft:red_terracotta")
                for command in commands():
                    send(proc,command)
                time.sleep(2)
                # Five independent actual game-state predicates, not rendered
                # image self-reports or model-generated descriptions.
                checks={
                  "pens":"execute if block -14 70 6 minecraft:oak_fence_gate "
                          "if block -14 70 0 minecraft:air "
                          "if block -16 70 -4 minecraft:water_cauldron "
                          "if block 14 70 6 minecraft:oak_fence_gate "
                          "if block 14 70 0 minecraft:air",
                  "interior":"execute if block -6 70 -1 minecraft:barrel "
                             "if block 6 70 -1 minecraft:barrel "
                             "if block -6 70 -3 minecraft:composter "
                             "if block 0 70 0 minecraft:air "
                             "if block -5 70 4 minecraft:hay_block",
                  "roof":"execute if block -7 70 6 minecraft:spruce_log "
                         "if block 2 86 0 minecraft:glass_pane "
                         "if block 0 90 0 minecraft:lantern",
                  "landscape":"execute if block 22 69 18 minecraft:grass_block "
                              "if block -24 69 18 minecraft:grass_block "
                              "if block 0 69 40 minecraft:dirt_path "
                              "if block -14 69 11 minecraft:dirt_path",
                  "threshold":"execute if block 0 69 5 minecraft:dark_oak_planks "
                              "if block 0 69 6 minecraft:dark_oak_planks "
                              "if block 0 70 6 minecraft:air",
                }
                latency={}
                for name,pred in checks.items():
                    latency[name]=wait_marker(log_path,proc,"H108_"+name.upper()+"_ACCEPTED",pred)
                send(proc,"save-all flush")
                time.sleep(1)
                send(proc,"stop")
                code=proc.wait(timeout=45)
                log.flush()
            finally:
                if proc.poll() is None:
                    proc.kill();proc.wait(timeout=10)
        if code!=0:
            raise RuntimeError("OFFICIAL_SERVER_NONZERO_EXIT:"+str(code))
        data=log_path.read_text(encoding="utf-8",errors="replace")
        if any("/ERROR]:" in line for line in data.splitlines()):
            raise RuntimeError("OFFICIAL_SERVER_ERROR_LINES")
        return {
            "schema":SCHEMA,
            "status":"NEW_REDROOF_V2_OFFICIAL_BLOCK_STATE_ORACLES_ACCEPTED_BOUNDED",
            "source_historical_fixture_executed":True,
            "baseline_latency_seconds":before,
            "new_variant_correction_latencies":latency,
            "source_jar_sha256":SERVER_SHA256,
            "version":VERSION,"protocol":PROTOCOL,
            "plan_command_sha256":hashlib.sha256(json.dumps(commands()).encode()).hexdigest(),
            "official_block_state_checks":list(checks),
            "source_fixture_unmodified":True,
            "new_world_disposable":True,
            "real_client_passage_test":False,
            "renderer_pixels_reviewed":False,
            "stock_client_verified":False,
            "human_visual_accepted":False,
            "private_lantern_accepted":False,
        }


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--evidence",required=True)
    parser.add_argument("--out",required=True)
    opts=parser.parse_args()
    try:
        result=run(json.loads(Path(opts.evidence).read_text()))
    except Exception as exc:
        result={"schema":SCHEMA,"status":"FIRST_REAL_GEOMETRY_RED",
                "error_type":type(exc).__name__,"reason":str(exc)[:650],
                "stock_client_verified":False,"private_lantern_accepted":False}
        Path(opts.out).parent.mkdir(parents=True,exist_ok=True)
        Path(opts.out).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
        raise
    Path(opts.out).parent.mkdir(parents=True,exist_ok=True)
    Path(opts.out).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
