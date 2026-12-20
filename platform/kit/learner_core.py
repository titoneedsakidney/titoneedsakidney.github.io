"""The generic core of a learner that finds recurring things, gives each a persistent id, and names it (item learn-and-adapt-kit-s1; first user: learner.py).
No domain words here: the caller says which event field holds the value being matched, how to describe an unnamed one, and every threshold. Stdlib only.
"""
from __future__ import annotations

import json
import math
import statistics
import time
from pathlib import Path


def log_dist(a: float, b: float) -> float:
    return abs(math.log(max(a, 1e-6) / max(b, 1e-6)))


def load_state(path: Path, schema: str) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"schema": schema, "next": {}, "clusters": {}}


def save_state(state: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def group_pending(pending: list[dict], value_key: str, match: float) -> list[list[dict]]:
    """Greedy grouping of events by their value: a group is closed when the next event is further than `match` from its running median."""
    groups: list[list[dict]] = []
    for e in sorted(pending, key=lambda e: e[value_key]):
        if groups and log_dist(e[value_key], statistics.median(x[value_key] for x in groups[-1])) <= match:
            groups[-1].append(e)
        else:
            groups.append([e])
    return groups


def adapt(events: list[dict], channel: str, state: dict, now: int, *, value_key: str, describe, min_count: int, match: float,
          dormant_days: float, retire_days: float, assign_key: str = "load") -> list[dict]:
    """Assign unlabelled events (no id yet) to learned entities, creating new ones when a group is big enough, and refit centroids.
    Mutates events (the assigned id, label, confidence) and the state. Returns events."""
    clusters = state.setdefault("clusters", {})
    nxt = state.setdefault("next", {})
    mine = {cid: c for cid, c in clusters.items() if c["channel"] == channel and c["status"] != "retired"}
    pending = []
    for e in events:
        if e[assign_key] is not None or not e.get(value_key):
            continue
        best = min(mine.values(), key=lambda c: log_dist(e[value_key], c[value_key]), default=None)
        if best is not None and log_dist(e[value_key], best[value_key]) <= match:
            e[assign_key] = best["id"]
        else:
            pending.append(e)
    for group in group_pending(pending, value_key, match):
        if len(group) < min_count:
            continue
        n = nxt.get(channel, 0) + 1
        nxt[channel] = n
        cid = f"{channel}-{n:02d}"
        clusters[cid] = {"id": cid, "channel": channel, value_key: statistics.median(e[value_key] for e in group), "minutes_med": 0.0,
                         "count": 0, "first_seen": min(e["start"] for e in group), "last_seen": 0, "name": None, "name_source": None,
                         "evidence": None, "status": "active"}
        mine[cid] = clusters[cid]
        for e in group:
            e[assign_key] = cid
    # refit every cluster of this scope from this window's events
    by: dict[str, list[dict]] = {}
    for e in events:
        if e[assign_key] in mine:
            by.setdefault(e[assign_key], []).append(e)
    for cid, c in mine.items():
        evs = by.get(cid, [])
        if evs:
            starts = sorted(e["start"] for e in evs)
            gaps = [b - a for a, b in zip(starts, starts[1:]) if b - a < 6 * 3600]
            hours = {}
            for s in starts:
                h = time.localtime(s).tm_hour
                hours[h] = hours.get(h, 0) + 1
            top_hour, top_n = max(hours.items(), key=lambda kv: kv[1])
            c["period_min"] = float(statistics.median(gaps)) / 60 if len(gaps) >= 3 else None
            c["top_hour"], c["top_hour_share"] = top_hour, top_n / len(starts)
            c["days_seen"] = len({time.strftime("%Y%m%d", time.localtime(s)) for s in starts})
            c[value_key] = float(statistics.median(e[value_key] for e in evs))
            c["minutes_med"] = float(statistics.median(e["minutes"] for e in evs))
            c["count"] = len(evs)
            c["last_seen"] = max(c["last_seen"], max(e["start"] for e in evs))
            c["first_seen"] = min(c["first_seen"], min(e["start"] for e in evs))
        else:
            c["count"] = 0
        age = (now - c["last_seen"]) / 86400 if c["last_seen"] else 0
        c["status"] = "retired" if age > retire_days else "dormant" if age > dormant_days else "active"
    for e in events:
        c = mine.get(e[assign_key])
        if c is not None:
            e["label"] = c["name"] or describe(c)
            e["confidence"] = "owner_confirmed" if c["name_source"] == "owner" else "inferred" if c["name_source"] == "inferred" else "candidate"
    return events


def retire_moved(state: dict, epochs: dict[str, int], reason: str) -> list[str]:
    """Retire entities of a scope whose last event predates the moment the scope started meaning something else."""
    gone = []
    for cid, c in state.get("clusters", {}).items():
        at = epochs.get(c["channel"])
        if at and c["status"] != "retired" and c["last_seen"] < at:
            c["status"] = "retired"
            c["retired_reason"] = reason
            gone.append(cid)
    return gone


def apply_owner_names(state: dict, names: list[dict], *, value_key: str, match: float) -> None:
    """Owner names match a scope and a value (within tolerance), not an id, so they survive a lost state file."""
    for c in state["clusters"].values():
        for n in names:
            if n["channel"] == c["channel"] and log_dist(c[value_key], n[value_key]) <= n.get("tolerance", match):
                c["name"], c["name_source"], c["evidence"] = n["name"], "owner", n.get("evidence", "named by the owner")
                break
        else:
            if c["name_source"] == "owner":
                c["name"], c["name_source"], c["evidence"] = None, None, None  # the owner entry was removed


def infer_names(state: dict, events_by_cluster: dict[str, list[dict]], transitions: list[tuple[int, str]], friendly: dict[str, str], *,
                lead_before: float, lead_after: float, min_hits: int, min_precision: float) -> None:
    """Name unnamed entities from the switch whose on-transition keeps coming just before their events."""
    import bisect  # noqa: PLC0415
    ts = [t for t, _ in transitions]
    on_counts: dict[str, int] = {}
    for _, eid in transitions:
        on_counts[eid] = on_counts.get(eid, 0) + 1
    for cid, c in state["clusters"].items():
        if c["name_source"] == "owner" or c["status"] == "retired":
            continue
        evs = events_by_cluster.get(cid, [])
        if len(evs) < min_hits:
            continue
        hits: dict[str, int] = {}
        for e in evs:
            lo, hi = bisect.bisect_left(ts, e["start"] - lead_after), bisect.bisect_right(ts, e["start"] + lead_before)
            for t, eid in transitions[lo:hi]:
                hits[eid] = hits.get(eid, 0) + 1
        ranked = sorted(((n, eid) for eid, n in hits.items()), reverse=True)
        if not ranked:
            if c["name_source"] == "inferred":
                c["name"], c["name_source"], c["evidence"] = None, None, None
            continue
        n, eid = ranked[0]
        precision = n / len(evs)
        recall = n / max(on_counts.get(eid, 1), 1)
        runner = ranked[1][0] / len(evs) if len(ranked) > 1 else 0.0
        if n >= min_hits and precision >= min_precision and recall >= 0.3 and runner < 0.8 * precision:
            c["name"] = f"{friendly.get(eid, eid)} (inferred)"
            c["name_source"] = "inferred"
            c["evidence"] = f"{n} of {len(evs)} events start within {lead_after} s after {eid} turns on; it turned on {on_counts.get(eid, 0)} times in the window"
        elif c["name_source"] == "inferred":
            c["name"], c["name_source"], c["evidence"] = None, None, None
