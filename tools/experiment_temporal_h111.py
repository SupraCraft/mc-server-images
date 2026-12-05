#!/usr/bin/env python3
"""Execute H111 predeclared synthetic DOE; no candidate promotion."""
import argparse
import json
import math
import random
import struct
from pathlib import Path
from experiment_temporal_h110 import AUDIO_CASES,SEED,pcm_fixture,write_wave,score_intervals
from temporal_event_primitives_h110 import RATE,sha
import temporal_acoustic_h111 as audio
import temporal_visual_h111 as visual
import temporal_clock_h111 as clocks

# Stress case oracle activity union specified independently of detector inputs.
# id, tones, constant noise, extra noise intervals, oracle (ms).
STRESS=(
 ("broadband_floor",(),1700,(),()),
 ("changing_floor",(),100,((700,1600,2000),),()),
 ("low_snr_tone",((233,891,600,440),),550,(),((233,891),)),
 ("gap_7ms",((251,481,2200,440),(488,729,2200,440)),0,(),((251,481),(488,729))),
 ("dense_duty",((73,1850,2600,330),),0,(),((73,1850),)),
 ("broadband_impulse",(),0,((317,332,8000),),((317,332),)),
 ("overlap_tones",((199,753,1400,330),(489,1287,1500,880)),100,(),((199,1287),)),
 ("sustained_signal",((0,2000,1800,440),),0,(),((0,2000),)),
)


