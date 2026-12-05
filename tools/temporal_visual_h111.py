#!/usr/bin/env python3
"""H111 marker-based 2D transform reference, not general image understanding."""
import math
import hashlib
import struct

W=H=96
N=W*H*3
COLORS={"a":b"\x00\x00\xff","b":b"\x00\xff\x00","c":b"\xff\xff\x00","target":b"\xff\x00\x00"}
EPS=.045
TRANSFORM_EPS=.10


def center(raw,color):
    points=[(i%W,i//W) for i in range(W*H) if raw[3*i:3*i+3]==color]
    if len(points)!=9:
        return None
    xs={x for x,y in points}
    ys={y for x,y in points}
    if len(xs)!=3 or len(ys)!=3 or max(xs)-min(xs)!=2 or max(ys)-min(ys)!=2:
        return None
    return sum(xs)/3,sum(ys)/3


def local(p,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    d=dx*dx+dy*dy
    if d<100:
        raise ValueError("DEGENERATE_BASELINE")
    x,y=p[0]-a[0],p[1]-a[1]
    return (x*dx+y*dy)/d,(-x*dy+y*dx)/d


def track(frames,method):
    if method not in ("translation","similarity") or not isinstance(frames,list) or not 2<=len(frames)<=30:
        raise ValueError("VISUAL_REFERENCE_DOMAIN")
    if any(type(t) is not int or t!=i*100 or not isinstance(raw,bytes) or len(raw)!=N
           for i,(t,raw) in enumerate(frames)):
        raise ValueError("VISUAL_TIME_OR_BYTES")
    coords=[]
    residual=[]
    for _,raw in frames:
        p={k:center(raw,v) for k,v in COLORS.items()}
        if any(v is None for v in p.values()):
            return {"label":"abstain","reason":"MISSING_OR_AMBIGUOUS_MARKER","trajectory":coords}
        if method=="translation":
            q=(p["target"][0]-p["a"][0])/28
        else:
            try:
                c=local(p["c"],p["a"],p["b"])
                q=local(p["target"],p["a"],p["b"])[0]
            except ValueError as exc:
                return {"label":"abstain","reason":str(exc),"trajectory":coords}
            error=math.hypot(c[0],c[1]-1)
            residual.append(round(error,6))
            if error>TRANSFORM_EPS:
                return {"label":"abstain","reason":"TRANSFORM_RESIDUAL","trajectory":coords,"anchor_residual":residual}
        coords.append(q)
    d=[b-a for a,b in zip(coords,coords[1:])]
    if all(abs(v)<=EPS for v in d):
        label="stationary_or_subresolution"
    elif all(v>EPS for v in d):
        label="forward"
    elif all(v<-EPS for v in d):
        label="reverse"
    elif all(v>=-EPS for v in d) or all(v<=EPS for v in d):
        label="monotonic_with_pause_or_resolution"
    else:
        label="nonmonotonic"
    return {"label":label,"trajectory":[round(v,6) for v in coords],"anchor_residual":residual}


def save(root,cid,frames):
    raw=b"".join(p for _,p in frames)
    root.joinpath(cid+".rgb").write_bytes(raw)
    joined=b"".join(p[y*W*3:(y+1)*W*3] for y in range(H) for _,p in frames)
    ppm=("P6\n%d %d\n255\n"%(W*len(frames),H)).encode()+joined
    root.joinpath(cid+".ppm").write_bytes(ppm)
    sha=lambda b:hashlib.sha256(b).hexdigest()
    rows=[{"time_ms":t,"sha256":sha(p)} for t,p in frames]
    return {"rgb_path":cid+".rgb","rgb_sha256":sha(raw),"ppm_path":cid+".ppm","ppm_sha256":sha(ppm),
            "frames":rows,"ordered_sha256":sha(b"".join(struct.pack(">I",t)+bytes.fromhex(sha(p)) for t,p in frames))}
