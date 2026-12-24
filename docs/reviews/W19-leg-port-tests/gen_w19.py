"""Review W19, S1: whole recordings for the iOS filter, from this file's own generator (not the
model's): a vehicle that follows a route of the real bundle with stops, stays, track stops, turns,
gaps without ticks or without a fix, missing speeds and walks off the train.

  python gen_w19.py <out dir> <count> <seed base>

Writes <out>/manifest.json and <out>/cases/<id>.json in the fixture format, with the reference
model's result as `expected`, and <out>/truth/<id>.json (family, what was drawn, per tick the
phase). One process; the families go round by case number."""
import bisect
import json
import math
import pathlib
import random
import sys

TOOLS = next(p / "tools" / "privacy_ref" for p in pathlib.Path(__file__).resolve().parents
             if (p / "tools" / "privacy_ref").is_dir())
sys.path.insert(0, str(TOOLS))
from privacy_ref.geo import Bundle, along, scales  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import bundle_path, latest_geom_version, load_params  # noqa: E402
from privacy_ref.properties import check_invariants  # noqa: E402
from gen.codec import encode_case  # noqa: E402

# Waypoints (line, m, stop?). A stop is a station the train can stand at.
ROUTES = {
    "coast-airport-modiin": [("coast", 95438, 1), ("coast", 99935, 1), ("coast", 101892, 1), ("coast", 113577, 1),
                             ("coast", 120508, 1), ("ayalon", 2128, 1), ("ayalon", 3431, 1), ("ayalon", 5796, 1),
                             ("a1", 10942, 1), ("modiin", 2098, 1), ("modiin", 6913, 1), ("modiin", 6948.3, 0)],
    "navon": [("ayalon", 2128, 1), ("ayalon", 3431, 1), ("ayalon", 5796, 1), ("a1", 10942, 1), ("a1", 53899, 1),
              ("a1", 54176.4, 0)],
    "nahariya": [("coast", 31021, 1), ("coast", 25815, 1), ("coast", 23383, 1), ("coast", 21416, 1), ("coast", 20369, 1),
                 ("coast", 8960, 1), ("coast", 69, 1), ("coast", 0.0, 0)],
    "beer-sheva": [("lod", 6539, 1), ("lod", 9414, 1), ("south", 2619, 1), ("south", 13160, 1), ("south", 24570, 1),
                   ("south", 41607, 1), ("south", 68616, 1), ("south", 81148, 1), ("south", 86727.8, 1)],
    "emek": [("coast", 23383, 1), ("coast", 25815, 1), ("emek", 206, 1), ("emek", 16099, 1), ("emek", 25164, 1),
             ("emek", 34001, 1), ("emek", 57164, 1), ("emek", 57299.5, 0)],
    "east": [("east", 23627, 1), ("east", 29124, 1), ("east", 42456, 1), ("petah-tikva", 4157, 1),
             ("petah-tikva", 7857, 1), ("petah-tikva", 10966, 1), ("coast", 120508, 1), ("ayalon", 2128, 1)],
    "sharon": [("coast", 101892, 1), ("coast", 113577, 1), ("sharon", 4446, 1), ("sharon", 8088, 1), ("sharon", 9590, 1),
               ("sharon", 11018, 1), ("east", 42456, 1), ("petah-tikva", 4157, 1)],
    "karmiel": [("coast", 20369, 1), ("coast", 8960, 0), ("karmiel", 8997, 1), ("karmiel", 20852, 1),
                ("karmiel", 21002.6, 0)],
    "ayalon-south": [("ayalon", 5796, 1), ("ayalon", 7954, 1), ("ayalon", 9792, 1), ("ayalon", 12109, 1),
                     ("ayalon", 13663, 1), ("ayalon", 15133, 1), ("ayalon", 26539, 1), ("ayalon", 41516, 1),
                     ("ayalon", 54104, 1), ("negev-west", 18919, 1), ("negev-west", 32161, 1)],
    "rehovot": [("lod", 9414, 1), ("south", 500, 0), ("rehovot", 4332, 1), ("rehovot", 8392, 1), ("rehovot", 16502, 1),
                ("ayalon", 26539, 1), ("ayalon", 15133, 1)],
}
FAMILIES = ["f7-airport", "f7-navon", "f7-modiin", "turn-terminus", "turn-mid", "track-stop", "station-stay",
            "junction", "f7-airport", "track-stop", "turn-terminus", "station-stay"]


