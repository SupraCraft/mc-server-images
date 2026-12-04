#!/usr/bin/env python3
"""Public synthetic Redroof v2 -> independent work-bay factorial treatments.

Native block-state screening only; not player use, perception, animal AI,
stock client, or private Lantern acceptance. Original source never modified.
"""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from h108_redroof_v2_candidate import commands as baseline_commands, VERSION, PROTOCOL, SERVER_SHA256
from probe_named_place_visual_26_3 import build_barn_fixture, write_server_config, wait_server, send
from smoke_vanilla_runtime import download_verified_server

FACTORS = ("geometry", "wayfinding", "lighting")
CELLS = tuple("".join(map(str, row)) for row in itertools.product((0, 1), repeat=3))
INFO = re.compile(r"^\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: (.*)$")


def check_cell(cell):
    if cell not in CELLS:
        raise ValueError("expected one of eight three-bit treatments")
    return tuple(int(c) for c in cell)


def treatment(cell):
    geometry, wayfinding, lighting = check_cell(cell)
    result = []
    for side in (-1, 1):
        x = 6 * side
        if geometry:
            # Original work objects replace floor cells at y=70.
            # Restore continuous floor and put usable blocks above it.
            for z, block in ((-1, "barrel"), (-3, "composter[level=3]")):
                result += [f"setblock {x} 70 {z} minecraft:dark_oak_planks",
                           f"setblock {x} 71 {z} minecraft:{block}"]
            result += [f"setblock {x} 71 -5 minecraft:crafting_table"]
        if wayfinding:
            # Flush surface cues beside (not in) the central five-block aisle.
            edge = 3 * side
            result += [f"fill {edge} 70 -4 {edge} 70 4 minecraft:spruce_planks"]
        if lighting:
            # Remove floor-recessed lighting; mount overhead below loft.
            lamp = 5 * side
            result += [f"setblock {x} 70 1 minecraft:dark_oak_planks",
                       f"setblock {lamp} 74 0 minecraft:spruce_planks",
                       f"setblock {lamp} 73 0 minecraft:lantern[hanging=true]"]
    return result


def block(x, y, z, kind):
    return f"if block {x} {y} {z} minecraft:{kind}"


def checks(cell):
    geometry, wayfinding, lighting = check_cell(cell)
    g, w, l = [], [], []
    for side in (-1, 1):
        x = 6 * side
        for z, kind in ((-1, "barrel"), (-3, "composter[level=3]")):
            g.extend((block(x, 70, z, "dark_oak_planks" if geometry else kind),
                      block(x, 71, z, kind if geometry else "air")))
        g.append(block(x, 71, -5, "crafting_table" if geometry else "air"))
        # Free space in front of work objects; static geometry, not use.
        for z in (-5, -3, -1):
            for y in (71, 72):
                g.append(block(5*side, y, z, "air"))
        for z in range(-4, 5):
            w.append(block(3*side, 70, z, "spruce_planks" if wayfinding else "dark_oak_planks"))
        l.extend((block(x, 70, 1, "dark_oak_planks" if lighting else "lantern"),
                  block(5*side, 74, 0, "spruce_planks" if lighting else "air"),
                  block(5*side, 73, 0, "lantern[hanging=true]" if lighting else "air")))
    groups = {"workstations": g, "wayfinding": w, "lighting": l}
    # All cells must retain the central circulation volume. Different y
    # levels are separate predicates to keep console commands bounded.
    for y in (70, 71, 72):
        groups[f"aisle_y{y}"] = [block(x,y,z,"dark_oak_planks" if y==70 else "air")
                                for x in range(-2,3) for z in range(-4,5)]
    groups["preserved_gates"] = [block(-14,70,6,"oak_fence_gate"),
                                  block(14,70,6,"oak_fence_gate"),
                                  block(0,69,6,"dark_oak_planks"),
                                  block(0,70,6,"air")]
    return groups


