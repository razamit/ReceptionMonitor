"""Rules C, D, F and G against a slow model of the same text (recheck_slow.py), on random
short rides over a small network. The limits in seconds are smaller than the real ones, so
that a short ride reaches them. Positions and times are whole numbers, so both sides add up
exactly and there is no case at a limit to leave out."""

import collections
import dataclasses
import random

import pytest

from ingest_ref.recheck_legs import chain_steps
from ingest_ref.recheck_track import Limits, Row, Step, moving_groups, parts, stretches

from recheck_rides import EXTRA, GPS, INTER, placed, refused_by
from recheck_slow import Slow

COUNT = 3000


@pytest.fixture(scope="module")
def short(cfg):
    return dataclasses.replace(Limits.load(cfg), station_stop_s=40, track_stop_s=60, slow_stretch_s=50)


def random_rows(rng):
    """A ride of a few phases: fast, slow, standing, a gap, with or without speeds, evenly
    interpolated or not, beside line c now and then, near a zone's end more often than not."""
    m = rng.choice([500, 1300, 19500, 19597, 20350, 24000, 39000, 49800])
    rows, t, way = [], 0, rng.choice([1, 1, 1, -1])
    honest_field, none = rng.random() < 0.6, rng.choice([0.05, 0.3, 1.0])
    tick = rng.choice([1, 5, 5, 5, 10])
    for _ in range(rng.randint(1, 5)):
        mps, source = rng.choice([(30, GPS)] * 4 + [(mps, GPS) for mps in (8, 7, 1, 0, 0)]
                                 + [(mps, INTER) for mps in (12, 9, 3)])
        for _ in range(rng.randint(1, 7)):
            if rng.random() < 0.05:
                way = -way
            field = None if source != GPS or rng.random() < none else mps if honest_field else rng.choice([0, 8, 9, 9])
            noise = rng.choice([0, 0, 0, 0, rng.randint(-7, 7), rng.randint(-30, 30)])
            at = m + noise if source == GPS or rng.random() < 0.5 else m
            pos = ("a", at) if at <= 50000 or rng.random() < 0.5 else ("b", at - 50000)
            if pos[0] == "a" and rng.random() < 0.06:
                pos = rng.choice([[pos, ("c", at)], [pos, ("a", at + rng.randint(-40, 40))],
                                  [("b", rng.randint(0, 60)), pos]])
            rows.append((t, pos, field, source))
            gap = rng.choice([tick] * 12 + [tick + 1, 15, 16, 30])
            t, m = t + gap, max(0, m + way * mps * gap)
    for end in (0, -1):  # a run now and then
        if rng.random() < 0.1 and len(rows) > 3:
            for k in range(1, rng.randint(2, 4)):
                k = -k if end else k - 1
                rows[k] = (*rows[k][:2], None, EXTRA)
    return rows


def evenly(rng, rows):
    """Put most interpolated samples where they belong, so that F has rides that pass."""
    fixes = [k for k, r in enumerate(rows) if r[3] == GPS or k in (0, len(rows) - 1)]
    out = list(rows)
    for x, y in zip(fixes, fixes[1:]):
        if all(isinstance(rows[k][1], tuple) and rows[k][1][0] == "a" for k in (x, y)):
            (_, mx), (_, my) = rows[x][1], rows[y][1]
            for k in range(x + 1, y):
                share = (rows[k][0] - rows[x][0]) / (rows[y][0] - rows[x][0])
                m = round(mx + (my - mx) * share) + rng.choice([0, 0, 0, 0, 0, 9, 25])
                out[k] = (rows[k][0], ("a", m), None, rows[k][3])
    return out


def rides(limits, seed, count):
    for k in range(count):
        rng = random.Random(seed * 100000 + k)
        rows = random_rows(rng)
        yield k, placed(limits, evenly(rng, rows) if rng.random() < 0.8 else rows)


def test_the_rules_equal_the_slow_model(short):
    seen = collections.Counter()
    for k, ride in rides(short, 1, COUNT):
        slow = Slow(ride)
        assert refused_by(ride) == slow.refused(), k
        seen.update(refused_by(ride) or ["none"])
    # every rule refuses some and passes some
    print(seen)
    assert min(seen[x] for x in ("C", "D", "F", "G", "none")) > COUNT / 50, seen
    assert max(seen[x] for x in "CDFG") < COUNT * 0.9, seen


def test_groups_parts_and_chains_equal_the_slow_model(short):
    seen = collections.Counter()
    for k, ride in rides(short, 2, COUNT):
        slow = Slow(ride)
        assert [(p.samples, p.between) for p in parts(ride)] == slow.parts, k
        moving = {ride.gps[j] for a, b in slow.ranges for j in range(a, b + 1)}
        assert set(moving_groups(ride)) == moving, k
        for end in (True, False):
            chain = chain_steps(ride, end)
            assert chain == [slow.chain(j, end) for j in range(len(chain))], k
            seen["chain"] += any(chain) and not all(chain)
        seen["between"] += sum(p.between for p in parts(ride))
        seen["whole"] += any(len(p.samples) == len(ride.gps) for p in parts(ride))
    assert min(seen[x] for x in ("chain", "between", "whole")) > COUNT / 20, seen


class _Steps(Slow):
    """The slow model over steps given as (seconds, metres, line, signed metres)."""

    def __init__(self, steps, limits):
        self.steps, self.lim, self.e = steps, limits, limits.position_tol_m

    def d(self, i, _):
        return self.steps[i][0]

    def longest(self, i, _):
        return self.steps[i][1:]


def test_the_row_test_equals_all_parts_added_up(short):
    slow_rows = 0
    for k in range(6000):
        rng = random.Random(k)
        steps = []
        for _ in range(rng.randint(1, 9)):
            seconds = rng.choice([1, 2, 5, 5, 5])
            metres = max(0, 8 * seconds + rng.choice([-9, -7, -6, -5, -4, -3, 0, 1, 20, -8 * seconds]))
            line = rng.choice(["a"] * 7 + ["b", None])
            steps.append((seconds, metres, line, metres * rng.choice([1, 1, -1])))
        slow, pairs = _Steps(steps, short), [(i, i + 1) for i in range(len(steps))]
        row, own = Row(short), [Step(s, m, line, (x > 0) - (x < 0) if line else 0) for s, m, line, x in steps]
        assert stretches(own) == slow.stretches(tuple(pairs)), k
        passes = [row.add(s) for s in own]
        assert (not all(passes)) == slow.slow(pairs), k
        slow_rows += not all(passes)
    assert 1000 < slow_rows < 5000, slow_rows
