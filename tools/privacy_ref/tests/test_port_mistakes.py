"""Stored cases that each fail one mistake of a port (docs/reviews/W04-f7-tie-review.md, findings 1
to 3). Every wrong filter here is the model with that one mistake; the cases it must fail are
listed, and the model itself passes them all."""

import copy
import inspect

import pytest

from gen import edge_turn_tie
from privacy_ref import edge_cases, ends, legs, model
from privacy_ref.geo import Bundle, sign
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, f7_failures, ni4

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))
SECOND_TIE = {"nahariya-way-back-starts-past-the-end", "nahariya-second-visit-past-the-end"}
F4_PAIR = {f"f4-fix_gap_15s_fix_3s_old-{s}" for s in ("at", "over")}
CHAIN_PAIR = {f"f7-chain_gap_15s_fix_3s_old-{s}" for s in ("at", "over")}
JUNCTION = {f"f7-profile_over_junction_{a}_{b}-over" for a in ("below", "above") for b in ("arrive", "leave")}
SYNTHETIC = F4_PAIR | CHAIN_PAIR | JUNCTION


def _synthetic(name):
    return edge_cases.build(next(c for c in edge_cases.CASES if c["id"] == name))


def failing(params):
    """The new cases whose check does not hold."""
    out = set()
    for row in edge_turn_tie.ROWS:
        if row[0] in SECOND_TIE:
            rec, _, check = edge_turn_tie.trace(row, BUNDLE, GEOM)
            if not check(filter_recording(rec, BUNDLE, params)):
                out.add(row[0])
    for name in SYNTHETIC:
        rec, bundle, check = _synthetic(name)
        if not check(filter_recording(rec, bundle, params)):
            out.add(name)
    return out


def test_the_cases_exist_and_the_model_passes(params):
    assert SECOND_TIE <= {r[0] for r in edge_turn_tie.ROWS if r[3]}
    assert SYNTHETIC <= {c["id"] for c in edge_cases.CASES}
    assert failing(params) == set()


@pytest.mark.parametrize("name", sorted(SYNTHETIC))
def test_invariants(name, params):
    rec, bundle, _ = _synthetic(name)
    debug = []
    r = filter_recording(rec, bundle, params, None, debug)
    assert check_invariants(rec, bundle, params, r) + f7_failures(debug) == []
    assert ni4(rec, bundle, params, r, debug) == []


# ---- finding 1: the latest fix wins every tie ---------------------------------------------------
def test_a_filter_in_which_the_latest_fix_wins_a_tie_fails(params, monkeypatch):
    src = inspect.getsource(legs.split_legs)
    key = "key=lambda k: (run.P[k] * g.direction, -k))"
    assert src.count(key) == 1
    ns = dict(vars(legs))
    exec(src.replace(key, "key=lambda k: (run.P[k] * g.direction, k))"), ns)
    monkeypatch.setattr(model, "split_legs", ns["split_legs"])
    assert failing(params) == SECOND_TIE


def test_the_second_visit_has_the_tie_in_two_groups(params):
    """What the wrong filter publishes there: a second ride with samples of the way back to
    Nahariya, a drive that has no fix."""
    row = next(r for r in edge_turn_tie.ROWS if r[0] == "nahariya-second-visit-past-the-end")
    rec, labels, _ = edge_turn_tie.trace(row, BUNDLE, GEOM)
    r = filter_recording(rec, BUNDLE, params)
    assert labels.count("stay") * 5 == 1800
    assert [x["outcome"] for x in r["legs"]] == ["too_short", "kept"]
    first = r["rides"][0]["samples"][0]["tick"]
    assert first > max(k for k, lab in enumerate(labels) if lab == "stay")


# ---- finding 2: fix_t_ms in the F4 gap and in the chain of F7 step 1 -----------------------------
def _aged(infos, pick=lambda k: True):
    out = [copy.copy(i) for i in infos]
    for k, i in enumerate(out):
        if i.f1_ok and pick(k):
            i.t_ms = i.fix["fix_t_ms"]
    return out


def test_a_filter_that_takes_the_time_of_the_fix_in_the_f4_gap_fails(params, monkeypatch):
    real = legs.moving_groups
    monkeypatch.setattr(model, "moving_groups", lambda run, infos, p, hits: real(run, _aged(infos), p, hits))
    assert failing(params) == F4_PAIR


def test_a_filter_that_takes_the_time_of_the_fix_in_the_f7_chain_fails(params, monkeypatch):
    real = ends._still_moving
    monkeypatch.setattr(ends, "_still_moving", lambda chain, run, infos, p: real(chain, run, _aged(infos), p))
    assert failing(params) == CHAIN_PAIR


@pytest.mark.parametrize("aged_end,side", [("earlier", "at"), ("later", "over")])
def test_one_end_of_the_chain_gap_is_enough(aged_end, side, params, monkeypatch):
    """The gap from the time of one fix and the tick of the other: one case of the pair fails."""
    real = ends._still_moving

    def wrong(chain, run, infos, p):
        return all(real([a, k], run, _aged(infos, lambda j: j == (a if aged_end == "earlier" else k)), p)
                   for a, k in zip(chain, chain[1:]))
    monkeypatch.setattr(ends, "_still_moving", wrong)
    assert failing(params) == {f"f7-chain_gap_15s_fix_3s_old-{side}"}


# ---- finding 3: a profile over a junction --------------------------------------------------------
def _first_line_only(pieces, s, start=None):
    if not pieces:
        return start
    line, m1, m2 = pieces[0]
    return (line, m1 + sign(m2 - m1) * s)


def _stops_at_the_junction(pieces, s, start=None):
    if not pieces:
        return start
    line, m1, m2 = pieces[0]
    return (line, m1 + sign(m2 - m1) * min(s, abs(m2 - m1)))


def _direction_of_the_first_line(pieces, s, start=None):
    if not pieces:
        return start
    way = sign(pieces[0][2] - pieces[0][1])
    for line, m1, m2 in pieces:
        if s <= abs(m2 - m1):
            return (line, m1 + way * s)
        s -= abs(m2 - m1)
    return (pieces[-1][0], pieces[-1][2])


@pytest.mark.parametrize("walk,fails", [
    (_first_line_only, JUNCTION), (_stops_at_the_junction, JUNCTION),
    (_direction_of_the_first_line, {n for n in JUNCTION if "above" in n})])
def test_a_filter_that_walks_the_junction_wrong_fails(walk, fails, params, monkeypatch):
    monkeypatch.setattr(ends, "along", walk)
    assert failing(params) == fails
