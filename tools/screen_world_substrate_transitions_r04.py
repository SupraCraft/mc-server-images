#!/usr/bin/env python3
"""Exhaustive finite inventory-flow model, not native runtime evidence."""
import argparse
import itertools
import json
from pathlib import Path
from collections import deque

# left upstream/downstream, right upstream/downstream, common receiver
def reachable(start,locked,parallel):
    edges=[(0,1)]
    if not locked: edges.append((1,4))
    if parallel: edges.extend([(2,3),(3,4)])
    seen={start}; queue=deque([start]); terminals=set(); transitions=0
    while queue:
        s=queue.popleft()
        assert sum(s)==sum(start) and min(s)>=0
        nxt=[]
        for a,b in edges:
            if s[a]>0:
                q=list(s);q[a]-=1;q[b]+=1;q=tuple(q)
                assert sum(q)==sum(s)
                nxt.append(q);transitions+=1
                if q not in seen:seen.add(q);queue.append(q)
        if not nxt:terminals.add(s)
    return seen,terminals,transitions

def main(out):
    rows=[]
    for parallel,locked in itertools.product((False,True),repeat=2):
        initial=(1,0,1,0,0) if parallel else (2,0,0,0,0)
        seen,terminal,edges=reachable(initial,locked,parallel)
        expected=(0,1,0,0,1) if locked and parallel else (0,2,0,0,0) if locked else (0,0,0,0,2)
        assert terminal=={expected}
        recovered,end,redges=reachable(expected,False,parallel)
        assert end=={(0,0,0,0,2)}
        # No movement may create/destroy an item; every state is reachable only from its supplied inventory.
        assert all(sum(x)==2 for x in seen|recovered)
        rows.append(dict(parallel=parallel,locked=locked,initial=initial,terminal=expected,
                         states=len(seen),transitions=edges,recovery_states=len(recovered),recovery_transitions=redges))
    # Counterexample to a model which assumes locking a hopper also prevents upstream insertion.
    assert (0,2,0,0,0) in reachable((2,0,0,0,0),True,False)[1]
    result=dict(scope="FINITE_STATIC_TRANSITION_MODEL_ONLY",rows=rows,cases=len(rows),
                limits=["unbounded stack capacity within two items","no tick or wall-clock claims","not native observations"])
    out.mkdir(parents=True,exist_ok=True)
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.out)
