#!/usr/bin/env python3
"""R06 signal quantization and type-specific admission, bounded model only."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

CAPACITY=27*64

def signal(n):
    return 0 if n==0 else 1+14*n//CAPACITY

def compatible_free(slots,item):
    return sum(64-n if t==item or n==0 else 0 for t,n in slots)

def main(out):
    groups=defaultdict(list);raw_errors=0;threshold_errors=0
    for n in range(CAPACITY+1):
        s=signal(n);groups[s].append(n)
        target=n==CAPACITY
        raw_errors+=bool(s>0)!=target
        threshold_errors+=bool(s==15)!=target
    assert raw_errors==1727 and threshold_errors==0
    assert len(groups)==16
    assert signal(CAPACITY-1)==signal(CAPACITY-2)==14
    # Identical comparator readings, different actual destination item compatibility.
    slots_iron=[("iron",62)]+[("cobblestone",64)]*26
    slots_copper=[("copper",62)]+[("cobblestone",64)]*26
    assert signal(sum(n for _,n in slots_iron))==signal(sum(n for _,n in slots_copper))==14
    assert compatible_free(slots_iron,"iron")==2 and compatible_free(slots_copper,"iron")==0
    # Stale and lock-state controls. Cannot treat a capacity signal as permission or current truth.
    controls={"nonmatching_partial_stack":compatible_free(slots_copper,"iron")==0,
              "matching_partial_stack":compatible_free(slots_iron,"iron")==2,
              "stale_empty_vs_full":signal(0)!=signal(CAPACITY),
              "capacity_with_locked_route":min(2,compatible_free(slots_iron,"iron"),0)==0}
    assert all(controls.values())
    result=dict(scope="FINITE_STATIC_SIGNAL_MODEL_ONLY",cells=CAPACITY+1,signal_levels=len(groups),
        raw_false_stops=raw_errors,full_threshold_errors=threshold_errors,
        aliases={str(k):dict(min=min(v),max=max(v),count=len(v)) for k,v in sorted(groups.items())},
        controls=controls,limits=["all 64-stackable items","fullness is not item-specific free capacity",
        "instantaneous observation model; no tick timing or native routing proof"])
    out.mkdir(parents=True,exist_ok=True)
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.out)
