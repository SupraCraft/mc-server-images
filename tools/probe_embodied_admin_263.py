#!/usr/bin/env python3
"""Compare embodied, administrative and hybrid actions on a disposable common fixture."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from probe_core_restoration_datapack_26_3 import (
    initial_predicate, restored_predicate, send, stop_server, wait_file,
    wait_for_predicate, write_datapack,
)
from qualify_vanilla_world_artifact_activation_263 import PORT, launch, server_config
from smoke_vanilla_runtime import download_verified_server

BOT = "SupraCraftProbe"
TARGETS = ((0, 70, 0), (-1, 70, 0))
SERVER_HASH = "d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
ARMS = {"player": 2, "admin": 0, "hybrid": 1}


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def verify(proc, log, marker, predicate):
    return wait_for_predicate(proc, log, marker=marker, predicate=predicate, timeout=20)


def verify_inventory(proc, log, expected, marker):
    # clear with maximum count zero queries matching items, it does not remove them.
    # Reset score to a sentinel so a stale previous successful result cannot pass.
    send(proc, f"scoreboard players set {BOT} rdte_count -1")
    send(proc, f"execute store result score {BOT} rdte_count run clear {BOT} minecraft:redstone_block 0")
    verify(proc, log, marker,
           f"execute if entity @a[name={BOT},gamemode=survival] if score {BOT} rdte_count matches {expected}")


def predicate_extra(base, block):
    return base + " if block -1 70 0 minecraft:" + block


def execute(evidence, arm, receipt):
    version = evidence["artifact_version_json"]
    require(version["id"] == "26.3" and version["protocol_version"] == 777, "VERSION")
    n = ARMS[arm]
    receipt.update({"fixture_admin_setup": True, "player_actions_planned": n,
                    "administrative_actions_planned": 2-n,
                    "unprivileged_story_acceptance": False,
                    "human_engagement_tested": False, "native_transition": "existing_datapack"})
    with tempfile.TemporaryDirectory(prefix="rdte-embodied-admin-") as tmp:
        root = Path(tmp)
        home = root / "server"
        home.mkdir()
        jar = home / "server.jar"
        download_verified_server(evidence, jar)
        digest = hashlib.sha256(jar.read_bytes()).hexdigest()
        require(digest == SERVER_HASH == evidence["server_artifact"]["sha256"], "ARTIFACT_SHA256")
        receipt["server_sha256"] = digest
        server_config(home)
        with (home / "server.properties").open("a") as out:
            out.write("pause-when-empty-seconds=-1\n")
        write_datapack(home)
        rendezvous = root / "handshake"
        rendezvous.mkdir()
        bot_result = rendezvous / "bot.json"
        handles = []
        bot = None
        try:
            receipt["stage"] = "materialize"
            proc, log = launch(home, jar, evidence, "initial", handles)
            send(proc, "forceload add -2 -2 4 3")
            verify(proc, log, "RDTE_LOADED", "execute if loaded -1 70 0 if loaded 2 70 0")
            send(proc, "fill -2 69 -2 4 69 3 minecraft:stone")
            send(proc, "fill -2 70 -2 4 72 3 minecraft:air")
            verify(proc, log, "RDTE_INITIAL", predicate_extra(initial_predicate(), "air"))
            send(proc, "scoreboard objectives add rdte_count dummy")
            receipt["initial_native_verified"] = True

            receipt["stage"] = "fixture_player"
            env = dict(os.environ, MC_PORT=str(PORT), RDTE_ARM=arm, RDTE_HANDSHAKE=str(rendezvous))
            with (root / "bot.log").open("w") as bot_log:
                bot = subprocess.Popen(
                    ["node", str(Path(__file__).with_name("probe_embodied_admin_263.js"))],
                    env=env, stdout=bot_log, stderr=subprocess.STDOUT, text=True,
                )
                wait_file(rendezvous / "spawn.ready", bot, 45)
                ops = home / "ops.json"
                require(not ops.exists() or not any(
                    x.get("name", "").lower() == BOT.lower() for x in json.loads(ops.read_text())),
                    "BOT_OPERATOR_REFUSED")
                receipt["bot_not_operator"] = True
                send(proc, f"gamemode survival {BOT}")
                send(proc, f"clear {BOT}")
                send(proc, f"give {BOT} minecraft:redstone_block 2")
                send(proc, f"tp {BOT} 0.5 70.0 2.5 180 0")
                wait_file(rendezvous / "fixture.ready", bot, 40)
                verify_inventory(proc, log, 2, "RDTE_INITIAL_INVENTORY")
                receipt["server_inventory_before"] = 2

                receipt["stage"] = "player_action"
                (rendezvous / "go").write_text("go\n")
                wait_file(rendezvous / "action.ready", bot, 60)
                intermediate = json.loads(bot_result.read_text())
                require(len(intermediate.get("placed", [])) == n, "PLAYER_PLACEMENT_COUNT")
                for i, coord in enumerate(TARGETS):
                    expected = "redstone_block" if i < n else "air"
                    verify(proc, log, "RDTE_INTERMEDIATE_" + str(i),
                           "execute if block %d %d %d minecraft:%s" % (*coord, expected))
                verify_inventory(proc, log, 2-n, "RDTE_AFTER_PLAYER_INVENTORY")
                receipt["server_inventory_after_player"] = 2-n

                receipt["stage"] = "admin_complement"
                for coord in TARGETS[n:]:
                    send(proc, "setblock %d %d %d minecraft:redstone_block" % coord)
                verify(proc, log, "RDTE_FINAL_NATIVE", predicate_extra(restored_predicate(), "redstone_block"))
                verify_inventory(proc, log, 2-n, "RDTE_FINAL_INVENTORY")
                receipt["server_inventory_after_admin"] = 2-n
                receipt["server_material_consumed"] = n
                receipt["native_target_verified"] = True
                (rendezvous / "observe").write_text("observe\n")
                require(bot.wait(timeout=45) == 0, "BOT_FINAL_EXIT")
                witness = json.loads(bot_result.read_text())
                receipt["bot"] = witness
                require(witness.get("stage") == "complete" and "error" not in witness
                        and witness.get("negotiated_version") == "26.3"
                        and witness.get("before_inventory") == 2
                        and witness.get("after_inventory") == 2-n
                        and witness.get("after_blocks") == ["redstone_block", "redstone_block"]
                        and witness.get("after_access") == "air"
                        and witness.get("after_feedback") == "sea_lantern", "CLIENT_WITNESS")
                receipt["client_target_verified"] = True

            receipt["stage"] = "restart"
            require(stop_server(proc) == 0, "STOP")
            require((home / "world/level.dat").is_file(), "PERSISTED_WORLD")
            proc, log = launch(home, jar, evidence, "restart", handles)
            verify(proc, log, "RDTE_RESTART_NATIVE", predicate_extra(restored_predicate(), "redstone_block"))
            require(stop_server(proc) == 0, "RESTART_STOP")
            receipt["restart_target_verified"] = True
            receipt["classification"] = "PASS_BOUNDED_EMBODIED_ADMIN_COMPARISON"
            receipt["stage"] = "complete"
        finally:
            if bot_result.exists() and "bot" not in receipt:
                receipt["bot"] = json.loads(bot_result.read_text())
            if bot is not None and bot.poll() is None:
                bot.terminate()
                try:
                    bot.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    bot.kill()
                    bot.wait(timeout=8)
            for proc, stream in handles:
                try:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=8)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait(timeout=8)
                finally:
                    stream.close()
            receipt["processes_cleaned"] = all(p.poll() is not None for p, _ in handles) and (
                bot is None or bot.poll() is not None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--arm", choices=tuple(ARMS), required=True)
    a = parser.parse_args()
    receipt = {"classification": "FAILED_OR_INCOMPLETE", "stage": "setup",
               "arm": a.arm, "minecraft_version": "26.3", "protocol": 777}
    try:
        execute(json.loads(a.evidence.read_text()), a.arm, receipt)
    except Exception as exc:
        receipt["failure_type"] = type(exc).__name__
        if isinstance(exc, RuntimeError) and str(exc).replace("_", "").isalnum() and len(str(exc)) < 100:
            receipt["failure_label"] = str(exc)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt["classification"] == "PASS_BOUNDED_EMBODIED_ADMIN_COMPARISON" else 1


if __name__ == "__main__":
    raise SystemExit(main())
