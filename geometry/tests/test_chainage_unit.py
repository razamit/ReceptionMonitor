"""Chainage and segmenting on small hand-made lines (no OSM data needed)."""

import math

import pytest

from rmgeo.chainage import LineRef
from rmgeo.features import flag_ranges, segments
from rmgeo.line_router import free_run, remove_loops


def test_chainage_of_an_l_shaped_line():
    ref = LineRef("t", [(0, 0), (1000, 0), (1000, 500)])
    assert ref.length_m == pytest.approx(1500)
    assert ref.project(500, 10) == pytest.approx((500, 10))
    assert ref.project(1010, 250) == pytest.approx((1250, 10))
    assert ref.point_at(1250) == pytest.approx((1000, 250))
    # Points before the start or past the end clamp to the ends.
    assert ref.project(-50, 0)[0] == pytest.approx(0)
    assert ref.point_at(9999) == pytest.approx((1000, 500))


def test_segments_are_1km_and_cover_the_line():
    ref = LineRef("x", [(0, 0), (2500, 0)])
    segs = segments(ref, tunnels=[(900, 1100)])
    assert [s["segment_id"] for s in segs] == ["x-0", "x-1", "x-2"]
    assert [s["length_m"] for s in segs] == [1000, 1000, 500]
    assert sum(s["length_m"] for s in segs) == pytest.approx(ref.length_m)
    assert segs[0]["tunnel_share"] == pytest.approx(0.1)
    assert segs[1]["tunnel_share"] == pytest.approx(0.1)
    assert segs[2]["tunnel_share"] == 0
    assert segs[2]["km_end"] == 2.5


def test_flag_ranges_join_short_gaps():
    ref = LineRef("y", [(0, 0), (100, 0), (110, 0), (300, 0), (400, 0)])
    assert flag_ranges(ref, [True, False, True, False]) == [(0, 300)]
    assert flag_ranges(ref, [True, False, False, True]) == [(0, 100), (300, 400)]


def test_remove_loops_cuts_dead_end_detours():
    assert remove_loops([1, 2, 3, 4, 3, 2, 5]) == [1, 2, 5]
    assert remove_loops([1, 2, 3]) == [1, 2, 3]


def test_free_run_cuts_shared_start_and_ignores_crossings():
    coords = [(i * 100.0, 0.0) for i in range(30)]
    flags = [True] * 10 + [False] * 20
    flags[20] = True  # a crossing, 1 vertex long
    s, e, warnings = free_run(coords, flags)
    assert (s, e) == (9, 29)
    assert warnings == []


def test_segment_geometry_length_matches():
    ref = LineRef("z", [(0, 0), (700, 700), (1400, 0)])
    for seg in segments(ref, []):
        xs = seg["geom_itm"]
        length = sum(math.dist(a, b) for a, b in zip(xs, xs[1:]))
        assert length == pytest.approx(seg["length_m"], abs=0.2)
