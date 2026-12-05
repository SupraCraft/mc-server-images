#!/usr/bin/env python3
"""Replay exact R03 artifact; falsify admission of corrupted packet/receipt evidence.

Different checker implementation, same-session review; not malicious-host attestation.
"""
import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from probe_world_substrate_flow_r03 import PHASES, expected, packet_replay

RECEIPT_SHA="1b2b008ddfcc4a141d65a9eccb3ec75200e7127c8d9072602be3ca2443ee1c4d"
SERVER_SHA="d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64"
# Pinned experimental 26.3 data source 924e26d6b3bb8f97a5d1e73d6190b09879c2e1e2
# data/pc/26.3/items.json Git blob 80c9221da057cb9936eca254f4badf4b074ec72b.
COPPER=1020
IRON=1018

def check(ok,why):
    if not ok:raise ValueError(why)
def h(b):
    return hashlib.sha256(b).hexdigest()

def old(r,client,packets,log):
    # Reproduce original evidence acceptance assertions, not a second engine execution.
    packet_replay(client,packets)
    lines=log.decode().splitlines()
    check(len(r["witnesses"])==8 and all(sum(l.endswith("[Server] "+v["marker"]) for l in lines)==1 for v in r["witnesses"]),"old marker checks")
    check(not any("/ERROR]" in l for l in lines),"old native error")
    check(any("Saved the game" in l for l in lines) and any("Stopping server" in l for l in lines),"old lifecycle")
    check(all(s.startswith("execute if ") and " run say FLOW_R03_" in s for s in r["commands"][r["intervention_start_ordinal"]:-2]),"old post-init prefix check")

def strict(r,c,p,log):
    old(r,c,p,log)
    check(r["result"]=="PASS_BOUNDED" and r["server_sha256"]==SERVER_SHA,"server/result")
    check((r["release"]["id"],r["release"]["protocol_version"],r["release"]["world_version"])==("26.3",777,5023),"release identity")
    check(r["files"]["server.log"]==h(log),"server log digest")
    labels=("READY",)+PHASES
    check(tuple(w["label"] for w in r["witnesses"])==labels,"phase labels")
    trace=[]
    def witness(w,pred):
        label=w["label"]
        m=re.fullmatch("FLOW_R03_"+label+r"_(\d+)",w["marker"])
        check(m is not None and 1<=int(m.group(1))<=20,"marker attempt")
        check(w["predicate"]==pred,"predicate differs from declared contract")
        for a in range(1,int(m.group(1))+1):trace.append(f"execute {pred} run say FLOW_R03_{label}_{a}")
        check(w["ordinal"]==len(trace),"witness ordinal")
    trace.append("forceload add 0 0 15 15")
    witness(r["witnesses"][0],"if loaded 8 70 2")
    trace.extend(["fill 0 69 0 15 69 15 minecraft:stone","fill 0 70 0 15 73 15 minecraft:air",
        "setblock 2 70 2 minecraft:barrel","setblock 8 71 2 minecraft:barrel","setblock 9 70 2 minecraft:barrel",
        "setblock 8 70 2 minecraft:hopper[facing=east]","setblock 8 70 3 minecraft:lever[face=floor,facing=north,powered=true]",
        "item replace block 2 70 2 container.0 with minecraft:copper_ingot 1","item replace block 2 70 2 container.1 with minecraft:iron_ingot 1",
        "gamemode survival SupraCraftSupply","tp SupraCraftSupply 2.5 70 8.5 180 0"])
    for i,w in enumerate(r["witnesses"][1:]):
        witness(w,expected(i))
        if i==0:check(r["intervention_start_ordinal"]==len(trace),"intervention start")
    trace.extend(["save-all flush","stop"])
    check(r["commands"]==trace,"undeclared command/retry")
    lines=log.decode().splitlines()
    selected=[next(i for i,l in enumerate(lines) if l.endswith("[Server] "+w["marker"])) for w in r["witnesses"]]
    startup=[i for i,l in enumerate(lines) if "Done (" in l and 'For help, type "help"' in l]
    saved=[i for i,l in enumerate(lines) if "System chat: Saved the game" in l]
    stopped=[i for i,l in enumerate(lines) if "Stopping server" in l]
    check(len(startup)==len(saved)==len(stopped)==1 and selected==sorted(selected) and startup[0]<selected[0]<=selected[-1]<saved[0]<stopped[0],"native lifecycle order")
    allowed={cmd.rsplit(" run say ",1)[1] for cmd in trace if " run say FLOW_R03_" in cmd}
    observed=[m.group(1) for l in lines if (m:=re.search(r"\[Server\] (FLOW_R03_\S+)$",l))]
    check(len(observed)==len(set(observed)) and set(observed)<=allowed,"unbound native witness")
    # Check exact observed trace for THIS fixture, not a generic slot assignment contract.
    action_packets=[x for x in p if x["direction"]=="client_send" and x["name"] in ("block_place","use_item_on","window_click","container_click","close_window")]
    plan=[
        ("open",(2,70,2)),("pickup",(1,0,COPPER)),("put",(1,27,COPPER)),("pickup",(1,1,IRON)),("put",(1,28,IRON)),("close",1),
        ("open",(8,71,2)),("pickup",(2,27,COPPER)),("put",(2,0,COPPER)),("close",2),
        ("open",(8,70,3)),("open",(8,70,3)),
        ("open",(8,71,2)),("pickup",(3,28,IRON)),("put",(3,0,IRON)),("close",3),("open",(8,70,3))]
    check(len(action_packets)==len(plan),"action packet cardinality")
    sequences=[]
    for a,(kind,want) in zip(action_packets,plan):
        d=a["data"]
        if kind=="open":
            check(a["name"] in ("block_place","use_item_on") and tuple(d["location"][k] for k in ("x","y","z"))==want,"activation role")
            sequences.append(d["sequence"])
        elif kind=="close":
            check(a["name"]=="close_window" and d["windowId"]==want,"window closure")
        else:
            wid,slot,item=want
            check(a["name"] in ("window_click","container_click") and (d["windowId"],d["slot"],d["mode"],d["mouseButton"])==(wid,slot,0,0),"window/slot/action")
            changed=d["changedSlots"]
            check(len(changed)==1 and changed[0]["location"]==slot,"changed-slot binding")
            cursor=d["cursorItem"];placed=changed[0]["item"]
            if kind=="pickup":
                check(cursor["itemCount"]==1 and cursor["itemId"]==item and placed["itemCount"]==0,"pickup item identity/count")
            else:
                check(cursor["itemCount"]==0 and placed["itemCount"]==1 and placed["itemId"]==item,"deposit item identity/count")
    check(sequences==list(range(1,7)),"activation sequence")
    check([x["at"] for x in p]==sorted(x["at"] for x in p),"packet time order")
    counts=lambda cu,fe:{"copper_ingot":cu,"iron_ingot":fe}
    transactions=[e for e in c["events"] if e["kind"] in ("withdraw","deposit")]
    tables=[((1,1),(0,0),(0,0),(1,1)),((0,0),(1,0),(1,1),(0,1)),((0,0),(0,1),(0,1),(0,0))]
    for e,table in zip(transactions,tables):
        for key,value in zip(("before","after","playerBefore","playerAfter"),table):
            check(e[key]==counts(*value),"client inventory "+key)
    phases=[e for e in c["events"] if e["kind"]=="phase"]
    check([e["player"] for e in phases]==[counts(1,1),counts(0,1),counts(0,1),counts(0,1),counts(0,0),counts(0,0)],"phase inventory")
    return {"native_witnesses":len(selected),"action_packets":len(action_packets),"clicks":8,"closed_windows":3,"activation_sequences":sequences}

