"""Q1, family 3: F7 runs built by hand at the three underground stations, the mean speed, the
place of F, the chain behind it, the time the phone stays dark and the tick loop all varied.

usage: q1_runs.py <family> <part> <of>
family: airport_west (Tel Aviv to the airport), navon (airport to Navon), both (Navon to the
airport, a run at each end), modiin (airport to Modiin Center, no fix in Paatei Modiin)."""
import itertools
import random
import sys

from kit import G, GEOM, Tally, judge  # first: sets the path

from gen.motion import Path  # noqa: E402


def recording(points):
    ticks = []
    for t, p in points:
        tick = {"t_ms": int(t)}
        if p is not None:
            lat, lon = G.latlon((p[0], p[1]))
            tick["fix"] = {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": int(t), "mock": False}
            if p[2] is not None:
                tick["fix"]["speed_mps"] = float(p[2])
        ticks.append(tick)
    return {"filter_version": 1, "geom_version": GEOM, "wall_ms_at_t0": 1798000000000, "ticks": ticks}


def step_ms(rng, loop):
    r = rng.random()
    if loop == "late":
        return 5000 + (rng.uniform(0, 9000) if r < 0.25 else 0) + rng.uniform(-300, 300)
    if loop == "bunched":
        return rng.uniform(1000, 2000) if r < 0.3 else rng.uniform(8000, 9500) if r < 0.6 else 5000
    return 5000 + rng.uniform(-300, 300)


def journey(rng, path, s_f, v, cruise, chain, dark_factor, loop, hole, dark_before=0.0, v_start=None, skip=None):
    """A train along the path from 0 to F at s_f: at `cruise`, the last 13 fixes at v. Then the
    phone is dark for dark_factor times the length of the profile. chain: how many fixes before F
    lose their speed ("n2"), or keep a fast one behind fixes without ("mix"). hole: a gap of this
    many seconds in the dark ticks. dark_before: the same factor before the first fix, with the
    first 13 fixes at v_start (a run at the start). skip: no fix where it says so."""
    points, t, s = [], 0.0, 0.0
    fixes = []
    slow_from = s_f - 13 * 5 * v
    fast_until = 13 * 5 * (v_start or 0)
    while s < s_f:
        speed = v_start if s < fast_until else v if s >= slow_from else cruise
        fixes.append((t, s, speed))
        dt = step_ms(rng, loop)
        t, s = t + dt, s + speed * dt / 1000
    fixes.append((t, s_f, v))  # F
    lead = []
    if dark_before:
        d0 = dark_before[1]
        length = (d0 / v_start + v_start) * dark_before[0]
        t0 = -length * 1000
        while t0 < -1000:
            lead.append((t0, None))
            t0 += step_ms(rng, loop)
    for k, (tf, sf, speed) in enumerate(fixes):
        line, m = path.pos(sf)
        left = len(fixes) - 1 - k
        if chain == "n2" and left < 2 or chain == "mix" and left in (1, 2) or chain == "n1" and left == 0:
            speed = None
        if skip and skip(line, m) or G.by_id[line].tunnel_interior(m, 150):
            points.append((tf, None))
        else:
            points.append((tf, (line, m + rng.uniform(-1.5, 1.5), speed)))
    dist = path.length - s_f
    profile = dist / v + v
    end, t = t + profile * dark_factor * 1000, t + step_ms(rng, loop)
    while t <= end:
        points.append((t, None))
        t += step_ms(rng, loop) + (hole * 1000 if hole and rng.random() < 0.08 else 0)
    shift = -lead[0][0] if lead else 0
    return recording([(tt + shift, p) for tt, p in lead + points])


FAMILIES = {
    # path, places of F (metres before the end of the path), speeds
    "airport_west": (Path(G, [("ayalon", 3200.0, 5786.0), ("a1", 0.0, 10942.0)]),
                     [390, 400, 420, 450, 479, 500, 700, 1500, 2900, 3350], [8.1, 9.5, 14, 25, 44, 59]),
    "navon": (Path(G, [("a1", 11000.0, 53899.0)]),
              [17250, 17300, 17400, 17500, 17600, 4200, 3150, 2100], [9, 12, 16, 19, 22, 25]),
    "modiin": (Path(G, [("a1", 11000.0, 24391.0), ("modiin", 0.0, 6913.0)]),
               [4300, 3800, 3000, 2200, 2000, 600, 420, 380], [9, 14, 25, 40]),
}


def cases(family, rng):
    if family == "both":
        path = Path(G, [("a1", 53899.0, 10942.0)])
        for back, v, v0, loop, dark, dark0 in itertools.product(
                [480, 600, 1200, 3300], [9, 20, 44], [16, 25, 40], ["even", "late"], [0.6, 1.0, 1.4], [0.7, 1.0, 1.3]):
            first = 17300 + rng.uniform(-80, 80)  # the first fix, between two tunnels
            yield (f"both back={back} v={v} v0={v0} {loop} dark={dark} dark0={dark0}",
                   journey(rng, path.sub(first, path.length), path.length - first - back, v, 30, "", dark, loop, 0,
                           dark_before=(dark0, first), v_start=v0))
        return
    path, backs, speeds = FAMILIES[family]
    paatei = (lambda line, m: line == "modiin" and 1400 <= m <= 2560) if family == "modiin" else None
    for back, v, chain, dark, loop, hole in itertools.product(
            backs, speeds, ["", "n1", "n2", "mix"], [0.35, 0.8, 0.97, 1.0, 1.3], ["even", "late", "bunched"], [0, 45]):
        yield (f"{family} back={back} v={v} chain={chain} dark={dark} {loop} hole={hole}",
               journey(rng, path, path.length - back + rng.uniform(-8, 8), v, 16 if family == "airport_west" else 30, chain, dark, loop,
                       hole, skip=paatei))


if __name__ != "__main__":  # imported to look at single recordings: no slice is run
    sys.argv = ["", "airport_west", "0", "1000000"]
family, part, of = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
rng = random.Random(family)
tally, made = Tally(f"{family} {part}/{of}"), 0
for n, (label, rec) in enumerate(cases(family, rng)):
    if n % of != part:
        continue
    made += 1
    for ride, check, pair, names in judge(rec):
        tally.add(label, ride, check, pair, names)
print("recordings", made)
tally.report()
