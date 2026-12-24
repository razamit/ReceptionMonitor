"""The privacy filter with one of its rules switched off, and recordings made for that rule, for
the kind `broken` (docs/plans/2026-12-23-server-recheck.md, section 4). The rides do not come
from the plan's list of tampers, so they can show a gap in the plan itself.

| Switch | What the filter leaves out |
|---|---|
| station_stop | F5 rule 2: a stay of more than 180 s in a station zone splits the ride |
| train_steps | F5 step 3: two moving groups stay together only over train steps or a track stop |
| f7_chain | F7 step 1: the fixes after the last moving fix are fast and close to each other |
| missing_speed | a missing speed counts as 0; here it counts as the least moving speed |"""

from __future__ import annotations

import contextlib
from unittest import mock

from .recordings import params, world  # first: puts tools/privacy_ref on sys.path

from gen.scenarios import draw_faults  # noqa: E402
from gen.timeline import Timeline  # noqa: E402
from privacy_ref import ends, legs, model  # noqa: E402

SWITCHES = ("station_stop", "train_steps", "f7_chain", "missing_speed")
WALL_MS = 1798000000000


@contextlib.contextmanager
def switched_off(name):
    real = model.classify

    def moving_without_speed(rec, bundle, p, hits):
        infos = real(rec, bundle, p, hits)
        for info in infos:
            if info.f1_ok and (info.fix.get("speed_mps") is None or info.fix["speed_mps"] < 0):
                info.speed = p["f4_min_speed_mps"]
        return infos

    what = {"station_stop": (legs, "_station_stop", lambda *a: None),
            "train_steps": (legs, "_train_step", lambda *a: True),
            "f7_chain": (ends, "_still_moving", lambda *a: True),
            "missing_speed": (model, "classify", moving_without_speed)}[name]
    with mock.patch.object(*what):
        yield


def place(s):
    return s["lat"], s["lon"], s["loc_source"]


def differing_rides(rec, name):
    """The rides of the filter without the rule that the right filter does not make, and what the
    right filter publishes: tick -> (lat, lon, loc_source)."""
    bundle = world().bundle
    right = model.filter_recording(rec, bundle, params())["rides"]
    with switched_off(name):
        wrong = model.filter_recording(rec, bundle, params())["rides"]
    key = lambda ride: [(s["tick"], *place(s)) for s in ride["samples"]]  # noqa: E731
    known = [key(r) for r in right]
    return [r for r in wrong if key(r) not in known], {s["tick"]: place(s) for r in right for s in r["samples"]}


# ---- recordings made for a rule ---------------------------------------------------------
def _away(tl, rng, path, d, onward):
    """What the rider does at distance d of the path, off the train. onward: +1 or -1, the way
    the ride goes. Returns the distance at which the rider gets on a train again."""
    line, m = path.pos(d)
    side = rng.choice([-1, 1])
    what = rng.choice(["platform", "home beside", "walk on and back", "walk on", "bus", "car", "no fix"])
    seconds = rng.choice([rng.randint(100, 260), rng.randint(300, 900), rng.randint(900, 1500)])
    if what == "platform":
        tl.dwell(line, m, side * rng.uniform(5, 25), seconds, label="platform")
    elif what == "home beside":
        tl.walk(line, m, side * 10, side * 70)
        tl.dwell(line, m, side * 70, seconds, wobble=5, label="home")
        tl.walk(line, m, side * 70, side * 10)
    elif what.startswith("walk on"):
        far = min(max(d + onward * 1.4 * seconds, 0.0), path.length)
        if abs(far - d) < 50:
            return d, "platform"
        lateral = side * rng.uniform(5, 40)
        tl.walk_along(path.sub(d, far), lateral)
        if what == "walk on":
            return far, what
        tl.walk_along(path.sub(far, d), lateral)
    elif what in ("bus", "car"):
        stops = [x for x, _ in path.stops if (x - d) * onward > 500]
        if not stops:
            return d, "none"
        to = (min if onward > 0 else max)(stops)
        tl.dwell(line, m, side * 20, rng.randint(20, 200), label="platform")
        tl.vehicle(path.sub(d, to), rng.uniform(3, 9) if what == "bus" else rng.uniform(8, 25), side * rng.uniform(20, 90))
        return to, what
    else:
        tl.nothing(seconds, label="indoors")
        far = min(max(d + onward * rng.uniform(0, 4000), 0.0), path.length)
        return far, what
    return d, what


