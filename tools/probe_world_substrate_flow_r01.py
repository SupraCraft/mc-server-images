#!/usr/bin/env python3
"""Public synthetic resource-flow R01: 2x2 x 3 spatial blocks, one vanilla boot.

This is a native mechanism experiment, NOT player acceptance, economy simulation,
world generation or evidence of independence across world seeds.
"""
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

from smoke_vanilla_runtime import download_verified_server
from probe_physical_presence_chain_26_3 import PORT, send, wait_server

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def point(x, y, z):
    return f"{x} {y} {z}"

def oracle(proc, log, predicate, name, timeout=12):
    # Affirmative, exact fresh console witnesses even for negative treatment.
    # Do not interpret absence of a positive event as a negative PASS.
    start = time.monotonic()
    attempt = 0
    while time.monotonic() - start < timeout:
        attempt += 1
        marker = f"FLOW_R01_{name}_{attempt}"
        send(proc, f"execute {predicate} run say {marker}")
        until = min(start + timeout, time.monotonic() + 0.6)
        while time.monotonic() < until:
            if proc.poll() is not None:
                raise RuntimeError(f"server exited during {name}")
            lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
            matches = [line for line in lines if re.search(r"\[Server\] " + re.escape(marker) + r"$", line)]
            if len(matches) == 1:
                return {"marker": marker, "predicate": predicate, "attempts": attempt,
                        "elapsed_seconds": round(time.monotonic() - start, 3)}
            if len(matches) > 1:
                raise RuntimeError("duplicate exact witness " + marker)
            time.sleep(0.1)
    raise RuntimeError(f"missing affirmative witness {name}: {predicate}")

def inv(pos, present):
    if present:
        return f'if data block {pos} Items[{{id:"minecraft:iron_ingot",count:1}}] unless data block {pos} Items[1]'
    return f"unless data block {pos} Items[0]"

def state(c, enabled, source, dest):
    return (f"if block {c['hopper']} minecraft:hopper[facing=down,enabled={str(enabled).lower()}] "
            f"if block {c['barrel']} minecraft:barrel "
            + inv(c["hopper"], source) + " " + inv(c["barrel"], dest))

def design():
    rng = random.Random(1205)
    cells = []
    for block, z in enumerate((2, 6, 10)):
        treatments = list(itertools.product((False, True), repeat=2))
        rng.shuffle(treatments)
        for x, (present, locked) in zip((2, 5, 8, 11), treatments):
            cells.append({"id": f"B{block}X{x}", "block": block, "present": present,
                          "locked": locked, "hopper": point(x, 71, z),
                          "barrel": point(x, 70, z), "power": point(x, 71, z+1)})
    return cells

def run(evidence_path, output):
    ev = json.loads(evidence_path.read_text())
    info = ev["artifact_version_json"]
    assert info["id"] == "26.3" and info["protocol_version"] == 777
    cells = design()
    receipt = {"schema": "world-substrate.resource-flow.r01", "scope": "public synthetic, one world",
               "release": info, "seed": 1205, "world_seed": 4242424242, "cells": cells,
               "result": "NOT_RUN", "witnesses": [], "limitations": [
                   "controller injects resources; no embodied player",
                   "spatial blocks share one server/world; not independent world replicates",
                   "no stock-client, aesthetic, persistence or higher-level economy claim"]}
    output.mkdir(parents=True, exist_ok=True)
    logfile = output / "native-console.log"
    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="substrate-flow-") as td:
            root = Path(td)
            jar = root / "server.jar"
            download_verified_server(ev, jar)
            receipt["server_sha256"] = sha(jar)
            if receipt["server_sha256"] != ev["server_artifact"]["sha256"]:
                raise RuntimeError("server SHA256 mismatch")
            (root / "eula.txt").write_text("eula=true\n")
            (root / "server.properties").write_text("\n".join([
                "online-mode=false", "server-ip=127.0.0.1", f"server-port={PORT}",
                "level-type=minecraft:flat", "level-seed=4242424242",
                'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}',
                "view-distance=3", "simulation-distance=3", "generate-structures=false",
                "pause-when-empty-seconds=-1", "enable-rcon=false", "enable-query=false",
                "sync-chunk-writes=true", "max-players=1", "spawn-protection=0", ""]))
            with logfile.open("w", encoding="utf-8") as log:
                proc = subprocess.Popen(["java", "-Xms512M", "-Xmx1536M", "-jar", str(jar), "nogui"],
                    cwd=root, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, text=True)
                def witness(pred, name):
                    receipt["witnesses"].append(oracle(proc, logfile, pred, name))
                try:
                    receipt["status"] = wait_server(proc, 777)
                    send(proc, "forceload add 0 0 15 15")
                    receipt["chunk_ready"] = oracle(proc, logfile, "if loaded 0 70 0", "CHUNK_READY")
                    send(proc, "fill 0 69 0 15 69 15 minecraft:stone")
                    send(proc, "fill 0 70 0 15 73 15 minecraft:air")
                    for c in cells:
                        send(proc, f"setblock {c['barrel']} minecraft:barrel")
                        send(proc, f"setblock {c['hopper']} minecraft:hopper[facing=down]")
                        if c["locked"]:
                            send(proc, f"setblock {c['power']} minecraft:redstone_block")
                    for c in cells:
                        witness(state(c, not c["locked"], False, False), c["id"]+"_BASE")
                    for c in cells:
                        if c["present"]:
                            send(proc, f"item replace block {c['hopper']} container.0 with minecraft:iron_ingot 1")
                    for c in cells:
                        witness(state(c, not c["locked"], c["present"] and c["locked"],
                                      c["present"] and not c["locked"]), c["id"]+"_TREAT")
                    for c in cells:
                        if c["locked"]:
                            send(proc, f"setblock {c['power']} minecraft:air")
                    for c in cells:
                        witness(state(c, True, False, c["present"]), c["id"]+"_RECOVERY")
                    send(proc, "stop")
                    if proc.wait(timeout=45) != 0:
                        raise RuntimeError("nonzero shutdown")
                    if len(receipt["witnesses"]) != 36:
                        raise RuntimeError("incomplete witness set")
                    receipt["server_error_lines"] = [line for line in logfile.read_text(errors="replace").splitlines() if "/ERROR]" in line]
                    if receipt["server_error_lines"]:
                        raise RuntimeError("server error log")
                    receipt["result"] = "PASS_BOUNDED"
                finally:
                    if proc.poll() is None:
                        try:
                            send(proc, "stop")
                            proc.wait(timeout=20)
                        except Exception:
                            proc.kill()
                            proc.wait(timeout=10)
    except Exception as exc:
        receipt["result"] = "RED"
        receipt["error"] = repr(exc)
        raise
    finally:
        receipt["elapsed_seconds"] = round(time.monotonic() - started, 3)
        if logfile.exists():
            receipt["console_sha256"] = sha(logfile)
        (output / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        print(json.dumps(receipt, sort_keys=True))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    run(args.evidence, args.out)
