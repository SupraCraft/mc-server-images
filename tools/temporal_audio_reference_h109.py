#!/usr/bin/env python3
"""H109 bounded synthetic acoustic chronology reference, not a semantic critic.

Known four-second H98 inputs have a fixture-provided two-second split.
Reproduce the exact original float32 PCM digests before comparison.
No model inference, credentials, game audio, or release authority.
"""
import argparse
import hashlib
import json
from pathlib import Path

from replay_real_clap_artifact_h99 import PAIRS, SR, SEED

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "evidence/critic/h98-clap-temporal-first-model-receipt.json"
ORIGINAL_BLOB = "23f476591c287e5809dbdc96161b645988f3fbdf"
TREATMENTS = ((100, 0), (50, 0), (20, 0), (10, 0), (100, .02), (20, .02))


def signals():
    import numpy as np
    t = np.arange(SR * 2, dtype=np.float64) / SR
    wave = (.18 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    return {
        "tone": wave,
        "beeps": (wave * (np.mod(t, .4) < .12).astype(np.float32)).astype(np.float32),
        "noise": np.random.default_rng(SEED).uniform(-.18, .18, size=len(t)).astype(np.float32),
        "quiet": np.zeros(len(t), dtype=np.float32),
    }


def segment(samples, window_ms, edge_fraction):
    """Fixed spectral-proxy and duty-cycle features; only synthetic signal classes."""
    import numpy as np
    if (window_ms, edge_fraction) not in TREATMENTS:
        raise ValueError("UNDECLARED_TREATMENT")
    x = np.asarray(samples)
    if x.shape != (SR * 2,) or x.dtype.kind != "f" or not np.isfinite(x).all() or np.max(np.abs(x)) > 1:
        raise ValueError("SEGMENT_OUTSIDE_REFERENCE_DOMAIN")
    frames = x.reshape(-1, SR * window_ms // 1000)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    crossing = np.mean((frames[:, 1:] >= 0) != (frames[:, :-1] >= 0), axis=1)
    quiet = rms < .002
    tonal = (~quiet) & (crossing >= .012) & (crossing <= .03)
    noisy = (~quiet) & (crossing >= .2)
    unknown = ~(quiet | tonal | noisy)
    if np.all(quiet):
        label = "quiet"
    elif np.all(noisy):
        label = "noise"
    elif np.all(tonal):
        label = "tone"
    elif (not np.any(noisy) and np.mean(unknown) <= edge_fraction
          and np.mean(quiet) >= .2 and np.mean(tonal) >= .2):
        label = "beeps"
    else:
        label = "abstain"
    return {"label": label, "window_counts": {
        "quiet": int(np.sum(quiet)), "tonal": int(np.sum(tonal)),
        "noisy": int(np.sum(noisy)), "unknown": int(np.sum(unknown)),
    }}


def chronology(raw, window_ms, edge_fraction):
    import numpy as np
    if not isinstance(raw, bytes) or len(raw) != SR * 4 * 4:
        raise ValueError("PCM_REFERENCE_LENGTH")
    x = np.frombuffer(raw, dtype="<f4")
    a = segment(x[:SR * 2], window_ms, edge_fraction)
    b = segment(x[SR * 2:], window_ms, edge_fraction)
    return {"segments": [
        {"start_ms": 0, "end_ms_exclusive": 2000, **a},
        {"start_ms": 2000, "end_ms_exclusive": 4000, **b},
    ], "distinct_order_observed": a["label"] != b["label"] and
        "abstain" not in (a["label"], b["label"])}


def experiment(original_bytes):
    import numpy as np
    blob = b"blob " + str(len(original_bytes)).encode() + b"\x00" + original_bytes
    if hashlib.sha1(blob).hexdigest() != ORIGINAL_BLOB:
        raise ValueError("ORIGINAL_FIRST_RED_BLOB_MISMATCH")
    original = json.loads(original_bytes)
    old = {row["id"]: row for row in original["results"]}
    src = signals()
    cases = []
    for pair, a, b, _, _ in PAIRS:
        for suffix, order, expected in (("_ab", (a, b), "first_a"), ("_ba", (b, a), "first_b")):
            cid = pair + suffix
            raw = np.concatenate([src[k] for k in order]).astype("<f4").tobytes()
            digest = hashlib.sha256(raw).hexdigest()
            if old[cid]["input_sha256"] != digest or old[cid]["expected"] != expected:
                raise ValueError("FROZEN_PCM_OR_ORACLE_MISMATCH")
            cases.append((cid, pair, order, raw, digest))
    if len(cases) != len(old) or len(cases) != 8:
        raise ValueError("FROZEN_CASE_CARDINALITY")
    results = []
    for window, edge in TREATMENTS:
        rows = []
        for cid, pair, order, raw, digest in cases:
            rec = chronology(raw, window, edge)
            labels = tuple(s["label"] for s in rec["segments"])
            rows.append({"id": cid, "pair_id": pair, "input_sha256": digest,
                         "oracle_order": list(order), "correct": labels == order,
                         "abstained": "abstain" in labels, **rec})
        complete = sum(all(r["correct"] for r in rows if r["pair_id"] == p[0]) for p in PAIRS)
        results.append({"window_ms": window, "edge_fraction": edge,
                        "correct": sum(r["correct"] for r in rows),
                        "complete_pairs": complete,
                        "abstentions": sum(r["abstained"] for r in rows), "rows": rows})
    t = np.arange(SR * 2, dtype=np.float64) / SR
    shifted = (src["tone"] * (np.mod(t + .017, .4) < .12).astype(np.float32)).astype(np.float32)
    out_of_band = (.18 * np.sin(2 * np.pi * 1200 * t)).astype(np.float32)
    controls = {
        "phase_shifted_beeps_17ms": segment(shifted, 20, .02),
        "mixed_noise_and_tone": segment(src["noise"] + src["tone"], 20, .02),
        "out_of_band_1200hz": segment(out_of_band, 20, .02),
        "repeated_tone": chronology(np.concatenate([src["tone"], src["tone"]]).astype("<f4").tobytes(), 20, .02),
    }
    return {"schema": "supracraft-h109-synthetic-temporal-reference/v1",
            "status": "EXPLORATORY_REVIEW_REQUIRED",
            "original_git_blob": ORIGINAL_BLOB, "verified_input_count": len(cases),
            "numpy_version": np.__version__, "known_split_ms": 2000,
            "original_clap": {"correct": original["correct"],
                              "complete_pairs": original["fully_correct_counterfactual_pairs"]},
            "order_blind_constant_first_a": {"correct": 4, "complete_pairs": 0},
            "treatments": results, "negative_controls": controls,
            "held_out_qualification": False, "model_inference_performed": False,
            "model_promoted": False, "minecraft_audio_verified": False,
            "stock_client_verified": False, "human_accepted": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    receipt = experiment(ORIGINAL.read_bytes())
    encoded = json.dumps(receipt, sort_keys=True, indent=2) + "\n"
    Path(args.out).write_text(encoded, encoding="utf-8")
    print(json.dumps({k: v for k, v in receipt.items() if k not in ("treatments", "negative_controls")}))
    for row in receipt["treatments"]:
        print({k: v for k, v in row.items() if k != "rows"})


if __name__ == "__main__":
    main()
