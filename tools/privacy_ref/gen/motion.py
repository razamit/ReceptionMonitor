"""Paths along the real geometry and simple train, car and walk motion for the trace
generator. Everything draws from one seeded random.Random."""

from __future__ import annotations

import json
import math

from privacy_ref.geo import along
from privacy_ref.paths import SCHEMA


class Path:
    """A list of stretches (line, from_m, to_m) with the stations on it."""

    def __init__(self, bundle, pieces):
        self.bundle = bundle
        self.pieces = pieces
        self.length = sum(abs(b - a) for _, a, b in pieces)
        self.stops = []  # (distance along path, station id)
        offset = 0.0
        for line, a, b in pieces:
            lo, hi = min(a, b), max(a, b)
            for st in bundle.stations:
                for on in st.on:
                    if on["line"] == line and lo <= on["m"] <= hi:
                        d = offset + abs(on["m"] - a)
                        if not any(abs(d - x) < 50 for x, _ in self.stops):
                            self.stops.append((d, st.id))
            offset += hi - lo
        self.stops.sort()

    def pos(self, s):
        return along(self.pieces, min(max(s, 0.0), self.length), (self.pieces[0][0], self.pieces[0][1]))

    def tunnel_at(self, s, margin=0.0):
        line, m = self.pos(s)
        return any(r[0] - margin <= m <= r[1] + margin for r in self.bundle.by_id[line].tunnels)

    def sub(self, s_from, s_to):
        """The stretch of this path from s_from to s_to (s_to may be smaller)."""
        if s_to < s_from:
            return self.sub(s_to, s_from).reversed()
        out, offset = [], 0.0
        for line, a, b in self.pieces:
            span = abs(b - a)
            lo, hi = max(s_from, offset), min(s_to, offset + span)
            if hi > lo:
                d = 1 if b >= a else -1
                out.append((line, a + d * (lo - offset), a + d * (hi - offset)))
            offset += span
        return Path(self.bundle, out)

    def reversed(self):
        return Path(self.bundle, [(l, b, a) for l, a, b in reversed(self.pieces)])


def line_paths(bundle):
    """Whole lines as paths."""
    return [Path(bundle, [(l.id, 0.0, l.length_m)]) for l in bundle.lines]


def route_paths(bundle, geom_version):
    f = SCHEMA / "geometry" / geom_version / "routes.json"
    if not f.exists():
        return []
    out = []
    for r in json.loads(f.read_text()):
        pieces = [(p["line_id"], p["km_from"] * 1000, p["km_to"] * 1000) for p in r["parts"]
                  if p["line_id"] in bundle.by_id]
        if pieces:
            out.append((r["id"], Path(bundle, pieces)))
    return out


def train_profile(rng, length, stop_at, cruise, crawl_m=0.0, accel=0.6, brake=0.5):
    """Distance and speed every second from 0 to length. stop_at: distances where the
    train stops, with dwell seconds. cruise: metres per second, or a function of the
    distance. Returns a list of (s, v) per second."""
    stops = sorted(stop_at) + [(length, 0)]
    s, v, out = 0.0, 0.0, []
    for target, dwell in stops:
        while target - s > 0.5:
            to_go = target - s
            limit = cruise(s) if callable(cruise) else cruise
            if crawl_m and length - s < crawl_m:
                limit = min(limit, rng.uniform(3.5, 6.0))
            if v * v / (2 * brake) >= to_go - v:
                v = max(1.0, v - brake)
            elif v < limit:
                v = min(limit, v + accel)
            else:
                v = max(limit, v - brake)
            s = min(target, s + v)
            out.append((s, v))
        s, v = target, 0.0
        out.extend((s, 0.0) for _ in range(int(dwell)))
    return out


def walk(rng, d_from, d_to, speed=1.4):
    """Lateral offsets per second walking from d_from to d_to metres."""
    n = max(2, int(abs(d_to - d_from) / speed))
    return [d_from + (d_to - d_from) * k / (n - 1) for k in range(n)]


def near_parallel_spots(bundle, max_m=15.0, step=100.0):
    """Places where a line passes within max_m of another line: (line, m)."""
    spots = []
    for line in bundle.lines:
        m = 0.0
        while m < line.length_m:
            lat, lon = line.point_at(m)
            for other in bundle.lines:
                if other.id != line.id and other.lower_bound(lat, lon) < max_m:
                    d, _ = other.distance(lat, lon)
                    if 3.0 < d < max_m:
                        spots.append((line.id, m))
                        break
            m += step
    return spots


def stations_on_path(path, min_gap=0.0):
    return [(d, sid) for d, sid in path.stops]


def clamp_lateral(x, lo=-90.0, hi=90.0):
    return max(lo, min(hi, x))


def gauss_lateral(rng, sigma, bias):
    return clamp_lateral(bias + rng.gauss(0, sigma))


def jitter_ms(rng):
    return int(rng.uniform(-300, 300))


def is_finite(x):
    return isinstance(x, float) and math.isfinite(x)
