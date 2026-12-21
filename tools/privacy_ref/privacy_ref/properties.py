"""Invariants and the non-interference replacements of SPEC.md section 5, so the model's
own tests and the generator can check every case."""

from __future__ import annotations

import copy
import math

from .classify import classify, make_runs
from .geo import scales
from .legs import zone_distance


def protected_window(rec, bundle, params, result):
    """Tick indices of NI-1's protected window."""
    p = params["filter"]
    infos = classify(rec, bundle, p, set())
    runs = make_runs(infos, bundle, p, set())
    kept = [(l["first_tick"], l["last_tick"]) for l in result["legs"] if l["outcome"] == "kept"]
    window = set()
    for run in runs:
        lo, hi = run.fixes[0], run.fixes[-1]
        if not any(lo <= a and b <= hi for a, b in kept):
            continue
        while lo > 0 and infos[lo - 1].cls == "none":
            lo -= 1
        while hi + 1 < len(infos) and infos[hi + 1].cls == "none":
            hi += 1
        window.update(range(lo, hi + 1))
    return window, infos


def _far_point(bundle, lat, lon, acc):
    """A point F2 classes off: more than 100 m + acc + 50 m from every track, and its
    nearest track not inside a tunnel."""
    kx, _ = scales(lat)
    for dist in (3000, -3000, 6000, -6000, 12000, -12000, 25000, -25000):
        test_lon = lon + dist / kx
        d, line, m = bundle.nearest(lat, test_lon)
        if d > 100 + acc + 50 and not bundle.by_id[line].tunnel_interior(m, 150):
            return lat, test_lon
    raise RuntimeError("no far point")


def ni1(rec, bundle, params, result, rng):
    window, infos = protected_window(rec, bundle, params, result)
    out = copy.deepcopy(rec)
    for i, t in enumerate(out["ticks"]):
        fx = t.get("fix")
        if i in window or fx is None:
            continue
        if infos[i].f1_ok:
            acc = rng.uniform(3, 40)
            lat, lon = _far_point(bundle, fx["lat"] + rng.uniform(-0.01, 0.01), fx["lon"], acc)
            fx.update(lat=lat, lon=lon, acc_m=acc, speed_mps=rng.uniform(0, 30))
        else:
            fx["lat"] += rng.uniform(-0.01, 0.01)
    return out


def ni2(rec, bundle, params, rng):
    infos = classify(rec, bundle, params["filter"], set())
    out = copy.deepcopy(rec)
    for i, t in enumerate(out["ticks"]):
        if infos[i].cls == "off":
            fx = t["fix"]
            acc = rng.uniform(1, 50)
            lat, lon = _far_point(bundle, fx["lat"] + rng.uniform(-0.005, 0.005), fx["lon"], acc)
            fx.update(lat=lat, lon=lon, acc_m=acc)
    return out


def ni3(rec, bundle, params, rng):
    infos = classify(rec, bundle, params["filter"], set())
    out = copy.deepcopy(rec)
    for i, t in enumerate(out["ticks"]):
        fx = t.get("fix")
        if fx is not None and not infos[i].f1_ok:
            if rng.random() < 0.5:
                del t["fix"]
            else:
                fx.update(lat=fx["lat"] + rng.uniform(-0.02, 0.02), mock=True)
    return out


def check_invariants(rec, bundle, params, result):
    """Invariants 1 to 5 of SPEC.md section 5; returns a list of failures."""
    bad = []
    seen = set()
    n = len(rec["ticks"])
    legs = {(l["first_tick"], l["last_tick"]) for l in result["legs"]}
    for ride in result["rides"]:
        ticks = [s["tick"] for s in ride["samples"]]
        if ticks != sorted(set(ticks)) or not all(0 <= k < n for k in ticks):
            bad.append("ticks not rising")
        if seen & set(ticks):
            bad.append("tick in two rides")
        seen |= set(ticks)
        for s in ride["samples"]:
            d = bundle.nearest(s["lat"], s["lon"])[0]
            if d > 1.0:
                bad.append(f"sample {s['tick']} {d:.2f} m off track")
        first, last = ride["samples"][0], ride["samples"][-1]
        for s, st in ((first, ride["from_station"]), (last, ride["to_station"])):
            dz = zone_distance(bundle, (s["line"], s["m"]), st)
            if dz is None or dz > params["filter"]["f6_max_overshoot_m"] + 0.01:
                bad.append(f"end {s['tick']} {dz} m from {st}")
        if ride["from_station"] == ride["to_station"]:
            bad.append("same station")
    if result["status"] == "ok" and not result["legs"] and result["rides"]:
        bad.append("rides without legs")
    for leg in legs:
        if leg[0] > leg[1]:
            bad.append("empty leg range")
    if any(not math.isfinite(s["lat"]) for r in result["rides"] for s in r["samples"]):
        bad.append("non-finite output")
    return bad
