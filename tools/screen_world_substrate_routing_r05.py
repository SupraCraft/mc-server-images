#!/usr/bin/env python3
"""Finite discrete routing screening: fixed vs fresh feedback vs stale feedback."""
import argparse
import itertools
import json
from pathlib import Path

def check(ok,why):
    if not ok: raise ValueError(why)

def valid(supply,available,source,delivered):
    return (source>=0 and all(0<=d<=cap for d,cap in zip(delivered,available))
            and source+sum(delivered)==supply)

def route(supply,capacity,locked,policy):
    available=tuple(0 if k else c for c,k in zip(capacity,locked))
    left=list(available); guessed=list(capacity); delivered=[0,0]
    source=supply
    for i in range(supply):
        if policy=="fixed":
            j=i%2
        elif policy=="fresh":
            if max(left)==0:break
            j=max(range(2),key=lambda j:left[j])
        elif policy=="stale":
            if max(guessed)==0:break
            j=max(range(2),key=lambda j:guessed[j])
            guessed[j]-=1
        else: raise ValueError(policy)
        if left[j]:
            left[j]-=1;delivered[j]+=1;source-=1
        check(valid(supply,available,source,delivered),"conservation or capacity")
    return source,delivered

def run(out):
    rows=[]
    for supply,c0,c1,l0,l1 in itertools.product(range(5),range(3),range(3),(False,True),(False,True)):
        capacity=(c0,c1);locked=(l0,l1)
        available=tuple(0 if k else c for c,k in zip(capacity,locked))
        # Independent exhaustive integer feasible set, then closed-form bound.
        bound=max(x+y for x in range(available[0]+1) for y in range(available[1]+1) if x+y<=supply)
        check(bound==min(supply,sum(available)),"bound")
        results={p:route(supply,capacity,locked,p) for p in ("fixed","fresh","stale")}
        values={p:sum(v[1]) for p,v in results.items()}
        check(values["fresh"]==bound and all(0<=v<=bound for v in values.values()),"optimality")
        rows.append(dict(supply=supply,capacity=capacity,locked=locked,available=available,bound=bound,
                         delivered=values,source_remaining={p:v[0] for p,v in results.items()}))
    check(len(rows)==180,"factorial coverage")
    negatives=[
        not valid(2,(1,1),2,(1,0)), # duplicate
        not valid(2,(1,1),0,(1,0)), # loss
        not valid(2,(0,2),1,(1,0)), # locked route
        not valid(2,(1,1),0,(2,0))  # capacity exceeded
    ]
    check(all(negatives),"red controls")
    summary={}
    for p in ("fixed","fresh","stale"):
        summary[p]=dict(optimal=sum(r["delivered"][p]==r["bound"] for r in rows),
                        delivered=sum(r["delivered"][p] for r in rows))
    result=dict(scope="FINITE_STATIC_ROUTING_MODEL_ONLY",cells=len(rows),summary=summary,
                fresh_beats_fixed=sum(r["delivered"]["fresh"]>r["delivered"]["fixed"] for r in rows),
                fresh_beats_stale=sum(r["delivered"]["fresh"]>r["delivered"]["stale"] for r in rows),
                stale_counterexample=next(r for r in rows if r["delivered"]["stale"]<r["bound"]),
                red_controls=len(negatives),
                limits=["perfect instantaneous knowledge assumed for fresh feedback",
                        "stale estimates ignore lock state; no retry or communication cost modeled",
                        "not native rerouting, time, resource costs, or population evidence"])
    out.mkdir(parents=True,exist_ok=True)
    (out/"cells.json").write_text(json.dumps(rows,sort_keys=True,indent=2)+"\n")
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();run(a.out)
