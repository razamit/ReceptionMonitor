"""The W04 re-check grid of finding 1 (docs/reviews/W04-review.md, "Re-check
(2026-12-22)"): a rider who leaves the train at Paatei Modiin and goes on foot, by bike
or by scooter, rebuilt as 5,940 deterministic traces on the real phone bundle.

Grid: walk 0 to 2,800 m in 11 steps, walk speed 1.4 to 12 m/s, 60 to 1,200 s indoors
without a fix, a normal or a dark arrival (25 s without a fix while braking), then Stop,
off fixes 900 m from the track or fixes at the home 60 m from it, and speeds all known,
every second one missing (iOS -1) or all missing from the braking on.

Each trace must give no ride to Modiin Center, no sample from a tick labelled walk,
home or indoors, pass the invariants and NI-4. `check_all` runs the whole grid on a
process pool; every STRIDE-th point is also stored as an edge fixture."""

from __future__ import annotations

import itertools
import multiprocessing

from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import WORKERS, bundle_path
from privacy_ref.properties import check_invariants, ni4

from .edge_real import MC, PM, Rider, _pm_route, _stop

WALK_M = [280 * i for i in range(11)]
WALK_SPEED = [1.4, 3.0, 5.0, 7.0, 9.5, 12.0]
INDOORS_S = [60, 345, 630, 915, 1200]
ARRIVAL = ["normal", "dark"]
AFTER = ["stop", "off", "home"]
SPEEDS = ["known", "every2", "none_after"]
AXES = (WALK_M, WALK_SPEED, INDOORS_S, ARRIVAL, AFTER, SPEEDS)
STRIDE = 67
OFF_TRAIN = ("walk", "home", "indoors")


def points():
    return list(itertools.product(*AXES))


def name(i, pt):
    walk_m, v, indoors, arrival, after, speeds = pt
    speed = f"{v:g}".replace(".", "p")
    return f"grid-{i:04d}-w{walk_m}-v{speed}-in{indoors}-{arrival}-{after}-{speeds}"


def build(pt, bundle, geom):
    """Recording and tick labels for one grid point."""
    walk_m, v, indoors, arrival, after, speeds = pt
    path = _pm_route(bundle, geom)
    d_pm = _stop(path, PM)
    rd = Rider(bundle)
    line0, m0 = path.pos(_stop(path, "tel-aviv-hahagana"))
    rd.dwell(line0, m0, 8, 60, "platform")
    rd.train(path.sub(_stop(path, "tel-aviv-hahagana"), d_pm), dark_last_s=25 if arrival == "dark" else 0)
    line, m = path.pos(d_pm)
    if arrival == "normal":
        rd.dwell(line, m, 8, 20, "platform")
    home = (line, m)
    if walk_m:
        onward = path.sub(d_pm, d_pm + walk_m)
        rd.walk_along(onward, 15.0, speed=v)
        home = onward.pos(onward.length)
        rd.walk_side(*home, 15.0, 60.0, speed=v)
    rd.add(None, "indoors", indoors)
    if after == "off":
        rd.dwell(line, m, 900, 120, "home")
    elif after == "home":
        rd.dwell(*home, 60, 120, "home")
    rec, labels = rd.recording(geom, 2 if speeds == "every2" else 0)
    if speeds == "none_after":
        _speed_missing_from_braking(rec)
    return rec, labels


def _speed_missing_from_braking(rec):
    """Every fix from the first slow one after the train ran fast reports -1."""
    fast, seen = False, False
    for t in rec["ticks"]:
        fx = t.get("fix")
        if not seen:
            fast = fast or bool(fx and fx["speed_mps"] > 20)
            seen = fast and bool(fx) and fx["speed_mps"] < 8
        if seen and fx:
            fx["speed_mps"] = -1


def check(rec, labels, res, bundle, params, debug):
    """Failures of one grid trace: a ride to Modiin Center, an off-train sample, an
    invariant or NI-4."""
    bad = []
    if any(r["to_station"] == MC or r["from_station"] == MC for r in res["rides"]):
        bad.append("ride to modiin-center")
    off = [s["tick"] for r in res["rides"] for s in r["samples"] if labels[s["tick"]] in OFF_TRAIN]
    if off:
        bad.append(f"{len(off)} off-train samples from tick {off[0]}")
    bad += check_invariants(rec, bundle, params, res)
    if res["rides"]:
        bad += ni4(rec, bundle, params, res, debug)
    return bad


_W = {}


def _init(geom, params):
    _W.update(bundle=Bundle.load(bundle_path(geom)), geom=geom, params=params)


def _one(i):
    pt = points()[i]
    bundle, geom, params = _W["bundle"], _W["geom"], _W["params"]
    rec, labels = build(pt, bundle, geom)
    debug = []
    res = filter_recording(rec, bundle, params, None, debug)
    rides = [(r["from_station"], r["to_station"], len(r["samples"])) for r in res["rides"]]
    return i, check(rec, labels, res, bundle, params, debug), rides


def check_all(geom, params, workers=WORKERS):
    """Run every grid point; returns (failures [(name, problems)], ride pair counts)."""
    pts = points()
    fails, pairs = [], {}
    with multiprocessing.get_context("fork").Pool(workers, _init, (geom, params)) as pool:
        for i, bad, rides in pool.imap_unordered(_one, range(len(pts)), chunksize=20):
            if bad:
                fails.append((name(i, pts[i]), bad))
            key = tuple((a, b) for a, b, _ in rides)
            pairs[key] = pairs.get(key, 0) + 1
    return sorted(fails), pairs


def fixture_points(offset=0):
    """Every STRIDE-th grid point from offset: offset 0 are the stored edge fixtures."""
    pts = points()
    return [(i, pts[i]) for i in range(offset, len(pts), STRIDE)]
