#!/usr/bin/env python3
"""Public synthetic 26.3 selector-volume calibration, not traversal proof.

Uses exact server identity + existing smoke download/status primitives. Each
native treatment is a fresh disposable world; operators only set up the probe.
No game assets, world saves, or private source in the receipt.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unittest

from smoke_vanilla_runtime import download_verified_server, status_query

SERVER_SHA = "d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
PORT = 25583
TAG = "H122Probe"
TARGET = "@e[type=minecraft:sheep,tag=" + TAG + "]"
ONE = TARGET[:-1] + ",limit=1]"
CENTER = (0.5, 70.0, 0.5)
PREFIX = re.compile(r"^\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: \[Not Secure\] \[Server\] (H122_[A-Z0-9_]+)$")
DATA = re.compile(r"^\[\d{2}:\d{2}:\d{2}\] \[Server thread/INFO\]: (?:System chat: )?[^:\[\]\r\n]+ has the following entity data: (.*)$")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def markers(raw):
    return [m[1] for line in raw.splitlines() if (m := PREFIX.fullmatch(line))]


def volume(axis, sign, offset):
    """One-block query box; offset measured outward from the entity anchor."""
    if axis not in range(3) or sign not in (-1, 1):
        raise ValueError("invalid face")
    origin = [0.0, 70.0, 0.0]
    origin[axis] = CENTER[axis] + offset if sign == 1 else CENTER[axis] - 1 - offset
    return TARGET[:-1] + "," + ",".join(
        f"{k}={v:.2f}" for k, v in zip("xyz", origin)
    ) + ",dx=0,dy=0,dz=0]"


def plan():
    rows = []
    for axis in (0, 2, 1):
        for sign in (-1, 1):
            offsets = (
                [-0.1, 0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 1.0]
                if axis != 1 else
                ([-0.2, -0.1, 0.0, 0.1, 0.2, 0.5] if sign == -1 else
                 [0.0, 0.1, 0.3, 0.5, 0.7, 0.9, 1.1, 1.3, 1.5, 1.7, 2.0])
            )
            for offset in offsets:
                rows.append(dict(id=f"H122_P{len(rows):03d}", axis=axis, sign=sign,
                                 offset=offset, selector=volume(axis, sign, offset)))
    return rows


def count_commands(marker, n):
    return ["scoreboard players set #count h122 0",
            f"execute as {TARGET} run scoreboard players add #count h122 1",
            f"execute if score #count h122 matches {n} run say {marker}"]


def require_once(raw, marker):
    if markers(raw).count(marker) != 1:
        raise ValueError("missing or duplicate marker " + marker)


def extract_snapshot(raw, name):
    lines = raw.splitlines()
    def indices(suffix):
        return [i for i,line in enumerate(lines) if (m := PREFIX.fullmatch(line)) and m[1] == name + suffix]
    begin, end = indices("_BEGIN"), indices("_END")
    if len(begin) != 1 or len(end) != 1 or begin[0] >= end[0]:
        raise ValueError("invalid snapshot envelope " + name)
    rows = [m[1] for line in lines[begin[0]+1:end[0]] if (m := DATA.fullmatch(line))]
    if len(rows) != 2 or not re.fullmatch(r"\[I;\s*-?\d+(?:,\s*-?\d+){3}\]", rows[0]):
        raise ValueError("missing or invalid UUID/Pos " + name)
    pos = re.fullmatch(r"\[\s*(-?\d+(?:\.\d+)?)[dD]?,\s*(-?\d+(?:\.\d+)?)[dD]?,\s*(-?\d+(?:\.\d+)?)[dD]?\s*\]", rows[1])
    if not pos or tuple(map(float, pos.groups())) != CENTER:
        raise ValueError("unexpected stationary position " + name)
    return rows[0]


def classify(raw, rows):
    observed = []
    for row in rows:
        key = row["id"]
        require_once(raw, key + "_ONE")
        names = markers(raw)
        hit, miss = names.count(key + "_HIT"), names.count(key + "_MISS")
        if (hit, miss) not in ((1, 0), (0, 1)):
            raise ValueError("ambiguous selector observation " + key)
        # Enforce actual order rather than accepting a matching bag of markers.
        expected = [key + "_ONE", key + ("_HIT" if hit else "_MISS")]
        if [m for m in names if m.startswith(key + "_")] != expected:
            raise ValueError("out-of-order probe " + key)
        observed.append(dict(row, hit=bool(hit)))
    brackets = []
    for axis in (0, 2, 1):
        for sign in (-1, 1):
            face = [r for r in observed if r["axis"] == axis and r["sign"] == sign]
            hits = [r["offset"] for r in face if r["hit"]]
            misses = [r["offset"] for r in face if not r["hit"]]
            if not hits or not misses or max(hits) >= min(misses):
                raise ValueError("nonmonotone/unbracketed selector face")
            # This is an observed selector transition, not independent AABB metrology.
            brackets.append(dict(axis=axis, sign=sign, hit=max(hits), miss=min(misses)))
            if axis != 1 and not any(r["offset"] == 0.1 and r["hit"] for r in face):
                raise ValueError("center-only not discriminated at lateral face")
    return observed, brackets


def run(age, evidence_path, out):
    out.mkdir(parents=True, exist_ok=False)
    log = out / "server.log"
    receipt = {"schema": "h122-selector-calibration/1", "treatment": age,
               "status": "FIRST_RED", "native_aabb_measured": False,
               "traversal_qualified": False, "gameplay_accepted": False}
    commands = []
    try:
        evidence = json.loads(evidence_path.read_text())
        ver = evidence["artifact_version_json"]
        if (ver["id"], ver["protocol_version"], ver["java_version"]) != ("26.3", 777, 25):
            raise ValueError("release identity drift")
        receipt["release_identity_sha256"] = digest(evidence_path)
        receipt["java"] = subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT, text=True).strip()
        with tempfile.TemporaryDirectory(prefix="h122-public-selector-") as temp:
            root = Path(temp)
            jar = root / "server.jar"
            download_verified_server(evidence, jar)
            if digest(jar) != SERVER_SHA:
                raise ValueError("server jar digest drift")
            receipt["jar_sha256"] = SERVER_SHA
            (root / "eula.txt").write_text("eula=true\n")
            (root / "server.properties").write_text(
                "online-mode=false\nserver-ip=127.0.0.1\nserver-port=25583\n"
                "enable-rcon=false\nenable-query=false\nmax-players=1\nview-distance=2\n"
                "simulation-distance=2\nlevel-type=minecraft:flat\ngenerate-structures=false\n"
                "level-seed=122\nspawn-protection=0\n"
                'generator-settings={"biome":"minecraft:plains","features":false,"lakes":false,"layers":[{"block":"minecraft:bedrock","height":1},{"block":"minecraft:dirt","height":2},{"block":"minecraft:grass_block","height":1}],"structure_overrides":[]}\n')
            with log.open("w", encoding="utf-8") as stream:
                proc = subprocess.Popen(["java", "-Xms512M", "-Xmx1536M", "-jar", str(jar), "nogui"],
                    cwd=root, stdin=subprocess.PIPE, stdout=stream, stderr=subprocess.STDOUT, text=True)
                def send(cmd):
                    commands.append(cmd)
                    proc.stdin.write(cmd + "\n")
                    proc.stdin.flush()
                def raw():
                    return log.read_text(encoding="utf-8", errors="strict")
                def wait(marker, timeout=30):
                    until = time.monotonic() + timeout
                    while time.monotonic() < until:
                        if proc.poll() is not None:
                            raise RuntimeError("server exited")
                        if marker in markers(raw()):
                            return
                        time.sleep(.15)
                    raise RuntimeError("missing terminal witness " + marker)
                def wait_condition(prefix, predicate, timeout=30):
                    until = time.monotonic() + timeout
                    attempt = 0
                    while time.monotonic() < until:
                        mark = f"{prefix}_{attempt:03d}"
                        send(predicate + " run say " + mark)
                        send("say " + mark + "_END")
                        wait(mark + "_END", 10)
                        if markers(raw()).count(mark) == 1:
                            return
                        attempt += 1
                        time.sleep(.25)
                    raise RuntimeError("condition readiness expired " + prefix)
                def wait_count(prefix, n, timeout=30):
                    until = time.monotonic() + timeout
                    attempt = 0
                    while time.monotonic() < until:
                        mark = f"{prefix}_{attempt:03d}"
                        for cmd in count_commands(mark, n):
                            send(cmd)
                        send("say " + mark + "_END")
                        wait(mark + "_END", 10)
                        if markers(raw()).count(mark) == 1:
                            return
                        attempt += 1
                        time.sleep(.25)
                    raise RuntimeError("entity count readiness expired " + prefix)
                def snapshot(name):
                    send("say " + name + "_BEGIN")
                    send("data get entity " + ONE + " UUID")
                    send("data get entity " + ONE + " Pos")
                    send("say " + name + "_END")
                def summon():
                    ticks = 0 if age == "adult" else -24000
                    send('summon minecraft:sheep 0.5 70 0.5 {Tags:["H122Probe"],Age:'+str(ticks)+',NoAI:1b,NoGravity:1b,PersistenceRequired:1b}')
                try:
                    deadline = time.monotonic() + 180
                    while time.monotonic() < deadline:
                        if proc.poll() is not None:
                            raise RuntimeError("early server exit")
                        try:
                            status = status_query("127.0.0.1", PORT, 777)
                            if status["version"] == {"name": "26.3", "protocol": 777} and "Done (" in raw():
                                break
                        except (OSError, EOFError, ValueError, KeyError):
                            pass
                        time.sleep(.5)
                    else:
                        raise RuntimeError("readiness expired")
                    receipt["status_version"] = status["version"]
                    send("forceload add 0 0")
                    wait_condition("H122_CHUNK_READY", "execute if loaded 0 70 0")
                    send("scoreboard objectives add h122 dummy")
                    for cmd in count_commands("H122_MISSING", 0):
                        send(cmd)
                    send("execute unless entity " + volume(0, 1, -0.1) + " run say H122_MISSING_QUERY")
                    summon()
                    wait_count("H122_ENTITY_READY", 1)
                    for cmd in count_commands("H122_UNIQUE_BEFORE", 1):
                        send(cmd)
                    send("execute store result score #age h122 run data get entity " + ONE + " Age")
                    send("execute if entity " + ONE + " if score #age h122 matches " + ("0" if age == "adult" else "..-1") + " run say H122_AGE")
                    snapshot("H122_PRE")
                    rows = plan()
                    for row in rows:
                        key, selector = row["id"], row["selector"]
                        for cmd in count_commands(key + "_ONE", 1):
                            send(cmd)
                        send("execute if entity " + selector + " run say " + key + "_HIT")
                        send("execute unless entity " + selector + " run say " + key + "_MISS")
                    snapshot("H122_POST")
                    for cmd in count_commands("H122_UNIQUE_AFTER", 1):
                        send(cmd)
                    summon()
                    wait_count("H122_DUPLICATE_READY", 2)
                    for cmd in count_commands("H122_DUPLICATE", 2):
                        send(cmd)
                    send("execute unless score #count h122 matches 1 run say H122_DUPLICATE_REJECTED")
                    send("kill " + TARGET)
                    send("say H122_TERMINAL")
                    wait("H122_TERMINAL", 90)
                    send("stop")
                    if proc.wait(timeout=45) != 0:
                        raise RuntimeError("server stop failed")
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=10)
        text = log.read_text(encoding="utf-8")
        if "/ERROR]:" in text or "/ERROR] " in text:
            raise ValueError("server error log")
        for marker in ("MISSING","MISSING_QUERY","UNIQUE_BEFORE","AGE","UNIQUE_AFTER",
                       "DUPLICATE","DUPLICATE_REJECTED","TERMINAL"):
            require_once(text, "H122_" + marker)
        before_uuid = extract_snapshot(text, "H122_PRE")
        if before_uuid != extract_snapshot(text, "H122_POST"):
            raise ValueError("entity UUID changed")
        receipt["entity_uuid_nbt"] = before_uuid
        receipt["observations"], receipt["selector_transition_brackets"] = classify(text, rows)
        receipt["status"] = "SELECTOR_VOLUME_CALIBRATED_BOUNDED"
    except Exception as exc:
        receipt["error"] = f"{type(exc).__name__}: {exc}"
        if log.exists():
            lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
            receipt["server_errors"] = [line for line in lines if "/ERROR]:" in line or "/ERROR] " in line][:20]
            receipt["last_server_lines"] = lines[-25:]
        raise
    finally:
        (out / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        receipt["commands_sha256"] = digest(out / "commands.json")
        if log.exists():
            receipt["log_sha256"] = digest(log)
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        print(json.dumps(receipt, sort_keys=True))


class SourceControls(unittest.TestCase):
    def line(self, m):
        return "[12:34:56] [Server thread/INFO]: [Not Secure] [Server] " + m
    def fixture(self):
        lines = []
        for r in plan():
            hit = r["offset"] < (0.4 if r["axis"] != 1 else (0 if r["sign"] == -1 else 1.1))
            lines += [self.line(r["id"]+"_ONE"), self.line(r["id"]+("_HIT" if hit else "_MISS"))]
        return lines
    def test_exact_plan(self):
        rows = plan()
        self.assertEqual(len(rows), 53)
        self.assertEqual(len({r["id"] for r in rows}), 53)
        self.assertEqual(volume(0, 1, .1), "@e[type=minecraft:sheep,tag=H122Probe,x=0.60,y=70.00,z=0.00,dx=0,dy=0,dz=0]")
        self.assertIn("x=-0.60", volume(0, -1, .1))
    def test_bounded_fixture(self):
        self.assertEqual(len(classify("\n".join(self.fixture()), plan())[1]), 6)
    def test_missing_duplicate_both_and_order(self):
        lines = self.fixture()
        for bad in (lines[1:], lines+[lines[0]], lines+[self.line("H122_P000_MISS")], [lines[1],lines[0]]+lines[2:]):
            with self.subTest(first=bad[:2]), self.assertRaises(ValueError):
                classify("\n".join(bad), plan())
    def test_center_only_rejected(self):
        lines = self.fixture()
        for r in plan():
            if r["axis"] != 1 and r["offset"] >= 0:
                lines = [line.replace(r["id"]+"_HIT", r["id"]+"_MISS") for line in lines]
        with self.assertRaisesRegex(ValueError, "center-only"):
            classify("\n".join(lines), plan())
    def test_nonmonotone_rejected(self):
        lines = self.fixture()
        lines = [line.replace("H122_P008_MISS","H122_P008_HIT") for line in lines]
        with self.assertRaises(ValueError):
            classify("\n".join(lines), plan())
    def test_snapshot_identity(self):
        raw = "\n".join([self.line("H122_PRE_BEGIN"),
            "[12:34:56] [Server thread/INFO]: Sheep has the following entity data: [I; 1, -2, 3, 4]",
            "[12:34:56] [Server thread/INFO]: Sheep has the following entity data: [0.5d, 70.0d, 0.5d]",
            self.line("H122_PRE_END")])
        self.assertEqual(extract_snapshot(raw, "H122_PRE"), "[I; 1, -2, 3, 4]")
        with self.assertRaises(ValueError):
            extract_snapshot(raw.replace("70.0d","70.1d"), "H122_PRE")
    def test_marker_spoof_rejected(self):
        with self.assertRaises(ValueError):
            require_once("[12:34:56] [Server thread/INFO]: player H122_AGE", "H122_AGE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--age", choices=("adult", "baby"))
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.selftest:
        unittest.main(argv=["source-controls"], verbosity=2)
    elif args.age and args.evidence and args.out:
        run(args.age, args.evidence, args.out)
    else:
        parser.error("provide --selftest or all native inputs")