def acoustic(root):
    sources=[]
    for i,(cid,events,noise,oracle) in enumerate(AUDIO_CASES):
        sources.append(("h110_"+cid,pcm_fixture(events,noise,SEED+i),oracle,"replay",cid=="overlap"))
    for i,(cid,events,noise,extra,oracle) in enumerate(STRESS):
        raw=pcm_fixture(events,noise,SEED+100+i)
        x=list(struct.unpack("<"+"h"*(len(raw)//2),raw))
        rng=random.Random(SEED+200+i)
        for start,end,amp in extra:
            for j in range(RATE*start//1000,RATE*end//1000):
                x[j]+=rng.randint(-amp,amp)
        sources.append(("stress_"+cid,struct.pack("<"+"h"*len(x),*x),oracle,"stress",cid=="overlap_tones"))
    rows=[]
    for cid,raw,oracle,group,overlap in sources:
        name=cid+".wav"
        trials={}
        for method in audio.TREATMENTS:
            rec=audio.detect(raw,method)
            score=score_intervals(rec["intervals_ms"],oracle)
            trials[method]={**rec,**score,"missed_count":max(0,len(oracle)-len(rec["intervals_ms"])),
                            "extra_count":max(0,len(rec["intervals_ms"])-len(oracle))}
        rows.append({"id":cid,"group":group,"pcm_sha256":sha(raw),"wav_sha256":write_wave(root/name,raw),
                     "path":name,"oracle":oracle,"source_multiplicity_unresolved":overlap,"trials":trials})
    results=[]
    for group in ("replay","stress"):
        selected=[c for c in rows if c["group"]==group]
        for method in audio.TREATMENTS:
            results.append({"group":group,"treatment":method,"correct":sum(c["trials"][method]["correct"] for c in selected),
                            "total":len(selected),"adverse":[c["id"] for c in selected if not c["trials"][method]["correct"]]})
    return {"cases":rows,"treatments":results,"endpoint_tolerance_ms":40}


def render(target,angle=0,scale=1,pan=(0,0),shear=0,anisotropy=1,hide=None,duplicate=None,recolor=False):
    data=bytearray(b"\x20\x20\x20"*(visual.W*visual.H))
    theta=math.radians(angle)
    co,si=math.cos(theta),math.sin(theta)
    def mark(u,v,color):
        x=28*scale*(u+shear*v)
        y=28*scale*v*anisotropy
        X=round(40+pan[0]+co*x-si*y)
        Y=round(32+pan[1]+si*x+co*y)
        if not 1<=X<visual.W-1 or not 1<=Y<visual.H-1:
            raise ValueError("FIXTURE_OUTSIDE_IMAGE")
        for yy in range(Y-1,Y+2):
            for xx in range(X-1,X+2):
                k=3*(yy*visual.W+xx)
                data[k:k+3]=color
    for key,(u,v) in {"a":(0,0),"b":(1,0),"c":(0,1),"target":(target,.45)}.items():
        if key!=hide:
            color=visual.COLORS[key]
            if key=="target" and recolor:
                color=b"\xe0\x10\x10"
            mark(u,v,color)
    if duplicate:
        # Fixed independent distractor on original pixels, far from markers.
        for yy in range(3,6):
            for xx in range(3,6):
                k=3*(yy*visual.W+xx)
                data[k:k+3]=visual.COLORS[duplicate]
    return bytes(data)


def visual_cases():
    increasing=[.20,.32,.44,.56,.68,.80]
    stationary=[.5]*6
    def series(xs,opts):
        return [(i*100,render(x,**opts(i))) for i,x in enumerate(xs)]
    return (
      ("forward",series(increasing,lambda i:{}),"forward"),
      ("reverse",series(increasing[::-1],lambda i:{}),"reverse"),
      ("pan_only",series(stationary,lambda i:{"pan":(i*2,-i)}),"stationary_or_subresolution"),
      ("rotation_only",series(stationary,lambda i:{"angle":i*18}),"stationary_or_subresolution"),
      ("zoom_only",series(stationary,lambda i:{"scale":.8+i*.13}),"stationary_or_subresolution"),
      ("combined_forward",series(increasing,lambda i:{"angle":i*12,"scale":.9+i*.1,"pan":(i,-i)}),"forward"),
      ("combined_reverse",series(increasing[::-1],lambda i:{"angle":-i*12,"scale":1.4-i*.1,"pan":(-i,i)}),"reverse"),
      ("occlusion",series(increasing,lambda i:{"hide":"target" if i==3 else None}),"abstain"),
      ("missing_anchor",series(increasing,lambda i:{"hide":"c" if i==2 else None}),"abstain"),
      ("duplicate_target",series(increasing,lambda i:{"duplicate":"target" if i==2 else None}),"abstain"),
      ("duplicate_anchor",series(increasing,lambda i:{"duplicate":"a" if i==2 else None}),"abstain"),
      ("shear",series(increasing,lambda i:{"shear":.35}),"abstain"),
      ("anisotropy",series(increasing,lambda i:{"anisotropy":1.4}),"abstain"),
      ("color_shift",series(increasing,lambda i:{"recolor":i==3}),"abstain"),
      ("subpixel_motion",series([.50+i*.002 for i in range(6)],lambda i:{}),"stationary_or_subresolution"),
    )


def imagery(root):
    rows=[]
    for cid,frames,expected in visual_cases():
        actual={method:visual.track(frames,method) for method in ("translation","similarity")}
        rows.append({"id":cid,"expected":expected,"actual":actual,
                     **visual.save(root,cid,frames)})
    return {"cases":rows,"treatments":[{"method":m,"correct":sum(r["actual"][m]["label"]==r["expected"] for r in rows),
                "total":len(rows),"adverse":[r["id"] for r in rows if r["actual"][m]["label"]!=r["expected"]]}
                for m in ("translation","similarity")]}


def anchors(scale=1,offset=0,jitter=(0,0,0,0),error=0):
    return [(str(i),x,round(scale*x+offset)+jitter[i],error)
            for i,x in enumerate((0,2000,4000,8000))]


def clock_cases():
    # event = remote tick, remote error, reference event tick, reference error.
    # Oracle labels describe expected safe disposition under declared bounds,
    # except biased-calibration control which retains a physical-oracle RED.
    return (
      ("same_clock",anchors(),(3000,0,3000,0),"aligned"),
      ("epoch_offset",anchors(offset=400),(3000,0,3400,0),"aligned"),
      ("drift",anchors(scale=1.008,offset=120),(7000,0,7176,0),"aligned"),
      ("lag",anchors(offset=400),(3000,0,3320,0),"out_of_sync"),
      ("lead",anchors(offset=400),(3000,0,3480,0),"out_of_sync"),
      ("jitter",anchors(scale=1.005,offset=200,jitter=(2,-3,4,-2),error=5),(6000,2,6230,2),"aligned"),
      ("boundary_uncertain",anchors(offset=400,error=5),(3000,2,3350,2),"uncertain"),
      ("exact_boundary",anchors(offset=400),(3000,0,3350,0),"aligned"),
      ("inconsistent",anchors(jitter=(0,0,120,0),error=2),(3000,0,3000,0),"refused"),
      ("reset",[(str(i),x,y,0) for i,(x,y) in enumerate(((0,0),(2000,2000),(4000,500),(8000,4500)))],(3000,0,3000,0),"refused"),
      ("duplicate_id",[("a",0,0,0),("a",2000,2000,0),("b",4000,4000,0)],(3000,0,3000,0),"refused"),
      ("duplicate_tick",[("a",0,0,0),("b",0,0,0),("c",4000,4000,0)],(3000,0,3000,0),"refused"),
      ("sparse",anchors()[:2],(1000,0,1000,0),"refused"),
      ("short_span",[("a",0,0,0),("b",100,100,0),("c",200,200,0)],(150,0,150,0),"refused"),
      ("extrapolation",anchors(),(8000,1,8000,0),"refused"),
      ("false_clock_relation",anchors(scale=1.02),(3000,0,3060,0),"refused"),
      ("no_event",anchors(),None,"no_event"),
      ("coherent_but_biased_calibration",anchors(offset=100),(3000,0,3100,0),"out_of_sync"),
    )


def clock_experiment(root):
    rows=[]
    for cid,cal,event,expected in clock_cases():
        source={"anchors":cal,"event":event}
        raw=(json.dumps(source,sort_keys=True)+"\n").encode()
        root.joinpath(cid+".json").write_bytes(raw)
        result={m:clocks.evaluate(cal,event,m) for m in ("naive","offset_only","affine_bounded")}
        rows.append({"id":cid,"expected":expected,"actual":result,"source":cid+".json","source_sha256":sha(raw),
                     "unobservable_calibration_bias":cid=="coherent_but_biased_calibration"})
    return {"cases":rows,"treatments":[{"method":m,"correct":sum(r["actual"][m]["label"]==r["expected"] for r in rows),
        "total":len(rows),"adverse":[r["id"] for r in rows if r["actual"][m]["label"]!=r["expected"]]}
        for m in ("naive","offset_only","affine_bounded")]}


def run(lane,root):
    root.mkdir(parents=True,exist_ok=True)
    data={"audio":acoustic,"visual":imagery,"clock":clock_experiment}[lane](root)
    receipt={"schema":"supracraft-h111-adaptive-temporal-doe/v1","lane":lane,
        "status":"EXPLORATORY_REVIEW_REQUIRED","same_author_fixture_and_detector":True,
        "independent_blind_holdout":False,"model_inference_performed":False,"model_promoted":False,
        "minecraft_gameplay_verified":False,"stock_client_verified":False,"causal_authority_verified":False,
        "human_accepted":False,**data}
    root.joinpath("receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in receipt.items() if k!="cases"},sort_keys=True))
    for c in receipt["cases"]:
        print(json.dumps(c,sort_keys=True))
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--lane",choices=("audio","visual","clock"),required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.lane,a.out)
