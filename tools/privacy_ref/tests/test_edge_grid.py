"""Slices of the re-check grids that the stored fixtures do not hold: every 67th trace of
gen/edge_grid.py from trace 33 and every 20th of gen/edge_grid_more.py from trace 10.
make_fixtures runs all of them."""

import pytest

from gen import edge_grid, edge_grid_more
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))
POINTS = edge_grid.fixture_points(offset=33)


@pytest.mark.parametrize("i,pt", POINTS, ids=[edge_grid.name(i, pt) for i, pt in POINTS])
def test_grid_trace(i, pt, params):
    rec, labels = edge_grid.build(pt, BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert edge_grid.check(rec, labels, r, BUNDLE, params, debug) == []


def test_grid_size():
    assert len(edge_grid.points()) == 5940
    assert len(edge_grid.fixture_points()) == 89


MORE = edge_grid_more.fixture_points(offset=10)


@pytest.mark.parametrize("g,i,pt", MORE, ids=[edge_grid_more.name(g, i, pt) for g, i, pt in MORE])
def test_more_grid_trace(g, i, pt, params):
    rec, labels, journey = edge_grid_more.build(g, pt, BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert edge_grid_more.check(rec, labels, journey, r, BUNDLE, params, debug) == []
