"""Decision 24 on the real bundle: honest rides with a stop or a crawl on open track are
published whole, and walks along the track are not. make_fixtures runs every walk; this
is a slice the stored fixtures do not hold (every 23rd trace from trace 12)."""

import pytest

from gen import edge_track_stop, edge_track_walk
from gen.edge_recheck import BIN, COAST, HOF, Trace
from gen.edge_track_stop import M
from gen.motion import Path
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, ni4, slow_stretch_s

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))
WALKS = edge_track_walk.fixture_points(offset=12)


@pytest.mark.parametrize("c", edge_track_stop.CASES, ids=[c["id"] for c in edge_track_stop.CASES])
def test_track_stop_case(c, params):
    rec, _, check = edge_track_stop.build(c, BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert check(r), ([(x["from_station"], x["to_station"]) for x in r["rides"]], r["legs"])
    assert check_invariants(rec, BUNDLE, params, r) == []
    assert ni4(rec, BUNDLE, params, r, debug) == []


@pytest.mark.parametrize("i,pt", WALKS, ids=[edge_track_walk.name(i, pt) for i, pt in WALKS])
def test_walk_trace(i, pt, params):
    rec, labels, journey = edge_track_walk.build(pt, BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert edge_track_walk.check(rec, labels, journey, r, BUNDLE, params, debug) == []


@pytest.mark.parametrize("seconds,published", [(120, 120), (440, 440), (480, 0), (600, 0)])
def test_residual_is_bounded(seconds, published, params):
    """The known residual (plan section 4): a car from zone to zone that stops beside the
    track. Its stop is published up to f5_track_stop_max_s, never longer."""
    rec, labels, _ = edge_track_walk.build(("binyamina", "car_walk_car", 1.0, seconds, 10.0), BUNDLE, GEOM)
    r = filter_recording(rec, BUNDLE, params)
    walk = [s["tick"] for x in r["rides"] for s in x["samples"] if labels[s["tick"]] == "walk"]
    assert 5 * len(walk) == published


@pytest.mark.parametrize("seconds,lateral,published", [(300, 10, 300), (450, 27, 450), (480, 10, 0), (300, 30, 0)])
def test_residual_holds_for_a_rider_who_goes_on_by_car(seconds, lateral, published, params):
    """The same residual after a real train ride: Hof HaCarmel to Binyamina, 60 s there, a
    car beside the track from Binyamina's zone, a stop, the car on to the next zones.
    Published up to f5_track_stop_max_s, within 28 m (20 m plus the accuracy, 8 m)."""
    m_stop, m_to = edge_track_walk._open_gap(BUNDLE, BIN)
    tr = Trace(BUNDLE)
    tr.at(COAST, M[HOF], 8, "platform", 60)
    edge_track_stop.Driver(tr, Path(BUNDLE, [(COAST, M[HOF], M[BIN])])).run()
    tr.at(COAST, M[BIN], 8, "platform", 60)
    tr.move(Path(BUNDLE, [(COAST, M[BIN], m_stop)]), 20.0, 20, "vehicle")
    tr.at(COAST, m_stop, lateral, "home", seconds)
    edge_track_walk._car(tr, m_stop, 1, 20.0, m_to - m_stop)
    rec, labels = tr.recording(GEOM)
    r = filter_recording(rec, BUNDLE, params)
    assert 5 * sum(labels[s["tick"]] == "home" for x in r["rides"] for s in x["samples"]) == published


def test_slow_stretch_reference():
    """C7: consecutive slow steps outside the stations; a stop in a zone does not count."""
    p = {"f4_min_speed_mps": 8}
    open_track = [{"line": "coast", "m": 60000.0 + m, "t_offset_s": t}
                  for t, m in ((0, 0), (5, 150), (10, 160), (15, 170), (20, 210), (25, 220))]
    assert slow_stretch_s(open_track, BUNDLE, p) == 10  # 5 to 15; 40 m in 5 s is not slow
    at_station = [{"line": "coast", "m": 70688.0, "t_offset_s": t} for t in (0, 5, 10)]
    assert slow_stretch_s(at_station, BUNDLE, p) == 0


def test_same_place_is_harmless_when_the_bundle_has_one_id(params):
    groups = params["filter"]["f6_same_place"]
    view = BUNDLE.same_place(groups)
    assert len(view.stations) == len(BUNDLE.stations) - 1
    st = next(s for s in view.stations if s.id == "hamifratz-central")
    assert [on["line"] for on in st.on] == ["coast", "emek"]
    assert view.same_place(groups) is view
