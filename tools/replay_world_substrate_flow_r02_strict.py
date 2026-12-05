#!/usr/bin/env python3
"""R02 offline red-team replay: exact intervention trace; never boots Minecraft."""
import argparse
import copy
import hashlib
import itertools
import json
import random
from pathlib import Path
from replay_world_substrate_flow_r02 import verify, expected, check, h

def strict(r,logs):
    total=verify(r,logs)
    check(r["assignment_seed"]==120502,"assignment seed")
    for w in r["worlds"]:
        seed=w["seed"]
        rng=random.Random(120502 ^ seed)
        layout=[]
        for x in (10,15):
            treatments=list(itertools.product((False,True),repeat=2))
            rng.shuffle(treatments)
            for z,(supplied,locked) in zip((2,6,10,14),treatments):
                layout.append((f"X{x}Z{z}",supplied,locked))
        check([(c["id"],c["present"],c["locked"]) for c in w["cells"]]==layout,"preregistered assignment")
        desired=[]
        by={(v["boot"],v["label"]):v for v in w["witnesses"]}
        for boot in (1,2):
            def cmd(s):
                desired.append(dict(boot=boot,ordinal=len(desired)+1,command=s))
            def witness(label,pred):
                v=by[(boot,label)]
                check(type(v["attempt"]) is int and 1<=v["attempt"]<=20,"attempt bound")
                for attempt in range(1,v["attempt"]+1):
                    cmd(f"execute {pred} run say FLOW_R02_{seed}_{boot}_{label}_{attempt}")
                check(v["ordinal"]==len(desired),"phase/command order")
            def phase(p):
                for c in w["cells"]:
                    witness(c["id"]+"_"+p,expected(c,p))
            if boot==1:cmd("forceload add 0 0 31 15")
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
            lines=logs[w["boots"][boot-1]["log"]].decode().splitlines()
            startup=[i for i,l in enumerate(lines) if "Done (" in l and 'For help, type "help"' in l]
            saved=[i for i,l in enumerate(lines) if "System chat: Saved the game" in l]
            stopped=[i for i,l in enumerate(lines) if "Stopping server" in l]
            witness_lines=[i for i,l in enumerate(lines) if any(l.endswith("[Server] "+v["marker"]) for v in w["witnesses"] if v["boot"]==boot)]
            check(len(startup)==len(saved)==len(stopped)==1,"native lifecycle cardinality")
            check(startup[0]<min(witness_lines)<=max(witness_lines)<saved[0]<stopped[0],"native lifecycle order")
        check(w["commands"]==desired,"unexpected controller command or retry")
    return total

def adversarial(r,logs):
    cases=[]
    def inject(q,command):
        w=q["worlds"][0]
        i=next(i for i,c in enumerate(w["commands"]) if c["boot"]==2)
        w["commands"].insert(i,dict(boot=2,ordinal=i+1,command=command))
        for j,c in enumerate(w["commands"]):c["ordinal"]=j+1
        for v in w["witnesses"]:
            if v["ordinal"]>=i+1:v["ordinal"]+=1
    for name,cmd in [
        ("hidden-execute-mutation","execute run setblock 10 71 2 minecraft:air"),
        ("hidden-execute-query","execute if block 10 71 2 minecraft:hopper run say EXTRA_QUERY")]:
        q=copy.deepcopy(r);inject(q,cmd);cases.append((name,q,logs))
    q=copy.deepcopy(r);q["assignment_seed"]=7;cases.append(("wrong-assignment-seed",q,logs))
    for label,needle in [("missing-native-startup","Done ("),("missing-native-save","System chat: Saved the game")]:
        q=copy.deepcopy(r);l=dict(logs);b=q["worlds"][0]["boots"][0];name=b["log"]
        l[name]=b"\n".join(line for line in l[name].splitlines() if needle.encode() not in line)+b"\n"
        b["sha256"]=h(l[name]);cases.append((label,q,l))
    output={}
    for name,q,l in cases:
        row={}
        for tag,fn in [("original",verify),("strict",strict)]:
            try:fn(q,l)
            except (ValueError,TypeError,KeyError,IndexError) as e:row[tag]="REJECTED: "+str(e)
            else:row[tag]="FALSE_ACCEPT"
        output[name]=row
    check(all(v["original"]=="FALSE_ACCEPT" and v["strict"].startswith("REJECTED") for v in output.values()),"unexpected red/blue outcome "+str(output))
    return output

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    raw=(a.out/"receipt.json").read_bytes()
    check(h(raw)=="7ba5a9be44e9c6befa875318d78ef8ac5b1607120e6c1f27d25f82047eb69771","wrong immutable input receipt")
    r=json.loads(raw)
    l={p.name:p.read_bytes() for p in a.out.glob("world-*-boot-*.log")}
    result=dict(scope="R02_ACTUAL_ARTIFACT_OFFLINE",witnesses=strict(r,l),red_blue=adversarial(r,l),input_receipt_sha256=h(raw))
    (a.out/"strict-replay.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
