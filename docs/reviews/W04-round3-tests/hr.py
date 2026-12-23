"""Honest ride kit for the W04 round 3 review, part S2a (docs/reviews/W04-round3-review.md).

Builds on rt.py. An honest ride is a rider who stays on the train from station A to station
B. The kit builds the recording second by second with the true position of every second
(also where the phone has no fix), runs the filter and says what became of the ride:

  whole      one ride from A to B
  split      two or more rides, the first from A and the last to B
  shortened  at least one ride, but it does not start at A or does not end at B
  lost       no ride

and which share of the train's ticks outside the zones of A and B was published (F6 never
publishes a tick inside the first or the last station zone, so that share is 1.0 for a clean
ride).

GPS error is drawn per tick. `rho` makes it wander (AR(1), 0 is white noise): a phone at rest
drifts slowly, it does not jump around its place.
"""
from __future__ import annotations

import math
import multiprocessing

import rt
from rt import BUNDLE, PARAMS, Path, Trace, kinematics  # noqa: F401

CLEAN = {"lat": 0.0, "along": 0.0, "speed": 0.0, "drop": 0.0, "rho": 0.0}
ACTIVE = {"params": PARAMS}  # what run() filters with; h2 swaps the rule under test in here


def cond(**kw):
    c = dict(CLEAN)
    c.update(kw)
    return c


def station_of(pos):
    """Id of the (merged) station whose zone holds the true position, or None."""
    for st in BUNDLE.stations:
        for on in st.on:
            if on["line"] == pos[0] and on["zone_m"][0] <= pos[1] <= on["zone_m"][1]:
                return st.id
    return None


