"""Generator part for W04 review finding 1: the rider gets off at a surface station
within F7 reach of an underground station, then walks on inside the corridor or loses
the fix. The filter must end the ride at the surface station and drop the walk."""

from __future__ import annotations

from privacy_ref.geo import pieces_tunnel_length

REACH_OPEN_M = 3500.0  # a little over f7_max_open_m, so the part also tests the edge


def _near_stations(bundle):
    """Surface stations with an underground station within reach of their zone."""
    ug = [(on["line"], float(on["m"])) for st in bundle.stations if st.underground for on in st.on]
    out = set()
    for st in bundle.stations:
        if st.underground:
            continue
        for on in st.on:
            for m in on["zone_m"]:
                reached = bundle.shortest((on["line"], float(m)), ug, max_len=20000.0)
                for length, pieces in reached.values():
                    if length - pieces_tunnel_length(bundle, pieces) <= REACH_OPEN_M:
                        out.add(st.id)
    return out


def near_underground_paths(world):
    """(path, distance of the surface station along it) for every path that reaches such a
    station after at least 8 km and goes on towards the underground station."""
    near = _near_stations(world.bundle)
    out = []
    for path in world.lines + world.routes:
        for d, sid in path.stops:
            if sid in near and d >= 8000 and path.length - d >= 1500:
                out.append((path, d))
    return out


def near_underground(w, tl, rng, parts):
    """Build the timeline; returns (faults, journey stations)."""
    path, d_s = rng.choice(w.near_ug)
    starts = [d for d, _ in path.stops if d_s - d >= 5000]
    d_from = rng.choice(starts[-3:])
    mode = rng.choice(["walk_on", "no_walk", "dark_arrival", "walk_to"])
    parts.append(f"near_underground:{mode}")
    cruise = rng.uniform(20, 40)
    sigma, bias = rng.uniform(3, 10), rng.uniform(-10, 10)
    side = rng.choice([-1, 1])
    walk_m = rng.uniform(150, 900)
    if mode == "walk_to":
        ride = path.sub(d_s, d_from)  # departs from the surface station, away from it
        beyond = path.sub(min(path.length, d_s + walk_m), d_s)
        line, m = beyond.pos(0.0)
        tl.dwell(line, m, side * 60, rng.randint(30, 300), wobble=3, label="home")
        tl.nothing(rng.randint(100, 400), label="indoors")
        tl.walk(line, m, side * 60, side * 10)
        tl.walk_along(beyond, side * 10)
        tl.dwell(*ride.pos(0.0), side * 8, rng.randint(30, 200), label="platform")
        tl.train(ride, _stops(rng, ride), cruise, sigma, bias)
    else:
        ride = path.sub(d_from, d_s)
        tl.dwell(*ride.pos(0.0), side * 8, rng.randint(30, 120), label="platform")
        tl.train(ride, _stops(rng, ride), cruise, sigma, bias)
        if mode == "dark_arrival":
            for k in range(1, min(len(tl.sec), rng.randint(10, 40)) + 1):
                if tl.sec[-k] is not None:
                    tl.sec[-k] = None  # the fix is lost while the train brakes in
        line, m = ride.pos(ride.length)
        if mode == "walk_on":
            tl.dwell(line, m, side * 8, rng.randint(10, 60), label="platform")
            onward = path.sub(d_s, min(path.length, d_s + walk_m))
            tl.walk_along(onward, side * rng.uniform(5, 30))
            end_line, end_m = onward.pos(onward.length)
            tl.walk(end_line, end_m, side * 20, side * 60)
            tl.nothing(rng.randint(150, 600), label="indoors")
        else:
            tl.nothing(rng.randint(140, 600), label="indoors" if mode == "no_walk" else "walk")
        end = rng.choice(["stop", "home_fixes", "off"])
        parts.append(f"after:{end}")
        if end == "home_fixes":
            end_line, end_m = path.pos(min(path.length, d_s + walk_m))
            tl.dwell(end_line, end_m, side * 60, rng.randint(60, 300), wobble=3, label="home")
        elif end == "off":
            tl.dwell(line, m, side * rng.uniform(400, 1500), rng.randint(60, 300), wobble=10, label="home")
    faults = {}
    if rng.random() < 0.4:
        share = rng.choice([0.4, 0.6, 0.9])
        faults["speed"] = ("minus_one", share)
        parts.append(f"speed:minus_one:{share}")
    from .scenarios import zone_stations
    return faults, zone_stations(w.bundle, ride)


def _stops(rng, ride):
    return [(d, rng.randint(25, 60)) for d, _ in ride.stops if 50 < d < ride.length - 50]

