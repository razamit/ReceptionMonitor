"""The rules of ticket 0050 against the slow model (recheck_slow.py), on random short rides made for
them: stands within 5 m of a zone's edge, on the way and at both ends, chains with a fix at rest, and
stands just after a junction. As in test_recheck_random.py the limits in seconds are small and all
places and times are whole numbers, so ties are exact.

Each new part of the rules must refuse at least 2 percent of its rides alone, else the comparison
says nothing about it: the tests take the part away and count the rides whose answer changes."""

import collections
import dataclasses
import random

import pytest

from ingest_ref import recheck_ends, recheck_legs
from ingest_ref.recheck_ends import EndLimits, passes_through, stations_pair
from ingest_ref.recheck_track import Limits, RideTrack, Row, parts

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


# ---- rule S1 ----------------------------------------------------------------------------
def chain_rows(rng):
    """On open track: a train with all steps up to 15 s, now and then a slow or missing speed, whose
    last or first gps sample is most often at rest, then interpolated samples."""
    way = Way(rng)
    m = 5000 + rng.randint(0, 50)
    for _ in range(rng.randint(3, 9)):
        seconds = rng.choice([5, 5, 5, 10, 15])
        m += seconds * rng.choice([30, 30, 30, 9, 8])
        way.add(m, rng.choice([30, 30, 30, 30, 30, 30, 8, 7]), seconds)
    for _ in range(rng.choice([0, 1, 1, 1, 2])):
        m += rng.choice([0, 0, 0, 2, 30, 90])
        way.add(m, rng.choice([0, 0, 0, 7, 8]), rng.choice([2, 5, 10, 15, 15, 15, 16]))
    for _ in range(rng.choice([0, 0, 1, 3])):
        way.add(m, None, 5, INTER)
    if rng.random() < 0.5:
        return way.rows
    return [(way.rows[-1][0] - t, m, speed, source) for t, m, speed, source in reversed(way.rows)]


def chain_steps_before(ride, end):
    """chain_steps without rule S1: only the outer samples are asked."""
    steps = list(zip(ride.gps, ride.gps[1:]))
    chain, row = [False] * len(steps), Row(ride.limits)
    for k in reversed(range(len(steps))) if end else range(len(steps)):
        step, outer = ride.step(*steps[k]), steps[k][1 if end else 0]
        if step.seconds > ride.limits.max_fix_gap_s:
            break
        if ride.fast_field(outer):
            row.clear()
        elif ride.speed[outer] is not None or not row.add(step):
            break
        chain[k] = True
    return chain


def test_chains_from_a_fix_at_rest_equal_the_slow_model(short, ends, monkeypatch):
    seen = collections.Counter()
    for k, ride in rides(short, chain_rows, 5):
        slow, own = agree(ride, k), refused_by(ride)
        for end in (False, True):
            chain = recheck_legs.chain_steps(ride, end)
            assert chain == [slow.chain(j, end) for j in range(len(chain))], k
        seen.update([own or "none"])
        with monkeypatch.context() as m:
            recheck_legs.legs.cache_clear()
            m.setattr(recheck_legs, "chain_steps", chain_steps_before)
            before = refused_by(ride)
        recheck_legs.legs.cache_clear()
        assert own or not before, k  # S1 only refuses more
        seen["S1 alone"] += bool(own) and not before
    print(seen)
    assert seen["S1 alone"] >= COUNT / 50 and seen["none"] >= COUNT / 5, seen


# ---- rule J -----------------------------------------------------------------------------
def switch_rows(rng):
    """A train to the junction of a and b, a stand up to 60 m after it where most samples keep both
    lines, and the train on along one of them."""
    way = Way(rng)
    way.fast(49400 + rng.randint(0, 100), rng.choice([1, 3, 3]))
    x, by, on = rng.choice([4, 10, 17, 18, 21, 30, 60]), rng.choice([0, 0, 0, 2, 9, 26]), rng.choice("ab")
    one = rng.choice([0, 0, 0.05, 0.3])  # share of samples with one line only
    speed, end = rng.choice([0, 0, 9]), way.t + rng.choice([15, 30, 45, 45, 50, 55, 60, 65, 80])
    while way.t < end:
        at = x + rng.choice([0, by])
        places = [("a", 50000 + at), ("b", at)]
        places = [rng.choice(places)] if rng.random() < one else rng.sample(places, 2)
        way.add(places, speed, rng.choice([5, 5, 5, 5, 10, 3]), rng.choice([GPS] * 30 + [INTER]))
    for k in range(rng.choice([0, 1, 3, 3])):
        way.add((on, (50000 if on == "a" else 0) + 200 + 150 * k), 30, 5)
    if rng.random() < 0.5:
        return way.rows
    return [(way.rows[-1][0] - t, m, speed, source) for t, m, speed, source in reversed(way.rows)]


def test_stands_after_a_switch_equal_the_slow_model(short, monkeypatch):
    seen = collections.Counter()
    for k, ride in rides(short, switch_rows, 7):
        agree(ride, k)
        own = refused_by(ride)
        seen.update([own or "none"])
        with monkeypatch.context() as m:  # every pair of kept lines counts
            m.setattr(RideTrack, "_pairs", lambda r, i, j: [(a, b) for a in r.kept[i] for b in r.kept[j]])
            before = refused_by(RideTrack(ride.g, _samples(ride), ride.kept, ride.limits))
        assert set(before) <= set(own), k  # J only refuses more
        seen["J alone"] += bool(own) and not before
        seen["J alone, C"] += own == "C" and not before
        seen["J alone, G"] += own == "G" and not before
    print(seen)
    assert min(seen[x] for x in ("J alone", "J alone, C", "J alone, G")) >= COUNT / 50, seen
    assert seen["none"] >= COUNT / 10, seen


def _samples(ride):
    return [{"t_offset_s": t, "loc_source": s, "speed_mps": v} for t, s, v in zip(ride.t, ride.source, ride.speed)]
