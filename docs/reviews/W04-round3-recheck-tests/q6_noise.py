"""Question 6: can a stay beside open track, longer than the 480 s of decision 30, be
published when the fixes carry GPS error as phones have it?

  flock /tmp/rm-heavy.lock <python> q6_noise.py <part> [processes] [traces per row]

Parts (each about a minute or less with 4 processes; the kit is q6_kit.py):
  steps    no model: how often a 5 s step of the error alone is 40 m or more along the track
           (what F5 step 3 takes as a train step), the longest chain of such steps, and what
           that gives for a whole stay
  ou_real  random walk with pull back, sigma 5 to 30 m, tau 0 to 120 s, the vehicle brakes
           and pulls away as a vehicle does
  ou_best  the same with the built best case way in and out
  other    heavy tail, sigma past the brief's range, the speed field derived from the
           positions or missing
  mp1 mp2  two places `far` metres apart, changed with probability q at every tick
  mp_real  two places, changed at every tick, the vehicle brakes and pulls away
  limit    stays just under and over the limit with an error that the track stop accepts:
           is a stay counted as shorter than it was

Every row: homes 30 to 90 m from the track on either side, 12 sites on 3 lines, both
directions, v 15 to 30 m/s. A row prints
  n      traces
  whole  traces with the whole stay in a ride (all but at most 10 s of it, gps samples)
  any    traces with any tick of the stay in a ride
  max    the most seconds of one stay published (gps samples), and its longest span
  over   traces where more than 480 s of the stay came out
  cut / stop  traces with an F5 cut / with a track stop taken
  off    traces where two fixes in a row off the corridor ended the run (F3)
  big    share of the stay's steps of 40 m or more along the track; chain: longest chain
"""
from __future__ import annotations

import json
import math
import multiprocessing
import random
import sys

import q6_kit as kit
import rc

STAYS = (485, 600, 900, 1800)


def rows(part):
    out = []
    if part in ("ou_real", "ou_best"):
        arr = part[3:]
        for sigma in (5, 10, 20, 30):
            for tau in (0, 20, 120):
                out.append(dict(kind="ou", sigma=sigma, tau=tau, arrival=arr))
    elif part == "other":
        for sigma in (10, 20, 30):
            out.append(dict(kind="tail", sigma=sigma, tau=20, arrival="best"))
        for sigma in (45, 60):
            out.append(dict(kind="ou", sigma=sigma, tau=0, arrival="best"))
        for sigma, tau in ((10, 0), (30, 0), (30, 20)):
            out.append(dict(kind="ou", sigma=sigma, tau=tau, arrival="best", speed_field="derived"))
        out.append(dict(kind="ou", sigma=30, tau=0, arrival="best", speed_field="none"))
        out.append(dict(kind="tail", sigma=30, tau=0, arrival="best", speed_field="derived"))
    elif part in ("mp1", "mp2"):
        for far in ((45, 60, 80) if part == "mp1" else (150, 370)):
            for q in (1.0, 0.98, 0.9, 0.5):
                for sigma in (3, 10):
                    out.append(dict(kind="mp", sigma=sigma, tau=20, q=q, far=far, arrival="best", stays=(600, 900)))
    elif part == "mp_real":
        for far in (80, 150, 370):
            for field in ("doppler", "derived"):
                # 605 and 905 s: an odd number of fixes, so the stay ends at the far place as often as at the home
                out.append(dict(kind="mp", sigma=3, tau=20, q=1.0, far=far, arrival="real", speed_field=field,
                                stays=(600, 605, 900, 905)))
    elif part == "limit":
        for stay in (300, 450, 470, 475, 480, 485, 500, 520):
            out.append(dict(kind="ou", sigma=4, claim=20, tau=120, arrival="best", stays=(stay,), lateral=(30, 34)))
        for stay in (470, 480, 490, 500, 520):
            out.append(dict(kind="ou", sigma=30, tau=0, arrival="best", stays=(stay,), speed_field="derived",
                            lateral=(30, 34)))
        for stay in (300, 450):
            for sigma in (5, 10, 20, 30):
                out.append(dict(kind="ou", sigma=sigma, tau=120, arrival="real", stays=(stay,)))
    return out


