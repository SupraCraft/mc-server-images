#!/usr/bin/env python3
"""Execute three independent frozen synthetic treatments; preserve adverse cases."""
import argparse
import collections
import itertools
import json
import math
from pathlib import Path
import random
import struct
import wave

from temporal_event_primitives_h110 import (
    RATE, WIDTH, HEIGHT, FRAME_BYTES, WINDOWS, LEVELS, activity, av_relation,
    frame_hashes, sha, visual_order,
)

DURATION_MS = 2000
SEED = 11020261205
# Independent fixture schedules are never arguments to the detector.
# Tuple: id, latent (start,end,amplitude,frequency), noise amplitude, activity union.
AUDIO_CASES = (
    ("quiet", (), 0, ()),
    ("off_grid", ((137,493,3000,440),), 0, ((137,493),)),
    ("separated", ((123,367,2100,330),(891,1309,2600,880)), 0, ((123,367),(891,1309))),
    ("short_gap", ((205,419,3000,440),(431,657,3000,440)), 0, ((205,419),(431,657))),
    ("short_pulse", ((307,315,2800,660),), 0, ((307,315),)),
    ("weak", ((177,571,450,440),), 0, ((177,571),)),
    ("low_noise", ((263,839,2400,550),), 200, ((263,839),)),
    ("loud_background", (), 1800, ()),
    ("overlap", ((215,823,2100,330),(547,1139,2200,880)), 0, ((215,1139),)),
    ("trailing_edge", ((1593,2000,2400,770),), 0, ((1593,2000),)),
    ("two_weak_separated", ((301,541,480,330),(1017,1211,480,880)), 0, ((301,541),(1017,1211))),
)


def pcm_fixture(events, noise=0, seed=SEED):
    r = random.Random(seed)
    n = RATE*DURATION_MS//1000
    x = [r.randint(-noise,noise) if noise else 0 for _ in range(n)]
    for start,end,amplitude,freq in events:
        a,b = RATE*start//1000,RATE*end//1000
        for i in range(a,b):
            x[i] += round(amplitude*math.sin(2*math.pi*freq*(i-a)/RATE))
    if any(not -32768 <= v <= 32767 for v in x):
        raise ValueError("FIXTURE_CLIPPING")
    return struct.pack("<" + "h"*n, *x)


def write_wave(path, raw):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(raw)
    return sha(path.read_bytes())


def score_intervals(found, oracle):
    cardinality = len(found) == len(oracle)
    errors = [[a-c,b-d] for (a,b),(c,d) in zip(found,oracle)] if cardinality else None
    return {"cardinality_match": cardinality, "endpoint_errors_ms": errors,
            "correct": cardinality and all(abs(v) <= 40 for pair in errors for v in pair)}


def audio_experiment(root):
    cases = []
    for i,(cid,events,noise,oracle) in enumerate(AUDIO_CASES):
        raw = pcm_fixture(events,noise,SEED+i)
        name = cid + ".wav"
        file_sha = write_wave(root/name,raw)
        trials = []
        for window,(enter,leave) in itertools.product(WINDOWS,LEVELS):
            actual = activity(raw,window,enter,leave)
            trials.append({"window_ms":window,"enter":enter,"leave":leave,
                           "actual_intervals_ms":actual,**score_intervals(actual,oracle)})
        cases.append({"id":cid,"pcm_sha256":sha(raw),"wav_sha256":file_sha,
                      "source":name,"oracle_activity_intervals_ms":oracle,
                      "latent_source_events":events,"noise_amplitude":noise,
                      "source_multiplicity_unresolved":cid=="overlap","trials":trials})
    treatments = []
    for j,(window,(enter,leave)) in enumerate(itertools.product(WINDOWS,LEVELS)):
        treatments.append({"window_ms":window,"enter":enter,"leave":leave,
                           "correct":sum(c["trials"][j]["correct"] for c in cases),
                           "total":len(cases),
                           "adverse_cases":[c["id"] for c in cases if not c["trials"][j]["correct"]]})
    return {"cases":cases,"treatments":treatments,"endpoint_tolerance_ms":40}


