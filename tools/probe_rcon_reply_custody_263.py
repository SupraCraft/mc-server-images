#!/usr/bin/env python3
"""Public diagnostic: distinguish RCON request-ID correlation from reply-text custody."""
from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import json
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from probe_core_restoration_datapack_26_3 import stop_server
from probe_worldgen_conflict_263 import (
    VERSION, PROTOCOL, launch, rcon, require, server_setup, verify, read_score,
)

OBJ = "rdte_reply"
ACTORS = ("a", "b")
ROUNDS = 24


def pair(port, secret, policy, expected):
    gate = threading.Barrier(2, timeout=15)
    lock = threading.Lock()

    def worker(actor):
        with rcon(port, secret) as client:
            gate.wait()
            guard = lock if policy == "serialized" else contextlib.nullcontext()
            with guard:
                start = time.monotonic_ns()
                reply = client.call(f"scoreboard players get #{actor} {OBJ}")
                end = time.monotonic_ns()
            values = re.findall(r"#([ab]) has (-?\d+) \[rdte_reply\]", reply)
            parsed = [[a, int(v)] for a, v in values]
            return {"actor": actor, "start_ns": start, "end_ns": end,
                    "expected": expected[actor], "reply": reply[:2000],
                    "parsed": parsed,
                    "exact_single_witness": parsed == [[actor, expected[actor]]],
                    "foreign_actor_text": any(a != actor for a, _ in parsed)}

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        a, b = [pool.submit(worker, actor) for actor in ACTORS]
        return [a.result(timeout=30), b.result(timeout=30)]


def execute(home, evidence, policy, receipt, handles):
    jar, port, secret, digest = server_setup(home, evidence, 4242424242, "flat")
    receipt["server_sha256"] = digest
    proc, log = launch(home, jar, evidence, "reply", handles)
    receipt["stage"] = "run"
    rounds = receipt["rounds"] = []
    with rcon(port, secret) as control:
        control.call(f"scoreboard objectives add {OBJ} dummy")
        for i in range(ROUNDS):
            values = {"a": 10000 + i, "b": 20000 + i}
            for actor in ACTORS:
                control.call(f"scoreboard players set #{actor} {OBJ} {values[actor]}")
            predicate = "execute " + " ".join(
                f"if score #{actor} {OBJ} matches {values[actor]}" for actor in ACTORS)
            verify(proc, log, predicate, f"REPLY_BASE_{i}")
            responses = pair(port, secret, policy, values)
            # Do not infer native state or actor attribution from concurrent reply text.
            verify(proc, log, predicate, f"REPLY_AFTER_{i}")
            observed = {actor: read_score(control, f"#{actor}", OBJ) for actor in ACTORS}
            require(observed == values, "INDEPENDENT_SCORE_ORACLE")
            overlap = max(x["start_ns"] for x in responses) < min(x["end_ns"] for x in responses)
            rounds.append({"round": i, "expected": values, "independent_readback": observed,
                           "overlap": overlap, "responses": responses})
    require(stop_server(proc) == 0, "STOP")
    receipt["overlap_rounds"] = sum(x["overlap"] for x in rounds)
    responses = [r for x in rounds for r in x["responses"]]
    receipt["response_count"] = len(responses)
    receipt["nonexact_replies"] = sum(not r["exact_single_witness"] for r in responses)
    receipt["foreign_actor_replies"] = sum(r["foreign_actor_text"] for r in responses)
    receipt["independent_oracle_pass"] = True
    if policy == "serialized":
        require(receipt["overlap_rounds"] == 0, "SERIALIZATION_OVERLAP")
        require(receipt["nonexact_replies"] == 0, "SERIALIZED_REPLY_DEFECT")
        receipt["classification"] = "PASS_BOUNDED_SERIALIZED_REPLIES"
    else:
        require(receipt["overlap_rounds"] > 0, "NO_CONCURRENT_REQUEST_OVERLAP")
        receipt["classification"] = ("OBSERVED_CONCURRENT_REPLY_DEFECT"
            if receipt["nonexact_replies"] else "NO_DEFECT_OBSERVED_IN_CONCURRENT_SAMPLE")
    receipt["stage"] = "complete"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policy", choices=("concurrent", "serialized"), required=True)
    a = parser.parse_args()
    receipt = {"classification": "FAILED_OR_INCOMPLETE", "stage": "setup",
               "policy": a.policy, "minecraft_version": VERSION, "protocol": PROTOCOL,
               "production_deployment": False, "general_thread_safety_claimed": False}
    handles = []
    try:
        evidence = json.loads(a.evidence.read_text())
        with tempfile.TemporaryDirectory(prefix="rdte-rcon-reply-") as tmp:
            try:
                execute(Path(tmp), evidence, a.policy, receipt, handles)
            finally:
                for proc, stream in handles:
                    try:
                        if proc.poll() is None:
                            proc.terminate()
                            try:
                                proc.wait(timeout=10)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                                proc.wait(timeout=10)
                    finally:
                        stream.close()
                receipt["processes_cleaned"] = all(p.poll() is not None for p, _ in handles)
    except Exception as exc:
        receipt["failure_type"] = type(exc).__name__
        if isinstance(exc, RuntimeError) and str(exc).replace("_", "").isalnum() and len(str(exc)) < 120:
            receipt["failure_label"] = str(exc)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt.get("stage") == "complete" and receipt.get("processes_cleaned") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
