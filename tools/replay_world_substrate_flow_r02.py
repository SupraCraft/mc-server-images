#!/usr/bin/env python3
"""Independent implementation of R02 evidence checks; not an external reviewer.

Checks the declared experimental envelope and exact console markers, not whether
the controller/host is malicious. Synthetic self-tests are not native evidence.
"""
import argparse
from collections import Counter
import copy
import hashlib
import itertools
import json
import re
from pathlib import Path

EXPECTED_SHA="d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
SEEDS={4242424242,8675309}

def check(ok,why):
    if not ok:
        raise ValueError(why)

def h(data):
    return hashlib.sha256(data).hexdigest()

def inventory(pos,has):
    if has:
        return 'if data block '+pos+' Items[{id:"minecraft:iron_ingot",count:1}] unless data block '+pos+' Items[1]'
    return "unless data block "+pos+" Items[0]"

def expected(c,phase):
    blocked=bool(c["locked"]) and phase!="RECOVERY"
    source=bool(c["present"]) and phase!="BASE" and blocked
    destination=bool(c["present"]) and phase!="BASE" and not blocked
    return " ".join(["if block "+c["hopper"]+" minecraft:hopper[facing=east,enabled="+("false" if blocked else "true")+"]",
                     "if block "+c["barrel"]+" minecraft:barrel",
                     "if block "+c["power"]+" minecraft:"+("redstone_block" if blocked else "air"),
                     inventory(c["hopper"],source),inventory(c["barrel"],destination)])