class Route:
    def __init__(self, bundle, name):
        self.b, self.name = bundle, name
        way = [(l, float(m)) for l, m, _ in ROUTES[name]]
        self.pieces, self.stops, r = [], [], 0.0
        for i, (a, b) in enumerate(zip(way, way[1:])):
            if i == 0:
                self.stops.append((0.0, ROUTES[name][0][2]))
            length, stretches, _ = bundle.step(a, b)
            self.pieces += stretches
            r += sum(abs(m2 - m1) for _, m1, m2 in stretches)
            self.stops.append((r, ROUTES[name][i + 1][2]))
        self.start, self.length = way[0], r

    def pos(self, r):
        return along(self.pieces, min(max(r, 0.0), self.length), self.start)

    def point(self, r, side=0.0, ahead=0.0):
        """lat, lon at route distance r, moved `side` metres across and `ahead` metres along the track."""
        lat, lon = self.b.latlon(self.pos(r))
        if side or ahead:
            la1, lo1 = self.b.latlon(self.pos(r - 4))
            la2, lo2 = self.b.latlon(self.pos(r + 4))
            kx, ky = scales(lat)
            dx, dy = (lo2 - lo1) * kx, (la2 - la1) * ky
            n = math.hypot(dx, dy) or 1.0
            dx, dy = dx / n, dy / n
            lat += (ahead * dy + side * dx) / ky
            lon += (ahead * dx - side * dy) / kx
        return lat, lon


class Sim:
    """True motion: knots (t s, r m, speed, phase)."""

    def __init__(self, r0):
        self.t, self.r, self.v, self.knots = 0.0, r0, 0.0, [(0.0, r0, 0.0, "stand")]

    def go(self, target, vmax, stop=True, acc=0.8, phase="train"):
        sgn, dt = (1 if target > self.r else -1), 0.5
        while (target - self.r) * sgn > 1e-6:
            left = (target - self.r) * sgn
            if stop and self.v * self.v / (2 * acc) >= left:
                self.v = max(0.4, self.v - acc * dt)
            elif self.v < vmax:
                self.v = min(vmax, self.v + acc * dt)
            else:
                self.v = max(vmax, self.v - acc * dt)
            self.r += sgn * min(left, self.v * dt)
            self.t += dt
            self.knots.append((self.t, self.r, self.v, phase))
        if stop:
            self.v = 0.0

    def hold(self, seconds, phase="stand"):
        self.v = 0.0
        self.t += seconds
        self.knots.append((self.t, self.r, 0.0, phase))

    def crawl(self, seconds, v, sgn, phase="crawl"):
        self.t += seconds
        self.r += sgn * v * seconds
        self.v = v
        self.knots.append((self.t, self.r, v, phase))

    def at(self, t):
        i = min(bisect.bisect_left(self.knots, (t,)), len(self.knots) - 1)
        if i == 0:
            return self.knots[0][1:]
        (t0, r0, _, _), (t1, r1, v1, ph) = self.knots[i - 1], self.knots[i]
        f = 0.0 if t1 == t0 else min(1.0, (t - t0) / (t1 - t0))
        return r0 + f * (r1 - r0), v1, ph


def window(wins, t, kind):
    return next((w for w in wins if w[2] == kind and w[0] <= t <= w[1]), None)


