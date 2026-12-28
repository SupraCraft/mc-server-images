"""Diagnostic for #176 after checking the archive and plan identity."""
import copy
import json
import math
import sys
from pathlib import Path


def route():
    yield [0.5, 0.2]
    for station, approach in [(6, 3.35), (-6, -2.35)]:
        yield [approach, 0.2]
        yield ([station, 70, -1], "barrel", "generic_9x3")
        yield [approach, -4.65]
        yield ([station, 70, -5], "crafting_table", "crafting")
        yield [approach, 0.2]


def numeric(value):
    return type(value) in (float, int) and math.isfinite(value)


def check(report):
    if not isinstance(report, dict) or report.get("passed") is not True or "first_failure" in report:
        raise ValueError("trial incomplete")
    if report.get("stock_client") is not False or report.get("item_transfer") is not False:
        raise ValueError("unsupported authority")
    events = report.get("events")
    expected = list(route())
    if not isinstance(events, list) or len(events) != len(expected):
        raise ValueError("event count")
    for i, (e, step) in enumerate(zip(events, expected)):
        if not isinstance(e, dict):
            raise ValueError("event type")
        if isinstance(step, list):
            actual = e.get("actual")
            if (set(e) != {"walk","actual","grounded"} or e["walk"] != step
                    or e["grounded"] is not True or not isinstance(actual, list)
                    or len(actual) != 3 or not all(map(numeric, actual))
                    or abs(actual[1]-70) > 0.01 or math.dist(actual[::2],step) > .65):
                raise ValueError(f"waypoint {i}")
        else:
            target, kind, menu = step
            if (set(e) != {"target","kind","window","id"} or e["target"] != target
                    or not all(type(v) is int for v in e["target"]) or e["kind"] != kind
                    or e["window"] not in (menu,"minecraft:"+menu)
                    or type(e["id"]) is not int or e["id"] <= 0):
                raise ValueError(f"station {i}")
    return True


def selftest():
    events = []
    for s in route():
        if isinstance(s, list):
            events.append(dict(walk=s, actual=[s[0],70,s[1]], grounded=True))
        else:
            events.append(dict(target=s[0],kind=s[1],window="minecraft:"+s[2],id=len(events)))
    good = dict(events=events, passed=True, stock_client=False, item_transfer=False)
    check(good)
    tests = [lambda r:r.update(passed=1),lambda r:r.update(stock_client=True),
             lambda r:r.update(item_transfer=True),lambda r:r.update(first_failure="miss"),
             lambda r:r["events"].pop(),lambda r:r["events"].reverse(),
             lambda r:r["events"][0].update(grounded=False),
             lambda r:r["events"][0].update(actual=[float("nan"),70,0]),
             lambda r:r["events"][1].update(actual=[3,72,0]),
             lambda r:r["events"][1].update(actual=[12,70,0]),
             lambda r:r["events"][2].update(id=True),
             lambda r:r["events"][2].update(window="crafting"),
             lambda r:r["events"][4].update(target=[-6,70,-5]),
             lambda r:r["events"].__setitem__(7,r["events"][2])]
    for i, mutate in enumerate(tests):
        bad = copy.deepcopy(good)
        mutate(bad)
        try:
            check(bad)
        except ValueError:
            continue
        raise RuntimeError(f"negative control {i} accepted")
    print("Synthetic valid trace passed and",len(tests),"invalid traces rejected")


if __name__ == "__main__":
    selftest()
    failures = 0
    for filename in sys.argv[1:]:
        data = json.loads(Path(filename).read_text())
        trial = data.get("workbayTrial")
        try:
            check(trial)
            print(filename, "complete route and four window receipts")
        except ValueError as exc:
            print(filename, exc, trial)
            failures += 1
    sys.exit(bool(failures))
