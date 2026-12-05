#!/usr/bin/env python3
"""H111 activity detection treatment; intentionally narrow, offline reference."""
import math
import struct
from temporal_event_primitives_h110 import RATE, activity

TREATMENTS=("fixed10","adaptive10","adaptive_coherence10","adaptive5")


def coherent(frame):
    # Normalized lag correlation, a periodicity proxy, not source identity.
    for lag in range(12,81):
        a,b=frame[:-lag],frame[lag:]
        aa=sum(v*v for v in a)
        bb=sum(v*v for v in b)
        if aa and bb:
            dot=sum(x*y for x,y in zip(a,b))
            if dot>0 and dot*dot >= .65**2*aa*bb:
                return True
    return False


def detect(raw,treatment):
    if treatment not in TREATMENTS or not isinstance(raw,bytes) or not 0<len(raw)<=RATE*6*2 or len(raw)%2:
        raise ValueError("AUDIO_REFERENCE_DOMAIN")
    if treatment=="fixed10":
        return {"intervals_ms":activity(raw,10,700,700),"threshold":700,"noise_floor":None}
    step=5 if treatment=="adaptive5" else 10
    n=RATE*step//1000
    x=struct.unpack("<"+"h"*(len(raw)//2),raw)
    frames=[x[i:i+n] for i in range(0,len(x),n)]
    rms=[math.sqrt(sum(v*v for v in f)/len(f)) for f in frames]
    floor=sorted(rms)[(len(rms)-1)//5]
    threshold=max(100,floor*2.5)
    active=[v>=threshold and (treatment!="adaptive_coherence10" or coherent(f))
            for v,f in zip(rms,frames)]
    start=None
    intervals=[]
    for i,on in enumerate(active):
        if on and start is None:
            start=i*step
        elif not on and start is not None:
            intervals.append([start,i*step])
            start=None
    if start is not None:
        intervals.append([start,len(x)*1000/RATE])
    return {"intervals_ms":intervals,"threshold":round(threshold,6),"noise_floor":round(floor,6)}
