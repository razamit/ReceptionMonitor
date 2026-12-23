"""Question 6, kit: a stay at a home beside open track, with GPS error, between two fast
stretches in one direction. Used by q6_noise.py (privacy) and q6_rule.py (closing rule).

The trace (5 s ticks): a vehicle starts in the zone of a station before the home, runs at v
along the track (3 m to the side, error sigma 3 m), stops at the home, stands there, and
runs on in the same direction to a later station. Each half alone holds two stations more
than 5.3 km apart, so with the stay cut out both halves can still be rides and a part of the
stay that comes out with either half is seen.

The way in and out, `arrival`:
  real   the vehicle brakes at 2.5 m/s2 and pulls away at 2 m/s2, the ticks fall where they
         fall, and it leaves the track for the home over the last 100 m.
  best   the best case for a leak, built: the last fast fix lies 60 m before the home (and
         before the far place of `mp`), the first fast fix 60 m after, nothing slow between.

The error of a fix is drawn in the track's frame (along, across), in metres:
  ou     a random walk with a pull back to the true place: x' = r x + sqrt(1 - r^2) sigma e,
         r = exp(-5 s / tau). tau 0 is white noise (every fix on its own).
  tail   ou, and one fix in ten gets a further error of 3 sigma (its accuracy says so).
  mp     two places: the true one and one `far` metres along the track; at every tick the
         phone changes place with probability q (q 1: at every tick); ou with sigma on top.
The reported accuracy is sigma times a log-normal factor (sd 0.2), so F1 rejects the fixes
that claim more than 50 m. The speed field at rest: "doppler" (|N(0, 0.3)| m/s), "derived"
(the distance from the fix before, over 5 s) or "none" (no speed).
"""
from __future__ import annotations

import math
import random

import rc
from rc import P, beside
from privacy_ref.synth import Ticks

RAW = rc.RAW
TICK = 5


def sites(min_gap=2400.0, reach=600.0):
    """Places for the home: the middle of a stretch of open track between two neighbouring
    stations of one line, with a further station on each side, no tunnel and no other line
    near. Returns [(line, m_home, m_start, m_end, names)], m rising from start to end."""
    out = []
    by_line = {}
    for sid, line, lo, hi, m in rc.ZONES:
        by_line.setdefault(line, []).append((lo, hi, m, sid))
    for line, zs in sorted(by_line.items()):
        zs.sort()
        ln = RAW.by_id[line]
        length = ln.verts[-1][2]
        for i in range(1, len(zs) - 2):
            a1, b0 = zs[i], zs[i + 1]
            a0 = next((z for z in reversed(zs[:i]) if a1[0] - z[1] >= 5300), None)
            b1 = next((z for z in zs[i + 2:] if z[0] - b0[1] >= 5300), None)
            if b0[0] - a1[1] < min_gap or a0 is None or b1 is None:
                continue
            home = (a1[1] + b0[0]) / 2
            start, end = a0[2], min(b1[1] + 400.0, length - 50.0)
            if end < b1[2] + 100:
                continue
            if any(ln.tunnel_interior(m, P["f2_tunnel_portal_m"]) for m in _grid(start, end, 100.0)):
                continue
            ok = True
            for m in _grid(home - reach, home + reach, 100.0):
                for lat_m in (-150.0, -90.0, -30.0, 30.0, 90.0, 150.0):
                    d, got, _ = RAW.nearest(*beside(RAW, line, m, lat_m))
                    if got != line or abs(d - abs(lat_m)) > 3.0:
                        ok = False
            if ok:
                out.append((line, home, start, end, (a0[3], a1[3], b0[3], b1[3])))
    return out


def _grid(lo, hi, step):
    m = lo
    while m <= hi:
        yield m
        m += step