def record(rng, bundle, route, sim, wins, o, tail_s=0.0):
    """Ticks from the true motion. wins: (t0 s, t1 s, kind, value) with kind notick, nofix, side, ahead,
    acc, nospeed, walk (the rider leaves the track at 1.4 m/s)."""
    ticks, phases, t, last_fix = [], [], o["t0"], -10**9
    end = (sim.t + tail_s) * 1000
    while t <= end:
        ts = t / 1000.0
        step = 5000 + rng.randint(-o["jitter"], o["jitter"])
        if window(wins, ts, "notick"):
            t += step
            continue
        r, v, phase = sim.at(ts)
        tick = {"t_ms": int(t)}
        line, m = route.pos(r)
        blind = o["blind"] and bundle.by_id[line].tunnel_interior(m, 150.0)
        if not blind and not window(wins, ts, "nofix") and rng.random() >= o["drop"]:
            side = rng.gauss(0, o["sigma"])
            w = window(wins, ts, "side")
            if w:
                side = w[3] + rng.gauss(0, 1.0)
            w = window(wins, ts, "walk")
            if w:
                side, v, phase = min(600.0, 1.4 * (ts - w[0])) * w[3], 1.4, "walk"
            w = window(wins, ts, "ahead")
            lat, lon = route.point(r, side, w[3] if w else 0.0)
            w = window(wins, ts, "acc")
            age = rng.choice([0, 0, 0, 300, 1200, 3000, 4900]) if rng.random() > 0.02 else rng.choice([5000, 5001, 9000])
            fix_t = int(t) - age
            if rng.random() < 0.01:
                fix_t = last_fix  # a position delivered twice
            last_fix = max(last_fix, fix_t)
            fx = {"lat": lat, "lon": lon, "acc_m": w[3] if w else rng.choice([4.0, 6.5, 9.0, 14.0, 22.0, 35.0]),
                  "fix_t_ms": fix_t, "mock": rng.random() < 0.004}
            sp = max(0.0, v + rng.gauss(0, 0.3)) if v > 0 else 0.0
            mode = o["speed"]
            if mode == "minus" or (mode == "window" and window(wins, ts, "nospeed")) or (mode == "some" and rng.random() < 0.12):
                fx["speed_mps"] = -1.0
            elif mode == "null" or (mode == "window-null" and window(wins, ts, "nospeed")):
                pass
            else:
                fx["speed_mps"] = round(sp, 2)
            tick["fix"] = fx
        ticks.append(tick)
        phases.append(phase)
        t += step
    return ticks, phases


