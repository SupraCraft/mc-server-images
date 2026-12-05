#!/usr/bin/env python3
"""Exercise a narrow MSMP control contract in a self-owned temporary vanilla world."""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import string
import subprocess
import tempfile
import time
from pathlib import Path

from minecraft_world_agent import tree_hash
from probe_core_restoration_datapack_26_3 import send, wait_for_predicate
from probe_msmp_lifecycle import Observer, canonical, reserve_ports, result, state, STATUS, DISCOVER
from qualify_vanilla_world_artifact_activation_263 import PORT, launch, server_config
from smoke_vanilla_runtime import download_verified_server, status_query

GET_MAX = "minecraft:serversettings/max_players"
SET_MAX = GET_MAX + "/set"
SAVE = "minecraft:server/save"
STOP = "minecraft:server/stop"
SCHEMA_HASH = "124ecaa77a524b7ec9b7d7ba57b1a8de3fe16ad513371f5a53baefb6de10e394"
SERVER_HASH = "d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
MARKER = "execute if block 0 70 0 minecraft:gold_block"
ALLOWED = {DISCOVER, STATUS, GET_MAX, SET_MAX, SAVE, STOP}


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


class BoundedObserver(Observer):
    def invoke(self, method, params):
        require(method in ALLOWED, "METHOD_OUTSIDE_FIXTURE")
        self.seq += 1
        ident = self.seq
        request = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            request["params"] = params
        self.ws.send(json.dumps(request))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            response = self.recv()
            if response.get("id") != ident:
                continue
            require(response.get("jsonrpc") == "2.0", "RPC_VERSION")
            if method != DISCOVER:
                encoded = json.dumps(response)
                require(self.secret not in encoded and len(encoded) < 12000, "RPC_CUSTODY")
                self.receipt.setdefault("rpc_control_samples", []).append({
                    "method": method, "params": params, "response": response,
                })
            return result(response)
        raise TimeoutError("RPC_DEADLINE")


def game_max(expected, receipt, label):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        status = status_query("127.0.0.1", PORT, 777)
        require(status.get("version", {}).get("protocol") == 777, "PROTOCOL")
        actual = status.get("players", {}).get("max")
        if actual == expected:
            receipt.setdefault("game_status_max", {})[label] = actual
            return
        time.sleep(.5)
    raise RuntimeError("GAME_STATUS_MAX_" + label)


def validate_schema(obs, receipt):
    schema = obs.invoke(DISCOVER, None)
    digest = hashlib.sha256(canonical(schema)).hexdigest()
    receipt["discovery_sha256"] = digest
    require(schema.get("info", {}).get("version") == "3.1.0", "MSMP_VERSION")
    require(digest == SCHEMA_HASH, "SCHEMA_DRIFT")
    require(ALLOWED - {DISCOVER} <= {m["name"] for m in schema["methods"]}, "METHOD_MISSING")
    require(state({"result": obs.invoke(STATUS, [])}) is True, "NOT_READY")


def observe_save(obs, proc, receipt):
    start = len(obs.events)
    value = obs.invoke(SAVE, [True])
    receipt["save_result"] = value
    require(value is True, "SAVE_RESULT")
    obs.observe_until(time.monotonic() + 25,
        lambda: "minecraft:notification/server/saved" in obs.events[start:])
    events = obs.events[start:]
    receipt["save_events"] = events
    require("minecraft:notification/server/saving" in events
            and "minecraft:notification/server/saved" in events
            and events.index("minecraft:notification/server/saving") <
                events.index("minecraft:notification/server/saved"), "SAVE_EVENT_ORDER")
    require(proc.poll() is None, "SAVE_STOPPED_PROCESS")


def observe_stop(obs, proc, receipt, label):
    start = len(obs.events)
    value = obs.invoke(STOP, [])
    receipt.setdefault("stop_results", {})[label] = value
    require(value is True, "STOP_RESULT")
    obs.observe_until(time.monotonic() + 25,
        lambda: "minecraft:notification/server/stopping" in obs.events[start:])
    events = obs.events[start:]
    receipt.setdefault("stop_events", {})[label] = events
    require("minecraft:notification/server/stopping" in events, "STOP_NOTIFICATION")
    require(proc.wait(timeout=45) == 0, "STOP_EXIT")
    receipt.setdefault("stop_exit_codes", {})[label] = proc.returncode


