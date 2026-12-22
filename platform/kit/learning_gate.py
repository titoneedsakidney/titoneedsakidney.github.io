#!/usr/bin/env python3
"""The learning gate for this repo's work list: a lane with open work and no item on the learning ladder is named, and fails when the gate is turned on.

  python3 platform/kit/learning_gate.py check [FILE]     lanes with open work and no learning item (default platform/work-items.json); exit 1 when the gate is on and any are named

The gate is OFF until this repo's platform/learning-gate.json says {"blocking": true}. Turn it on only after the lanes it names each have a learning item, so it
never fails the day it is turned on. The rungs are data (lane_ladder_rungs.json beside this file; the platform repo's tools/lane_ladder_rungs.json is the source and a
platform test keeps the two equal). An item counts for a rung when its id or title matches the rung's pattern; the lane is the item's lane, then track, then phase.
Stdlib only.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ITEMS = HERE.parent / "work-items.json"
SWITCH = HERE.parent / "learning-gate.json"
OPEN = ("todo", "active")


def rungs() -> list[re.Pattern]:
    return [re.compile(r["pattern"], re.I) for r in json.loads((HERE / "lane_ladder_rungs.json").read_text(encoding="utf-8"))["rungs"]]


def lane_of(item: dict) -> str:
    return next((str(item[k]) for k in ("lane", "track", "phase") if item.get(k)), "(no lane)")


def lanes_without_a_rung(items: list) -> list[str]:
    """Lanes with open work and no item (open or done, not dropped) whose id or title names a rung of the learning ladder."""
    patterns, open_lanes, with_rung = rungs(), set(), set()
    for it in items:
        if not isinstance(it, dict) or it.get("status") == "dropped":
            continue
        lane = lane_of(it)
        if it.get("status") in OPEN:
            open_lanes.add(lane)
        if any(p.search(f"{it.get('id', '')} {it.get('title', '')}") for p in patterns):
            with_rung.add(lane)
    return sorted(open_lanes - with_rung)


def is_on(switch: Path = SWITCH) -> bool:
    try:
        return json.loads(switch.read_text(encoding="utf-8")).get("blocking") is True
    except (OSError, ValueError, AttributeError):
        return False


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] != ["check"]:
        print(__doc__)
        return 2
    path = Path(argv[1]) if len(argv) > 1 else ITEMS
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = lanes_without_a_rung(data["items"] if isinstance(data, dict) else data)
    print(json.dumps({"blocking": is_on(), "lanes_with_open_work_and_no_learning_item": missing}))
    return 1 if missing and is_on() else 0


if __name__ == "__main__":
    sys.exit(main())