def one(job):
    ri, row, seed = job
    rng = random.Random(seed)
    site = SITES[rng.randrange(len(SITES))]
    lo, hi = row.get("lateral", (30, 90))
    lateral = rng.uniform(lo, hi) * rng.choice((-1, 1))
    stay = rng.choice(row.get("stays", STAYS))
    noise = kit.Noise(rng, row["kind"], row["sigma"], row.get("tau", 0), row.get("q", 0.0),
                      row.get("far", 0.0) * rng.choice((-1, 1)), row.get("claim"))
    rec, labels, along = kit.stay_trace(rng, site, lateral, stay, rng.uniform(15, 30), noise,
                                        row.get("speed_field", "doppler"), rng.choice((-1, 1)), row["arrival"])
    hits = set()
    res = rc.filter_recording(rec, rc.RAW, rc.PARAMS, hits)
    assert res["status"] == "ok", res
    gps, every, span = kit.measure(rec, labels, res)
    ks = sorted(along)
    big = [abs(along[b] - along[a]) >= 40.0 for a, b in zip(ks, ks[1:])]
    chain = best = 0
    for b in big:
        chain = chain + 1 if b else 0
        best = max(best, chain)
    return ri, stay, gps, every, span, "F5-cut" in hits, "F5-track-stop" in hits, sum(big) / len(big), best, seed, \
        "F3-off" in hits


def steps():
    """The error alone, 2,000,000 steps per row, one long series."""
    print("sigma tau | share of steps >= 40 m: by formula, counted | after a big step | longest chain |"
          " a stay of 485 s (96 steps) by p1 * p2^95")
    for sigma in (5, 10, 20, 30, 45, 60):
        for tau in (0, 20, 120):
            rng = random.Random(1000 * sigma + tau)
            r = math.exp(-5 / tau) if tau else 0.0
            k = math.sqrt(1 - r * r) * sigma
            x = rng.gauss(0, sigma)
            n = 2_000_000
            big = pairs = chain = best = 0
            was = False
            for _ in range(n):
                nx = r * x + k * rng.gauss(0, 1)
                b = abs(nx - x) >= 40.0
                x = nx
                big += b
                pairs += b and was
                chain = chain + 1 if b else 0
                best = max(best, chain)
                was = b
            sd = sigma * math.sqrt(2 * (1 - r))
            formula = math.erfc(40.0 / sd / math.sqrt(2))
            p1 = big / n
            p2 = pairs / big if big else 0.0
            whole = p1 * p2 ** 95 if p2 else 0.0
            print(f"{sigma:5d} {tau:3d} | {formula:.2e}  {p1:.2e} | {p2:.3f} | {best:3d} | {whole:.1e}")


def main(argv):
    part = argv[0]
    if part == "steps":
        return steps()
    procs = int(argv[1]) if len(argv) > 1 else 4
    per = int(argv[2]) if len(argv) > 2 else 150
    table = rows(part)
    jobs = [(ri, row, 100000 * (ri + 1) + i) for ri, row in enumerate(table) for i in range(per)]
    with multiprocessing.Pool(procs) as pool:
        res = pool.map(one, jobs, chunksize=20)
    print(f"part {part}: {len(jobs)} traces, geometry {rc.GEOM}, {len(SITES)} sites")
    for ri, row in enumerate(table):
        rs = [r for r in res if r[0] == ri]
        whole = [r for r in rs if r[2] >= r[1] - 10]
        over = [r for r in rs if r[2] > 480]
        top = max(rs, key=lambda r: r[2])
        print(json.dumps(row), f"\n    n {len(rs)}  whole {len(whole)}  any {sum(1 for r in rs if r[3])}  "
              f"max {top[2]} s (span {top[4]} s, stay {top[1]} s, seed {top[9]})  over {len(over)}  "
              f"cut {sum(r[5] for r in rs)}  stop {sum(r[6] for r in rs)}  off {sum(r[10] for r in rs)}  "
              f"big {sum(r[7] for r in rs) / len(rs):.3f}  chain {max(r[8] for r in rs)}")


SITES = kit.sites()

if __name__ == "__main__":
    main(sys.argv[1:])