def verify(r,logs):
    check(r["result"]=="PASS_BOUNDED","not PASS_BOUNDED")
    check(r["server_sha256"]==EXPECTED_SHA,"wrong server hash")
    check((r["release"]["id"],r["release"]["protocol_version"],r["release"]["world_version"])==("26.3",777,5023),"wrong release")
    check(len(r["worlds"])==2 and {w["seed"] for w in r["worlds"]}==SEEDS,"wrong distinct saves")
    total=0
    for w in r["worlds"]:
        seed=w["seed"]
        check(w["result"]=="PASS_BOUNDED","world result")
        check(w["identity"]==seed%2147483647,"save identity")
        check(w["after_stop"]==w["before_restart"] and "level.dat" in w["after_stop"] and any(k.endswith(".mca") for k in w["after_stop"]),"save snapshot")
        check(all(re.fullmatch(r"[a-f0-9]{64}",v) for v in w["after_stop"].values()),"snapshot digests")
        cells=w["cells"]
        check(len(cells)==8 and len({c["id"] for c in cells})==8,"cell uniqueness")
        check(all(type(c[k]) is bool for c in cells for k in ("boundary","present","locked")),"typed factors")
        check({(c["boundary"],c["present"],c["locked"]) for c in cells}==set(itertools.product((False,True),repeat=3)),"factorial coverage")
        occupied=set()
        for c in cells:
            x,y,z=map(int,c["hopper"].split())
            check(x in (10,15) and y==71 and z in (2,6,10,14) and c["id"]==f"X{x}Z{z}","role binding")
            check(c["barrel"]==f"{x+1} 71 {z}" and c["power"]==f"{x} 71 {z+1}" and c["boundary"]==(x==15),"endpoint binding")
            for k in ("hopper","barrel","power"):
                check(c[k] not in occupied,"overlap")
                occupied.add(c[k])
        check([b["boot"] for b in w["boots"]]==[1,2],"two sequential boots")
        check(len({b["pid"] for b in w["boots"]})==2,"distinct process ids")
        witnesses=w["witnesses"]
        check(len(witnesses)==36,"witness cardinality")
        check(len({v["marker"] for v in witnesses})==36,"marker uniqueness")
        by={(v["boot"],v["label"]):v for v in witnesses}
        desired={}
        for boot,phases in ((1,("BASE","TREAT")),(2,("RESTART","RECOVERY"))):
            desired[(boot,"CHUNKS_READY")]="if loaded 10 71 2 if loaded 16 71 2"
            desired[(boot,"WORLD_ID")]=f"if score #world r02_world matches {w['identity']}"
            for phase in phases:
                for c in cells:
                    desired[(boot,c["id"]+"_"+phase)]=expected(c,phase)
        check(set(by)==set(desired),"wrong phase/label coverage")
        commands=w["commands"]
        check([c["ordinal"] for c in commands]==list(range(1,len(commands)+1)),"trace ordinals")
        check([c["boot"] for c in commands]==sorted(c["boot"] for c in commands),"boot ordering")
        for key,pred in desired.items():
            v=by[key]
            check(v["predicate"]==pred,"wrong predicate")
            check(v["marker"]==f"FLOW_R02_{seed}_{key[0]}_{key[1]}_{v['attempt']}","wrong marker binding")
            check(1<=v["ordinal"]<=len(commands),"missing trace ordinal")
            cmd=commands[v["ordinal"]-1]
            check(cmd["boot"]==key[0] and cmd["command"]==f"execute {pred} run say {v['marker']}","trace/observation mismatch")
        for b in w["boots"]:
            boot=b["boot"]
            name=f"world-{seed}-boot-{boot}.log"
            check(b["log"]==name and b["exit_code"]==0 and b["port"]==25569,"boot identity")
            check((b["status"]["version"]["name"],b["status"]["version"]["protocol"])==("26.3",777),"boot protocol")
            raw=logs[name]
            check(h(raw)==b["sha256"],"log digest")
            lines=raw.decode("utf-8").splitlines()
            check(not b["error_lines"] and not any("/ERROR]" in l for l in lines),"server error")
            check(any("Stopping server" in l for l in lines),"missing native shutdown")
            native=Counter(m.group(1) for l in lines if (m:=re.search(r"\[Server\] (FLOW_R02_\S+)$",l)))
            selected=[v for v in witnesses if v["boot"]==boot]
            for v in selected:
                check(native[v["marker"]]==1,"missing/duplicate selected native witness")
            allowed={c["command"].rsplit(" run say ",1)[1] for c in commands if c["boot"]==boot and c["command"].startswith("execute ") and " run say FLOW_R02_" in c["command"]}
            check(set(native)<=allowed and all(n==1 for n in native.values()),"unbound/duplicate native marker")
            orders=[next(i for i,l in enumerate(lines) if l.endswith("[Server] "+v["marker"])) for v in sorted(selected,key=lambda v:v["ordinal"])]
            check(orders==sorted(orders),"native witness ordering")
            actual=[c["command"] for c in commands if c["boot"]==boot and not c["command"].startswith("execute ")]
            if boot==1:
                wanted=["forceload add 0 0 31 15","scoreboard objectives add r02_world dummy",
                        f"scoreboard players set #world r02_world {w['identity']}",
                        "fill 0 70 0 31 70 15 minecraft:stone","fill 0 71 0 31 73 15 minecraft:air"]
                for c in cells:
                    wanted.extend([f"setblock {c['barrel']} minecraft:barrel",f"setblock {c['hopper']} minecraft:hopper[facing=east]"])
                    if c["locked"]:
                        wanted.append(f"setblock {c['power']} minecraft:redstone_block")
                wanted += [f"item replace block {c['hopper']} container.0 with minecraft:iron_ingot 1" for c in cells if c["present"]]
            else:
                wanted=[f"setblock {c['power']} minecraft:air" for c in cells if c["locked"]]
            check(actual==wanted+["save-all flush","stop"],"unexpected mutations")
            subset=[v for v in witnesses if v["boot"]==boot]
            first,second=("BASE","TREAT") if boot==1 else ("RESTART","RECOVERY")
            a=max(v["ordinal"] for v in subset if v["label"].endswith("_"+first))
            z=min(v["ordinal"] for v in subset if v["label"].endswith("_"+second))
            interventions=[c["ordinal"] for c in commands if c["boot"]==boot and
                (c["command"].startswith("item replace") if boot==1 else c["command"].startswith("setblock "))]
            check(interventions and a<min(interventions)<=max(interventions)<z,"intervention order")
            if boot==2:
                check(min(v["ordinal"] for v in subset if v["label"]=="CHUNKS_READY")<a,"restart readiness")
            check(max(v["ordinal"] for v in subset)<max(c["ordinal"] for c in commands if c["boot"]==boot and c["command"]=="save-all flush"),"save ordering")
        total+=len(witnesses)
    return total

def mutations(r,logs):
    cases=[]
    def receipt_case(name,fn):
        q=copy.deepcopy(r);fn(q);cases.append((name,q,logs))
    receipt_case("wrong-release",lambda q:q["release"].update(id="26.2"))
    receipt_case("same-seed",lambda q:q["worlds"][1].update(seed=q["worlds"][0]["seed"]))
    receipt_case("wrong-role",lambda q:q["worlds"][0]["cells"][0].update(barrel=q["worlds"][0]["cells"][1]["barrel"]))
    receipt_case("wrong-factor",lambda q:q["worlds"][0]["cells"][0].update(locked=not q["worlds"][0]["cells"][0]["locked"]))
    receipt_case("wrong-predicate",lambda q:q["worlds"][0]["witnesses"][2].update(predicate="if block 0 0 0 minecraft:air"))
    receipt_case("missing-witness",lambda q:q["worlds"][0]["witnesses"].pop())
    receipt_case("changed-save",lambda q:q["worlds"][0]["before_restart"].update({"level.dat":"0"*64}))
    receipt_case("restart-mutation",lambda q:next(c for c in q["worlds"][0]["commands"] if c["boot"]==2 and c["command"].startswith("setblock ")).update(command="setblock 10 71 2 minecraft:air"))
    receipt_case("duplicate-pid",lambda q:q["worlds"][0]["boots"][1].update(pid=q["worlds"][0]["boots"][0]["pid"]))
    w=r["worlds"][0];name=w["boots"][0]["log"];marker=w["witnesses"][0]["marker"]
    for label,edit in [
        ("raw-missing",lambda x:x.replace(marker.encode(),b"REMOVED_MARKER")),
        ("raw-duplicate",lambda x:x+b"\n[Server] "+marker.encode()+b"\n"),
        ("raw-server-error",lambda x:x+b"\n[Server thread/ERROR]: synthetic fault\n"),
        ("unbound-native-marker",lambda x:x+b"\n[Server] FLOW_R02_FAKE\n")]:
        q=copy.deepcopy(r);l=dict(logs);l[name]=edit(l[name]);q["worlds"][0]["boots"][0]["sha256"]=h(l[name])
        cases.append((label,q,l))
    results={}
    for name,q,l in cases:
        try:
            verify(q,l)
        except (ValueError,KeyError,IndexError,TypeError) as e:
            results[name]="REJECTED: "+str(e)
        else:
            results[name]="FALSE_ACCEPT"
    check(all(v.startswith("REJECTED") for v in results.values()),"mutation false accept: "+str(results))
    return results

