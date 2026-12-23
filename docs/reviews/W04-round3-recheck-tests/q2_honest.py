"""Question 2: does rule A cut honest rides that the rule before it kept?

A train on one line from a station 6 km or more before S to one 6 km or more after it, that
stands at the platform of S. Every station that has such neighbours, both directions, two
tick phases. Rows: the stand in seconds and what the phone does around it. Each trace runs
twice: the model, and the model with F5 rule 2 as it was before the fix round (old_stop, the
code of commit 97a1f78). Printed per row: whole rides under each, and the traces whose rides
differ.

  plain      every fix with its speed
  crawl_in   the train does 6 m/s from 250 m before the platform (inside the zone)
  crawl_out  the same for 250 m after it
  rej_in     the fixes of the last 400 m before the platform have an accuracy of 60 m (F1 rejects)
  nospeed_in the fixes of the last 400 m carry no speed (the round's own 20 rides are of this kind)

Usage: q2_honest.py [procs]
"""
import multiprocessing
import sys

import rc
from rc import P, RAW, beside
from privacy_ref import legs
from privacy_ref.legs import station_at
from privacy_ref.synth import Ticks
from q1_random import LINE_ZONES

NEW_STOP = legs._station_stop


def old_stop(run, g, h, infos, bundle, p):
    ta, tb = infos[g.fixes[-1]].t_ms, infos[h.fixes[0]].t_ms
    if tb - ta > p["f5_station_stop_split_s"] * 1000:
        stop = [k for k in run.fixes if g.fixes[-1] <= k <= h.fixes[0]]
        st = {station_at(bundle, infos[k].pos) for k in stop}
        if len(st) == 1 and None not in st:
            return min(range(g.fixes[-1], h.fixes[0] + 1), key=lambda k: (abs(2 * infos[k].t_ms - (ta + tb)), k))
    return None


def sim(m_from, m_to, stop_m, stand, limit):
    """[(m, v)] per second; limit(m) is the speed limit there."""
    d = 1 if m_to >= m_from else -1
    out, m, v = [], m_from, 0.0
    for goal, wait in ((stop_m, stand), (m_to, 0)):
        while abs(goal - m) > 0.05:
            left = abs(goal - m)
            ahead = min(limit(m + d * x) ** 2 + 2 * 0.5 * x for x in (0, 25, 50, 100, 200, 400, 800) if x <= left)
            v = max(min(v + 0.6, limit(m), (2 * 0.5 * left) ** 0.5, ahead ** 0.5), 0.5)
            m += d * min(v, left)
            out.append((m, v if abs(goal - m) > 0.05 else 0.0))
        out += [(m, 0.0)] * wait
        v = 0.0
    return out


def trace(job):
    line, d, a, s, b, stand, kind, phase = job
    lim = lambda m: 33.0  # noqa: E731
    if kind == "crawl_in":
        lim = lambda m: 6.0 if 0 <= (s - m) * d <= 250 else 33.0  # noqa: E731
    if kind == "crawl_out":
        lim = lambda m: 6.0 if 0 <= (m - s) * d <= 250 else 33.0  # noqa: E731
    tk = Ticks(RAW)
    prof = [(a, 0.0)] * 60 + sim(a, b, s, stand, lim) + [(b, 0.0)] * 60
    for i in range(phase, len(prof), 5):
        m, v = prof[i]
        near = 0 < (s - m) * d <= 400
        lat, lon = beside(RAW, line, m, 5.0)
        tk.fix(lat, lon, acc=60.0 if kind == "rej_in" and near else 8.0,
               speed=-1 if kind == "nospeed_in" and near else round(v, 2))
    rec = tk.recording(rc.GEOM)
    out = []
    for fn in (NEW_STOP, old_stop):
        legs._station_stop = fn
        out.append(rc.pairs(rc.run(rec)))
    legs._station_stop = NEW_STOP
    return job, out[0], out[1]


def main():
    procs = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    places = []
    for line, zs in sorted(LINE_ZONES.items()):
        for lo, hi, m, sid in zs:
            before = [z for z in zs if z[2] <= m - 6000]
            after = [z for z in zs if z[2] >= m + 6000]
            if before and after:
                places.append((line, 1, before[-1], m, after[0], sid))
                places.append((line, -1, after[0], m, before[-1], sid))
    rows = [(st, k) for k in ("plain", "crawl_in", "crawl_out") for st in (60, 90, 120, 150, 240)]
    rows += [(st, k) for k in ("rej_in", "nospeed_in") for st in (90, 120, 150, 240)]
    jobs = [(line, d, a[2], m, b[2], st, k, ph) for st, k in rows for line, d, a, m, b, sid in places for ph in (0, 3)]
    with multiprocessing.get_context("fork").Pool(procs) as pool:
        res = pool.map(trace, jobs, chunksize=20)
    print(f"{len(places) // 2} stations, {len(places)} station and direction pairs, {len(jobs)} traces")
    name = {(line, m): sid for line, d, a, m, b, sid in places}
    for st, k in rows:
        mine = [r for r in res if r[0][5] == st and r[0][6] == k]
        whole_new = sum(len(r[1]) == 1 for r in mine)
        whole_old = sum(len(r[2]) == 1 for r in mine)
        diff = [r for r in mine if r[1] != r[2]]
        print(f"{k:10} stand {st:3} s: one ride under the model {whole_new:3}, under the old rule {whole_old:3}, "
              f"of {len(mine)}; rides differ in {len(diff)}")
        seen = set()
        for job, new, old in diff:
            key = (name[(job[0], job[3])], job[1], str(new), str(old))
            if key[0] not in seen and len(seen) < 3:
                seen.add(key[0])
                print(f"      {key[0]} d {job[1]} phase {job[7]}: model {new}, old rule {old}")
        if k == "plain" and st <= 120:
            for job, new, old in mine:
                if len(new) != 1:
                    print(f"      not whole: {name[(job[0], job[3])]} d {job[1]} phase {job[7]}: {new}")


if __name__ == "__main__":
    main()
