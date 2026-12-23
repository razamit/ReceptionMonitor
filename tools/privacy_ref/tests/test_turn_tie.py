"""F5 rule 1 never splits before G's last fix (docs/reviews/W04-round3-recheck.md, finding 1)."""

import random

import pytest

from gen import edge_turn_tie
from privacy_ref import edge_cases, legs
from privacy_ref.classify import classify, make_runs
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, ni4
from privacy_ref.synth import EqTicks

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))


@pytest.mark.parametrize("row", edge_turn_tie.ROWS, ids=[r[0] for r in edge_turn_tie.ROWS])
def test_no_stay_after_a_turn(row, params):
    rec, labels, check = edge_turn_tie.trace(row, BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert edge_turn_tie.stay_seconds(r, labels) == 0
    assert check(r), ([(x["from_station"], x["to_station"]) for x in r["rides"]], r["legs"])
    assert check_invariants(rec, BUNDLE, params, r) + ni4(rec, BUNDLE, params, r, debug) == []


# ---- the split tick -------------------------------------------------------------------------
def split(tk, params):
    """(run, groups, last tick of every split range but the last) of a one-run recording."""
    bundle, p = edge_cases.bundle("synthetic.eq1"), params["filter"]
    infos = classify(tk.recording("synthetic.eq1"), bundle, p, set())
    (run,) = make_runs(infos, bundle, p, set())
    groups = legs.moving_groups(run, infos, p, set())
    out = legs.split_legs(run, groups, infos, bundle, p, set())
    return run, groups, sorted({leg.split_last for leg in out} - {run.fixes[-1]})


def there(ms, speed=20.0):
    tk = EqTicks(edge_cases.bundle("synthetic.eq1"))
    for m in ms:
        tk.on("s", m, 8.0, speed=speed)
    return tk


def back(tk, ms, speed=20.0):
    for m in ms:
        tk.on("s", m, 8.0, speed=speed)
    return tk


OUT, HOME = range(27000, 30001, 100), range(29900, 26999, -100)  # clear of the tunnel at km 25 to 26


@pytest.mark.parametrize("repeats", [0, 1, 2])
def test_split_at_the_last_of_the_fixes_at_the_farthest_place(repeats, params):
    """The turning fix is G's last and H's first; the fixes before it at the same place are G's."""
    tk = there([*OUT] + [30000] * repeats)
    turn = len(tk.ticks) - 1
    _, (g, h), at = split(back(tk, HOME), params)
    assert at == [turn] == [g.fixes[-1]] == [h.fixes[0]]


@pytest.mark.parametrize("repeats", [0, 1])
def test_slow_fixes_at_the_same_place_belong_to_the_way_back(repeats, params):
    tk = there([*OUT] + [30000] * repeats)
    turn = len(tk.ticks) - 1
    back(tk, [30000] * 5, speed=0.0)
    _, (g, h), at = split(back(tk, HOME), params)
    assert at == [turn] == [g.fixes[-1]] and h.fixes[0] > turn + 5


def test_a_farther_fix_after_the_last_moving_one_is_still_the_split(params):
    """The train rolls on slowly after its last fast fix: the turn is where it stood first."""
    tk = back(there([*OUT, 30000]), [30040, 30080, 30080], speed=5.0)
    _, _, at = split(back(tk, HOME), params)
    assert at == [len(OUT) + 2]


def test_a_farther_first_fix_of_the_way_back_still_goes_with_the_way_back(params):
    tk = there([*OUT, 30000])
    tk.none(20)
    first = len(tk.ticks)
    _, (g, h), at = split(back(tk, [30100, 30000, *HOME]), params)
    assert at == [first - 1] and h.fixes[0] == first


def test_no_fix_of_a_group_lies_farther_than_its_last(params):
    """Why the rule can only move a split along a tie: F4 closes a group at the first step back,
    so P never falls inside one. Between G's last and H's first fix no leg has a tick."""
    rng, turns = random.Random(5), 0
    for _ in range(40):
        ms, m = [], 30000
        for _ in range(8):
            d = rng.choice([-1, 1])
            for _ in range(rng.randrange(2, 9)):
                m += d * rng.choice([0, 0, 20, 100, 100, 200])
                ms.append((m, rng.choice([0.0, 20.0, 20.0, 20.0, 20.0])))
        tk = there([])
        for x, v in ms:
            tk.on("s", x, 8.0, speed=v)
        run, groups, at = split(tk, params)
        for g in groups:
            ps = [run.P[k] * g.direction for k in g.fixes]
            assert ps == sorted(ps)
        for g, h in zip(groups, groups[1:]):
            if g.direction != h.direction:
                turns += 1
                assert any(g.fixes[-1] <= k <= h.fixes[0] for k in at)
    assert turns > 40