def _faults(rng, name, parts):
    faults = draw_faults(rng, parts) if rng.random() < 0.3 else {}
    if name == "missing_speed" or rng.random() < 0.2:
        faults["speed"] = ("minus_one", rng.choice([0.3, 0.6, 0.9, 1.0]))
    return faults


def _train(tl, rng, way, cruise):
    stops = [(d, rng.randint(25, 60)) for d, _ in way.stops if 50 < d < way.length - 50]
    tl.train(way, stops, cruise, rng.uniform(3, 10), rng.uniform(-10, 10))


def _between_trains(w, tl, rng):
    """Train, some time off it at a station on the way, and the next train the same way."""
    while True:
        path = rng.choice(w.lines + w.routes)
        if len(path.stops) > 3:
            i = rng.randrange(len(path.stops) - 2)
            mid = rng.randrange(i + 1, len(path.stops) - 1)
            break
    j = min(len(path.stops) - 1, mid + rng.randint(1, 3))
    onward = 1
    if rng.random() < 0.5:
        i, j, onward = j, i, -1
    cruise = rng.uniform(20, 44)
    d_i, d_mid, d_j = (path.stops[k][0] for k in (i, mid, j))
    _train(tl, rng, path.sub(d_i, d_mid), cruise)
    again, what = _away(tl, rng, path, d_mid, onward)
    if (d_j - again) * onward > 100:
        _train(tl, rng, path.sub(again, d_j), cruise)
    return [f"between:{what}"]


def _before_a_tunnel(w, tl, rng):
    """A train or a car up to a point before an underground station, then something slower or
    nothing at all, then no fix: what F7 would take for the way into the station."""
    station = rng.choice(w.underground)
    on = rng.choice(station.on)
    path = next(p for p in w.lines if p.pieces[0][0] == on["line"])
    way = rng.choice([1, -1])
    edge = on["zone_m"][0] if way > 0 else on["zone_m"][1]
    f = edge - way * rng.uniform(20, 2800)
    before = [d for d, _ in path.stops if 6000 < (f - d) * way < 45000]
    if not before or not 0 < f < path.length:
        return None
    by, side = rng.choice(["train", "car"]), rng.choice([-1, 1])
    ride = path.sub(rng.choice(before), f)
    if by == "train":
        _train(tl, rng, ride, rng.uniform(12, 44))
    else:
        tl.vehicle(ride, rng.uniform(15, 30), side * rng.uniform(5, 60))
    line, m = path.pos(f)
    what = rng.choice(["walk on", "stand", "no fix then a fix", "stand and one fast fix", "crawl"])
    if what in ("walk on", "crawl"):
        far = min(max(f + way * rng.uniform(20, 900), 0.0), path.length)
        if what == "walk on":
            tl.walk_along(path.sub(f, far), side * rng.uniform(5, 40))
        else:
            tl.vehicle(path.sub(f, far), rng.uniform(2, 7), 0.0)
    elif what == "stand":
        tl.dwell(line, m, side * rng.uniform(5, 40), rng.randint(20, 900), label="home")
    else:
        if what.startswith("no fix"):
            tl.nothing(rng.randint(20, 900), label="indoors")
        else:
            tl.dwell(line, m, side * rng.uniform(5, 40), rng.randint(20, 900), label="home")
        far = min(max(f + way * rng.uniform(30, 250), 0.0), path.length)
        tl.vehicle(path.sub(f, far), rng.uniform(9, 20), side * 20)
    tl.nothing(rng.randint(60, 900), label="indoors")
    if rng.random() < 0.5:  # the same way round: out of the tunnel first
        tl.sec.reverse()
        tl.lab.reverse()
    return [f"tunnel:{by}, {what}"]


def made_for(rng, name):
    """(recording, labels, parts) for one switch."""
    w = world()
    while True:
        tl = Timeline(w.bundle, rng)
        build = _before_a_tunnel if name == "f7_chain" or name == "missing_speed" and rng.random() < 0.3 else _between_trains
        parts = build(w, tl, rng)
        if parts:
            break
    ticks = tl.ticks(_faults(rng, name, parts))
    labels = [t.pop("label") for t in ticks]
    return {"filter_version": 1, "geom_version": w.geom_version, "wall_ms_at_t0": WALL_MS, "ticks": ticks}, labels, parts
