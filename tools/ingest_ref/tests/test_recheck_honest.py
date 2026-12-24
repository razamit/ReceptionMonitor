"""The server re-check on honest rides: recordings through the privacy filter, trains over every
junction, and the stored expected rides. None may be refused, but the crawl of ticket 0032, and
the server finds the filter's own station pair."""

import json
import time

import pytest

from ingest_ref import checks
from ingest_ref.config import load_config
from ingest_ref.paths import SCHEMA
from ingest_ref.recheck_ends import EndLimits
from ingest_ref.recheck_legs import slow_stretch_s
from ingest_ref.recheck_track import Limits, RideTrack, kept_lines, parts

from recheck_rides import EXTRA, GPS, INTER, filtered, go, points_on, recording, refusals, refused_by, stand

from privacy_ref.geo import Bundle, along as path_at  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import load_params  # noqa: E402
from privacy_ref.properties import slow_stretch_s as filter_slow_stretch_s  # noqa: E402


@pytest.fixture(scope="module")
def lim(cfg):
    return Limits.load(cfg)


@pytest.fixture(scope="module")
def ends(cfg):
    return EndLimits.load(cfg)


# ---- honest rides through the filter --------------------------------------------------
def honest(g, lim, points, **kw):
    """The filter's rides of a recording; the finish lets each pass with the filter's stations."""
    rides = filtered(g, points, **kw)
    tracks = [RideTrack.place(g, r["samples"], lim) for r in rides]
    ends = EndLimits.load(load_config())
    for r, track in zip(rides, tracks):
        assert checks.recheck(track, ends) == (None, (r["from_station"], r["to_station"])), refusals(track, ends)
    return tracks


BEFORE, AFTER = go(70700, 77000), go(77000, 81900)
NETANYA = 95438


def test_honest_stand_at_a_signal(g, lim):
    for seconds, jitter_ms in ((60, 900), (300, 900), (400, 900), (465, 40)):
        way = points_on(g, "coast", BEFORE, stand(77000, seconds, noise=8), AFTER)
        rides = honest(g, lim, way, jitter_ms=jitter_ms)
        assert len(rides) == 1 and any(p.between for p in parts(rides[0]))


def test_honest_stands_at_signals_on_both_sides_of_a_station(g, lim):
    way = points_on(g, "coast", go(70700, 72500), stand(72500, 380), go(72500, 73900), stand(73900, 150),
                    go(73900, 76000), stand(76000, 380), go(76000, 81900))
    assert len(honest(g, lim, way, jitter_ms=900)) == 1


def test_honest_crawl_into_and_out_of_a_station(g, lim):
    way = points_on(g, "coast", go(70700, 73600), go(73600, 73900, 6), stand(73900, 45),
                    go(73900, 74300, 6), go(74300, 81900))
    assert len(honest(g, lim, way)) == 1


def test_honest_tunnel(g, lim):
    dark = [(None, None, None, 5)]
    way = points_on(g, "coast", go(70700, 74600), dark * 40, go(80600, 81900))
    ride, = honest(g, lim, way, jitter_ms=900)
    assert ride.source.count(INTER) >= 40
    # and a run into the underground station: the airport to Navon, both ways
    way = points_on(g, "a1", go(10600, 34000, 40), go(34000, 36600, 20), dark * 220)
    for points in (way, way[::-1]):
        ride, = honest(g, lim, points, jitter_ms=900)
        assert ride.source.count(EXTRA) > 50


def test_honest_runs_slower_than_8_mps(g, lim, ends):
    """F7 step 5 fits a slow speed to a run under 480 m, shorter than the braking distance of
    the train's own speed. Rule A5 allows it, and C7 too, with a track stop of 460 s before it."""
    slow = []
    for back in (10, 40, 60):  # F in front of the airport's zone, 388 m before its platform
        f = 10554 - back
        for mps in (58, 60):
            for dark in (57, 60, 64):
                fast = [("a1", f - (13 - k) * 5 * mps, mps) for k in range(14)]
                stop = [("a1", 5700 + 2 * k, 0.5) for k in range(92)]
                way = [*[("a1", m, 30) for m in range(300, 5700, 150)], *stop, *[
                    ("a1", m, 30) for m in range(5900, int(fast[0][1]), 150)], *fast, *[None] * dark]
                for points in (way, way[::-1]):
                    debug = []
                    rides = filter_recording(recording(g, points, dark_ms=1000, jitter_ms=0), g, load_params(), None, debug)["rides"]
                    for r, d in zip(rides, debug):
                        track = RideTrack.place(g, r["samples"], lim)
                        assert checks.recheck(track, ends) == (None, (r["from_station"], r["to_station"]))
                        if EXTRA in track.source and (v := min(f7["v"] for f7 in d["f7"])) < 8:
                            slow.append((v, slow_stretch_s(track)))
    assert len(slow) >= 10 and min(slow)[0] < 7.5 and max(seconds for _, seconds in slow) >= 460, slow


def test_honest_cut_first_and_last_leg(g, lim):
    """Platform and home before and after the train, and a recording that begins and ends just
    inside the zones, so that F6 cuts a moving group to one or two samples."""
    for first, last in ((stand(70690, 900, 1, noise=15), stand(NETANYA, 600, 1, noise=15)),
                        (go(71100, 71200, 9), go(NETANYA, NETANYA + 100, 9))):
        for mps in (16, 31, 44):
            way = points_on(g, "coast", first, go(first[-1][0], last[0][0], mps), last)
            assert len(honest(g, lim, way)) == 1