def synthetic():
    # Build a checker-only positive without importing producer or relying on RNG.
    r={"result":"PASS_BOUNDED","server_sha256":EXPECTED_SHA,"release":{"id":"26.3","protocol_version":777,"world_version":5023},"worlds":[]}
    logs={}
    for seed in sorted(SEEDS):
        w={"result":"PASS_BOUNDED","seed":seed,"identity":seed%2147483647,"cells":[],"boots":[],"witnesses":[],"commands":[]}
        r["worlds"].append(w)
        w["after_stop"]={"level.dat":"1"*64,"region/r.0.0.mca":"2"*64}
        w["before_restart"]=dict(w["after_stop"])
        for x in (10,15):
            for z,(supplied,locked) in zip((2,6,10,14),itertools.product((False,True),repeat=2)):
                w["cells"].append(dict(id=f"X{x}Z{z}",boundary=x==15,present=supplied,locked=locked,
                    hopper=f"{x} 71 {z}",barrel=f"{x+1} 71 {z}",power=f"{x} 71 {z+1}"))
        for boot in (1,2):
            lines=[]
            def cmd(s):
                w["commands"].append(dict(boot=boot,ordinal=len(w["commands"])+1,command=s))
            def witness(label,pred):
                m=f"FLOW_R02_{seed}_{boot}_{label}_1"
                cmd("execute "+pred+" run say "+m)
                w["witnesses"].append(dict(boot=boot,label=label,marker=m,predicate=pred,ordinal=len(w["commands"]),attempt=1))
                lines.append("[Server] "+m)
            def phase(p):
                for c in w["cells"]:
                    witness(c["id"]+"_"+p,expected(c,p))
            if boot==1:
                cmd("forceload add 0 0 31 15")
            witness("CHUNKS_READY","if loaded 10 71 2 if loaded 16 71 2")
            if boot==1:
                cmd("scoreboard objectives add r02_world dummy")
                cmd(f"scoreboard players set #world r02_world {w['identity']}")
            witness("WORLD_ID",f"if score #world r02_world matches {w['identity']}")
            if boot==1:
                cmd("fill 0 70 0 31 70 15 minecraft:stone")
                cmd("fill 0 71 0 31 73 15 minecraft:air")
                for c in w["cells"]:
                    cmd(f"setblock {c['barrel']} minecraft:barrel")
                    cmd(f"setblock {c['hopper']} minecraft:hopper[facing=east]")
                    if c["locked"]:cmd(f"setblock {c['power']} minecraft:redstone_block")
                phase("BASE")
                for c in w["cells"]:
                    if c["present"]:cmd(f"item replace block {c['hopper']} container.0 with minecraft:iron_ingot 1")
                phase("TREAT")
            else:
                phase("RESTART")
                for c in w["cells"]:
                    if c["locked"]:cmd(f"setblock {c['power']} minecraft:air")
                phase("RECOVERY")
            cmd("save-all flush");cmd("stop")
            lines.append("Stopping server")
            name=f"world-{seed}-boot-{boot}.log"
            logs[name]="\n".join(lines).encode()
            w["boots"].append(dict(boot=boot,pid=100+boot,log=name,port=25569,exit_code=0,
                status={"version":{"name":"26.3","protocol":777}},sha256=h(logs[name]),error_lines=[]))
    return r,logs

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        r,l=synthetic()
    else:
        r=json.loads((a.out/"receipt.json").read_text())
        l={p.name:p.read_bytes() for p in a.out.glob("world-*-boot-*.log")}
    result=dict(scope="SYNTHETIC_CHECKER_ONLY" if a.self_test else "ACTUAL_NATIVE_REPLAY",
                witnesses=verify(r,l),mutation_results=mutations(r,l))
    if not a.self_test:
        (a.out/"replay.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
