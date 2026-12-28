"""One disposable Redroof v4 world per cell. A=control B=lamp C=backing D=both E=both plus aisle-facing benches F=D with short rails."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import ImageChops
import h118_v4_render_overlay as overlay
from h108_paired_camera_gate import paired
from h108_real_renderer_paired_qa import read_image
from h115_compare_flush_workbay import FRAMES

CELLS = ("A", "B", "C", "D", "E", "F")


def plan(cell):
    if cell not in CELLS:
        raise ValueError("unknown cell")
    commands, checks = [], []
    for side in (-1, 1):
        # Keep the original route lights, same headroom and both exit beams.
        for x, y, z, before, after, active in [
            (6*side, 74, -4, "air", "spruce_planks", cell in "BDEF"),
            (6*side, 73, -4, "air", "lantern[hanging=true]", cell in "BDEF"),
            *((i*side, j, -6, "bricks", "smooth_sandstone", cell in "CDEF")
              for i in (5, 6) for j in (70, 71, 72))
        ]:
            if active:
                commands.append(f"setblock {x} {y} {z} minecraft:{after}")
            checks.append(overlay.h115.block(x, y, z, after if active else before))
        # Extend the work surface toward the approaching player. Keep all v4
        # rail segments and the x=3 floor guide intact. Original A-D pins stay valid.
        if cell == "E":
            commands.append(f"setblock {4*side} 70 -1 minecraft:crafting_table")
            for y, kind in [(69,"dark_oak_planks"),(70,"crafting_table"),(71,"air")]:
                checks.append(overlay.h115.block(4*side,y,-1,kind))
            for y in (70,71):
                checks.append(overlay.h115.block(3*side,y,-1,"air"))
                checks.append(overlay.h115.block(4*side,y,0,"air"))
        if cell in ("D", "F"):
            for z in (-4,-3,-2):
                block = "air" if cell == "F" and z == -4 else "oak_fence"
                checks.append(overlay.h115.block(4*side,70,z,block))
    return commands, checks


def after_overlay(cell):
    return [f"setblock {x} 70 -4 minecraft:air" for x in (-4,4)] if cell == "F" else []


def digest(obj):
    return hashlib.sha256(json.dumps(obj, separators=(",", ":")).encode()).hexdigest()


def render(cell, root):
    commands, witnesses = plan(cell)
    dest = root / cell
    dest.mkdir(parents=True, exist_ok=False)
    mod = overlay.h115
    old_t, old_c = mod.treatment, mod.checks
    def checks(code):
        groups = dict(old_c(code))
        groups["focus"] = witnesses
        return groups
    original = overlay.compose_treatment
    def composed(factory, code, variant):
        return original(factory, code, variant) + after_overlay(cell)
    try:
        overlay.compose_treatment = composed
        mod.treatment = lambda code: list(old_t(code)) + commands
        mod.checks = checks
        overlay.run("11", "probes/26.3-release-identity.json", dest)
    finally:
        overlay.compose_treatment = original
        mod.treatment, mod.checks = old_t, old_c
    receipt = json.loads((dest / "visual-receipt.json").read_text())
    receipt["focus"] = {"cell": cell, "plan_sha256": digest([plan(cell), after_overlay(cell)])}
    receipt["image_hashes"] = {name: read_image(dest, name)[1] for name in FRAMES}
    # Keep only the extended receipt so it cannot be mistaken for plain v4.
    (dest / "focus.json").write_text(json.dumps(receipt, sort_keys=True, indent=2))
    (dest / "visual-receipt.json").unlink()


def validate(r, cell):
    groups = set(overlay.compose_checks(overlay.PRIOR_CHECKS, "111", "11")) | {"focus"}
    names = r["workbay_native_checks"]
    if (r["focus"] != {"cell": cell, "plan_sha256": digest([plan(cell), after_overlay(cell)])}
            or r["h118_variant"] != "11" or r["status_protocol"] != 777
            or r["official_server_verified"] is not True
            or r["h118_v4_native_predicates_executed"] is not True
            or r["h118_overlay_command_sha256"] != digest(overlay.h118.treatment_v4("11"))
            or len(names) != len(groups) or set(names) != groups
            or not isinstance(r["renderer"], dict) or not r["renderer"]):
        raise ValueError("source or renderer mismatch")
    views = {v["name"]: v for v in r["views"]}
    if len(views) != len(r["views"]):
        raise ValueError("duplicate view")
    for name, (pos, target) in FRAMES.items():
        v = views[name]
        if (v["camera_position"], v["camera_target"], v["camera_authority"]) != (
                pos, target, "presentation_only"):
            raise ValueError("pose mismatch")


def compare(root, cell):
    if cell not in ("B", "C", "D", "E", "F"):
        raise ValueError("expected treatment")
    baseline = "D" if cell in ("E","F") else "A"
    a, b = [json.loads((root / k / "focus.json").read_text()) for k in (baseline, cell)]
    validate(a, baseline)
    validate(b, cell)
    proof = paired(a, b)
    if a["renderer"] != b["renderer"]:
        raise ValueError("renderer changed")
    frames = {}
    for name in FRAMES:
        images = []
        for k, r in ((baseline, a), (cell, b)):
            im, sha = read_image(root / k, name)
            if sha != r["image_hashes"][name]:
                raise ValueError("image changed")
            images.append(im)
        delta = ImageChops.difference(*images)
        red, green, blue = delta.split()
        peak = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        frames[name] = sum(peak.histogram()[13:]) / (640*360)
    report = dict(control=baseline, treatment=cell, authority=proof, changed_fraction=frames,
                  review="REQUIRES_ARTIST_AND_PLAYER_REVIEW")
    (root / f"{baseline}-{cell}.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["render", "compare"])
    parser.add_argument("cell", choices=CELLS)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    if args.action == "render":
        render(args.cell, args.root)
    else:
        compare(args.root, args.cell)