def pixels(rel, pan=0, hide_marker=False, hide_anchor=False, distractor=False):
    data = bytearray(b"\x20\x20\x20"*(WIDTH*HEIGHT))
    def mark(x,y,color):
        if not 1 <= x < WIDTH-1 or not 1 <= y < HEIGHT-1:
            raise ValueError("MARKER_OUTSIDE_FRAME")
        for yy in range(y-1,y+2):
            for xx in range(x-1,x+2):
                k = (yy*WIDTH+xx)*3
                data[k:k+3] = color
    if not hide_anchor:
        mark(12+pan,20,b"\x00\x00\xff")
    if not hide_marker:
        mark(12+pan+rel,12,b"\xff\x00\x00")
    if distractor:
        mark(5,5,b"\xff\x00\x00")
    return bytes(data)


def visual_cases():
    rel = [8,10,12,14,16,18]
    forward = [pixels(x) for x in rel]
    def clock(seq):
        return [(i*100,p) for i,p in enumerate(seq)]
    return (
        ("forward",clock(forward),"forward"),
        ("reversed",clock(forward[::-1]),"reverse"),
        ("shuffled",clock([forward[i] for i in [0,3,1,5,2,4]]),"nonmonotonic"),
        ("missing_frame",[(t,p) for t,p in clock(forward) if t!=200],"incomplete"),
        ("duplicate_timestamp",[(0,forward[0]),(0,forward[1])]+clock(forward)[2:],"REFUSED"),
        ("retimestamped_repeat",clock([forward[i] for i in [0,1,1,3,4,5]]),"repeated_or_paused"),
        ("stationary",clock([forward[0]]*6),"stationary"),
        ("camera_only",clock([pixels(12,pan=i) for i in range(6)]),"stationary"),
        ("camera_and_motion",clock([pixels(x,pan=-i) for i,x in enumerate(rel)]),"forward"),
        ("occluded",clock([pixels(x,hide_marker=(i==3)) for i,x in enumerate(rel)]),"abstain"),
        ("anchor_missing",clock([pixels(x,hide_anchor=True) for x in rel]),"abstain"),
        ("ambiguous_distractor",clock([pixels(x,distractor=True) for x in rel]),"abstain"),
    )


def save_frames(root,cid,frames,contact=False):
    packed = b"".join(p for _,p in frames)
    (root/(cid+".rgb")).write_bytes(packed)
    rows,seq_hash=frame_hashes(frames)
    result={"source":cid+".rgb","source_sha256":sha(packed),"frames":rows,
            "sequence_sha256":seq_hash}
    if contact:
        # Original pixel strip, no altered imagery or model rendering.
        joined = b"".join(p[y*WIDTH*3:(y+1)*WIDTH*3] for y in range(HEIGHT) for _,p in frames)
        ppm = ("P6\n%d %d\n255\n" % (WIDTH*len(frames),HEIGHT)).encode()+joined
        name=cid+".ppm"
        (root/name).write_bytes(ppm)
        result["contact_sheet"]={"path":name,"sha256":sha(ppm)}
    return result


def visual_experiment(root):
    cases = []
    for cid,frames,expected in visual_cases():
        try:
            obs=visual_order(frames)
        except ValueError as exc:
            obs={"label":"REFUSED","reason":str(exc)}
        cases.append({"id":cid,"expected":expected,"actual":obs,
                      "correct":obs["label"]==expected,**save_frames(root,cid,frames,True)})
    by_id={r["id"]:r for r in cases}
    a,b=by_id["forward"],by_id["reversed"]
    same=sorted(r["rgb_sha256"] for r in a["frames"])==sorted(r["rgb_sha256"] for r in b["frames"])
    return {"cases":cases,"correct":sum(r["correct"] for r in cases),"total":len(cases),
            "reverse_same_frame_multiset":same,
            "reverse_distinct_order_hash":a["sequence_sha256"]!=b["sequence_sha256"],
            "frame_width":WIDTH,"frame_height":HEIGHT,"cadence_ms":100}


