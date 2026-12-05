#!/usr/bin/env python3
"""Bounded integer-flow design screen. NOT Minecraft runtime evidence."""
import argparse
import csv
import itertools
import json
from pathlib import Path
# Serial and redundant routes equal total installed edge capacity (4) and normal delivery cap (2).
GRAPHS={
 "serial":(("S","A",2),("A","T",2)),
 "parallel":(("S","A",1),("A","T",1),("S","B",1),("B","T",1)),
 "shared_trunk":(("S","J",2),("J","A",1),("A","T",1),("J","B",1),("B","T",1))
}
def mincut(edges):
    interior=sorted({n for a,b,c in edges for n in (a,b)}-{"S","T"})
    return min(sum(c for a,b,c in edges if a in left and b not in left)
        for mask in itertools.product((False,True),repeat=len(interior))
        for left in [{"S"}|{n for n,use in zip(interior,mask) if use}])
def feasible(edges,flows,supply,demand):
    if len(flows)!=len(edges) or any(type(f) is not int or f<0 or f>c for f,(_,_,c) in zip(flows,edges)):return None
    net={n:0 for a,b,c in edges for n in (a,b)}
    for f,(a,b,c) in zip(flows,edges):net[a]-=f;net[b]+=f
    if any(v!=0 for n,v in net.items() if n not in ("S","T")):return None
    if not (0<=net["T"]<=demand and 0<=-net["S"]<=supply and net["T"]==-net["S"]):return None
    return net["T"]
def run(out):
    rows=[]
    for name,graph in GRAPHS.items():
        for failure in [None]+list(range(len(graph))):
            edges=[(a,b,0 if i==failure else cap) for i,(a,b,cap) in enumerate(graph)]
            for supply,demand in itertools.product((0,1,2),(1,2)):
                theoretical=min(supply,demand,mincut(edges))
                delivered=max(n for f in itertools.product(*(range(c+1) for _,_,c in edges)) if (n:=feasible(edges,f,supply,demand)) is not None)
                assert delivered==theoretical
                rows.append(dict(topology=name,failure="none" if failure is None else graph[failure][0]+"-"+graph[failure][1],
                    supply=supply,demand=demand,installed_capacity=sum(c for _,_,c in graph),edges=len(graph),delivered=delivered,
                    unserved=demand-delivered,fully_served=delivered==demand))
    assert len(rows)==84
    # Red-team controls: phantom output, capacity breach, disconnected balance.
    controls=[feasible(GRAPHS["serial"],[1,1],0,1),feasible(GRAPHS["serial"],[3,3],3,3),
              feasible(GRAPHS["serial"],[0,1],1,1)]
    assert controls==[None,None,None]
    s={}
    for name in GRAPHS:
        q=[r for r in rows if r["topology"]==name and r["failure"]!="none" and r["supply"]==2]
        s[name]={"single_failure_unit_demand":sum(r["fully_served"] for r in q if r["demand"]==1),
            "single_failures":sum(r["demand"]==1 for r in q),"single_failure_full_demand":sum(r["fully_served"] for r in q if r["demand"]==2),
            "normal_delivery_cap":mincut(GRAPHS[name]),"installed_edge_capacity":sum(c for _,_,c in GRAPHS[name])}
    out.mkdir(parents=True,exist_ok=True)
    with (out/"cells.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    result=dict(scope="FINITE_STATIC_GRAPH_SCREEN_ONLY",cells=len(rows),mincut_vs_exhaustive=len(rows),negative_controls=3,results=s,
                limits=["no native timing, storage, route switching/control or ordinary player proof","no population inference or actual resource costs"])
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();run(a.out)
