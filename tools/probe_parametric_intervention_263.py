#!/usr/bin/env python3
"""Public fixture: parameterized materialization, live intervention and offline repair."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from minecraft_world_agent import tree_hash
from probe_core_restoration_datapack_26_3 import send, stop_server, wait_for_predicate
from qualify_vanilla_world_artifact_activation_263 import launch, server_config
from smoke_vanilla_runtime import download_verified_server

SEED = 4242424242
VERSION = "26.3"
PROTOCOL = 777
PREFIX = "minecraft:"


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def layout(width):
    # A bounded open-air stone enclosure with a gate and indicator.
    # This is an original synthetic fixture, not a production world.
    require(width in (5, 7), "WIDTH")
    gate = (2 + width // 2, 70, 2)
    indicator = (2 + width // 2, 70, 3 + width)
    defect = (2, 70, 2)
    baseline = {}
    for x in range(2, 2 + width):
        for z in range(2, 2 + width):
            baseline[(x, 69, z)] = PREFIX + "stone"
            boundary = x in (2, 1 + width) or z in (2, 1 + width)
            baseline[(x, 70, z)] = PREFIX + ("stone_bricks" if boundary else "air")
    baseline[gate] = PREFIX + "stone_bricks"
    baseline[indicator] = PREFIX + "black_concrete"
    # Sentinel outside the authored enclosure: must survive every change.
    baseline[(13, 70, 13)] = PREFIX + "gold_block"
    target = dict(baseline)
    target[gate] = PREFIX + "air"
    target[indicator] = PREFIX + "sea_lantern"
    return baseline, target, defect


def commands(cells):
    return ["setblock %d %d %d %s" % (*coord, block)
            for coord, block in sorted(cells.items())]


def delta(before, after):
    return {coord: block for coord, block in after.items()
            if before.get(coord) != block}


def semantic_digest(cells):
    rows = [[*coord, block] for coord, block in sorted(cells.items())]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def write_functions(home, actions):
    pack = home / "world/datapacks/rdte_fixture"
    fn = pack / "data/rdte_fixture/function"
    fn.mkdir(parents=True)
    (pack / "pack.mcmeta").write_text(json.dumps({"pack": {
        "description": "Bounded public lifecycle experiment",
        "min_format": [121, 0], "max_format": [121, 0]}}))
    for name, cells in actions.items():
        (fn / (name + ".mcfunction")).write_text("\n".join(commands(cells)) + "\n")


def apply(proc, adapter, action, cells):
    if adapter == "function":
        send(proc, "function rdte_fixture:" + action)
    else:
        for command in commands(cells):
            send(proc, command)


def verify_live(proc, log, cells, label):
    # Actual Minecraft-side readback; use small groups to avoid command length issues.
    rows = sorted(cells.items())
    for i in range(0, len(rows), 12):
        predicate = "execute " + " ".join(
            "if block %d %d %d %s" % (*coord, block)
            for coord, block in rows[i:i + 12])
        wait_for_predicate(proc, log, marker="RDTE_" + label + "_" + str(i),
                           predicate=predicate, timeout=12)


def read_offline(path, coords):
    import amulet
    from probe_amulet_26_3 import DIMENSION, GAME_VERSION, block_name
    level = amulet.load_level(str(path))
    try:
        require((26, 3, 0) in [tuple(v) for v in
                level.translation_manager.version_numbers("java")], "TRANSLATION")
        return {coord: block_name(level.get_version_block(
            *coord, DIMENSION, GAME_VERSION)[0]) for coord in coords}
    finally:
        level.close()


def edit_offline(path, coord, block):
    import amulet
    from amulet.api.block import Block
    from probe_amulet_26_3 import DIMENSION, GAME_VERSION
    level = amulet.load_level(str(path))
    try:
        level.set_version_block(*coord, DIMENSION, GAME_VERSION,
                                Block.from_string_blockstate(block))
        level.save()
    finally:
        level.close()


def snapshot(world, dest, proc):
    require(proc.poll() == 0, "STOPPED_WORLD_REQUIRED")
    require((world / "level.dat").is_file(), "LEVEL_DAT")
    before = tree_hash(world)
    shutil.copytree(world, dest)
    require(tree_hash(dest) == before == tree_hash(world), "SNAPSHOT_CUSTODY")
    return before


def file_manifest(path):
    return {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*") if p.is_file()}


def offline_read_verified(path, expected, label, receipt):
    # Amulet's open/close can mutate files even without a block edit.
    # Inspect a disposable fork, never the retained snapshot or active world.
    before = tree_hash(path)
    with tempfile.TemporaryDirectory(prefix="rdte-inspect-") as temp:
        scratch = Path(temp) / "world"
        shutil.copytree(path, scratch)
        require(tree_hash(scratch) == before, "INSPECTION_COPY_DRIFT_" + label)
        files_before = file_manifest(scratch)
        observed = read_offline(scratch, expected)
        files_after = file_manifest(scratch)
        changed = sorted(p for p in files_before.keys() & files_after.keys()
                         if files_before[p] != files_after[p])
        added = sorted(files_after.keys() - files_before.keys())
        removed = sorted(files_before.keys() - files_after.keys())
        receipt.setdefault("inspection_side_effects", {})[label] = {
            "changed": changed, "added": added, "removed": removed,
            "changed_content_hashes": {p: [files_before[p], files_after[p]]
                                       for p in changed},
        }
        receipt["inspection_source_custody"] = tree_hash(path) == before
        require(receipt["inspection_source_custody"], "INSPECTION_SOURCE_DRIFT_" + label)
        require(observed == expected, "OFFLINE_STATE_" + label)
    return observed


def execute(evidence, adapter, width, receipt, offline):
    info = evidence["artifact_version_json"]
    require(info["id"] == VERSION and info["protocol_version"] == PROTOCOL, "VERSION")
    baseline, target, defect = layout(width)
    change = delta(baseline, target)
    bad = dict(target)
    bad[defect] = PREFIX + "obsidian"
    repair = delta(bad, target)
    receipt.update({"seed": SEED, "cells": len(target),
                    "planned_intervention_cells": len(change),
                    "expected_baseline_digest": semantic_digest(baseline),
                    "expected_target_digest": semantic_digest(target),
                    "defect_coordinate": list(defect)})
    with tempfile.TemporaryDirectory(prefix="rdte-parametric-") as tmp:
        root = Path(tmp)
        home = root / "server"
        home.mkdir()
        jar = home / "server.jar"
        download_verified_server(evidence, jar)
        digest = hashlib.sha256(jar.read_bytes()).hexdigest()
        require(digest == evidence["server_artifact"]["sha256"], "ARTIFACT_SHA256")
        receipt["server_sha256"] = digest
        server_config(home)
        with (home / "server.properties").open("a") as out:
            out.write("level-type=minecraft:flat\npause-when-empty-seconds=-1\n")
        world = home / "world"
        if adapter == "function":
            write_functions(home, {"build": baseline, "intervene": change, "repair": repair})
        handles = []
        try:
            receipt["stage"] = "materialize"
            proc, log = launch(home, jar, evidence, "build", handles)
            send(proc, "forceload add 0 0")
            wait_for_predicate(proc, log, marker="RDTE_CHUNK_LOADED",
                               predicate="execute if loaded 2 70 2", timeout=20)
            # Clear bounded volume so the generated base is common to both adapters.
            send(proc, "fill 0 70 0 14 72 14 minecraft:air")
            apply(proc, adapter, "build", baseline)
            verify_live(proc, log, baseline, "BUILT")
            receipt["live_baseline_verified"] = True
            require(stop_server(proc) == 0, "BASELINE_STOP")
            receipt["baseline_snapshot_hash"] = snapshot(world, root / "baseline", proc)
            if offline:
                observed = offline_read_verified(root / "baseline", baseline, "BASELINE", receipt)
                receipt["offline_baseline_digest"] = semantic_digest(observed)

            receipt["stage"] = "intervene"
            proc, log = launch(home, jar, evidence, "live", handles)
            verify_live(proc, log, baseline, "RESTART_BASELINE")
            receipt["baseline_restart_verified"] = True
            apply(proc, adapter, "intervene", change)
            verify_live(proc, log, target, "INTERVENED")
            # Repeat identical semantic action: require same observable world state.
            apply(proc, adapter, "intervene", change)
            verify_live(proc, log, target, "REPEATED")
            receipt["repeat_state_equal"] = True
            require(stop_server(proc) == 0, "INTERVENTION_STOP")
            receipt["target_snapshot_hash"] = snapshot(world, root / "after", proc)
            if offline:
                actual = offline_read_verified(root / "after", target, "TARGET", receipt)
                receipt["offline_target_digest"] = semantic_digest(actual)
                receipt["observed_delta_cells"] = len(delta(observed, actual))
                require(delta(observed, actual) == change, "UNEXPECTED_AUTHORED_DELTA")
                receipt["stage"] = "offline_defect"
                require(proc.poll() == 0, "OFFLINE_EDIT_WHILE_RUNNING")
                edit_offline(world, defect, bad[defect])
                faulty = offline_read_verified(world, bad, "FAULT", receipt)
                require(delta(target, faulty) == {defect: bad[defect]}, "DEFECT_NOT_LOCALIZED")
                receipt["posthoc_detected_delta_cells"] = len(delta(target, faulty))
                receipt["posthoc_defect_detected"] = True

            receipt["stage"] = "restart_repair"
            proc, log = launch(home, jar, evidence, "repair", handles)
            if offline:
                verify_live(proc, log, bad, "DEFECT_PERSISTS")
                receipt["offline_edit_native_verified"] = True
            else:
                verify_live(proc, log, target, "RESTART_TARGET")
                receipt["target_restart_verified"] = True
                # Independent online path: exercise defect and repair without
                # depending on the optional stopped-world editor.
                for command in commands({defect: bad[defect]}):
                    send(proc, command)
                verify_live(proc, log, bad, "LIVE_DEFECT")
                receipt["live_defect_native_verified"] = True
            apply(proc, adapter, "repair", repair)
            verify_live(proc, log, target, "REPAIRED")
            require(stop_server(proc) == 0, "REPAIR_STOP")
            receipt["repaired_snapshot_hash"] = snapshot(world, root / "repaired", proc)
            if offline:
                final = offline_read_verified(root / "repaired", target, "REPAIRED", receipt)
                receipt["offline_final_digest"] = semantic_digest(final)
            else:
                proc, log = launch(home, jar, evidence, "final", handles)
                verify_live(proc, log, target, "RESTART_REPAIRED")
                receipt["repaired_restart_verified"] = True
                require(stop_server(proc) == 0, "FINAL_STOP")
            receipt["verified_target_contract_digest"] = semantic_digest(target)
            require(tree_hash(root / "baseline") == receipt["baseline_snapshot_hash"]
                    and tree_hash(root / "after") == receipt["target_snapshot_hash"],
                    "RETAINED_SNAPSHOT_DRIFT")
            receipt["retained_snapshots_unchanged"] = True
            receipt["classification"] = ("PASS_BOUNDED_OFFLINE_INTERVENTION" if offline
                                         else "PASS_BOUNDED_NATIVE_INTERVENTION")
            receipt["stage"] = "complete"
        finally:
            for proc, stream in handles:
                try:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=10)
                        except Exception:
                            proc.kill()
                            proc.wait(timeout=10)
                finally:
                    stream.close()
            receipt["processes_cleaned"] = all(p.poll() is not None for p, _ in handles)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--adapter", choices=["command", "function"], required=True)
    parser.add_argument("--width", type=int, choices=[5, 7], required=True)
    parser.add_argument("--offline", action="store_true")
    a = parser.parse_args()
    receipt = {"classification": "FAILED_OR_INCOMPLETE", "stage": "setup",
               "adapter": a.adapter, "width": a.width, "minecraft_version": VERSION,
               "protocol": PROTOCOL, "offline_adapter_requested": a.offline,
               "human_engagement_tested": False,
               "player_equivalence_tested": False, "native_worldgen_comparison": False}
    try:
        execute(json.loads(a.evidence.read_text()), a.adapter, a.width, receipt, a.offline)
    except Exception as exc:
        receipt["failure_type"] = type(exc).__name__
        # Only bounded fixture labels, never server logs or filesystem content.
        if isinstance(exc, RuntimeError) and str(exc).replace("_", "").isalnum() and len(str(exc)) < 100:
            receipt["failure_label"] = str(exc)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt["classification"] in ("PASS_BOUNDED_NATIVE_INTERVENTION",
                                             "PASS_BOUNDED_OFFLINE_INTERVENTION") else 1


if __name__ == "__main__":
    raise SystemExit(main())