def draw(rng, bundle, family):
    """One journey: (route, sim, windows, options, notes)."""
    o = {"t0": rng.randint(0, 900), "jitter": rng.choice([0, 40, 250, 900]), "sigma": rng.choice([2.0, 4.0, 8.0]),
         "drop": rng.choice([0.0, 0.0, 0.03, 0.12]), "blind": True,
         "speed": rng.choice(["all"] * 7 + ["minus", "null", "some", "window", "window", "window-null"])}
    name = {"f7-airport": "coast-airport-modiin", "f7-navon": "navon", "f7-modiin": "coast-airport-modiin",
            "turn-terminus": rng.choice(["nahariya", "beer-sheva", "emek", "karmiel", "navon", "coast-airport-modiin"]),
            }.get(family) or rng.choice(list(ROUTES))
    route = Route(bundle, name)
    stops = [r for r, s in route.stops if s]
    wins, notes, tail = [], [], 0.0
    vmax = rng.choice([14.0, 19.0, 25.0, 33.0, 41.0])
    n = len(stops)

    def ride(sim, to, sgn, events=True):
        """From the current stop to stop index `to`, standing at or passing the stops between."""
        i = min(range(n), key=lambda k: abs(stops[k] - sim.r))
        while i != to:
            j = i + sgn
            if events and family == "track-stop" and abs(stops[j] - stops[i]) > 3500 and rng.random() < 0.8:
                for _ in range(rng.choice([1, 1, 2, 3])):
                    lo, hi = sorted((stops[i], stops[j]))
                    at = rng.uniform(lo + 500, hi - 500) if rng.random() < 0.8 else rng.choice([lo + 320, hi - 320, lo + 290])
                    if (at - sim.r) * sgn <= 50:
                        continue
                    sim.go(at, vmax, stop=rng.random() < 0.7)
                    t0 = sim.t
                    secs = rng.choice([40, 120, 200, 236, 242, 300, 420, 470, 478, 484, 520, 700])
                    if rng.random() < 0.5:
                        sim.hold(secs, "trackstop")
                    else:
                        sim.crawl(secs, rng.choice([0.5, 2.0, 5.0, 7.5]), sgn, "trackstop")
                    notes.append(f"track stop {secs}s at r={at:.0f}")
                    kind = rng.random()
                    if kind < 0.35:
                        side, acc = rng.choice([(18.0, 4.0), (26.0, 4.0), (26.0, 9.0), (38.0, 22.0), (43.0, 35.0), (60.0, 35.0)])
                        wins.append((t0 - 3, sim.t + 3, "side", side * rng.choice([1, -1])))
                        wins.append((t0 - 3, sim.t + 3, "acc", acc))
                    elif kind < 0.45:
                        wins.append((t0 + secs / 2, t0 + secs / 2 + rng.choice([4, 9]), "side", rng.choice([118.0, 165.0, 240.0])))
                        wins.append((t0 + secs / 2, t0 + secs / 2 + 9, "acc", rng.choice([9.0, 35.0])))
                    elif kind < 0.6:
                        wins.append((t0 + 10, t0 + 10 + rng.choice([8, 13, 17, 30]), rng.choice(["notick", "nofix"]), 0))
                    elif kind < 0.7:
                        wins.append((t0 - 20, sim.t + 20, "nospeed", 0))
            stand = rng.random() < 0.75 or j == to
            sim.go(stops[j], vmax, stop=stand)
            if stand and j != to:
                secs = rng.choice([25, 45, 70, 110]) if family != "station-stay" else rng.choice(
                    [150, 170, 176, 181, 186, 200, 260, 420])
                t0 = sim.t
                sim.hold(secs)
                if family == "station-stay" and rng.random() < 0.5:
                    kind = rng.choice(["nospeed", "nofix", "notick", "side"])
                    wins.append((t0 - rng.choice([5, 25, 60]), sim.t + rng.choice([5, 25, 60]), kind, 30.0))
                    notes.append(f"stay {secs}s with {kind}")
            i = j
        return i

    a = rng.randrange(0, n - 1)
    b = rng.randrange(a + 1, n)
    if family in ("f7-airport", "f7-modiin", "f7-navon"):
        target = {"f7-airport": ("a1", 10942.0), "f7-modiin": ("modiin", 6913.0), "f7-navon": ("a1", 53899.0)}[family]
        ti = next(k for k, r in enumerate(stops) if route.pos(r) == target)
        arrive = rng.random() < 0.55
        if family == "f7-airport" and rng.random() < 0.4:  # through the airport, or to it and back
            a, b = rng.randrange(max(0, ti - 4), ti), min(n - 1, ti + 1)
            arrive = None
        elif arrive:
            a, b = rng.randrange(max(0, ti - 4), ti), ti
        else:
            a, b = ti, rng.randrange(max(0, ti - 4), ti)
    sim = Sim(stops[a])
    sim.hold(rng.choice([10, 40, 90, 200]))
    if family in ("f7-airport", "f7-modiin", "f7-navon"):
        gap = rng.choice([300.0, 700.0, 1500.0, 2600.0, 3300.0]) if family != "f7-navon" else rng.choice([150.0, 900.0, 2300.0, 3400.0])
        if arrive is None:
            ride(sim, b, 1)
            t_in = next(t for t, r, _, _ in sim.knots if r >= stops[ti] - gap)
            t_out = next(t for t, r, _, _ in sim.knots if r >= stops[ti] + rng.choice([-200.0, 150.0, 600.0, 2500.0]))
            wins.append((t_in, max(t_in + 6, t_out), rng.choice(["nofix", "nofix", "notick"]), 0))
            if rng.random() < 0.5:
                sim.hold(rng.choice([30, 200, 400]))
                ride(sim, a, -1)
        elif arrive:
            ride(sim, b, 1)
            t_in = next(t for t, r, _, _ in sim.knots if r >= stops[ti] - gap)
            end = rng.choice(["stop-early", "stop-on-arrival", "stand", "walk", "seen-again", "missed-ticks"])
            notes.append(f"arrive {end} gap {gap:.0f}")
            if end == "stop-early":
                sim.knots = [k for k in sim.knots if k[0] <= t_in + rng.uniform(5, max(6, sim.t - t_in))]
                sim.t = sim.knots[-1][0]
                wins.append((t_in, sim.t + 1, "nofix", 0))
            elif end == "stop-on-arrival":
                wins.append((t_in, sim.t + 1, "nofix", 0))
            elif end == "stand":
                sim.hold(rng.choice([20, 120, 500, 1300]))
                wins.append((t_in, sim.t + 1, "nofix", 0))
            elif end == "walk":
                t0 = sim.t
                sim.hold(rng.choice([60, 300]))
                wins.append((t_in, t0 + rng.choice([0, 20, 90]), "nofix", 0))
                wins.append((t0, sim.t + 1, "walk", rng.choice([1, -1])))
            elif end == "seen-again":
                t0 = sim.t
                sim.hold(rng.choice([15, 60, 200]))
                wins.append((t_in, t0 - rng.choice([0, 10, 40]), "nofix", 0))
            else:
                t0 = sim.t
                sim.hold(rng.choice([20, 160, 400]))
                wins.append((t_in, t_in + rng.choice([5, 15, 40]), "nofix", 0))
                wins.append((t_in + 5, t0 + rng.choice([-30, -8, 4, 30]), "notick", 0))
                if rng.random() < 0.5:
                    wins.append((t0 + 30, sim.t + 1, "nofix", 0))
        else:
            t0 = sim.t
            ride(sim, b, -1)
            t_out = next(t for t, r, _, _ in sim.knots if r <= stops[ti] - gap)
            start = rng.choice(["start-late", "from-start", "walk-in", "missed-ticks"])
            notes.append(f"leave {start} gap {gap:.0f}")
            if start == "start-late":
                cut = rng.uniform(t0, t_out)
                sim.knots = [(t - cut, r, v, p) for t, r, v, p in sim.knots if t >= cut]
                sim.t -= cut
                wins.append((0, t_out - cut, "nofix", 0))
            elif start == "from-start":
                wins.append((0, t_out, "nofix", 0))
            elif start == "walk-in":
                wins.append((0, t0 - rng.choice([5, 30]), "side", rng.choice([40.0, 130.0, 300.0])))
                wins.append((t0 - 4, t_out, "nofix", 0))
            else:
                wins.append((t0 - 20, t_out, "nofix", 0))
                wins.append((t0 + rng.choice([-10, 5, 30]), t_out - rng.choice([4, 12, 40]), "notick", 0))
    elif family == "turn-terminus":
        a, b = rng.randrange(max(0, n - 4), n - 1), n - 1
        sim = Sim(stops[a])
        sim.hold(rng.choice([10, 60]))
        ride(sim, b, 1)
        kind = rng.choice(["stand", "overshoot", "past-end", "no-fix-turn", "twice"])
        t0 = sim.t
        if kind == "overshoot":
            sim.go(route.length, vmax, stop=True)
        secs = rng.choice([0, 20, 90, 170, 185, 400, 1500])
        sim.hold(secs)
        if kind == "past-end":
            wins.append((t0 - rng.choice([8, 14, 22]), sim.t + rng.choice([4, 9, 14]), "ahead", rng.choice([30.0, 80.0, 400.0])))
        elif kind == "no-fix-turn":
            wins.append((t0 - rng.choice([10, 40, 200]), sim.t + rng.choice([10, 40, 200]), rng.choice(["nofix", "notick"]), 0))
        elif kind == "twice":
            wins.append((t0 - 12, t0 + 12, "nofix", 0)) if rng.random() < 0.5 else None
        notes.append(f"turn {kind} stay {secs}s")
        ride(sim, rng.randrange(max(0, n - 5), n - 1), -1)
        if rng.random() < 0.4:  # then a home in the zone of the last station
            t0 = sim.t
            sim.hold(rng.choice([300, 1800]), "home")
            wins.append((t0 + 5, sim.t + 1, "side", rng.choice([15.0, 45.0, 80.0])))
    elif family == "turn-mid":
        ride(sim, b, 1)
        kind = rng.choice(["station", "open-track", "open-track-slow"])
        if kind != "station" and b + 1 < n:
            sim.go(rng.uniform(stops[b] + 400, stops[b + 1] - 400), vmax, stop=True)
            if kind == "open-track-slow":
                sim.crawl(rng.choice([10, 30]), 3.0, 1)
        sim.hold(rng.choice([0, 5, 30, 150, 190, 600]))
        notes.append(f"turn {kind}")
        ride(sim, rng.randrange(0, b), -1)
    else:
        sgn = 1 if rng.random() < 0.6 else -1
        if sgn < 0:
            a, b = b, a
            sim = Sim(stops[a])
            sim.hold(rng.choice([10, 40, 90, 200]))
        ride(sim, b, sgn)
        if family == "junction":
            wins.append((0, sim.t, "side", rng.choice([-22.0, -12.0, 12.0, 22.0, 34.0])))
    end = rng.choice(["stop", "stand", "walk", "walk"])
    if end != "stop":
        t0 = sim.t
        sim.hold(rng.choice([30, 150, 600]))
        if end == "walk":
            wins.append((t0 + rng.choice([0, 20]), sim.t + 1, "walk", rng.choice([1, -1])))
    # anywhere: gaps without ticks or without a fix, and missing speeds
    for _ in range(rng.choice([0, 0, 1, 1, 2])):
        t0 = rng.uniform(0, sim.t)
        wins.append((t0, t0 + rng.choice([7, 12, 16, 21, 45, 120, 400, 1150, 1260]), rng.choice(["notick", "nofix"]), 0))
    for _ in range(rng.choice([1, 2, 4])):
        t0 = rng.uniform(0, sim.t)
        wins.append((t0, t0 + rng.choice([6, 20, 90, 600]), "nospeed", 0))
    return route, sim, wins, o, notes, tail