def flashes(onsets,missing_tick=None):
    return [(t,bytes([255 if any(s<=t<s+80 for s in onsets) else 0])*FRAME_BYTES)
            for t in range(0,DURATION_MS,40) if t!=missing_tick]


# Tuple: id, visual onset schedule, audio onset schedule (None means absent), expected, omitted frame.
AV_CASES=(
    ("aligned",(400,1000),(400,1000),"aligned",None),
    ("lead_40",(400,1000),(360,960),"aligned",None),
    ("lag_50",(400,1000),(450,1050),"aligned",None),
    ("lead_120",(400,1000),(280,880),"out_of_sync",None),
    ("lag_120",(400,1000),(520,1120),"out_of_sync",None),
    ("drift",(400,1000),(440,1120),"out_of_sync",None),
    ("missing_audio_event",(400,1000),(400,),"event_count_mismatch",None),
    ("extra_audio_event",(400,1000),(400,1000,1500),"event_count_mismatch",None),
    ("silence",(400,1000),(),"event_count_mismatch",None),
    ("absent_track",(400,1000),None,"no_audio_track",None),
    ("no_events",(),(),"no_joint_event",None),
    ("missing_flash",(400,),(400,1000),"event_count_mismatch",None),
    ("incomplete_frames",(400,1000),(400,1000),"incomplete_visual_clock",400),
    ("lag_60",(400,1000),(460,1060),"out_of_sync",None),
)


def av_experiment(root):
    cases=[]
    for cid,v,a,expected,missing in AV_CASES:
        frames=flashes(v,missing)
        raw=None if a is None else pcm_fixture(tuple((t,t+100,3000,440) for t in a))
        audio={"present":False} if raw is None else {
            "present":True,"pcm_sha256":sha(raw),"source":cid+".wav",
            "wav_sha256":write_wave(root/(cid+".wav"),raw)}
        obs=av_relation(frames,raw)
        cases.append({"id":cid,"expected":expected,"oracle_visual_ms":v,"oracle_audio_ms":a,
                      "actual":obs,"correct":obs["label"]==expected,
                      "audio_source":audio,**save_frames(root,cid,frames)})
    return {"cases":cases,"correct":sum(c["correct"] for c in cases),"total":len(cases),
            "tolerance_ms":50,"frame_cadence_ms":40,"clock":"fixture_shared_epoch_only"}


def run(lane,root):
    root.mkdir(parents=True,exist_ok=True)
    results={"audio":audio_experiment,"visual":visual_experiment,"av":av_experiment}[lane](root)
    receipt={"schema":"supracraft-h110-temporal-primitives/v1","lane":lane,
             "status":"EXPLORATORY_REVIEW_REQUIRED","same_author_fixture_and_detector":True,
             "independent_blind_holdout":False,"model_inference_performed":False,
             "model_promoted":False,"minecraft_gameplay_verified":False,
             "causal_authority_verified":False,"stock_client_verified":False,"human_accepted":False,
             **results}
    (root/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in receipt.items() if k!="cases"},sort_keys=True))
    for c in receipt["cases"]:
        if lane=="audio":
            print(json.dumps({"id":c["id"],"oracle":c["oracle_activity_intervals_ms"],
                              "actual":[t["actual_intervals_ms"] for t in c["trials"]],
                              "correct":[t["correct"] for t in c["trials"]]}))
        else:
            print(json.dumps({"id":c["id"],"expected":c["expected"],"actual":c["actual"],"correct":c["correct"]}))
    return receipt


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--lane",choices=("audio","visual","av"),required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    run(args.lane,args.out)


if __name__=="__main__":
    main()
