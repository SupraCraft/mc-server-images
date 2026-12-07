#!/usr/bin/env python3
"""Offline source-level test of post-oracle handoff; no Minecraft or network."""
import ast
import concurrent.futures
import hashlib
import json
from pathlib import Path
import tempfile

probe = Path(__file__).resolve().parents[1] / "tools/probe_ordinary_harvest_craft_263.py"
text = probe.read_text(encoding="utf-8")
tree = ast.parse(text)
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "observe_dig_terminal")
source = ast.get_source_segment(text, node) + "\n"

def run(cell):
    disposition, mutation = cell
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        witness = root / "bot.json"
        receipt = {"dig_witness": {"wire_dig": [{"sequence": 1}], "wire_feedback": [{"sequence": 1}]}}
        def require(ok, label):
            if not ok:
                raise RuntimeError(label)
        def wait_file(path, bot, timeout):
            assert timeout == 15 and path.name == "dig.observed.ready"
            assert (root / "dig.observed").read_text() == disposition + "\n"
            assert not (root / "dig.observed.tmp").exists()
            if mutation == "timeout":
                raise RuntimeError("timeout")
            snapshot = {"native_oracle_disposition": disposition, "wire_dig": [{"sequence": 1}],
                        "wire_feedback": [{"sequence": 1}, {"sequence": 2}]}
            if mutation == "wrong_disposition":
                snapshot["native_oracle_disposition"] = "WRONG"
            if mutation == "prefix_drift":
                snapshot["wire_feedback"][0]["sequence"] = 3
            if mutation == "missing_list":
                snapshot.pop("wire_dig")
            witness.write_text(json.dumps(snapshot))
            path.write_text("ready\n")
        if mutation == "stale":
            (root / "dig.observed.ready").write_text("old\n")
        namespace = {"require": require, "wait_file": wait_file, "json": json}
        exec(source, namespace)
        expected = {"positive": None, "timeout": "timeout", "wrong_disposition": "DIG_OBSERVATION_DISPOSITION",
                    "prefix_drift": "DIG_OBSERVATION_PREFIX", "missing_list": "DIG_OBSERVATION_PREFIX",
                    "stale": "STALE_DIG_OBSERVATION", "invalid": "BAD_ORACLE_DISPOSITION"}[mutation]
        actual = None
        try:
            namespace["observe_dig_terminal"](root, None, witness, receipt, disposition)
        except RuntimeError as exc:
            actual = str(exc)
        return {"disposition": disposition, "mutation": mutation, "actual": actual, "expected": expected,
                "pass": actual == expected and ("dig_post_oracle_witness" in receipt) == (expected is None)}

if __name__ == "__main__":
    cells = [(d, m) for d in ("AIR_CONFIRMED", "LOG_RETAINED", "UNKNOWN")
             for m in ("positive", "timeout", "wrong_disposition", "prefix_drift", "missing_list", "stale")]
    cells.append(("INVALID", "invalid"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(run, cells))
    report = {"scope": "exact extracted candidate helper; real temporary files; mocked bot/wait_file",
              "helper_sha256": hashlib.sha256(source.encode()).hexdigest(),
              "passed": sum(x["pass"] for x in rows), "total": len(rows), "rows": rows}
    print(json.dumps(report, indent=2))
    assert report["passed"] == report["total"]
