"""Ticket 0028: rides over the junctions of the real bundle (gen/edge_junction.py)."""

import math

import pytest

from gen import edge_junction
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
