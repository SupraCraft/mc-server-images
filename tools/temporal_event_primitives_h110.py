#!/usr/bin/env python3
"""H110 bounded byte-level temporal evidence primitives, synthetic domain only."""
import hashlib
import struct

RATE = 16000
WIDTH, HEIGHT = 48, 32
FRAME_BYTES = WIDTH * HEIGHT * 3
WINDOWS = (10, 20, 40)
LEVELS = ((700, 700), (700, 350))
MAX_AUDIO_MS = 6000


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def activity(pcm, window_ms, enter=700, leave=350):
    """Fixed/hysteretic RMS; half-open sample intervals, no oracle boundary."""
    if (window_ms not in WINDOWS or (enter, leave) not in LEVELS
            or not isinstance(pcm, bytes) or len(pcm) % 2
            or not 0 < len(pcm) <= RATE * MAX_AUDIO_MS * 2 // 1000):
        raise ValueError("PCM_REFERENCE_DOMAIN")
    samples = struct.unpack("<" + "h" * (len(pcm) // 2), pcm)
    width = RATE * window_ms // 1000
    intervals = []
    start = None
    for i in range(0, len(samples), width):
        frame = samples[i:i+width]
        power = sum(v*v for v in frame)
        threshold = enter if start is None else leave
        present = power >= threshold*threshold*len(frame)
        if present and start is None:
            start = i
        elif not present and start is not None:
            intervals.append((start, i))
            start = None
    if start is not None:
        intervals.append((start, len(samples)))
    return [[a*1000/RATE, b*1000/RATE] for a, b in intervals]


def checked_frames(frames, cadence_ms, duration_ms):
    if (type(cadence_ms) is not int or type(duration_ms) is not int
            or not 1 <= cadence_ms <= duration_ms <= MAX_AUDIO_MS
            or duration_ms % cadence_ms or duration_ms//cadence_ms > 150
            or not isinstance(frames, list) or not 0 < len(frames) <= 150):
        raise ValueError("FRAME_REFERENCE_DOMAIN")
    times = []
    for row in frames:
        if not isinstance(row, tuple) or len(row) != 2:
            raise ValueError("FRAME_RECORD")
        t, pixels = row
        if type(t) is not int or not 0 <= t < duration_ms or not isinstance(pixels, bytes) or len(pixels) != FRAME_BYTES:
            raise ValueError("FRAME_RECORD")
        times.append(t)
    if any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("FRAME_TIME_NOT_STRICT")
    return times == list(range(0, duration_ms, cadence_ms))


def frame_hashes(frames):
    """Bind the time ordering to the actual pixel bytes; no claimed native authority."""
    rows = [{"time_ms": t, "rgb_sha256": sha(p)} for t,p in frames]
    packed = b"".join(struct.pack(">I", t) + hashlib.sha256(p).digest() for t,p in frames)
    return rows, sha(packed)


def center(pixels, color):
    # This detector knows a synthetic 3x3 marker, not arbitrary objects.
    found = [(i % WIDTH, i // WIDTH) for i in range(WIDTH*HEIGHT)
             if pixels[i*3:i*3+3] == color]
    if len(found) != 9:
        return None
    xs, ys = set(x for x,_ in found), set(y for _,y in found)
    if len(xs) != 3 or len(ys) != 3 or max(xs)-min(xs) != 2 or max(ys)-min(ys) != 2:
        return None
    return (sum(xs)//3, sum(ys)//3)


def visual_order(frames, cadence_ms=100, duration_ms=600):
    if not checked_frames(frames, cadence_ms, duration_ms):
        return {"label": "incomplete", "relative_x": []}
    relative, absolute = [], []
    for _, pixels in frames:
        marker = center(pixels, b"\xff\x00\x00")
        anchor = center(pixels, b"\x00\x00\xff")
        if marker is None or anchor is None:
            return {"label": "abstain", "relative_x": [], "reason": "MARKER_OR_ANCHOR_UNOBSERVABLE"}
        relative.append(marker[0] - anchor[0])
        absolute.append(marker[0])
    diff = [b-a for a,b in zip(relative,relative[1:])]
    if all(d > 0 for d in diff):
        label = "forward"
    elif all(d < 0 for d in diff):
        label = "reverse"
    elif all(d == 0 for d in diff):
        label = "stationary"
    elif (all(d >= 0 for d in diff) or all(d <= 0 for d in diff)):
        label = "repeated_or_paused"
    else:
        label = "nonmonotonic"
    return {"label": label, "relative_x": relative, "absolute_x": absolute}


def flash_onsets(frames, cadence_ms=40, duration_ms=2000):
    if not checked_frames(frames, cadence_ms, duration_ms):
        return None
    previous = False
    onsets = []
    for t,pixels in frames:
        bright = sum(pixels) >= 192*FRAME_BYTES
        if bright and not previous:
            onsets.append(t)
        previous = bright
    return onsets


def av_relation(frames, pcm, tolerance_ms=50):
    """Compare events on the fixture's shared clock, not a causal oracle."""
    if type(tolerance_ms) is not int or not 0 <= tolerance_ms <= 100:
        raise ValueError("AV_TOLERANCE")
    video = flash_onsets(frames)
    if video is None:
        return {"label": "incomplete_visual_clock", "visual_ms": None, "audio_ms": None, "offsets_ms": []}
    if pcm is None:
        return {"label": "no_audio_track", "visual_ms": video, "audio_ms": None, "offsets_ms": []}
    if len(pcm) != RATE*2*2:
        raise ValueError("AV_CLOCK_DURATION_MISMATCH")
    audio = [a for a,_ in activity(pcm, 10)]
    offsets = []
    if not video and not audio:
        label = "no_joint_event"
    elif len(video) != len(audio):
        label = "event_count_mismatch"
    else:
        offsets = [a-v for a,v in zip(audio,video)]
        label = "aligned" if all(abs(x) <= tolerance_ms for x in offsets) else "out_of_sync"
    return {"label": label, "visual_ms": video, "audio_ms": audio, "offsets_ms": offsets}
