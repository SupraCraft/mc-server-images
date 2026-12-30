"""Isolated Redroof G experiment. The historical F factory stays unchanged."""
import sys
from pathlib import Path
import workbay_focus as work

base_plan = work.plan
base_checks = work.overlay.h118.checks_v4
block = work.overlay.h115.block


def plan(cell):
    if cell != "G":
        return base_plan(cell)
    commands, checks = base_plan("F")
    if work.digest((commands, checks)) != "db6a48710c742bf236f144b92d3312d34437ca2ea6a389060f05e9fd2703bfa6":
        raise ValueError("unexpected control")
    for x in (-4, 4):
        commands.append(f"setblock {x} 70 -3 minecraft:air")
        i = checks.index(block(x, 70, -3, "oak_fence"))
        checks[i] = block(x, 70, -3, "air")
    return commands, checks


def post_checks(code):
    groups = base_checks(code)
    if code != "11":
        raise ValueError("wrong variant")
    # Replace the old two central witnesses with the two surviving posts.
    # The focus group independently checks both cut positions and both posts.
    checks = groups.pop("functional_husbandry")
    for x in (-4, 4):
        i = checks.index(block(x, 70, -3, "oak_fence"))
        checks[i] = block(x, 70, -2, "oak_fence")
    groups["single_post_husbandry"] = checks
    return groups


def install():
    plan("G")
    post_checks("11")
    work.plan = plan
    work.overlay.h118.checks_v4 = post_checks


if __name__ == "__main__":
    install()
    if sys.argv[1:] == ["test"]:
        print(work.digest(plan("G")))
    else:
        work.render("G", Path(sys.argv[1]))