class Noise:
    def __init__(self, rng, kind, sigma, tau=0.0, q=0.0, far=0.0, claim=None):
        """claim: the sigma that the reported accuracy follows, when not the true one."""
        self.rng, self.kind, self.sigma, self.q, self.far = rng, kind, sigma, q, far
        self.claim = sigma if claim is None else claim
        self.r = math.exp(-TICK / tau) if tau > 0 else 0.0
        self.x = rng.gauss(0, sigma)
        self.y = rng.gauss(0, sigma)
        self.place = 0

    def next(self):
        """(error along, error across, reported accuracy) of the next fix."""
        rng, s, r = self.rng, self.sigma, self.r
        k = math.sqrt(1 - r * r) * s
        self.x = r * self.x + k * rng.gauss(0, 1)
        self.y = r * self.y + k * rng.gauss(0, 1)
        x, y, claim = self.x, self.y, self.claim
        if self.kind == "tail" and rng.random() < 0.1:
            x += rng.gauss(0, 3 * s)
            y += rng.gauss(0, 3 * s)
            claim = 3 * self.claim
        if self.kind == "mp":
            if rng.random() < self.q:
                self.place = 1 - self.place
            x += self.far * self.place
        acc = round(max(1.0, claim * rng.lognormvariate(0, 0.2)), 1)
        return x, y, acc


def stay_trace(rng, site, lateral, stay_s, v, noise, speed_field="doppler", direction=1, arrival="real"):
    """Returns (recording, labels, along): labels[k] is "stay" for the ticks at the home;
    along[k] is the fix's place along the track for those ticks (the true m plus the error)."""
    line, home, start, end, _ = site
    if direction < 0:
        start, end = end, start
    tk, labels, along = Ticks(RAW), [], {}
    road = Noise(rng, "ou", 3.0, 20.0)

    def drive(dist, speed, label="move"):
        """A fix of the moving vehicle, dist metres before (negative) or after the home."""
        ex, ey, acc = road.next()
        side = 3.0 + (lateral - 3.0) * max(0.0, 1 - abs(dist) / 100.0)
        lat, lon = beside(RAW, line, home + direction * dist + ex, side + ey)
        tk.fix(lat, lon, acc=acc, speed=max(0.0, speed + rng.gauss(0, 0.3)))
        labels.append(label)

    far_lo, far_hi = min(0.0, direction * noise.far), max(0.0, direction * noise.far)
    if arrival == "best":
        way_in = [(far_lo - 60.0, v)]
        way_out = [(far_hi + 60.0, v)]
    else:
        way_in = _ramp(rng, v, 2.5, -1)
        way_out = _ramp(rng, v, 2.0, 1)
    d0 = way_in[0][0]
    n = int((abs(home - start) + d0) // (v * TICK))
    for j in range(n, 0, -1):
        drive(d0 - j * v * TICK, v)
    for dist, speed in way_in:
        drive(dist, speed)
    prev = None
    for _ in range(stay_s // TICK):
        ex, ey, acc = noise.next()
        lat, lon = beside(RAW, line, home + ex, lateral + ey)
        if speed_field == "none":
            speed = None
        elif speed_field == "derived":
            speed = 0.0 if prev is None else math.hypot(ex - prev[0], ey - prev[1]) / TICK
        else:
            speed = abs(rng.gauss(0, 0.3))
        prev = (ex, ey)
        along[tk.fix(lat, lon, acc=acc, speed=speed)] = home + ex
        labels.append("stay")
    for dist, speed in way_out:
        drive(dist, speed)
    dist = way_out[-1][0] + v * TICK
    while dist <= abs(end - home):
        drive(dist, v)
        dist += v * TICK
    return tk.recording(rc.GEOM), labels, along


def _ramp(rng, v, a, side):
    """The fixes of a vehicle that brakes to the home (side -1) or pulls away from it (side
    1) at a m/s2: [(metres from the home, signed along the way; speed)], in time order. The
    first tick falls 0 to 5 s from the standstill."""
    out = []
    tau = rng.uniform(0.0, TICK)
    while a * tau < v:
        out.append((side * a * tau * tau / 2, a * tau))
        tau += TICK
    out.append((side * (v * v / (2 * a) + v * (tau - v / a)), v))
    return out[::-1] if side < 0 else out


def measure(rec, labels, res):
    """Seconds of the stay in the rides (gps samples; every sample) and the longest stretch
    of the stay in one ride, first to last stay tick published, in seconds."""
    gps = rc.published(res, labels, "stay", "gps")
    every = rc.published(res, labels, "stay")
    span = 0
    for r in res["rides"]:
        ks = [s["tick"] for s in r["samples"] if labels[s["tick"]] == "stay"]
        if ks:
            span = max(span, (rec["ticks"][max(ks)]["t_ms"] - rec["ticks"][min(ks)]["t_ms"]) // 1000 + TICK)
    return TICK * gps, TICK * every, span
