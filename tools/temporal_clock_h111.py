#!/usr/bin/env python3
"""Feasible affine clock mapping with bounded calibration errors (exact rationals)."""
from fractions import Fraction as F
from itertools import combinations
from statistics import median

SLOPE_MIN=F(99,100)
SLOPE_MAX=F(101,100)
TOLERANCE=50


def valid_int(v,limit=10**9):
    return type(v) is int and abs(v)<=limit


def calibration(anchors):
    if not isinstance(anchors,list) or not 3<=len(anchors)<=20:
        raise ValueError("INSUFFICIENT_ANCHORS")
    seen=set()
    pairs=[]
    for row in anchors:
        if not isinstance(row,(tuple,list)) or len(row)!=4:
            raise ValueError("ANCHOR_RECORD")
        key,x,y,e=row
        if not isinstance(key,str) or not key or key in seen or not valid_int(x) or not valid_int(y) or not valid_int(e,100) or e<0:
            raise ValueError("ANCHOR_IDENTITY_OR_BOUNDS")
        seen.add(key)
        pairs.append((F(x),F(y),F(e)))
    if any(a[0]>=b[0] or a[1]>=b[1] for a,b in zip(pairs,pairs[1:])):
        raise ValueError("CLOCK_RESET_OR_NONMONOTONIC")
    if pairs[-1][0]-pairs[0][0]<1000:
        raise ValueError("INSUFFICIENT_SPAN")
    lo,hi=SLOPE_MIN,SLOPE_MAX
    for (x,y,e),(X,Y,E) in combinations(pairs,2):
        lo=max(lo,(Y-E-y-e)/(X-x))
        hi=min(hi,(Y+E-y+e)/(X-x))
    if lo>hi:
        raise ValueError("NO_FEASIBLE_AFFINE_MAP")
    # Extremal intercept envelopes change slope only at pairwise line crossings.
    critical={lo,hi}
    for (x,y,e),(X,Y,E) in combinations(pairs,2):
        for sign in (-1,1):
            a=(Y+sign*E-y-sign*e)/(X-x)
            if lo<=a<=hi:
                critical.add(a)
    vertices=[]
    for a in sorted(critical):
        bmin=max(y-e-a*x for x,y,e in pairs)
        bmax=min(y+e-a*x for x,y,e in pairs)
        if bmin<=bmax:
            vertices.extend([(a,bmin),(a,bmax)])
    if not vertices:
        raise ValueError("NO_FEASIBLE_AFFINE_MAP")
    return pairs,vertices,(lo,hi)


def number(f):
    return str(f.numerator) if f.denominator==1 else str(f)


def event_bounds(anchors,event):
    pairs,vertices,(lo,hi)=calibration(anchors)
    if not isinstance(event,(tuple,list)) or len(event)!=4:
        raise ValueError("EVENT_RECORD")
    x,ex,y,ey=event
    if not all(valid_int(v) for v in event) or not 0<=ex<=100 or not 0<=ey<=100:
        raise ValueError("EVENT_BOUNDS")
    if x-ex<pairs[0][0] or x+ex>pairs[-1][0]:
        raise ValueError("EXTRAPOLATION_REFUSED")
    lower=min(a*(x-ex)+b for a,b in vertices)-(y+ey)
    upper=max(a*(x+ex)+b for a,b in vertices)-(y-ey)
    if lower>=-TOLERANCE and upper<=TOLERANCE:
        label="aligned"
    elif lower>TOLERANCE or upper<-TOLERANCE:
        label="out_of_sync"
    else:
        label="uncertain"
    return {"label":label,"offset_interval_exact":[number(lower),number(upper)],
            "offset_interval_ms":[float(lower),float(upper)],
            "slope_interval_exact":[number(lo),number(hi)],"vertex_count":len(vertices)}


def evaluate(anchors,event,method):
    if event is None:
        return {"label":"no_event"}
    if method=="affine_bounded":
        try:
            return event_bounds(anchors,event)
        except ValueError as exc:
            return {"label":"refused","reason":str(exc)}
    if method not in ("naive","offset_only"):
        raise ValueError("CLOCK_METHOD")
    x,ex,y,ey=event
    shift=0 if method=="naive" else (median([a[2]-a[1] for a in anchors]) if anchors else 0)
    delta=x+shift-y
    return {"label":"aligned" if abs(delta)<=TOLERANCE else "out_of_sync","offset_ms":delta,
            "uncertainty_ignored":True}
