"""Honest recordings made for the proof of ticket 0050 (docs/plans/2026-12-24-server-recheck-zone-edge.md,
section 1): a train that stands within 4.5 m of a zone's edge, most often for nearly 180 or 480 s, and
fast fixes that go to and fro over one. Ticks of 1 to 10 s with bursts of 200 to 900 ms, missing
speeds, missing fixes, noise along and across the track, both ways. `switch_rides` has the same train
stand beside a junction, for rule J (section 5).

The privacy filter decides what is published; most recordings give no ride, since their stand is
too long for it."""

from __future__ import annotations

from .recordings import params, world  # first: puts tools/privacy_ref on sys.path

from privacy_ref.geo import along  # noqa: E402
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
    return _recording(rng, train, lambda m: (line.id, min(max(m, 0.0), line.length_m)))


def _recording(rng, train, place):
    """The train's fixes as a recording. place(m): the position (line, m) for the train's metres."""
    g, ticks, bias = world().bundle, [], rng.uniform(-6, 6)
    for t, m, speed in train.fixes:
        lat, lon = beside(g, *place(m), bias + rng.gauss(0, 2))
        fix = {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": t, "mock": False}
        ticks.append({"t_ms": t, "fix": fix if speed is None else {**fix, "speed_mps": speed}})
    return {"filter_version": 1, "geom_version": world().geom_version, "wall_ms_at_t0": WALL_MS, "ticks": ticks}


def switch_recording(rng):
    """A train from one station to another, 5 to 25 km, that stands 4 to 45 m before or after a junction
    on its way (rule J), now and then twice. No zone lies within 100 m of the junction, nor a tunnel. Two
    of three stand where `coast` and `east` meet: only there a place keeps both lines on this track."""
    g = world().bundle
    platforms = [(on["line"], float(on["m"])) for st in g.stations for on in st.on]
    clear = [j for j in g.junctions if {j[0], j[2]} != {"a1", "lod"} and not any(
        on["line"] == line and on["zone_m"][0] - 100 < m < on["zone_m"][1] + 100
        for line, m in ((j[0], j[1]), (j[2], j[3])) for st in g.stations for on in st.on)]
    double = [j for j in clear if {j[0], j[2]} == {"coast", "east"}]
    while True:
        line, at, *_ = rng.choice(double if rng.random() < 0.67 else clear)
        start, end = rng.sample(platforms, 2)
        (to, _, _), (after, _, _) = g.step(start, (line, at)), g.step((line, at), end)
        length, whole, _ = g.step(start, end)
        if 5000 < length < 25000 and min(to, after) > 1000 and abs(to + after - length) < 1:
            break
    train = _Train(rng, 0.0, 1)
    train.no_speed = rng.choice([0, 0, 0.1, 0.3])  # without any speed the filter finds no moving group
    cruise = rng.uniform(12, 42)
    stands = rng.choice([1, 1, 1, 2])  # their times add up to 480 s
    for off in sorted(rng.choice([-1, 1, 1, 1]) * rng.uniform(4, rng.choice([15, 45])) for _ in range(stands)):
        train.go(to + off - rng.choice([0, 0, 40]), cruise)
        (train.zigzag if rng.random() < 0.1 else train.stand)(rng.uniform(60, 480) / stands)
    train.go(length, cruise)
    return _recording(rng, train, lambda m: along(whole, min(max(m, 0.0), length), start))


def switch_rides(rng) -> list:
    """The filter's rides of one such recording."""
    return filter_recording(switch_recording(rng), world().bundle, params())["rides"]


def edge_rides(rng) -> list:
    """The filter's rides of one such recording, as it returns them."""
    return filter_recording(edge_recording(rng), world().bundle, params())["rides"]
