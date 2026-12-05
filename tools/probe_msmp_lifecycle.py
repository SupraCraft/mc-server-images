#!/usr/bin/env python3
"""Read-only MSMP lifecycle observation against an isolated, verified vanilla server."""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import socket
import string
import subprocess
import tempfile
import time
from pathlib import Path

import websocket
from smoke_vanilla_runtime import download_verified_server, status_query

HOST = "127.0.0.1"
STATUS = "minecraft:server/status"
PLAYERS = "minecraft:players"
DISCOVER = "rpc.discover"


def reserve_ports():
    with socket.socket() as a, socket.socket() as b:
        a.bind((HOST, 0))
        b.bind((HOST, 0))
        return a.getsockname()[1], b.getsockname()[1]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def state(response):
    value = response.get("result")
    if isinstance(value, dict) and isinstance(value.get("status"), dict):
        value = value["status"]
    if isinstance(value, dict) and type(value.get("started")) is bool:
        return value["started"]
    return None


class Observer:
    def __init__(self, port, secret, events, receipt=None):
        self.ws = websocket.create_connection(
            f"ws://{HOST}:{port}", timeout=3, suppress_origin=True,
            header=["Authorization: Bearer " + secret],
        )
        self.events = events
        self.receipt = receipt
        self.secret = secret
        self.seq = 0

    def close(self):
        self.ws.close(timeout=1)

    def recv(self):
        message = json.loads(self.ws.recv())
        if not isinstance(message, dict):
            raise ValueError("unexpected RPC message shape")
        if "method" in message and "id" not in message:
            self.events.append(message["method"])
            if self.receipt is not None:
                samples = self.receipt.setdefault("notification_samples", [])
                encoded = json.dumps(message)
                if len(samples) < 40 and len(encoded) < 12000 and self.secret not in encoded:
                    samples.append(message)
        return message

    def call(self, method, explicit_params=True):
        self.seq += 1
        ident = self.seq
        request = {"jsonrpc": "2.0", "id": ident, "method": method}
        if explicit_params and method != DISCOVER:
            request["params"] = []
        self.ws.send(json.dumps(request))
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            response = self.recv()
            if response.get("id") == ident:
                if self.receipt is not None and method != DISCOVER:
                    samples = self.receipt.setdefault("rpc_samples", [])
                    if len(samples) < 24:
                        # Preserve bounded original responses in this empty, loopback-only fixture.
                        encoded = json.dumps(response)
                        if self.secret not in encoded and len(encoded) < 12000:
                            samples.append({"method": method, "explicit_params": explicit_params,
                                            "response": response})
                if response.get("jsonrpc") != "2.0":
                    raise ValueError("invalid RPC version")
                return response
        raise TimeoutError("RPC response deadline")

    def observe_until(self, deadline, predicate):
        while time.monotonic() < deadline and not predicate():
            try:
                self.recv()
            except websocket.WebSocketTimeoutException:
                continue
            except websocket.WebSocketConnectionClosedException:
                break


def result(response):
    if "error" in response or "result" not in response:
        raise ValueError("RPC returned error or no result")
    value = response["result"]
    if isinstance(value, dict) and "error" in value and "jsonrpc" in value:
        raise ValueError("nested RPC error")
    return value


def error_code(response):
    error = response.get("error")
    if not isinstance(error, dict) and isinstance(response.get("result"), dict):
        error = response["result"].get("error")
    return error.get("code") if isinstance(error, dict) else None


def pre_initialization_rejection(response, method):
    error = response.get("error")
    return (isinstance(error, dict) and error.get("code") == -32600
            and error.get("data") == "Method cannot be dispatched pre server initialization: " + method)


def console(proc, command):
    proc.stdin.write(command + "\n")
    proc.stdin.flush()