def observe(proc, log, marker, predicates, timeout=25):
    # A single command, unique whole-record witness, no repeated mutation.
    send(proc, "execute " + " ".join(predicates) + " run say " + marker)
    deadline = time.monotonic() + timeout
    expected = "[Not Secure] [Server] " + marker
    while time.monotonic() < deadline:
        messages = [m[1] for line in log.read_text(encoding="utf-8",errors="replace").splitlines()
                    if (m := INFO.fullmatch(line))]
        n = messages.count(expected)
        if n == 1:
            return
        if n > 1:
            raise RuntimeError("duplicate official witness: " + marker)
        if proc.poll() is not None:
            raise RuntimeError("server exited before: " + marker)
        time.sleep(0.25)
    raise RuntimeError("missing official witness: " + marker)


def run(cell, evidence, out):
    check_cell(cell)
    out.mkdir(parents=True, exist_ok=True)
    log = out/"server.log"
    receipt = {"schema":"redroof-workbay-doe/v1","cell":cell,
               "levels":dict(zip(FACTORS,check_cell(cell))),
               "scope":"NATIVE_BLOCK_STATE_SCREENING_ONLY",
               "gameplay_accepted":False,"visual_accepted":False,"human_accepted":False,
               "native_checks":[],"status":"FIRST_RED"}
    try:
        version = evidence.get("artifact_version_json",{})
        if version.get("id") != VERSION or int(version.get("protocol_version",-1)) != PROTOCOL:
            raise ValueError("wrong official runtime version")
        with tempfile.TemporaryDirectory(prefix="redroof-h114-"+cell+"-") as tmp:
            root=Path(tmp); jar=root/"server.jar"
            download_verified_server(evidence,jar)
            actual=hashlib.sha256(jar.read_bytes()).hexdigest()
            if actual != SERVER_SHA256:
                raise ValueError("wrong official server digest")
            receipt["jar_sha256"]=actual
            write_server_config(root)
            props=root/"server.properties"
            props.write_text(props.read_text()+"server-ip=127.0.0.1\n")
            with log.open("x",encoding="utf-8") as stream:
                proc=subprocess.Popen(["java","-Xms512M","-Xmx1536M","-jar",str(jar),"nogui"],
                                      cwd=root,stdin=subprocess.PIPE,stdout=stream,
                                      stderr=subprocess.STDOUT,text=True)
                try:
                    wait_server(proc,PROTOCOL,180)
                    build_barn_fixture(proc)
                    for command in baseline_commands():
                        send(proc,command)
                    # Verify every cell begins from its own v2 baseline.
                    observe(proc,log,"H114_V2_BASELINE",
                            [block(-6,70,-1,"barrel"),block(6,70,-3,"composter[level=3]"),
                             block(0,69,6,"dark_oak_planks"),block(-14,70,6,"oak_fence_gate")])
                    receipt["baseline_observed"]=True
                    plan=treatment(cell)
                    receipt["treatment_sha256"]=hashlib.sha256(json.dumps(plan,separators=(",",":")).encode()).hexdigest()
                    for command in plan:
                        send(proc,command)
                    for group,predicates in checks(cell).items():
                        observe(proc,log,"H114_"+cell+"_"+group.upper(),predicates)
                        receipt["native_checks"].append(group)
                    send(proc,"save-all flush")
                    send(proc,"stop")
                    if proc.wait(timeout=45)!=0:
                        raise RuntimeError("nonzero official server exit")
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=10)
            raw=log.read_bytes()
            receipt["transcript_sha256"]=hashlib.sha256(raw).hexdigest()
            if b"/ERROR]:" in raw:
                raise RuntimeError("official server error in transcript")
            receipt["status"]="PASS_BOUNDED"
    except Exception as exc:
        receipt["error"]=f"{type(exc).__name__}: {exc}"
        if log.is_file():
            receipt["transcript_sha256"]=hashlib.sha256(log.read_bytes()).hexdigest()
        raise
    finally:
        (out/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
        print(json.dumps(receipt,sort_keys=True))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cell",choices=CELLS,required=True)
    parser.add_argument("--evidence",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    run(args.cell,json.loads(args.evidence.read_text()),args.out)


if __name__=="__main__":
    main()
