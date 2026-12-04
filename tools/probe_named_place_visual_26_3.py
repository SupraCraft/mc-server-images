#!/usr/bin/env python3
"""Run a bounded exact-Java-26.3 server/client/render visual smoke.

The official server remains semantic authority. Mineflayer supplies a real
protocol client/traversal actor. Prismarine-viewer is presentation-only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import sys
import time
from pathlib import Path
from typing import Any

from smoke_vanilla_runtime import download_verified_server, status_query

PORT = 25571
BOT_NAME = "SupraCraftVisual"


def write_server_config(root: Path) -> None:
    (root / "eula.txt").write_text("eula=true\n", "utf-8")
    (root / "server.properties").write_text(
        "\n".join(
            [
                "server-ip=127.0.0.1",
                "online-mode=false",
                "white-list=false",
                "enforce-whitelist=false",
                f"server-port={PORT}",
                "view-distance=6",
                "simulation-distance=4",
                "spawn-protection=0",
                "max-players=1",
                "enable-rcon=false",
                "enable-query=false",
                "generate-structures=false",
                "level-seed=4242424242",
                "level-type=minecraft:flat",
                'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}' ,
                "sync-chunk-writes=true",
                "motd=SupraCraft named-place visual qualification",
                "",
            ]
        ),
        "utf-8",
    )


def send(process: subprocess.Popen[str], command: str) -> None:
    if process.stdin is None:
        raise RuntimeError("server stdin unavailable")
    process.stdin.write(command + "\n")
    process.stdin.flush()


def wait_server(process: subprocess.Popen[str], protocol: int, timeout: int = 180) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"server exited early: {process.returncode}")
        try:
            status = status_query("127.0.0.1", PORT, protocol)
            if int(status.get("version", {}).get("protocol", -1)) == protocol:
                return status
        except Exception as exc:
            last_error = str(exc)
        time.sleep(1)
    raise RuntimeError(f"server readiness timeout: {last_error}")


def wait_file(path: Path, process: subprocess.Popen[str], timeout: int) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return
        if process.poll() is not None:
            out = ""
            if process.stdout is not None:
                out = process.stdout.read()[-5000:]
            raise RuntimeError(f"worker exited before {path.name}: {process.returncode}; {out!r}")
        time.sleep(0.2)
    raise RuntimeError(f"timeout waiting for {path.name}")


def marker_present(log_text: str, marker: str) -> bool:
    prefix = r"\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: \[Not Secure\] \[Server\] "
    return any(re.fullmatch(prefix + re.escape(marker), line) for line in log_text.splitlines())


def verify_threshold(receipt: dict[str, Any]) -> None:
    threshold = receipt.get("threshold", {})
    start, end = threshold.get("start"), threshold.get("end")
    if not all(isinstance(p, list) and len(p) == 3 and
               all(type(v) in (float, int) and -1000 < v < 1000 for v in p)
               for p in (start, end)):
        raise ValueError("invalid threshold coordinates")
    if not (threshold.get("passed") is True and threshold.get("grounded") is True and
            threshold.get("server_position_witness") is True and
            threshold.get("movement") == "forward_only_no_jump_no_teleport_after_setup" and
            threshold.get("authority") == "grounded_threshold_evidence" and
            type(threshold.get("frames")) is int and threshold["frames"] >= 10 and
            start[2] > 7 and abs(start[0]) <= 1.5 and 1 <= end[2] <= 4 and
            abs(end[0]) <= 1.5 and abs(end[1] - start[1]) <= 0.5):
        raise ValueError("threshold evidence outside bounded contract")


def wait_marker(log_path: Path, marker: str, timeout: int = 12) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if marker_present(log_path.read_text(encoding="utf-8", errors="replace"), marker):
            return
        time.sleep(0.2)
    raise RuntimeError("official server did not emit " + marker)


def build_barn_fixture(server: subprocess.Popen[str]) -> None:
    # A deliberately simple recognizable silhouette using common vanilla blocks
    # that the current 26.x viewer asset fallback can render.
    commands = [
        # Keep the visual fixture deterministic. Entity rendering is a separate
        # compatibility surface from structure/world rendering and must not
        # contaminate this first named-place visual slice.
        "gamerule doMobSpawning false",
        # Java 26.x names the command mutation limit max_block_modifications.
        # The deterministic clearing volume exceeds the vanilla default, so
        # raise it explicitly rather than relying on a silent /fill failure.
        "gamerule max_block_modifications 200000",
        "kill @e[type=!minecraft:player]",
        # /forceload takes block coordinates, not chunk indexes. Cover the
        # complete fixture/terrain envelope so subsequent fills cannot straddle
        # unloaded chunks.
        "forceload add -96 -96 96 96",
        "setworldspawn 0 70 20",
        "fill -32 68 -32 32 90 48 minecraft:air",
        "fill -90 69 -90 90 69 90 minecraft:grass_block",
        # brick barn shell
        "fill -8 70 -6 8 76 6 minecraft:bricks hollow",
        "fill -2 70 6 2 74 6 minecraft:air",
        "fill -2 70 -6 2 74 -6 minecraft:air",
        # dark timber floor / loft
        # Flush floor and thresholds keep the approach readable at ground level.
        "fill -7 70 -5 7 70 5 minecraft:air",
        "fill -7 69 -5 7 69 5 minecraft:dark_oak_planks",
        "fill -2 69 6 2 69 6 minecraft:dark_oak_planks",
        "fill -2 69 -6 2 69 -6 minecraft:dark_oak_planks",
        "fill -7 75 -5 7 75 5 minecraft:spruce_planks",
        # Red stepped gable roof: constant longitudinal ridge along X;
        # taper Z only. The previous two-axis taper was a hipped roof.
        "fill -10 77 -8 10 77 8 minecraft:red_terracotta",
        "fill -10 78 -7 10 78 7 minecraft:red_terracotta",
        "fill -10 79 -6 10 79 6 minecraft:red_terracotta",
        "fill -10 80 -5 10 80 5 minecraft:red_terracotta",
        "fill -10 81 -4 10 81 4 minecraft:red_terracotta",
        "fill -10 82 -3 10 82 3 minecraft:red_terracotta",
        "fill -10 83 -2 10 83 2 minecraft:red_terracotta",
        "fill -10 84 -1 10 84 1 minecraft:red_terracotta",
        "fill -10 85 0 10 85 0 minecraft:red_terracotta",
        # cupola
        "fill -2 84 -2 2 87 2 minecraft:dark_oak_planks hollow",
        "setblock 0 88 0 minecraft:lantern",
        # pens and hay recognition cues
        # Perimeter pens, not solid fence grids. Keep interior walkable.
        "fill -14 70 -5 -10 70 -5 minecraft:oak_fence",
        "fill -14 70 5 -10 70 5 minecraft:oak_fence",
        "fill -14 70 -5 -14 70 5 minecraft:oak_fence",
        "fill -10 70 -5 -10 70 5 minecraft:oak_fence",
        "setblock -12 70 5 minecraft:oak_fence_gate[facing=south]",
        "fill 10 70 -5 14 70 -5 minecraft:oak_fence",
        "fill 10 70 5 14 70 5 minecraft:oak_fence",
        "fill 10 70 -5 10 70 5 minecraft:oak_fence",
        "fill 14 70 -5 14 70 5 minecraft:oak_fence",
        "setblock 12 70 5 minecraft:oak_fence_gate[facing=south]",
        "fill -6 70 3 -4 72 5 minecraft:hay_block",
        "fill 4 70 3 6 72 5 minecraft:hay_block",
        # approach path
        "fill -2 69 7 2 69 24 minecraft:dirt_path",
        # bounded terrain-render diagnostic swatches, outside the authored route.
        # These distinguish grass-specific presentation loss from generic
        # horizontal-surface/chunk rendering defects in the exact-26.3 viewer.
        "fill 20 69 8 27 69 15 minecraft:grass_block",
        "fill 20 69 17 27 69 24 minecraft:dirt",
        "fill -27 69 8 -20 69 15 minecraft:stone",
        "fill -27 69 17 -20 69 24 minecraft:green_concrete",
    ]
    for command in commands:
        send(server, command)
    time.sleep(2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--candidate", choices=("v1","v2","v3"), default="v1")
    args = ap.parse_args()

    evidence = json.loads(args.evidence.read_text("utf-8"))
    info = evidence["artifact_version_json"]
    if info["id"] != "26.3":
        raise RuntimeError("probe requires exact Minecraft Java 26.3 identity")
    protocol = int(info["protocol_version"])

    chrome = (
        shutil.which("google-chrome")
        or shutil.which("google-chrome-stable")
        or shutil.which("chromium")
        or shutil.which("chromium-browser")
    )
    if not chrome:
        raise RuntimeError("no Chrome/Chromium executable found on runner")

    args.output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="named-place-visual-26.3-") as td:
        root = Path(td)
        server_jar = root / "server.jar"
        download_verified_server(evidence, server_jar)
        write_server_config(root)
        properties=root/"server.properties"
        properties.write_text(properties.read_text()+"server-ip=127.0.0.1\n")

        log_path = root / "server.log"
        with log_path.open("w+", encoding="utf-8") as log:
            server = subprocess.Popen(
                ["java", "-Xms512M", "-Xmx1536M", "-jar", str(server_jar), "nogui"],
                cwd=root,
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                text=True,
            )
            bot = None
            try:
                status = wait_server(server, protocol)
                build_barn_fixture(server)
                if args.candidate in ("v2","v3"):
                    # Apply a distinct, reviewable candidate over the historic v1
                    # fixture. Do not write to old immutable artifacts/worlds.
                    from h108_redroof_v2_candidate import commands as v2_commands
                    for candidate_command in v2_commands():
                        send(server, candidate_command)
                    time.sleep(2)
                    # Compare exact v2 control with H114 full work-bay treatment.
                    from h115_redroof_flush_workbay import treatment, checks, observe, SERVER_SHA256
                    import hashlib
                    if hashlib.sha256(server_jar.read_bytes()).hexdigest()!=SERVER_SHA256:
                        raise RuntimeError("H114 official server identity mismatch")
                    cell = "111" if args.candidate == "v3" else "000"
                    for command in treatment(cell):
                        send(server, command)
                    for group, predicates in checks(cell).items():
                        observe(server,log_path,"H115_RENDER_"+cell+"_"+group.upper(),predicates)

                ready = root / "bot.ready"
                setup_ready = root / "setup.ready"
                threshold_ready = root / "threshold.ready"
                threshold_verified = root / "threshold.verified"
                result_path = args.output_dir / "visual-receipt.json"

                env = dict(os.environ)
                env.update(
                    {
                        "MC_HOST": "127.0.0.1",
                        "MC_PORT": str(PORT),
                        "MC_USER": BOT_NAME,
                        "BOT_READY_FILE": str(ready),
                        "SETUP_READY_FILE": str(setup_ready),
                        "THRESHOLD_READY_FILE": str(threshold_ready),
                        "THRESHOLD_VERIFIED_FILE": str(threshold_verified),
                        "VISUAL_OUTPUT_DIR": str(args.output_dir),
                        "VISUAL_RESULT_FILE": str(result_path),
                        "VISUAL_ROUTE_FILE": str(
                            Path(__file__).resolve().parents[1]
                            / "probes/named-place-visual/redroof-route.json"
                        ),
                        "CHROME_PATH": chrome,
                    }
                )

                bot = subprocess.Popen(
                    ["node", str(Path(__file__).with_name("probe_named_place_visual.js"))],
                    cwd=Path(__file__).resolve().parents[1],
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                wait_file(ready, bot, 45)
                # Controller setup occurs once, before capture; client never receives OP.
                send(server, f"gamemode survival {BOT_NAME}")
                send(server, f"tp {BOT_NAME} 0 70 24")
                time.sleep(1)
                setup_ready.write_text("ready\n", "utf-8")

                wait_file(threshold_ready, bot, 150)
                send(server, f"execute if entity @a[name={BOT_NAME},gamemode=survival,x=-1,y=69,z=1,dx=2,dy=2,dz=3] run say SUPRACRAFT_REDROOF_THRESHOLD_OK")
                wait_marker(log_path, "SUPRACRAFT_REDROOF_THRESHOLD_OK")
                threshold_verified.write_text("verified\n", "utf-8")

                try:
                    bot_stdout, _ = bot.communicate(timeout=120)
                except subprocess.TimeoutExpired:
                    bot.kill()
                    bot_stdout, _ = bot.communicate(timeout=10)
                    raise RuntimeError("visual worker timed out: " + bot_stdout[-5000:])

                if not result_path.exists():
                    raise RuntimeError("visual worker produced no receipt: " + bot_stdout[-5000:])
                receipt = json.loads(result_path.read_text("utf-8"))
                if bot.returncode != 0 or not receipt.get("traversal", {}).get("passed"):
                    raise RuntimeError(
                        "visual worker failed: "
                        + json.dumps(receipt, sort_keys=True)
                        + " stdout="
                        + bot_stdout[-5000:]
                    )

                verify_threshold(receipt)
                # Official block-state check is independent of renderer pixels.
                # Preserve the v1 predicate exactly in the historic branch.
                if args.candidate in ("v2","v3"):
                    send(
                        server,
                        "execute "
                        "if block -14 70 6 minecraft:oak_fence_gate "
                        "if block 14 70 6 minecraft:oak_fence_gate "
                        "if block -14 70 0 minecraft:air "
                        "if block -6 70 -1 minecraft:barrel "
                        "if block 2 86 0 minecraft:glass_pane "
                        "if block 0 90 0 minecraft:lantern "
                        "if block 22 69 18 minecraft:grass_block "
                        "if block 0 69 40 minecraft:dirt_path "
                        "if block 0 69 6 minecraft:dark_oak_planks "
                        "run say SUPRACRAFT_V2_VISUAL_FIXTURE_OK"
                    )
                else:
                    # Independently require the actual corrected geometry on the
                    # official server, not just the cupola lantern or a saved image.
                    send(
                        server,
                        "execute "
                        "if block -10 85 0 minecraft:red_terracotta "
                        "if block 10 85 0 minecraft:red_terracotta "
                        "if block 0 85 4 minecraft:air "
                        "if block -12 70 0 minecraft:air "
                        "if block 12 70 0 minecraft:air "
                        "if block -12 70 5 minecraft:oak_fence_gate "
                        "if block 12 70 5 minecraft:oak_fence_gate "
                        "if block -14 70 0 minecraft:oak_fence "
                        "if block 14 70 0 minecraft:oak_fence "
                        "if block 0 69 6 minecraft:dark_oak_planks "
                        "if block 0 70 5 minecraft:air "
                        "if block -5 70 4 minecraft:hay_block "
                        "if block 5 70 4 minecraft:hay_block "
                        "if block 0 88 0 minecraft:lantern "
                        "run say SUPRACRAFT_VISUAL_FIXTURE_OK",
                    )
                time.sleep(1)
                send(server, "save-all flush")
                time.sleep(1)
                send(server, "stop")
                exit_code = server.wait(timeout=45)
                log.flush()
                log.seek(0)
                server_log = log.read()
            finally:
                if bot is not None and bot.poll() is None:
                    bot.kill()
                    bot.wait(timeout=10)
                if server.poll() is None:
                    try:
                        send(server, "stop")
                        server.wait(timeout=20)
                    except Exception:
                        server.kill()
                        server.wait(timeout=10)
                log.flush()
                shutil.copyfile(log_path,args.output_dir/"server.log")

        if exit_code != 0:
            raise RuntimeError(f"server exit code {exit_code}")
        fixture_marker = (
            "SUPRACRAFT_V2_VISUAL_FIXTURE_OK" if args.candidate in ("v2","v3")
            else "SUPRACRAFT_VISUAL_FIXTURE_OK"
        )
        if not marker_present(server_log, fixture_marker):
            raise RuntimeError("official server did not verify chosen visual fixture")
        errors = [
            line for line in server_log.splitlines()
            if "/ERROR]:" in line or "/ERROR] " in line
        ]
        if errors:
            raise RuntimeError("server emitted ERROR lines: " + " | ".join(errors[-20:]))

        receipt["candidate_variant"] = args.candidate
        receipt["candidate_status"] = (
            "NEW_PUBLIC_GEOMETRY_PENDING_VISUAL_REVIEW" if args.candidate in ("v2","v3")
            else "HISTORICAL_BASELINE_CONTROL_NOT_NEW_QUALIFICATION"
        )
        if args.candidate in ("v2","v3"):
            receipt["workbay_doe_cell"] = cell
            receipt["workbay_floor_y"] = 69
            receipt["workbay_native_checks"] = list(checks(cell))
        receipt["historic_visual_evidence_preserved"] = True
        receipt["official_server_verified"] = True
        receipt["status_protocol"] = int(status.get("version", {}).get("protocol", -1))
        receipt["chrome_executable"] = Path(chrome).name
        result_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", "utf-8")

        # Materialize the stock-client HIL packet while the exact saved world is
        # still available. This is presentation/review preparation only; it
        # does not confer semantic or visual acceptance.
        repo_root = Path(__file__).resolve().parents[1]
        world_dir = root / "world"
        route_path = repo_root / "probes/named-place-visual/redroof-route.json"
        packager = repo_root / "tools/package_named_place_hil.py"
        subprocess.run(
            [
                sys.executable,
                str(packager),
                "--world",
                str(world_dir),
                "--provenance",
                str(result_path),
                "--route",
                str(route_path),
                "--output-dir",
                str(args.output_dir),
                "--place-id",
                "redroof-husbandry-hall",
            ],
            cwd=repo_root,
            check=True,
        )

        print(json.dumps(receipt, indent=2, sort_keys=True))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
