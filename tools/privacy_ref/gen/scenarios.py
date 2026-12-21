"""Seeded random traces built from parts (plan section 4, review finding 10, W04 brief).
One seed gives one recording and the list of parts it used."""

from __future__ import annotations

import random

from .motion import Path, line_paths, near_parallel_spots, route_paths
from .timeline import Timeline

WALL_FROM = 1767218400000  # 2026-01-01 00:00 Israel time
WALL_SPAN = 364 * 86400000


class World:
    """The geometry and the paths a journey can take, built once per bundle."""

    def __init__(self, bundle, geom_version):
        self.bundle = bundle
        self.geom_version = geom_version
        self.lines = [p for p in line_paths(bundle) if len(p.stops) >= 2]
        self.routes = [p for _, p in route_paths(bundle, geom_version) if len(p.stops) >= 2]
        self.underground = [st for st in bundle.stations if st.underground]
        self.parallel = near_parallel_spots(bundle)


def _journey(w, rng, parts):
    """Pick a path and the stretch between two of its stations."""
    kind = rng.choices(["line", "route", "underground", "parallel"], [45, 20, 25, 10])[0]
    if kind == "route" and w.routes:
        path = rng.choice(w.routes)
    elif kind == "underground" and w.underground:
        st = rng.choice(w.underground)
        on = st.on[0]
        path = next(p for p in w.lines + [Path(w.bundle, [(on["line"], 0.0, w.bundle.by_id[on["line"]].length_m)])]
                    if p.pieces[0][0] == on["line"])
        if len(path.stops) < 2:
            kind = "line"
            path = rng.choice(w.lines)
    elif kind == "parallel" and w.parallel:
        line_id, _ = rng.choice(w.parallel)
        path = next((p for p in w.lines if p.pieces[0][0] == line_id), rng.choice(w.lines))
    else:
        kind = "line"
        path = rng.choice(w.lines)
    parts.append(f"journey:{kind}")
    stops = path.stops
    if kind == "underground":
        ug = {s.id for s in w.underground}
        ends = [i for i, (_, sid) in enumerate(stops) if sid in ug]
        i = rng.choice(ends) if ends else 0
        j = rng.choice([k for k in range(len(stops)) if k != i])
        if rng.random() < 0.5:
            i, j = j, i
    else:
        i = rng.randrange(len(stops) - 1)
        far = [k for k in range(i + 1, len(stops)) if stops[k][0] - stops[i][0] >= 8000]
        if far and rng.random() < 0.7:
            j = rng.choice(far[:4])
        else:
            j = rng.randrange(i + 1, min(len(stops), i + 1 + rng.choice([1, 2, 3])))
        if rng.random() < 0.5:
            i, j = j, i
    return path, stops[i][0], stops[j][0]


