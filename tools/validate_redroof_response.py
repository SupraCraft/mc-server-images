"""Check one Redroof-F-01 export offline. Usage: python tools/validate_redroof_response.py response.json
A structurally valid response does not establish human authorship or correct choices.
"""
import json
import math
import sys
from pathlib import Path

POSES = {
    "3263b21258d2aae4d511353272eb1d7ba267a3309fe33eabfba3c9999b1d9586": "center_near_east",
    "5e5ff3df623c771a693b5740ab34becf0835753bf86dbe407ffebd17a787ccf8": "center_near_west",
    "1e7fdc774ae8422ca6470325d74bec0e14a3318cae43e0af452b33cc92d57c06": "center_far_east",
    "065c932f687f7fe620a9d0385b7804276776fa269fe2c563f4635a840891edc8": "center_far_west",
}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def validate(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    if type(obj) is not dict or set(obj) != {"study", "units", "records"}:
        raise ValueError("export keys")
    if obj["study"] != "Redroof-F-01" or obj["units"] != "640x360 original image pixels, origin top left":
        raise ValueError("study or units")
    rows = obj["records"]
    if type(rows) is not list or len(rows) != 4:
        raise ValueError("expected four observations")
    remaining = POSES.copy()
    result = []
    for order, row in enumerate(rows, 1):
        if type(row) is not dict or set(row) != {"order","sha256","selection","unsure","elapsed_ms","display_width"}:
            raise ValueError("record keys")
        digest = row["sha256"]
        if type(digest) is not str or digest not in remaining:
            raise ValueError("unknown or repeated frame")
        if type(row["order"]) is not int or row["order"] != order:
            raise ValueError("order")
        width, elapsed = row["display_width"], row["elapsed_ms"]
        if type(width) not in (int, float) or not 0 < width <= 2**53-1 or not math.isfinite(width):
            raise ValueError("display width")
        if type(elapsed) is not int or not 0 <= elapsed <= 2**53-1:
            raise ValueError("elapsed milliseconds")
        xy = row["selection"]
        if row["unsure"] is not (xy is None):
            raise ValueError("inconsistent abstention")
        if xy is not None and (type(xy) is not list or len(xy) != 2 or
                               any(type(n) is not int or not 0 <= n < bound for n, bound in zip(xy, (640,360)))):
            raise ValueError("pixel position")
        result.append(dict(row, pose=remaining.pop(digest)))
    return {"scope":"structure only", "first_exposure":result[0], "later_exposures":result[1:]}


if __name__ == "__main__":
    try:
        print(json.dumps(validate(Path(sys.argv[1]).read_text(encoding="utf-8")), indent=2))
    except (ValueError, IndexError, OSError, RecursionError) as exc:
        sys.exit(f"Rejected export: {exc}")