class HTrace(Trace):
    """Trace with the true position of every second and a GPS condition per second."""

    def __init__(self, seed=0, phase=2, gps=None):
        super().__init__(seed=seed, phase=phase)
        self.truth, self.conds = [], []
        self.gps = gps or CLEAN

    def add(self, state, label, seconds=1, truth=None):
        if truth is None and state is not None and state[0] != "@":
            truth = (state[0], state[1])
        for _ in range(int(seconds)):
            self.sec.append(state)
            self.labels.append(label)
            self.truth.append(truth)
            self.conds.append(self.gps)

    def ride(self, path, prof, lateral=4.0, acc=8.0, label="train", dark=(), no_speed=(),
             portal=150.0, reacquire=0, gps_at=()):
        """Follow a profile. No fix in a tunnel (from `portal` metres inside each portal) and
        for `reacquire` seconds after it. dark, no_speed: (s_from, s_to) stretches.
        gps_at: (s_from, s_to, condition) overrides the GPS condition on a stretch."""
        base, wait = self.gps, 0
        for s, v in prof:
            line, m = path.pos(s)
            self.gps = next((c for a, b, c in gps_at if a <= s <= b), base)
            if path.in_tunnel(s, portal):
                wait = reacquire
                hidden = True
            else:
                hidden = wait > 0
                wait -= 1
            hidden = hidden or any(a <= s <= b for a, b in dark)
            if any(a <= s <= b for a, b in no_speed):
                v = -1
            self.add(None if hidden else (line, m, lateral, v, acc), label, truth=(line, m))
        self.gps = base

    def recording(self, tick_ms=5000):
        ticks, labels, truth = [], [], []
        e_lat = e_along = 0.0
        for k in range(len(self.sec) // 5):
            i = 5 * k + self.phase
            st, c = self.sec[i], self.conds[i]
            labels.append(self.labels[i])
            truth.append(self.truth[i])
            t = {"t_ms": k * tick_ms}
            keep = math.sqrt(1.0 - c["rho"] ** 2)
            e_lat = c["rho"] * e_lat + keep * self.rng.gauss(0, c["lat"]) if c["lat"] else 0.0
            e_along = c["rho"] * e_along + keep * self.rng.gauss(0, c["along"]) if c["along"] else 0.0
            lost = bool(c["drop"]) and self.rng.random() < c["drop"]
            if st is not None and not lost:
                line, m, lateral, speed, acc = st
                if line == "@":
                    lat, lon = m, lateral
                else:
                    lat, lon = rt.offset_point(line, m + e_along, lateral + e_lat)
                if c["speed"] and speed >= 0:
                    speed = max(0.0, speed + self.rng.gauss(0, c["speed"]))
                t["fix"] = {"lat": lat, "lon": lon, "acc_m": acc, "fix_t_ms": k * tick_ms - 400,
                            "speed_mps": round(speed, 2), "mock": False}
            ticks.append(t)
        rec = {"filter_version": PARAMS["filter"]["filter_version"], "geom_version": rt.GEOM,
               "wall_ms_at_t0": rt.T0_WALL_MS, "ticks": ticks}
        return rec, labels, truth


def platform(pos, acc=8.0, lateral=6.0):
    """The state of a rider standing on the platform: no fix when it is inside a tunnel."""
    if rt.RAW.by_id[pos[0]].tunnel_interior(pos[1], 150.0):
        return None
    return (pos[0], pos[1], lateral, 0.0, acc)


def journey(path, prof, seed=0, phase=2, gps=None, wait=60, edit=None, **ride_kw):
    """A rider waits on the platform, rides the whole profile and stands on the platform.
    edit(trace, first second of the ride) may change single seconds before sampling."""
    tr = HTrace(seed=seed, phase=phase, gps=gps)
    a, b = path.pos(0.0), path.pos(path.length)
    tr.add(platform(a, ride_kw.get("acc", 8.0)), "platform0", wait, truth=a)
    tr.ride(path, prof, **ride_kw)
    tr.add(platform(b, ride_kw.get("acc", 8.0)), "platform9", wait, truth=b)
    if edit:
        edit(tr, wait)
    return tr.recording()


def line_ride(pieces, holds=(), limits=(), dwell=60, dwells=None, only=None, cruise=36.0,
              accel=0.6, brake=0.5, burst=None, dark=(), no_speed=(), **kw):
    """One honest ride over the path `pieces`, stopping `dwell` seconds at every station on
    the way (dwells: other seconds per station id; only: stop at these ids alone).
    holds: (line, m, seconds) stops on the way. limits: (line, m_from, m_to, v_max).
    burst: (hold number or station id, seconds into that stop, seconds, what) changes the fixes of a stop:
    what is "none" (no fix), a number (that many metres beside the track) or "acc" (a stated
    accuracy of 60 m, which F1 rejects). dark, no_speed: (line, m_from, m_to) stretches with
    no fix, or with fixes that carry no speed. Returns judge()."""
    path = Path(pieces)
    st = path.station_stops()
    a_id = station_of(path.pos(0.0)) or st[0][1]  # station_of also knows carried zones
    b_id = station_of(path.pos(path.length)) or st[-1][1]
    stops = [(s, (dwells or {}).get(sid, dwell)) for s, sid in st
             if sid not in (a_id, b_id) and (only is None or sid in only)]
    hold_s = [path.s_of(line, m) for line, m, _ in holds]
    stops += [(s, t) for s, (_, _, t) in zip(hold_s, holds)]
    lim = []
    for line, m1, m2, v in limits:
        s1, s2 = path.s_of(line, m1), path.s_of(line, m2)
        lim.append((min(s1, s2), max(s1, s2), v))
    prof = kinematics(path.length, cruise, stops=stops, limits=lim, accel=accel, brake=brake)

    def edit(tr, t0):
        k, after, seconds, what = burst
        at = hold_s[k] if isinstance(k, int) else next(s for s, sid in st if sid == k)
        first = next(i for i, (s, v) in enumerate(prof) if s == at and v == 0.0) + t0 + after
        for i in range(first, first + seconds):
            line, m, lateral, speed, acc = tr.sec[i]
            tr.sec[i] = None if what == "none" else (line, m, lateral, speed, 60.0) if what == "acc" \
                else (line, m, float(what), speed, acc)

    def spans(items):
        return tuple(tuple(sorted((path.s_of(line, m1), path.s_of(line, m2)))) for line, m1, m2 in items)

    rec, labels, truth = journey(path, prof, edit=edit if burst else None, dark=spans(dark),
                                 no_speed=spans(no_speed), **kw)
    return judge(run(rec), labels, truth, a_id, b_id)


def run(rec):
    return rt.run_filter(rec, ACTIVE["params"])


def judge(result, labels, truth, a_id, b_id):
    """(kind, rides, share of the expected train ticks published, off-train samples,
    train samples published, expected train ticks, the rides' station pairs)."""
    expected = sum(1 for lab, pos in zip(labels, truth)
                   if lab == "train" and pos is not None and station_of(pos) not in (a_id, b_id))
    got, off = counts(result, labels)
    pr = rt.pairs(result)
    if not pr:
        kind = "lost"
    elif pr[0][0] == a_id and pr[-1][1] == b_id:
        kind = "whole" if len(pr) == 1 else "split"
    else:
        kind = "shortened"
    return kind, len(pr), min(1.0, got / expected) if expected else 0.0, off, got, expected, tuple(pr)


def counts(result, labels):
    got = off = 0
    for r in result["rides"]:
        for s in r["samples"]:
            if labels[s["tick"]] == "train":
                got += 1
            else:
                off += 1
    return got, off


KINDS = ("whole", "split", "merged", "shortened", "lost")


def tally(rows):
    """One line for a list of judge() results. `merged` is counted for two-train trips only:
    one ride over the change of train."""
    n = len(rows)
    kinds = {k: sum(1 for r in rows if r[0] == k) for k in KINDS}
    share = sum(r[2] for r in rows) / n if n else 0.0
    off = max((r[3] for r in rows), default=0)
    return (f"whole {kinds['whole']:>3}  split {kinds['split']:>3}  shortened {kinds['shortened']:>3}  "
            f"lost {kinds['lost']:>3}" + (f"  merged {kinds['merged']:>3}" if kinds["merged"] else "")
            + f"  of {n:>3}; published {100 * share:5.1f} % (least {100 * min((r[2] for r in rows), default=0):.0f} %)"
            + (f"; off-train samples, most {off}" if off else ""))


def pool_map(fn, items, procs=4):
    """Run fn over items in `procs` processes, order kept. The rule under test travels with
    the fork, so set ACTIVE before calling."""
    if len(items) < 8:
        return [fn(x) for x in items]
    with multiprocessing.get_context("fork").Pool(procs) as pool:
        return pool.map(fn, items, chunksize=max(1, len(items) // (procs * 8)))
