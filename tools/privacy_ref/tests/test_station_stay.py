"""F5 rule 2, station stop: a stay in the zone of a station on the way is published for at
most 180 s, wherever the moving fixes before and after it lie (docs/reviews/
W04-round3-review.md, findings 1 and 2, and the attacks of part H2)."""

import pytest

from gen import edge_station_stay
from privacy_ref import edge_cases, edge_round4
from privacy_ref.classify import classify, make_runs
from privacy_ref.geo import Bundle
from privacy_ref.legs import moving_groups, split_legs
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, ni4
from privacy_ref.synth import EqTicks

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))


@pytest.mark.parametrize("r", edge_station_stay.ROWS, ids=[r[0] for r in edge_station_stay.ROWS])
def test_stay_in_a_station_zone(r, params):
    bad = []
    for phase in range(5):
        rec, labels, check = edge_station_stay.trace(r, BUNDLE, GEOM, phase)
        debug = []
        res = filter_recording(rec, BUNDLE, params, None, debug)
        if not check(res):
            bad.append((phase, edge_station_stay.published(res, labels),
                        [(x["from_station"], x["to_station"]) for x in res["rides"]]))
        bad += check_invariants(rec, BUNDLE, params, res) + ni4(rec, BUNDLE, params, res, debug)
    assert bad == []


# ---- which tick is the split tick -------------------------------------------------------
def splits(tk, params):
    """The split ticks of a one-run recording: where a split range ends before the run does."""
    bundle, p = edge_cases.bundle("synthetic.eq1"), params["filter"]
    infos = classify(tk.recording("synthetic.eq1"), bundle, p, set())
    (run,) = make_runs(infos, bundle, p, set())
    legs = split_legs(run, moving_groups(run, infos, p, set()), infos, bundle, p, set())
    return sorted({leg.split_last for leg in legs} - {run.fixes[-1]})


def ticks():
    return EqTicks(edge_cases.bundle("synthetic.eq1"))


@pytest.mark.parametrize("side", ["arrive", "leave", "both"])
@pytest.mark.parametrize("more", [1, 2, 5, 6])
def test_split_tick_is_the_middle_of_the_stay(side, more, params):
    """The tick nearest to the mean of the first and the last on fix in the zone; an odd
    number of steps has two such ticks, and the earlier one wins."""
    tk = ticks()
    first, last = edge_round4.stop_at_b(tk, side, stand=(29 if side == "both" else 32) + more)
    assert (last - first) % 2 == more % 2
    assert splits(tk, params) == [(first + last) // 2]


def test_split_tick_can_have_no_fix(params):
    tk = ticks()
    first, last = edge_round4.stop_at_b(tk, "leave", stand=34)
    middle = (first + last) // 2
    del tk.ticks[middle]["fix"]
    assert splits(tk, params) == [middle]


def test_two_stations_that_both_qualify_split_once_in_the_first(params):
    tk = ticks()
    first, middle, last = edge_round4.stop_at_e_and_f(tk, 40, 40)
    assert splits(tk, params) == [(first + middle - 1) // 2]


def test_only_the_station_with_the_long_stay_counts(params):
    tk = ticks()
    first, middle, last = edge_round4.stop_at_e_and_f(tk, 20, 40)
    assert splits(tk, params) == [(middle + last) // 2]


@pytest.mark.parametrize("extra_ms,n", [(0, 0), (1, 1)])
def test_exactly_180_s_does_not_split(extra_ms, n, params):
    for side in ("arrive", "leave", "both"):
        tk = ticks()
        first, last = edge_round4.stop_at_b(tk, side, extra_ms)
        assert tk.ticks[last]["t_ms"] - tk.ticks[first]["t_ms"] == 180000 + extra_ms
        assert len(splits(tk, params)) == n, side