def build_trace(w, seed, long=False):
    rng = random.Random(seed)
    parts = []
    tl = Timeline(w.bundle, rng)
    path, s_a, s_b = _journey(w, rng, parts)
    ride = path.sub(s_a, s_b)
    start_line, start_m = ride.pos(0.0)
    end_line, end_m = ride.pos(ride.length)
    sigma, bias = rng.uniform(3, 12), rng.uniform(-20, 20)
    cruise = rng.uniform(20, 44)
    side = rng.choice([-1, 1])

    if rng.random() < 0.03:
        parts.append("no_fix_at_all")
        tl.nothing(rng.randint(300, 3000))
        return _finish(w, tl, rng, parts, {})

    # ---- before the train ------------------------------------------------------
    pre = rng.choice(["home_walk", "home_60m", "car_in_corridor", "road_beside",
                      "start_mid", "none_prefix", "platform_wait", "start_in_tunnel"])
    parts.append(f"pre:{pre}")
    if pre == "home_walk":
        far = side * rng.uniform(300, 2500)
        tl.dwell(start_line, start_m, far, rng.randint(60, 900), wobble=15)
        tl.walk(start_line, start_m, far, side * rng.uniform(0, 30))
    elif pre == "home_60m":
        tl.dwell(start_line, start_m + rng.uniform(-150, 150), side * 60, rng.randint(120, 900))
        tl.walk(start_line, start_m, side * 60, 0.0)
    elif pre in ("car_in_corridor", "road_beside"):
        back = path.sub(max(0.0, s_a - rng.uniform(1000, 6000)), s_a) if s_a <= s_b else \
            path.sub(min(path.length, s_a + rng.uniform(1000, 6000)), s_a)
        lat = rng.uniform(20, 90) if pre == "car_in_corridor" else rng.uniform(115, 300)
        if back.length > 50:
            tl.vehicle(back, rng.uniform(10, 25), side * lat)
        tl.walk(start_line, start_m, side * min(lat, 120), 0.0)
    elif pre == "start_mid":
        cut = ride.length * rng.uniform(0.1, 0.6)
        ride = ride.sub(cut, ride.length)
    elif pre == "none_prefix":
        tl.nothing(rng.randint(30, 600))
    elif pre == "platform_wait":
        tl.dwell(start_line, start_m, side * rng.uniform(5, 25), rng.randint(60, 600))
    elif pre == "start_in_tunnel":
        tl.nothing(rng.randint(30, 240))

    # ---- the train ---------------------------------------------------------------
    stop_at = []
    for d, _ in ride.stops:
        if 50 < d < ride.length - 50 and rng.random() < 0.8:
            stop_at.append((d, rng.randint(25, 90)))
    mid = rng.choices(["none", "transfer_short", "transfer_long", "transfer_out"], [60, 12, 10, 18])[0]
    if mid != "none" and stop_at:
        k = rng.randrange(len(stop_at))
        wait = {"transfer_short": rng.randint(120, 540), "transfer_long": rng.randint(660, 1500),
                "transfer_out": rng.randint(300, 900)}[mid]
        stop_at[k] = (stop_at[k][0], wait)
        parts.append(f"mid:{mid}")
    crawl = rng.uniform(800, 2000) if rng.random() < 0.15 else 0.0
    if crawl:
        parts.append("crawl_into_station")
    dead = rng.random() < 0.2
    if dead:
        parts.append("dead_reckoning_in_tunnel")
    if mid == "transfer_out" and stop_at:
        d_out = stop_at[k][0]
        tl.train(ride.sub(0, d_out), [x for x in stop_at if x[0] < d_out], cruise, sigma, bias, 0.0, dead)
        line, m = ride.pos(d_out)
        tl.walk(line, m, 0.0, side * rng.uniform(300, 700))
        tl.dwell(line, m, side * 500, stop_at[k][1], wobble=20)
        tl.walk(line, m, side * 500, 0.0)
        rest = ride.sub(d_out, ride.length)
        tl.train(rest, [(d - d_out, w) for d, w in stop_at if d > d_out], cruise, sigma, bias, crawl, dead)
    else:
        tl.train(ride, stop_at, cruise, sigma, bias, crawl, dead)

    if rng.random() < 0.12:
        parts.append("return_trip")
        wait = rng.choice([rng.randint(60, 480), rng.randint(700, 1100)])
        tl.dwell(end_line, end_m, side * rng.uniform(5, 20), wait)
        back = ride.reversed()
        tl.train(back, [(d, rng.randint(25, 60)) for d, _ in back.stops if 50 < d < back.length - 50],
                 cruise, sigma, bias)
        end_line, end_m = back.pos(back.length)

    # ---- after the train -------------------------------------------------------
    post = rng.choice(["walk_home", "car_after", "parallel_highway", "stop_mid", "stop_early_tunnel",
                       "bus_above_tunnel", "idle_off", "none_suffix", "platform_stay"])
    parts.append(f"post:{post}")
    if post == "walk_home":
        tl.walk(end_line, end_m, 0.0, side * rng.uniform(300, 1500))
        tl.dwell(end_line, end_m, side * 1500, rng.randint(60, 600), wobble=20)
    elif post in ("car_after", "parallel_highway"):
        onward = _onward(path, s_a, s_b, rng.uniform(2000, 15000))
        lat = rng.uniform(20, 90) if post == "car_after" else rng.uniform(30, 90)
        if onward is not None and onward.length > 100:
            tl.walk(end_line, end_m, 0.0, side * lat)
            tl.vehicle(onward, rng.uniform(15, 30), side * lat)
    elif post == "stop_mid":
        tl.sec = tl.sec[: max(60, int(len(tl.sec) * rng.uniform(0.5, 0.95)))]
    elif post == "stop_early_tunnel":
        cut = 0
        while tl.sec and tl.sec[-1] is None and cut < 400:
            tl.sec.pop()
            cut += 1
        tl.nothing(int(cut * rng.uniform(0.3, 1.1)))
    elif post == "bus_above_tunnel":
        _bus_above_tunnel(w, tl, rng)
    elif post == "idle_off":
        tl.dwell(end_line, end_m, side * rng.uniform(400, 3000), rng.randint(60, 1200), wobble=10)
    elif post == "none_suffix":
        tl.nothing(rng.randint(30, 900))
    elif post == "platform_stay":
        tl.dwell(end_line, end_m, side * rng.uniform(5, 25), rng.randint(60, 900))

    if long:
        parts.append("long_recording_3600_ticks")
        tl.dwell(end_line, end_m, side * rng.uniform(400, 3000), max(0, 18200 - len(tl.sec)), wobble=10)
    faults = {}
    for name, p, hi in (("stale", 0.2, 4), ("duplicate", 0.2, 4), ("out_of_order", 0.15, 3),
                        ("mock", 0.1, 6), ("poor_accuracy", 0.2, 12), ("outliers", 0.35, 3),
                        ("tick_gaps", 0.3, 5)):
        if rng.random() < p:
            faults[name] = rng.randint(1, hi)
            parts.append(f"fault:{name}")
    r = rng.random()
    if r < 0.25:
        mode = "absent" if r < 0.12 else "minus_one"
        share = 1.0 if rng.random() < 0.1 else rng.uniform(0.05, 0.4)
        faults["speed"] = (mode, share)
        parts.append(f"speed:{mode}:{'all' if share == 1.0 else 'some'}")
    return _finish(w, tl, rng, parts, faults)


def _onward(path, s_a, s_b, dist):
    if s_b >= s_a:
        to = min(path.length, s_b + dist)
        return path.sub(s_b, to) if to > s_b else None
    to = max(0.0, s_b - dist)
    return path.sub(s_b, to) if to < s_b else None


def _bus_above_tunnel(w, tl, rng):
    lines = [l for l in w.bundle.lines if any(r[1] - r[0] > 800 for r in l.tunnels)]
    line = rng.choice(lines)
    r = rng.choice([r for r in line.tunnels if r[1] - r[0] > 800])
    path = Path(w.bundle, [(line.id, r[0] + 300, r[1] - 300)])
    tl.vehicle(path, rng.uniform(8, 14), rng.uniform(-60, 60), wobble=5)


def _finish(w, tl, rng, parts, faults):
    ticks = tl.ticks(faults)
    rec = {"filter_version": 1, "geom_version": w.geom_version,
           "wall_ms_at_t0": WALL_FROM + int(rng.uniform(0, WALL_SPAN)), "ticks": ticks}
    return rec, parts
