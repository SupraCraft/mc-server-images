"""Index the authored purpose of verified Redroof views for manual QA.

Run python3 tools/index_redroof_views.py archive.zip [archive.zip ...].
Only the pinned public archives are supported. Output is a JSON array, or
an error before output. This does not classify pixels or approve artwork.
"""
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

ARCHIVES = {
    # GitHub Actions run and expected cells
    "3ff8776c032772da497d28815d41398c217138d45bf24d492cbc4aceff4f19ce": (52227370524, "AD"),
    "455bb294f692f04f81415f74a5ce58fadca51888ca736c4ef54ef10eaf7d85e2": (52228733889, "DE"),
    "b891f6634cc9c354abb0ccd6562fc7e91c476aa425e1af447d2146b5804c93d1": (52230957740, "DF"),
}
# Grounded positions are approximate. Fixed cameras require the exact target.
VIEWS = {
    "01_approach": ("entrance", [.5, 69.938, 24.5], None),
    "02_after_walk": ("entrance", [.39, 69.938, 13.07], None),
    "02b_fixed_threshold": ("entrance", [.5, 69.938, 14], [0, 72.5, 5]),
    "03_three_quarter": ("entrance", [16, 75, 16], [0, 76, 0]),
    "04_interior": ("aisle", [0, 70.1, -4], [0, 71.8, 5]),
    "04b_hay_storage": ("station", [0, 70.5, 5.5], [5, 71.5, 4]),
    "05_landmark_distance": ("landmark", [0, 84, 42], [0, 76, 0]),
    "06_terrain_probe": ("terrain", [0, 96, 16], [0, 69, 16]),
    "07_grounded_inside": ("aisle", [.44, 70, 3.25], None),
    "08_workbay_east": ("station", [0, 70, -1], [6, 71.2, -2]),
    "09_workbay_west": ("station", [0, 70, 2], [-6, 71.2, -3]),
    "10_workbay_aisle": ("aisle", [0, 70, -4], [0, 71.5, 5]),
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def close(point, expected, tolerance):
    return (isinstance(point, list) and len(point) == 3
            and all(type(x) in (float, int) and abs(x-y) <= tolerance
                    for x, y in zip(point, expected)))


def purpose(view):
    name = view["name"]
    require(name in VIEWS, "unknown pose")
    label, position, target = VIEWS[name]
    grounded = target is None
    authority = "grounded_client" if grounded else "presentation_only"
    require(view["camera_authority"] == authority, name)
    require(close(view["camera_position"], position, .25 if grounded else 0), name)
    if grounded:
        require(view["camera_target"] is None, name)
        require(close(view["bot_position"], view["camera_position"], .01), name)
    else:
        require(close(view["camera_target"], target, 0), name)
    return label


def index(data):
    digest = hashlib.sha256(data).hexdigest()
    require(digest in ARCHIVES, "unrecognized archive digest")
    run, cells = ARCHIVES[digest]
    rows = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = archive.namelist()
        require(len(files) == len(set(files)) and archive.testzip() is None, "bad ZIP")
        for cell in cells:
            report = json.loads(archive.read(cell + "/focus.json"))
            require(report["focus"]["cell"] == cell, cell)
            require(set(report["image_hashes"]) == {"02b_fixed_threshold", "08_workbay_east",
                                                     "09_workbay_west", "10_workbay_aisle"}, cell)
            views = report["views"]
            require(len(views) == len(VIEWS) and {v["name"] for v in views} == set(VIEWS), cell)
            for view in views:
                name = view["name"]
                path = cell + "/" + name + ".jpg"
                image = archive.read(path)
                sha = hashlib.sha256(image).hexdigest()
                require(len(image) == view["bytes"], path)
                if name in report["image_hashes"]:
                    require(report["image_hashes"][name] == sha, path)
                rows.append(dict(run=run, path=path, sha256=sha, review_group=purpose(view),
                                 camera_authority=view["camera_authority"]))
        require({r["path"] for r in rows} == {f for f in files if f.endswith(".jpg")}, "coverage")
    return rows


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    rows = [r for p in sys.argv[1:] for r in index(Path(p).read_bytes())]
    require(len({(r["run"], r["path"]) for r in rows}) == len(rows), "duplicate input")
    print(json.dumps(rows, indent=2, sort_keys=True))