def mutants(r,c,p,log):
    cases=[]
    def packet_case(name,fn):
        q=copy.deepcopy(p);fn(q);cases.append((name,r,c,q,log))
    def click(q):return next(x for x in q if x["name"]=="window_click")
    packet_case("wrong-slot",lambda q:click(q)["data"].update(slot=5))
    packet_case("wrong-item",lambda q:click(q)["data"]["cursorItem"].update(itemId=IRON))
    packet_case("wrong-window",lambda q:click(q)["data"].update(windowId=99))
    packet_case("missing-click",lambda q:q.remove(click(q)))
    q=copy.deepcopy(p)
    first=next(i for i,x in enumerate(q) if x["name"]=="window_click")
    last=next(i for i,x in enumerate(q) if x["name"]=="close_window")
    a=q.pop(first);q.insert(last,a)
    cases.append(("out-of-order-click",r,c,q,log))
    q=copy.deepcopy(c)
    e=next(x for x in q["events"] if x["kind"]=="deposit")
    e["player"]=e["playerAfter"]={"copper_ingot":8,"iron_ingot":8}
    cases.append(("wrong-client-inventory",r,q,p,log))
    q=copy.deepcopy(r);i=q["intervention_start_ordinal"]
    q["commands"].insert(i,"execute if block 8 70 3 minecraft:lever store result score #undeclared r03 run say FLOW_R03_UNDECLARED")
    for w in q["witnesses"]:
        if w["ordinal"]>i:w["ordinal"]+=1
    cases.append(("undeclared-execute-store",q,c,p,log))
    q=copy.deepcopy(r);w=next(x for x in q["witnesses"] if x["label"]=="WRONG_DELIVERED")
    w["predicate"]="if block 9 70 2 minecraft:barrel"
    q["commands"][w["ordinal"]-1]="execute "+w["predicate"]+" run say "+w["marker"]
    cases.append(("weakened-resource-predicate",q,c,p,log))
    results={}
    for name,q,d,t,l in cases:
        row={}
        for tag,fn in (("original",old),("strict",strict)):
            try:fn(q,d,t,l)
            except (ValueError,AssertionError,KeyError,IndexError,TypeError) as e:row[tag]="REJECTED: "+str(e)
            else:row[tag]="FALSE_ACCEPT"
        results[name]=row
    check(all(v["original"]=="FALSE_ACCEPT" and v["strict"].startswith("REJECTED") for v in results.values()),"unexpected mutation result "+str(results))
    return results

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);p=a.parse_args().out
    b=(p/"receipt.json").read_bytes()
    check(h(b)==RECEIPT_SHA,"immutable input receipt")
    r=json.loads(b);check(all(h((p/k).read_bytes())==v for k,v in r["files"].items()),"original artifact member hashes")
    c=json.loads((p/"client.json").read_bytes());packets=[json.loads(l) for l in (p/"packets.ndjson").read_text().splitlines()]
    log=(p/"server.log").read_bytes()
    result=dict(scope="R03_ACTUAL_ARTIFACT_OFFLINE",input_receipt_sha256=h(b),positive=strict(r,c,packets,log),mutations=mutants(r,c,packets,log),
        limits=["fixture-specific exact observed slot assignment", "not a proof against malicious host or independent external acceptance"])
    (p/"strict-replay.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
