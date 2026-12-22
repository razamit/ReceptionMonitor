"""Ticket 0028: rides over the junctions of the real bundle (gen/edge_junction.py)."""

import math

import pytest

from gen import edge_junction, edge_turnoff
from gen.edge_track_stop import ride
from privacy_ref.geo import JUNCTION_WAY_M, Bundle, scales
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, ni4

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))
CLEAN = edge_junction.clean_rides(BUNDLE, GEOM)


def _checked(rec, params):
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert check_invariants(rec, BUNDLE, params, r) == []
    assert ni4(rec, BUNDLE, params, r, debug) == []
    return r


@pytest.mark.parametrize("rid,first,last,pieces", CLEAN, ids=[f"{a}-{b}" for _, a, b, _ in CLEAN])
def test_clean_ride_is_whole(rid, first, last, pieces, params):
    rec, labels = ride(BUNDLE, GEOM, pieces, [], cruise=36.0)
    r = _checked(rec, params)
    assert [(x["from_station"], x["to_station"]) for x in r["rides"]] == [(first, last)]
    assert {labels[s["tick"]] for s in r["rides"][0]["samples"]} <= {"train", "tunnel", "platform"}


def test_every_route_both_ways():
    assert len(CLEAN) == 20


@pytest.mark.parametrize("c", edge_junction.CASES, ids=[c["id"] for c in edge_junction.CASES])
def test_junction_case(c, params):
    rec, _, check = c["build"](BUNDLE, GEOM)
    assert check(_checked(rec, params))


@pytest.mark.parametrize("j", BUNDLE.junctions, ids=lambda j: f"{j[0]}-{j[1]:.0f}-{j[2]}")
def test_lines_meet_along_each_other(j):
    """The junction sign needs lines that meet along each other. A new geometry with a
    junction at a wide angle must be looked at before it is used."""
    kx, ky = scales(BUNDLE.latlon((j[0], j[1]))[0])
    (ax, ay), (bx, by) = BUNDLE._way(j[0], j[1], kx, ky), BUNDLE._way(j[2], j[3], kx, ky)
    assert abs(ax * bx + ay * by) / (math.hypot(ax, ay) * math.hypot(bx, by)) > 0.9
    assert JUNCTION_WAY_M == 50.0
    assert BUNDLE.junction_sign(*j) == BUNDLE.junction_sign(j[2], j[3], j[0], j[1])


# ---- turn-arounds at stations near a junction ------------------------------------------
TWO, ONE = edge_junction.TWO_LINES, edge_junction.ONE_LINE


def _name(journey):
    return "-".join(journey)


def _pairs(r):
    return [(x["from_station"], x["to_station"]) for x in r["rides"]]


def _spans(r, middle):
    """The rides with samples from before and from after the change of trains."""
    return [x for x in r["rides"] if x["samples"][0]["tick"] < middle - 3 and x["samples"][-1]["tick"] > middle + 3]


@pytest.mark.parametrize("seconds", [60, 120])
@pytest.mark.parametrize("journey", TWO + ONE, ids=_name)
def test_change_of_trains_is_seen(journey, seconds, params):
    """A rider who turns back at the station, with fixes on the platform."""
    rec, _, middle = edge_junction.change_trains(BUNDLE, GEOM, *journey, seconds)
    r = _checked(rec, params)
    assert _spans(r, middle) == [] and len(r["rides"]) == 2
    if journey[1] != edge_junction.TAU:  # its platform is 66 m inside the zone: F6 may end one stop before
        assert _pairs(r) == [journey[:2], journey[1:]]


@pytest.mark.parametrize("journey", ONE, ids=_name)
def test_turn_back_on_one_line_is_seen_without_a_fix(journey, params):
    rec, _, middle = edge_junction.change_trains(BUNDLE, GEOM, *journey, 120, dark=1500.0)
    assert _spans(_checked(rec, params), middle) == []


@pytest.mark.parametrize("journey", TWO, ids=_name)
def test_known_gap_change_between_two_lines_without_a_fix(journey, params):
    """The turn-around that is not seen (SPEC.md, "Turn-off without a track"): one ride,
    and nothing measured while there was no fix, only positions on the track."""
    rec, labels, _ = edge_junction.change_trains(BUNDLE, GEOM, *journey, 120, dark=1500.0)
    r = _checked(rec, params)
    assert _pairs(r) == [(journey[0], journey[2])]
    change = [s for s in r["rides"][0]["samples"] if labels[s["tick"]] == "platform"]
    assert change and {s["loc_source"] for s in change} == {"interpolated"}


# ---- turn-offs, both ways at every junction --------------------------------------------
TURN_OFFS = edge_turnoff.turn_offs(BUNDLE)


@pytest.mark.parametrize("radius,dark,phase", [(200, False, 2), (300, True, 0), (800, True, 0)])
@pytest.mark.parametrize("k,l", TURN_OFFS, ids=[edge_turnoff.name(k, l) for k, l in TURN_OFFS])
def test_turn_off_is_not_a_turn_around(k, l, radius, dark, phase, params):
    rec, _, first, last = edge_turnoff.ride(BUNDLE, GEOM, k, l, radius, dark, phase)
    r = _checked(rec, params)
    assert len([x for x in r["legs"] if x["last_tick"] - x["first_tick"] > 10]) == 1
    if {first, last} != {"hadera-east", "hadera-west"}:  # too short for a ride
        assert _pairs(r) == [(first, last)]


def test_turn_offs_cover_the_junctions():
    assert len(BUNDLE.junctions) == 23 and len(TURN_OFFS) == 30
