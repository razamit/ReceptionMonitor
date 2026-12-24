"""Honest recordings made for the proof of ticket 0050 (docs/plans/2026-12-24-server-recheck-zone-edge.md,
section 1): a train that stands within 4.5 m of a zone's edge, most often for nearly 180 or 480 s, and
fast fixes that go to and fro over one. Ticks of 1 to 10 s with bursts of 200 to 900 ms, missing
speeds, missing fixes, noise along and across the track, both ways.

The privacy filter decides what is published; most recordings give no ride, since their stand is
too long for it."""

from __future__ import annotations

from .recordings import params, world  # first: puts tools/privacy_ref on sys.path

from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.synth import beside  # noqa: E402

WALL_MS = 1798000000000


class _Train:
    """Fixes (t_ms, m, speed or None) one after the other on one line."""

    def __init__(self, rng, m, way):
        self.rng, self.m, self.way, self.t, self.fixes = rng, m, way, 0, []
        self.tick = rng.choice([5000, 5000, 5000, 5000, 1000, 2000, 3000, 10000])
        self.bursts = rng.choice([0, 0.05, 0.3])
        self.no_speed = rng.choice([0, 0, 0.3, 1])
        self.no_fix = rng.choice([0, 0, 0.05])
        self.noise = rng.choice([0, 0, 0.5, 2])

    def _tick(self):
        if self.rng.random() < self.bursts:
            return self.rng.randint(200, 900)
        return max(200, self.tick + self.rng.randint(-60, 60))

    def _fix(self, ms, mps, noise=0.0, speed=True):
        self.t += ms
        if self.rng.random() >= self.no_fix:
            known = speed and self.rng.random() >= self.no_speed
            self.fixes.append((self.t, self.m + self.rng.uniform(-noise, noise), mps if known else None))

    def go(self, to, mps):
        while (to - self.m) * self.way > 0:
            ms = self._tick()
            self.m += self.way * min(mps * ms / 1000, (to - self.m) * self.way)
            self._fix(ms, mps)

    def stand(self, seconds):
        """Often with a fast speed field in the first and the last fix, which makes them moving
        fixes: only then can a stand just outside a zone be a track stop."""
        end, fast = self.t + int(1000 * seconds), self.rng.random() < 0.7
        if fast:
            self.t += 1000
            self.fixes.append((self.t, self.m, 12.0))
        while self.t < end:
            self._fix(min(self._tick(), max(200, end - self.t)), 0.0, self.noise)
        if fast:
            self.t += 1000
            self.fixes.append((self.t, self.m, 12.0))

    def zigzag(self, seconds):
        """To and fro at 8 m/s and a little more, without speeds: train steps for the filter."""
        end, way, home = self.t + int(1000 * seconds), 1, self.m
        while self.t < end:
            ms = self._tick()
            self.m += way * self.rng.uniform(8.03, 9.5) * ms / 1000
            self._fix(ms, 0.0, speed=False)
            way = -1 if self.m > home else 1


def _seconds(rng, inside):
    """Most often a little less than what the filter allows there."""
    limit = rng.choice([180 if inside else 480] * 4 + [180, 480, None])
    return rng.uniform(5, 600) if limit is None else limit + rng.uniform(-30, 1)


def edge_recording(rng):
    """A train past a station on the way from one to another on the same line, 7 to 16 km in all, with
    one to three of these stands."""
    g = world().bundle
    while True:
        line = rng.choice(g.lines)
        zones = sorted(on["zone_m"] for st in g.stations for on in st.on if on["line"] == line.id)
        ways = [(a, mid, b) for x, a in enumerate(zones) for mid, b in zip(zones[x + 1:x + 4], zones[x + 2:x + 5])
                if 7000 < b[0] - a[1] < 16000]
        if ways:
            break
    a, mid, b = rng.choice(ways)
    way = rng.choice([1, -1])
    if way < 0:
        a, b = b, a
    near, far = (0, 1) if way > 0 else (1, 0)  # which end of a zone the train meets first
    train = _Train(rng, a[near] + way * 20, way)
    cruise = rng.uniform(12, 42)
    edges = {"start": a[far], "in": mid[near], "out": mid[far], "end": b[near]}
    here = set(rng.sample(list(edges), rng.choice([1, 1, 2, 3])))
    for name, edge in edges.items():
        if name not in here:
            continue
        at = edge + rng.uniform(-4.5, 4.5)
        train.go(at - way * rng.choice([0, 0, 0, 40]), cruise)
        inside = (at > edge) == (edge in (a[0], mid[0], b[0]))
        (train.zigzag if rng.random() < 0.15 else train.stand)(_seconds(rng, inside))
        if rng.random() < 0.3:
            train.go(at + way * rng.uniform(1, 45), rng.uniform(3, 9))
    train.go(b[far] - way * 20, cruise)
    ticks, bias = [], rng.uniform(-6, 6)
    for t, m, speed in train.fixes:
        lat, lon = beside(g, line.id, min(max(m, 0.0), line.length_m), bias + rng.gauss(0, 2))
        fix = {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": t, "mock": False}
        ticks.append({"t_ms": t, "fix": fix if speed is None else {**fix, "speed_mps": speed}})
    return {"filter_version": 1, "geom_version": world().geom_version, "wall_ms_at_t0": WALL_MS, "ticks": ticks}


def edge_rides(rng) -> list:
    """The filter's rides of one such recording, as it returns them."""
    return filter_recording(edge_recording(rng), world().bundle, params())["rides"]
