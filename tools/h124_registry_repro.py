#!/usr/bin/env python3
"""Public-only official 26.3 report identity and semantic reproducibility.
No Minecraft binary, registry report, world, or private input is published.
The normalized digest is an experimental fingerprint, not a new registry.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from smoke_vanilla_runtime import download_verified_server

RAW_PIN = "7a0de8aaf7b04d00c40b8ffdc4cfe75184cff2e821d336a020573201867105a4"
JAR_PIN = "d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
FIXTURES = {
    "minecraft:chest": ({"facing":"south","type":"single","waterlogged":"false"},5550),
    "minecraft:redstone_lamp": ({"lit":"false"},11214),
    "minecraft:lantern": ({"hanging":"false","waterlogged":"false"},24197),
}


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def strict_load(raw):
    def unique(pairs):
        result = {}
        for k,v in pairs:
            if k in result:
                raise ValueError("duplicate key")
            result[k] = v
        return result
    def reject(s):
        raise ValueError("nonfinite JSON constant " + s)
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject)


def normalized(blocks, expected_blocks=1286, expected_states=35723):
    if not isinstance(blocks,dict) or len(blocks)!=expected_blocks:
        raise ValueError("block cardinality drift")
    ids=set()
    out={}
    for name, row in blocks.items():
        if not isinstance(name,str) or not name.startswith("minecraft:") or not isinstance(row,dict):
            raise ValueError("block identity drift")
        states=row.get("states")
        if not isinstance(states,list) or not states:
            raise ValueError("state list absent")
        result=[]
        defaults=0
        prop_keys=set()
        for state in states:
            ident=state["id"]
            if type(ident) is not int or ident in ids or ident<0:
                raise ValueError("state identity drift")
            ids.add(ident)
            props=state.get("properties")
            if props is None: props={}
            if not isinstance(props,dict) or any(type(k) is not str or type(v) is not str for k,v in props.items()):
                raise ValueError("state property drift")
            default=state.get("default",False)
            if type(default) is not bool:
                raise ValueError("default type drift")
            defaults+=default
            key=tuple(sorted(props.items()))
            if key in prop_keys:
                raise ValueError("nonunique state properties")
            prop_keys.add(key)
            result.append({"id":ident,"properties":props,"default":default})
        if defaults!=1:
            raise ValueError("default cardinality drift")
        out[name]=sorted(result,key=lambda r:r["id"])
    if ids!=set(range(expected_states)):
        raise ValueError("state ID range drift")
    return out


def semantic_digest(value):
    return sha(json.dumps(value,ensure_ascii=True,sort_keys=True,allow_nan=False,
                          separators=(",",":")).encode("utf-8"))


def run(evidence_path, output):
    receipt={"schema":"h124-public-registry-repro/1","status":"FIRST_RED",
             "report_payload_retained":False,"gameplay_accepted":False}
    output.parent.mkdir(parents=True,exist_ok=True)
    try:
        evidence=json.loads(evidence_path.read_text())
        version=evidence["artifact_version_json"]
        if (version["id"],version["protocol_version"],version["java_version"])!=("26.3",777,25):
            raise ValueError("release identity drift")
        receipt["release_identity_sha256"]=sha(evidence_path.read_bytes())
        receipt["java"]=subprocess.check_output(["java","-version"],stderr=subprocess.STDOUT,text=True).strip()
        with tempfile.TemporaryDirectory(prefix="h124-catalog-") as tmp:
            root=Path(tmp); jar=root/"server.jar"
            download_verified_server(evidence,jar)
            actual=sha(jar.read_bytes())
            if actual!=JAR_PIN:
                raise ValueError("server jar digest drift")
            receipt["jar_sha256"]=actual
            generated=root/"generated"
            result=subprocess.run(["java","-DbundlerMainClass=net.minecraft.data.Main","-jar",str(jar),
                                   "--reports","--output",str(generated)],cwd=root,stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT,timeout=240)
            receipt["generator_log_sha256"]=sha(result.stdout)
            receipt["generator_exit"]=result.returncode
            if result.returncode:
                raise RuntimeError("official data generator failed")
            paths=list(generated.rglob("blocks.json"))
            if len(paths)!=1:
                raise ValueError("missing/ambiguous blocks report")
            payload=paths[0].read_bytes()
            receipt["raw_bytes"]=len(payload)
            receipt["raw_sha256"]=sha(payload)
            receipt["raw_matches_retained_pin"]=receipt["raw_sha256"]==RAW_PIN
            norm=normalized(strict_load(payload))
            receipt["normalized_sha256"]=semantic_digest(norm)
            receipt["blocks"]=len(norm)
            receipt["states"]=sum(map(len,norm.values()))
            found={}
            for name,(props,expected) in FIXTURES.items():
                ids=[s["id"] for s in norm[name] if s["properties"]==props]
                if ids!=[expected]:
                    raise ValueError("fixture state identity drift: "+name)
                found[name]=ids[0]
            receipt["fixture_state_ids"]=found
            # Reordering should preserve the semantic fingerprint; changing an
            # ID or default should not, even if the overall counts are unchanged.
            reversed_norm={k:list(reversed(v)) for k,v in reversed(list(norm.items()))}
            resorted={k:sorted(v,key=lambda s:s["id"]) for k,v in reversed_norm.items()}
            changed=copy.deepcopy(norm)
            changed["minecraft:redstone_lamp"][0]["id"]+=1
            receipt["semantic_reordering_invariant"]=semantic_digest(resorted)==receipt["normalized_sha256"]
            receipt["semantic_id_mutation_detected"]=semantic_digest(changed)!=receipt["normalized_sha256"]
            if not all(receipt[k] for k in ("raw_matches_retained_pin","semantic_reordering_invariant","semantic_id_mutation_detected")):
                raise ValueError("retained source or semantic control drift")
        receipt["status"]="PASS_BOUNDED"
    except Exception as exc:
        receipt["error"]=f"{type(exc).__name__}: {exc}"
        raise
    finally:
        output.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
        print(json.dumps(receipt,sort_keys=True))


class SourceControls(unittest.TestCase):
    def fixture(self):
        return {"minecraft:stone":{"states":[{"id":0,"default":True}]},
                "minecraft:lamp":{"states":[{"id":2,"properties":{"lit":"true"}},
                                              {"id":1,"properties":{"lit":"false"},"default":True}]}}
    def test_exact_cardinality_and_order(self):
        a=normalized(self.fixture(),2,3)
        self.assertEqual([x["id"] for x in a["minecraft:lamp"]],[1,2])
        b=self.fixture();b["minecraft:lamp"]["states"].reverse()
        self.assertEqual(semantic_digest(a),semantic_digest(normalized(b,2,3)))
    def test_id_swap_changes_fingerprint(self):
        a=self.fixture();b=copy.deepcopy(a)
        b["minecraft:stone"]["states"][0]["id"]=2
        b["minecraft:lamp"]["states"][0]["id"]=0
        self.assertNotEqual(semantic_digest(normalized(a,2,3)),semantic_digest(normalized(b,2,3)))
    def test_duplicate_id(self):
        a=self.fixture();a["minecraft:lamp"]["states"][0]["id"]=0
        with self.assertRaises(ValueError):normalized(a,2,3)
    def test_duplicate_properties(self):
        a=self.fixture();a["minecraft:lamp"]["states"][0]["properties"]={"lit":"false"}
        with self.assertRaises(ValueError):normalized(a,2,3)
    def test_duplicate_default(self):
        a=self.fixture();a["minecraft:lamp"]["states"][0]["default"]=True
        with self.assertRaises(ValueError):normalized(a,2,3)
    def test_strict_json(self):
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}'):
            with self.assertRaises(ValueError):strict_load(raw)
    def test_bool_id(self):
        a=self.fixture();a["minecraft:stone"]["states"][0]["id"]=False
        with self.assertRaises(ValueError):normalized(a,2,3)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--evidence",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.selftest:unittest.main(argv=["source-controls"],verbosity=2)
    elif a.evidence and a.out:run(a.evidence,a.out)
    else:p.error("provide --selftest or both paths")