def probe(evidence, receipt):
    version = evidence["artifact_version_json"]["id"]
    protocol = evidence["artifact_version_json"]["protocol_version"]
    game_port, management_port = reserve_ports()
    secret = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(40))
    events = receipt["notifications"]
    with tempfile.TemporaryDirectory(prefix="msmp-lifecycle-") as tmp:
        root = Path(tmp)
        jar = root / "server.jar"
        download_verified_server(evidence, jar)
        digest = hashlib.sha256(jar.read_bytes()).hexdigest()
        if digest != evidence["server_artifact"]["sha256"]:
            raise ValueError("server SHA-256 mismatch")
        receipt["server_sha256"] = digest
        (root / "eula.txt").write_text("eula=true\n", encoding="utf-8")
        props = {
            "server-ip": HOST, "server-port": game_port,
            "online-mode": "true", "white-list": "true",
            "enable-rcon": "false", "enable-query": "false",
            "management-server-enabled": "true", "management-server-host": HOST,
            "management-server-port": management_port,
            "management-server-tls-enabled": "false",
            "management-server-secret": secret, "status-heartbeat-interval": 1,
            "level-seed": 3819, "level-type": "minecraft:flat",
            "view-distance": 2, "simulation-distance": 2,
        }
        (root / "server.properties").write_text(
            "".join(f"{key}={value}\n" for key, value in props.items()), encoding="utf-8")
        obs = None
        with (root / "server.log").open("w", encoding="utf-8") as log:
            proc = subprocess.Popen(
                ["java", "-Xms512M", "-Xmx1536M", "-jar", str(jar), "nogui"],
                cwd=root, stdin=subprocess.PIPE, stdout=log,
                stderr=subprocess.STDOUT, text=True,
            )
            try:
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline and proc.poll() is None:
                    try:
                        obs = Observer(management_port, secret, events, receipt)
                        break
                    except (OSError, websocket.WebSocketException):
                        time.sleep(.15)
                if obs is None:
                    raise RuntimeError("management endpoint never connected")
                receipt["stage"] = "discovery"
                schema = result(obs.call(DISCOVER))
                if not isinstance(schema, dict) or not schema:
                    raise ValueError("empty discovery")
                if secret in json.dumps(schema):
                    raise ValueError("secret in discovery payload")
                receipt["discovery"] = schema
                receipt["discovery_sha256"] = hashlib.sha256(canonical(schema)).hexdigest()
                receipt["management_protocol_version"] = schema.get("info", {}).get("version")
                if receipt["management_protocol_version"] != "3.1.0":
                    raise RuntimeError("unexpected management protocol version for this 26.3 probe")

                # Discovery is not readiness. Observe the actual status and probe one
                # harmless read-only method when the server is demonstrably pre-ready.
                receipt["stage"] = "status_poll"
                deadline = time.monotonic() + 180
                explicit_params = False
                while time.monotonic() < deadline and proc.poll() is None:
                    response = obs.call(STATUS, explicit_params=explicit_params)
                    ready = state(response)
                    if ready is None:
                        # The observed 26.3 initialization gate precedes started=false.
                        # The exact native error is evidence; generic failures are not.
                        if pre_initialization_rejection(response, STATUS):
                            receipt["pre_initialization_status_denied"] = True
                            if not receipt["pre_initialization_players_denied"]:
                                other = obs.call(PLAYERS)
                                if pre_initialization_rejection(other, PLAYERS):
                                    receipt["pre_initialization_players_denied"] = True
                                else:
                                    receipt["pre_initialization_players_probe_not_denied"] = True
                        explicit_params = not explicit_params
                        time.sleep(.15)
                        continue
                    if ready:
                        receipt["ready_status_observed"] = True
                        break
                    receipt["pre_ready_status_observed"] = True
                    if not receipt["pre_ready_players_probe_done"]:
                        other = obs.call(PLAYERS)
                        receipt["pre_ready_players_probe_done"] = True
                        receipt["pre_ready_read_error_code"] = error_code(other)
                        # Bracket the read. A started=false observation alone does not
                        # prove the adjacent read occurred before gameplay readiness.
                        after = obs.call(STATUS, explicit_params=explicit_params)
                        receipt["pre_ready_players_bracketed"] = state(after) is False
                        receipt["pre_ready_players_result_observed"] = "result" in other
                        if state(after) is True:
                            receipt["ready_status_observed"] = True
                            break
                    time.sleep(.15)
                if not receipt["ready_status_observed"]:
                    raise RuntimeError("server never reached ready state")
                receipt["stage"] = "ready_players"
                receipt["ready_players_response"] = result(obs.call(PLAYERS))
                # Independent game protocol status, not merely an MSMP declaration.
                receipt["stage"] = "game_protocol"
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    try:
                        actual = status_query(HOST, game_port, protocol)
                        if actual.get("version", {}).get("protocol") == protocol:
                            receipt["game_protocol_confirmed"] = True
                            break
                    except (OSError, EOFError, ValueError):
                        time.sleep(.3)
                if not receipt["game_protocol_confirmed"]:
                    raise RuntimeError("independent game status not confirmed")

                # Negative authentication test; do not print exception/header data.
                receipt["stage"] = "auth_negative"
                try:
                    rejected = Observer(management_port, "0" * 40, [])
                except websocket.WebSocketBadStatusException as exc:
                    receipt["wrong_secret_http_status"] = exc.status_code
                else:
                    rejected.close()
                    raise RuntimeError("wrong secret unexpectedly authenticated")
                if receipt["wrong_secret_http_status"] not in (401, 403):
                    raise RuntimeError("unexpected authentication rejection")

                receipt["stage"] = "reconnect"
                obs.close()
                obs = Observer(management_port, secret, events, receipt)
                receipt["reconnect_schema_equal"] = result(obs.call(DISCOVER)) == schema
                receipt["reconnect_ready"] = state(obs.call(STATUS, explicit_params=explicit_params)) is True
                if not receipt["reconnect_schema_equal"] or not receipt["reconnect_ready"]:
                    raise RuntimeError("reconnect reconciliation failed")

                # MSMP remains observer-only. External console is the stimulus.
                receipt["stage"] = "console_save"
                start = len(events)
                console(proc, "save-all flush")
                obs.observe_until(time.monotonic() + 25,
                    lambda: "minecraft:notification/server/saved" in events[start:])
                receipt["save_notifications"] = events[start:]
                receipt["stage"] = "console_stop"
                start = len(events)
                console(proc, "stop")
                obs.observe_until(time.monotonic() + 30,
                    lambda: "minecraft:notification/server/stopping" in events[start:])
                receipt["stop_notifications"] = events[start:]
                receipt["process_exit_code"] = proc.wait(timeout=45)
                receipt["persisted_level_dat"] = (root / "world/level.dat").is_file()
                if receipt["process_exit_code"] != 0 or not receipt["persisted_level_dat"]:
                    raise RuntimeError("graceful exit/persisted world not confirmed")
            finally:
                try:
                    if obs is not None:
                        obs.close()
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait(timeout=10)
                    receipt["temporary_process_cleaned"] = proc.poll() is not None
    receipt["stage"] = "complete"
    # Missing observation is incomplete, not evidence that the feature is absent.
    receipt["classification"] = ("PASS_OBSERVED_LIFECYCLE"
        if receipt["pre_ready_status_observed"]
        and receipt["pre_initialization_status_denied"]
        and receipt["pre_initialization_players_denied"]
        and "minecraft:notification/server/saved" in receipt["save_notifications"]
        and "minecraft:notification/server/stopping" in receipt["stop_notifications"]
        else "PARTIAL_OBSERVATION")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    receipt = {
        "minecraft_version": evidence["artifact_version_json"]["id"],
        "expected_protocol": evidence["artifact_version_json"]["protocol_version"],
        "classification": "FAILED_OR_INCOMPLETE",
        "pre_ready_status_observed": False, "pre_ready_read_error_code": None,
        "ready_status_observed": False, "game_protocol_confirmed": False,
        "notifications": [], "temporary_process_cleaned": False,
        "management_mutation_issued": False, "tls_disabled_loopback_only": True,
        "stage": "setup",
        "pre_initialization_status_denied": False,
        "pre_initialization_players_denied": False,
        "pre_initialization_players_probe_not_denied": False,
        "pre_ready_players_probe_done": False,
        "pre_ready_players_bracketed": False,
        "pre_ready_players_result_observed": False,
    }
    try:
        probe(evidence, receipt)
    except Exception as exc:
        # Never publish exception text, process logs, properties, or credentials.
        receipt["failure_type"] = type(exc).__name__
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in receipt.items() if k != "discovery"}, sort_keys=True))
    return 0 if receipt["classification"] == "PASS_OBSERVED_LIFECYCLE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
