import json, random, sys, time, psycopg
from geo import Geo, DSN
from mymodel import Model
from dbrun import run
V = "2026-12-20.3"
seed = int(sys.argv[1]); count = int(sys.argv[2]); budget = float(sys.argv[3]) if len(sys.argv) > 3 else 55
conn = psycopg.connect(DSN, autocommit=True)
geo = Geo(V, conn); model = Model(geo)
rnd = random.Random(seed)
ZE = sorted({z for (_, l, z0, z1) in geo.zones if l == "coast" for z in (z0, z1) if 70000 < z < 96000})

def make():
    ride = []; t = 0
    d = rnd.choice([1, 1, -1])
    m = rnd.uniform(72000, 90000) if rnd.random() < 0.6 else rnd.choice(ZE) + rnd.choice([-400, -100, -20, 20, 100, 400])
    def add(src, v, dt, mm=None, extra=None):
        nonlocal t
        pos = m if mm is None else mm
        s = {"t": t, "src": src, "v": v if src == "gps" else None, "lines": ["coast"], "ms": [pos]}
        if extra: s["lines"].append(extra[0]); s["ms"].append(extra[1])
        ride.append(s); t += dt
    nseg = rnd.randint(1, 6)
    if rnd.random() < 0.15:
        for _ in range(rnd.randint(1, 3)):
            add("interpolated", None, rnd.choice([1, 5, 5, 16])); m += d * rnd.choice([0, 5, 40, 45, 150])
    for _ in range(nseg):
        kind = rnd.choice(["train", "train", "fast", "stand", "stand", "gap", "interp", "edge", "nospeed"])
        dt = rnd.choice([1, 2, 5, 5, 5, 5, 15, 16])
        if kind == "fast":
            for _ in range(rnd.randint(1, 6)):
                add("gps", rnd.choice([8, 9, 30]), rnd.choice([5, 5, 15, 16]) if rnd.random() < 0.2 else 5); m += d * rnd.choice([10, 27, 40, 150]) * 1.0
        elif kind == "train":
            pace = rnd.choice([0.5, 2, 5, 7, 7.9, 8, 8.2, 9, 15, 30]); v = rnd.choice([None, 0, 5, 7.9, 8, 9, 30])
            for _ in range(rnd.randint(1, 8)):
                add("gps", v if rnd.random() < 0.8 else rnd.choice([None, 0, 7.9, 8, 30]), dt); m += d * pace * dt
        elif kind == "nospeed":
            pace = rnd.choice([0, 5, 7, 7.5, 8, 9, 30])
            for _ in range(rnd.randint(1, 10)):
                add("gps", None, dt); m += d * pace * dt
        elif kind == "stand":
            v = rnd.choice([0, 0, None, 8, 9]); jit = rnd.choice([0, 0, 1, 4])
            n = rnd.randint(1, 40) if rnd.random() < 0.7 else rnd.randint(30, 110)
            m0 = m
            for _ in range(n):
                add("gps", v, dt, m0 + rnd.uniform(-jit, jit))
        elif kind == "gap":
            D = rnd.choice([15, 16, 30, 100]); add("gps", rnd.choice([None, 0, 9, 30]), D)
            m += d * rnd.choice([0, 3, 7.4, 7.9, 8, 8.5, 30]) * (D - rnd.choice([0, 1]))
        elif kind == "interp":
            D = rnd.choice([2, 3, 6, 10, 20, 40]); L = rnd.choice([0, 5, 7.5, 8, 9, 30]) * D
            add("gps", rnd.choice([None, 0, 9, 30]), 0)
            t0 = t; m0 = m; k = rnd.randint(1, min(4, D - 1)); offs = sorted(rnd.sample(range(1, D), k))
            mode = rnd.choice(["even", "even", "off", "limit"])
            for u in offs:
                pos = m0 + d * L * u / D
                if mode == "off": pos += rnd.choice([-1, 1]) * rnd.choice([5, 20, 60])
                if mode == "limit": pos += rnd.choice([-1, 1]) * (L / (D - 1) + 6 + rnd.choice([-0.01, 0.01]))
                ride.append({"t": t0 + u, "src": "interpolated", "v": None, "lines": ["coast"], "ms": [pos]})
            t = t0 + D; m = m0 + d * L
        elif kind == "edge":
            z = rnd.choice(ZE); m = z + rnd.choice([-3.1, -2.9, -0.1, 0, 0.1, 2.9, 3, 3.1])
            for _ in range(rnd.randint(1, 45)):
                add("gps", rnd.choice([0, None]), dt)
    add("gps", rnd.choice([None, 0, 9, 30]), 0)
    if rnd.random() < 0.15:
        for _ in range(rnd.randint(1, 3)):
            t += rnd.choice([1, 5, 16]); m += d * rnd.choice([0, 5, 40, 150])
            ride.append({"t": t, "src": "interpolated", "v": None, "lines": ["coast"], "ms": [m]})
    if rnd.random() < 0.08:
        s = rnd.choice(ride); s["lines"].append("emek"); s["ms"].append(rnd.choice([5000.0, 5001.0]))
    if rnd.random() < 0.03:
        ride = [s for s in ride if s["src"] != "gps"] or ride
    # offsets must rise
    out = []; last = -1
    for s in ride:
        if s["t"] <= last: s["t"] = last + 1
        last = s["t"]; out.append(s)
    for s in out:
        s["ms"] = [min(max(x, 0.0), geo.length[l]) for l, x in zip(s["lines"], s["ms"])]
    return out

t0 = time.time(); diffs = 0; tally = {}; done = 0
for i in range(count):
    if time.time() - t0 > budget: break
    ride = make()
    mine = model.check(ride); db = run(conn, V, ride)
    done += 1
    key = "".join(mine[0]) + ("G" if mine[1] is None or mine[1] > 600 else "")
    tally[key] = tally.get(key, 0) + 1
    if mine[0] != db[0] or mine[1] != db[1]:
        diffs += 1
        if diffs <= 5:
            print("DIFF seed", seed, "ride", i, "mine", mine, "db", db, "samples", len(ride))
            json.dump(ride, open(f"/tmp/rv-legs-diff_{seed}_{i}.json", "w"))
print("seed", seed, "rides", done, "differences", diffs, "seconds", round(time.time() - t0, 1), "refused by", dict(sorted(tally.items())))