def main(out, count, base):
    geom = latest_geom_version()
    params = load_params()
    bundle = Bundle.load(bundle_path(geom))
    out = pathlib.Path(out)
    for d in ("cases", "truth"):
        (out / d).mkdir(parents=True, exist_ok=True)
    ids, stats = [], {}
    for i in range(count):
        family = FAMILIES[i % len(FAMILIES)]
        seed = base + i
        rng = random.Random(seed)
        route, sim, wins, o, notes, tail = draw(rng, bundle, family)
        ticks, phases = record(rng, bundle, route, sim, wins, o, tail)
        if len(ticks) < 3:
            continue
        rec = {"filter_version": params["filter"]["filter_version"], "geom_version": geom,
               "wall_ms_at_t0": 1797400000000 + seed * 977, "ticks": ticks}
        res = filter_recording(rec, bundle, params)
        bad = check_invariants(rec, bundle, params, res) if res["status"] == "ok" else []
        cid = f"w{seed}"
        case = {"case_id": cid, "kind": "generated", "seed": seed, "parts": [family, route.name], "geometry": geom,
                "recording": rec, "expected": res}
        (out / "cases" / f"{cid}.json").write_text(encode_case(case) + "\n")
        (out / "truth" / f"{cid}.json").write_text(json.dumps(
            {"family": family, "route": route.name, "options": o, "notes": notes, "phases": phases,
             "model_invariants": bad}) + "\n")
        ids.append(cid)
        s = stats.setdefault(family, {"cases": 0, "rides": 0, "f7": 0, "legs": 0, "error": 0, "model_bad": 0})
        s["cases"] += 1
        s["rides"] += len(res["rides"])
        s["legs"] += len(res["legs"])
        s["f7"] += sum(("f7_end" in l) + ("f7_start" in l) for l in res["legs"])
        s["error"] += res["status"] != "ok"
        s["model_bad"] += bool(bad)
    (out / "manifest.json").write_text(json.dumps({"geom_version": geom, "cases": ids}, indent=1) + "\n")
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