def execute(evidence, receipt):
    require(evidence["artifact_version_json"]["id"] == "26.3", "VERSION")
    _, mgmt_port = reserve_ports()
    if mgmt_port == PORT:
        raise RuntimeError("PORT_COLLISION")
    secret = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(40))
    handles = []
    observers = []
    with tempfile.TemporaryDirectory(prefix="msmp-control-") as tmp:
        home = Path(tmp)
        jar = home / "server.jar"
        download_verified_server(evidence, jar)
        digest = hashlib.sha256(jar.read_bytes()).hexdigest()
        require(digest == SERVER_HASH == evidence["server_artifact"]["sha256"], "ARTIFACT_SHA256")
        receipt["server_sha256"] = digest
        server_config(home)
        with (home / "server.properties").open("a") as out:
            out.write("online-mode=true\nwhite-list=true\npause-when-empty-seconds=-1\n")
            out.write("management-server-enabled=true\nmanagement-server-host=127.0.0.1\n")
            out.write(f"management-server-port={mgmt_port}\nmanagement-server-secret={secret}\n")
            out.write("management-server-tls-enabled=false\n")
        try:
            receipt["stage"] = "ready"
            proc, log = launch(home, jar, evidence, "msmp-control", handles)
            obs = BoundedObserver(mgmt_port, secret, [], receipt)
            observers.append(obs)
            validate_schema(obs, receipt)
            require(obs.invoke(GET_MAX, []) == 2, "BASELINE_SETTING")
            game_max(2, receipt, "baseline")

            receipt["stage"] = "settings"
            require(obs.invoke(SET_MAX, [3]) == 3, "SET_RESULT")
            require(obs.invoke(GET_MAX, []) == 3, "SET_READBACK")
            game_max(3, receipt, "changed")
            obs.close()
            obs = BoundedObserver(mgmt_port, secret, [], receipt)
            observers.append(obs)
            validate_schema(obs, receipt)
            require(obs.invoke(GET_MAX, []) == 3, "RECONNECT_SETTING")
            require(obs.invoke(SET_MAX, [2]) == 2, "RESTORE_RESULT")
            require(obs.invoke(GET_MAX, []) == 2, "RESTORE_READBACK")
            game_max(2, receipt, "restored")
            receipt["setting_reversible"] = True

            receipt["stage"] = "save"
            send(proc, "forceload add 0 0")
            wait_for_predicate(proc, log, marker="RDTE_CONTROL_LOADED",
                               predicate="execute if loaded 0 70 0", timeout=20)
            # This is an ordinary console fixture mutation, not an MSMP world edit.
            send(proc, "setblock 0 70 0 minecraft:gold_block")
            wait_for_predicate(proc, log, marker="RDTE_CONTROL_MARKER", predicate=MARKER, timeout=20)
            observe_save(obs, proc, receipt)

            receipt["stage"] = "stop"
            observe_stop(obs, proc, receipt, "first")
            require((home / "world/level.dat").is_file(), "PERSISTENCE")
            receipt["stopped_world_hash"] = tree_hash(home / "world")

            receipt["stage"] = "restart"
            proc, log = launch(home, jar, evidence, "msmp-restart", handles)
            obs = BoundedObserver(mgmt_port, secret, [], receipt)
            observers.append(obs)
            validate_schema(obs, receipt)
            require(obs.invoke(GET_MAX, []) == 2, "RESTART_SETTING")
            game_max(2, receipt, "restart")
            wait_for_predicate(proc, log, marker="RDTE_CONTROL_RESTART_MARKER", predicate=MARKER, timeout=20)
            receipt["restart_world_marker_verified"] = True
            observe_stop(obs, proc, receipt, "restart")
            receipt["classification"] = "PASS_BOUNDED_MSMP_CONTROL"
            receipt["stage"] = "complete"
        finally:
            for obs in observers:
                try:
                    obs.close()
                except Exception:
                    pass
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    receipt = {"classification": "FAILED_OR_INCOMPLETE", "stage": "setup",
               "minecraft_version": "26.3", "protocol": 777, "management_protocol": "3.1.0",
               "tls_disabled_loopback_only": True, "production_deployment": False,
               "world_edit_via_msmp": False, "observer_contract_changed": False}
    try:
        execute(json.loads(args.evidence.read_text()), receipt)
    except Exception as exc:
        receipt["failure_type"] = type(exc).__name__
        if isinstance(exc, RuntimeError) and str(exc).replace("_", "").isalnum() and len(str(exc)) < 100:
            receipt["failure_label"] = str(exc)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt["classification"] == "PASS_BOUNDED_MSMP_CONTROL" and receipt["processes_cleaned"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
