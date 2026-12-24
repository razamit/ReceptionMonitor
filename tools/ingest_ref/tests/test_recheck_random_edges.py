"""The rules of ticket 0050 against the slow model (recheck_slow.py), on random short rides made for
them: stands within 5 m of a zone's edge, on the way and at both ends. As in test_recheck_random.py
the limits in seconds are small and all places and times are whole numbers, so ties are exact.

Each new part of the rules must refuse at least 2 percent of its rides alone, else the comparison
says nothing about it: the tests take the part away and count the rides whose answer changes."""

import collections
import dataclasses
import random

import pytest

from ingest_ref import recheck_ends, recheck_legs
from ingest_ref.recheck_ends import EndLimits, passes_through, stations_pair
from ingest_ref.recheck_track import Limits, parts

from recheck_rides import GPS, INTER, placed, refused_by
from recheck_slow import Slow

COUNT = 3000


@pytest.fixture(scope="module")
def short(cfg):
    return dataclasses.replace(Limits.load(cfg), station_stop_s=40, track_stop_s=60, slow_stretch_s=50)


@pytest.fixture(scope="module")
def ends(cfg):
    return EndLimits.load(cfg)


# ---- rides ------------------------------------------------------------------------------
class Way:
    """Rows of a ride against or along the chainage, one after the other."""

    def __init__(self, rng):
        self.rng, self.rows, self.t = rng, [], 0
        self.none = rng.choice([0, 0, 0.1, 1])  # share of samples without a speed

    def add(self, m, speed, seconds, source=GPS):
        """A sample at m, `seconds` after the one before."""
        self.t += seconds if self.rows else 0
        none = source != GPS or self.rng.random() < self.none
        self.rows.append((self.t, m, None if none else speed, source))

    def fast(self, m, n=3):
        for k in range(n):
            self.add(m + 150 * k, 30, 5)

    def stand(self, edge, seconds):
        """Up to `seconds` at one place, within 5 m of the edge, mostly nearly still."""
        rng = self.rng
        base, by = edge + rng.randint(-5, 5), rng.choice([0, 0, 0, 1, 3, 26])
        speed, end = rng.choice([0, 0, 0, 0, 9]), self.t + seconds
        while self.t < end:
            m = base + rng.choice([0, by]) * rng.choice([1, 1, 1, -1])
            self.add(m, speed, rng.choice([5, 5, 5, 10, 10, 15, 2, 16 if rng.random() < 0.1 else 5]))


def seconds_at_a_limit(rng):
    return rng.choice([10, 25, 38, 40, 42, 45, 55, 60, 65, 90])


def edge_rows(rng):
    """P to Q, through Q to R, or from Q to R, with stands at the edges it passes."""
    way = Way(rng)
    start, stops = rng.choice([(1400, [19600]), (20400, [39600]), *[(1400, [19600, 20400, None])] * 3])
    if rng.random() < 0.15:
        way.stand(start, seconds_at_a_limit(rng))
    elif rng.random() < 0.3:
        way.add(start + rng.randint(-5, 5), 30, 5)
    way.fast(start + rng.choice([10, 100]), rng.choice([1, 3, 3]))
    if stops[-1] is None:  # stands on the way
        if rng.random() < 0.3:  # on open track first, for the sum
            way.fast(9000)
            for _ in range(rng.randint(2, 4)):
                way.add(9300, 0, rng.choice([5, 10]))
            way.fast(9300)
        for edge in stops[:-1] if rng.random() < 0.4 else [rng.choice(stops[:-1])]:
            bracket = rng.random() < 0.6  # fast samples beside the edge: a track stop may be possible
            if bracket:
                way.fast(edge - 300 + rng.randint(-5, 2))
            way.stand(edge, seconds_at_a_limit(rng))
            if not bracket and rng.random() < 0.5:  # deeper in the zone, in the same part
                way.add(edge + rng.choice([10, 30]) * (1 if edge == 19600 else -1), 0, 5)
            if bracket:
                way.fast(edge + rng.randint(-2, 5))
        way.fast(25000)
        way.fast(39200)
    else:
        way.fast(stops[0] - rng.choice([400, 900]))
        if rng.random() < 0.6:
            way.stand(stops[0], seconds_at_a_limit(rng))
        if rng.random() < 0.3:
            way.add(stops[0] + rng.randint(-5, 5), rng.choice([0, 30]), 5, rng.choice([GPS, INTER]))
    if rng.random() < 0.5:
        return way.rows
    return [(way.rows[-1][0] - t, m, speed, source) for t, m, speed, source in reversed(way.rows)]


def rides(limits, rows_of, seed, count=COUNT):
    for k in range(count):
        yield k, placed(limits, rows_of(random.Random(seed * 100000 + k)))


def answer(ride, ends):
    return refused_by(ride) + ("" if stations_pair(ride, ends) else "H")


def agree(ride, k):
    """The model and the slow model say the same of the legs and of the stations H rules out."""
    slow = Slow(ride)
    assert refused_by(ride) == slow.refused(), k
    assert recheck_legs.legs(ride).stood == slow.stood, k
    inside = {st.id for st in ride.g.stations if any(st.id in slow.surely_in(i) for i in range(len(ride)))}
    assert {st.id for st in ride.g.stations if passes_through(ride, st.id)} == inside | slow.stood, k
    return slow


def without(monkeypatch, ride, ends, module, name, value):
    """The answer with one function replaced."""
    with monkeypatch.context() as m:
        recheck_legs.legs.cache_clear()
        m.setattr(module, name, value)
        out = answer(ride, ends)
    recheck_legs.legs.cache_clear()
    return out


# ---- the zone edge ----------------------------------------------------------------------
def test_stands_at_an_edge_equal_the_slow_model(short, ends, monkeypatch):
    seen = collections.Counter()
    real = recheck_legs.legs
    held_times = recheck_legs.held_times
    for k, ride in rides(short, edge_rows, 3):
        slow, own = agree(ride, k), answer(ride, ends)
        seen.update(own or ["none"])
        if own == "D":  # rule D as it was: only the samples surely in the zone
            seen["D by a stand step alone"] += without(
                monkeypatch, ride, ends, recheck_legs, "held_times",
                lambda r, part, stands, chains: held_times(r, part, [], chains)) == ""
        elif own == "H":
            seen["H by a stand alone"] += without(
                monkeypatch, ride, ends, recheck_ends, "legs",
                lambda r: dataclasses.replace(real(r), stood=frozenset())) == ""
        elif not own:
            longest = max((s for _, held in slow.answers for s in held.values()), default=0)
            seen["passes with a long stand"] += longest > short.station_stop_s / 2
            seen["passes with a stop at an edge"] += any(
                a == "stop" and any(slow.may_be_in(i) for i in p.samples) for (a, _), p in zip(slow.answers, parts(ride)))
    print(seen)
    for name in ("D by a stand step alone", "H by a stand alone", "passes with a long stand"):
        assert seen[name] >= COUNT / 50, seen
    assert seen["passes with a stop at an edge"] >= COUNT / 100 and seen["C"] >= COUNT / 50, seen
