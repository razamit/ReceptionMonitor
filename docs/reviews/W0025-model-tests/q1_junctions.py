"""Q1, family 4: trains over every junction of the generator's routes, between the stations on
both sides, with a stop at a signal near the junction, a stand of up to 175 s at a station on
the way, coarse fixes that can change the line a fix is placed on, speeds missing in rows, and a
late or bunched tick loop.

usage: q1_junctions.py <part> <of> [rounds]"""
import math
import random
import sys

from kit import G, GEOM, Tally, judge  # first: sets the path

from gen.scenarios import World  # noqa: E402
from gen.timeline import Timeline  # noqa: E402


def ticks_of(tl, rng, loop, noise_m, drop):
    out, t, row = [], 400, 0
    while t < len(tl.sec) * 1000:
        st, tick = tl.sec[t // 1000], {"t_ms": t}
        if st is not None:
            lat, lon, v = st
            r, a = abs(rng.gauss(0, noise_m)), rng.uniform(0, 2 * math.pi)
            lat += r * math.sin(a) / 111320
            lon += r * math.cos(a) / (111320 * math.cos(math.radians(lat)))
            fx = {"lat": lat, "lon": lon, "acc_m": round(max(4.0, 2 * noise_m), 1), "fix_t_ms": t - int(rng.uniform(0, 1500)),
                  "mock": False}
            if row == 0 and rng.random() < drop:
                row = rng.randint(1, 8)
            if row == 0:
                fx["speed_mps"] = round(max(0.0, v + rng.gauss(0, 0.4)), 2)
            row = max(0, row - 1)
            tick["fix"] = fx
        out.append(tick)
        r, dt = rng.random(), 5000 + rng.uniform(-300, 300)
        if loop == "late":
            dt += rng.uniform(0, 9000) if r < 0.25 else rng.uniform(11000, 40000) if r < 0.02 else 0
        elif loop == "bunched":
            dt = rng.uniform(1000, 2000) if r < 0.3 else rng.uniform(8000, 9500) if r < 0.6 else dt
        t += int(dt)
    return out


def in_a_zone(line, m, margin):
    return any(on["line"] == line and on["zone_m"][0] - margin <= m <= on["zone_m"][1] + margin
               for st in G.stations for on in st.on)


def journeys(world):
    for path in world.routes:
        offset = 0.0
        for piece in path.pieces[:-1]:
            offset += abs(piece[2] - piece[1])
            before = [d for d, _ in path.stops if d < offset - 400]
            after = [d for d, _ in path.stops if d > offset + 400]
            if before and after:
                for i, j in ((-1, 0), (-2, 1), (-3, 2)):
                    if len(before) >= -i and len(after) > j and after[j] - before[i] >= 6000:
                        yield path.sub(before[i], after[j]), offset - before[i]
                        break


part, of = int(sys.argv[1]), int(sys.argv[2])
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 2
world, tally, made = World(G, GEOM), Tally(f"junctions {part}/{of}"), 0
ways = list(journeys(world))
print(len(ways), "stretches over a junction")
for n, (way, at) in enumerate(ways):
    for back in (False, True):
        for k in range(rounds):
            made += 1
            if made % of != part:
                continue
            rng = random.Random(f"{n}{back}{k}")
            ride = way.reversed() if back else way
            where = (ride.length - at if back else at) + rng.uniform(-1500, 1500)
            where = min(max(where, 700), ride.length - 700)
            line, m = ride.pos(where)
            stops = [(d, rng.choice([40, 120, 170, 175])) for d, _ in ride.stops if 50 < d < ride.length - 50]
            if not in_a_zone(line, m, 80) and not ride.tunnel_at(where, 300):
                stops.append((where, rng.choice([90, 300, 440, 465])))
            tl = Timeline(G, rng)
            tl.dwell(*ride.pos(0.0), rng.uniform(5, 15), rng.randint(40, 200), label="platform")
            tl.train(ride, stops, rng.uniform(18, 44), rng.uniform(2, 6), rng.uniform(-10, 10))
            tl.dwell(*ride.pos(ride.length), rng.uniform(5, 15), 60, label="platform")
            rec = {"filter_version": 1, "geom_version": GEOM, "wall_ms_at_t0": 1798000000000,
                   "ticks": ticks_of(tl, rng, rng.choice(["even", "late", "bunched"]), rng.choice([2, 8, 14]),
                                     rng.choice([0, 0.05, 0.3]))}
            for r, check, pair, names in judge(rec):
                tally.add(f"{n} back={back} k={k}", r, check, pair, names)
tally.report()
