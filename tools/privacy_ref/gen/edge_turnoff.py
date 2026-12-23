"""Trains that turn off at a junction over a curve the bundle lacks (ticket 0028, SPEC.md
"Turn-off without a track").

On one side of a junction the two lines run side by side and then part. A real network
often has a second curve between the two arms, away from the junction, which the bundle
does not have: the train leaves line K some way before the junction and joins line L on the
same side. `turn_offs` lists every such pair of arms, both ways, and `ride` draws the curve
as a circle of a given radius that touches both lines, and a train on it. Whether such a
curve is really there is not known to the bundle, so the tests ask for all of them."""

from __future__ import annotations

import math

from privacy_ref.geo import scales
from privacy_ref.legs import station_at

from .edge_recheck import Trace, expect

CASES = []
SPEED = 20.0
LATERAL = 6.0
MIN_ARM_M = 1500.0  # an arm shorter than this ends before the lines are 100 m apart
FAR_M = 14000.0


def turn_offs(bundle):
    """[(K, L)] with K and L = (line, junction m, way away from the junction): the arms on
    the side where the two lines run together, every junction once in each direction."""
    seen, out = set(), []
    for a, am, b, bm in bundle.junctions:
        if (b, bm, a, am) in seen:
            continue
        seen.add((a, am, b, bm))
        for way in (1, -1):
            k, l = (a, am, way), (b, bm, way * bundle.junction_sign(a, am, b, bm))
            if min(_room(bundle, k), _room(bundle, l)) > MIN_ARM_M:
                out += [(k, l), (l, k)]
    return out


def _room(bundle, arm):
    line, m, way = arm
    return bundle.by_id[line].length_m - m if way > 0 else m


def _end(bundle, arm):
    """Distance from the junction to the farthest station on the arm within FAR_M, or to
    the first one when all are farther."""
    line, m, way = arm
    ds = [(on["m"] - m) * way for st in bundle.stations for on in st.on if on["line"] == line]
    ds = [d for d in ds if d > 1000.0]
    return max((d for d in ds if d <= FAR_M), default=min(ds, default=None))


def curve(bundle, k, l, radius):
    """(distance from the junction where the curve leaves K, the same where it joins L, its
    points every metre), or None when no circle of this radius touches both arms."""
    (kl, km, kd), (ll, lm, ld) = k, l
    lat0, lon0 = bundle.latlon((ll, lm))
    kx, ky = scales(lat0)
    line_k, line_l = bundle.by_id[kl], bundle.by_id[ll]

    def xy(p):
        return (p[1] - lon0) * kx, (p[0] - lat0) * ky

    crossed = False
    for y in range(100, int(min(8000.0, _room(bundle, l))) - 50, 5):
        p, q = xy(line_l.point_at(lm + ld * y)), xy(line_l.point_at(lm + ld * (y + 10)))
        t = ((q[0] - p[0]) / 10, (q[1] - p[1]) / 10)
        away = xy(line_k.point_at(km + kd * max(y, 1000)))
        side = 1 if (away[0] - p[0]) * -t[1] + (away[1] - p[1]) * t[0] > 0 else -1
        c = (p[0] - t[1] * radius * side, p[1] + t[0] * radius * side)
        d, m = line_k.distance(lat0 + c[1] / ky, lon0 + c[0] / kx)
        if (m - km) * kd < 0:
            continue
        if d < radius:
            crossed = True
        elif crossed:  # the circle touches L at p and K at m
            touch = xy(line_k.point_at(m))
            a0 = math.atan2(touch[1] - c[1], touch[0] - c[0])
            turn = _wrap(math.atan2(p[1] - c[1], p[0] - c[0]) - a0)
            if turn * _wrap(math.atan2(-c[1], -c[0]) - a0) < 0:  # go round by the junction's side
                turn -= math.copysign(2 * math.pi, turn)
            n = int(abs(turn) * radius)
            pts = [(lat0 + (c[1] + radius * math.sin(a0 + turn * i / n)) / ky,
                    lon0 + (c[0] + radius * math.cos(a0 + turn * i / n)) / kx) for i in range(n)]
            return (m - km) * kd, float(y), pts
    return None


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def ride(bundle, geom, k, l, radius, dark=False, phase=0):
    """(recording, labels, from station, to station): platform, the train from a station
    on K over the curve to a station on L, platform. dark: no fix in the curve. phase:
    seconds the train starts later, which moves every fix along the track. None when there
    is no curve of this radius or no station on an arm."""
    found, dk, dl = curve(bundle, k, l, radius), _end(bundle, k), _end(bundle, l)
    if found is None or dk is None or dl is None or found[0] >= dk or found[1] >= dl:
        return None
    leaves, joins, pts = found
    (kl, km, kd), (ll, lm, ld) = k, l
    tr = Trace(bundle)
    first, last = (kl, km + kd * dk), (ll, lm + ld * dl)

    def platform(pos, seconds):
        if any(lo <= pos[1] <= hi for lo, hi in bundle.by_id[pos[0]].tunnels):
            tr.add(None, "platform", seconds)
        else:
            tr.at(*pos, 8, "platform", seconds)

    def on_line(line, m):
        if any(lo + 150.0 <= m <= hi - 150.0 for lo, hi in bundle.by_id[line].tunnels):
            tr.add(None, "tunnel")
        else:
            tr.at(line, m, LATERAL, "train", 1, speed=SPEED)

    platform(first, 60 + phase)
    length = dk - leaves + len(pts) + dl - joins
    for i in range(int(length / SPEED)):
        s = i * SPEED
        if s < dk - leaves:
            on_line(kl, km + kd * (dk - s))
        elif s < dk - leaves + len(pts):
            lat, lon = pts[int(s - dk + leaves)]
            tr.add(None if dark else (lat, lon, SPEED), "train")
        else:
            on_line(ll, lm + ld * (joins + s - (dk - leaves + len(pts))))
    platform(last, 120)
    rec, labels = tr.recording(geom)
    return rec, labels, station_at(bundle, first), station_at(bundle, last)


def name(k, l):
    return f"{k[0]}-{k[1]:.0f}-{l[0]}"