def test_honest_fixes_without_a_speed(g, lim):
    train = go(70700, 81900, 24)
    for keep in (lambda k: k % 4, lambda k: k % 9 < 3, lambda k: not 30 < k < 40):
        way = [(m, v if keep(k) else None, s, dt) for k, (m, v, s, dt) in enumerate(train)]
        assert len(honest(g, lim, points_on(g, "coast", way), jitter_ms=900)) == 1
    dark = [(None, None, None, 5)]
    # a chain without speeds before a run
    way = points_on(g, "a1", go(10600, 34000, 40), go(34000, 36450, 15), go(36450, 36650, 15, None), dark * 220)
    ride, = honest(g, lim, way)
    assert ride.speed[max(ride.gps)] is None and ride.source[-1] == EXTRA


def test_honest_ride_without_a_gps_sample(g, lim):
    """Caesarea to Hadera West with fixes in the two zones only."""
    for mps in (18, 20, 22):
        for phase in range(5):
            way = go(73540 + phase * 20, 82060, mps)
            points = [("coast", m, mps) if m <= 74378 or m >= 81236 else None for m, *_ in way]
            ride, = honest(g, lim, points)
            assert set(ride.source) == {INTER}


def test_honest_positions_near_a_junction(g, lim):
    """A train over every junction, each way it can go, at 5 decimals. Every third fix is
    missing, and a third of the positions have no speed."""
    rides = both = 0
    for a, am, b, bm in g.junctions:
        for from_m in (am - 3000, am + 3000):
            for to_m in (bm - 3000, bm + 3000):
                if not (0 <= from_m <= g.by_id[a].length_m and 0 <= to_m <= g.by_id[b].length_m):
                    continue
                length, stretches, _ = g.step((a, from_m), (b, to_m))
                for mps in (8.3, 31):
                    for phase in (0.0, 0.31, 0.77):
                        rows, k = [], 0
                        while (s := (k + phase) * 5 * mps) <= length:
                            lat, lon = g.latlon(path_at(stretches, s))
                            row = {"t_offset_s": 5 * k, "lat": round(lat, 5), "lon": round(lon, 5),
                                   "loc_source": INTER if k % 3 == 1 else GPS}
                            if k % 9 not in (1, 2, 3, 4):
                                row["speed_mps"] = mps
                            rows.append(row)
                            k += 1
                        ride = RideTrack.place(g, rows, lim)
                        assert refused_by(ride) == "", (a, b, from_m, to_m, mps, phase)
                        rides, both = rides + 1, both + sum(len(k) > 1 for k in ride.kept)
    assert rides > 100 and both > 20


def test_a_point_beside_two_lines_keeps_both(g, lim):
    lat, lon = g.latlon(("ayalon", 6188.0))
    kept = dict(kept_lines(g, round(lat, 5), round(lon, 5), lim.line_tol_m))
    assert set(kept) == {"ayalon", "a1"} and abs(kept["ayalon"] - 6188) < 1
    assert len(kept_lines(g, *g.latlon(("coast", 77000.0)), lim.line_tol_m)) == 1


def test_a_long_crawl_with_a_fast_speed_field_is_refused_by_c7_alone(g, lim):
    """Ticket 0032: the filter keeps it. Up to 600 s it passes."""
    def rides(seconds):
        way = points_on(g, "coast", go(70700, 74600), go(74600, 74600 + 7.5 * seconds, 7.5, 8.2),
                        go(74600 + 7.5 * seconds, 81900, 25))
        return [refused_by(RideTrack.place(g, r["samples"], lim)) for r in filtered(g, way)]
    assert rides(590) == [""] and rides(700) == ["G"]


# ---- the stored rides -----------------------------------------------------------------
def stored_rides():
    """(case, bundle, samples with the filter's own line and m, stations) of every expected ride."""
    folder, bundles = SCHEMA / "fixtures" / "privacy", {}
    for path in sorted((folder / "cases").glob("*.json")):
        case = json.loads(path.read_text())
        name = case["case"]["geometry"]
        if name not in bundles:
            real = name.startswith("20")
            bundles[name] = checks.bundle(name) if real else Bundle.load(folder / "geometry" / f"{name}.json")
        for ride in case["expected"]["rides"]:
            keys = ("tick", "t_offset_s", "lat", "lon", "loc_source", "line", "m", "accuracy_m", "speed_mps")
            yield path.stem, name, bundles[name], [
                {k: v for k, v in zip(keys, row) if v is not None} for row in ride["samples"]], (
                    ride["from_station"], ride["to_station"])


def test_no_stored_expected_ride_is_refused(lim, ends):
    params = json.loads((SCHEMA / "params.json").read_text())["filter"]
    count, refused, start = {"real": 0, "synthetic": 0, "with a run": 0}, [], time.time()
    for case, name, bundle, samples, pair in stored_rides():
        ride = RideTrack.place(bundle, samples, lim)
        for s, kept in zip(samples, ride.kept):  # the filter's own line is always kept
            assert any(line == s["line"] and abs(m - s["m"]) < lim.position_tol_m for line, m in kept), (case, s)
        assert slow_stretch_s(ride) <= filter_slow_stretch_s(samples, ride.g, params) + 60, case
        if checks.recheck(ride, ends) != (None, pair):
            refused.append((case, pair, checks.recheck(ride, ends), refusals(ride, ends)))
        count["with a run"] += EXTRA in ride.source
        count["real" if name.startswith("20") else "synthetic"] += 1
    print(count, f"{time.time() - start:.0f} s")
    assert refused == []
    assert count["real"] >= 488 and count["synthetic"] >= 150
