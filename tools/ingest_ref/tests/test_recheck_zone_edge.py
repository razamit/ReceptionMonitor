"""Stands at the edge of a station zone (ticket 0050, docs/plans/2026-12-24-server-recheck-zone-edge.md,
sections 1 and 2): the rides of the two reviewers and of the plan's checker, and each limit from both
sides. Random rides near edges are in test_recheck_random_edges.py, honest recordings in
test_recheck_honest_edges.py."""

import pytest

from ingest_ref import checks
from ingest_ref.recheck_ends import EndLimits, end_stations
from ingest_ref.recheck_legs import legs
from ingest_ref.recheck_track import Limits, RideTrack, Row

from recheck_rides import NETWORK, GPS, INTER, along, go, placed, refusals, refused_by, samples_on, stand

from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import load_params

A, B = 71300, 81100  # Binyamina's zone ends at km 71.175, Hadera West's starts at 81.236
IN, OUT = 73532, 74378  # Caesarea


@pytest.fixture(scope="module")
def lim(cfg):
    return Limits.load(cfg)


@pytest.fixture(scope="module")
def ends(cfg):
    return EndLimits.load(cfg)


@pytest.fixture(scope="module")
def finish(g, lim, ends):
    """The names of all rules that refuse a ride on the coast line. The other way round it is refused
    too, or passes too; which of C and D speaks for two stops depends on the one that comes second."""
    def of(*stretches):
        samples = samples_on(g, "coast", *stretches)
        back = [{**s, "t_offset_s": samples[-1]["t_offset_s"] - s["t_offset_s"]} for s in reversed(samples)]
        names, mirrored = (refusals(RideTrack.place(g, way, lim), ends) for way in (samples, back))
        assert bool(names) == bool(mirrored)
        return names
    return of


def to_and_fro(m, seconds, by, field=0, dt=5):
    return [(m + by * (k % 2), field, GPS, dt) for k in range(seconds // dt)]


# ---- the reviewers' rides, on the real track ----------------------------------------------
def on_the_way(m, *stands):
    """The train to m, the stands, and the train on: the next sample lies 150 m farther."""
    return go(A, m - 100), *stands, go(m + 150, B)


def test_a_long_stand_at_an_edge_on_the_way_is_refused(finish):
    for edge, inward in ((IN, 1), (OUT, -1)):
        for inside in (1, 1.5):
            for seconds in (190, 1150, 2000):
                for field in (0, None):
                    m = edge + inward * inside
                    assert finish(*on_the_way(m, stand(m, seconds, field))) == ["D"], (edge, inside, seconds, field)
        m = edge - 2 * inward  # 2 m before the zone the filter may see a track stop of up to 480 s
        assert finish(*on_the_way(m, stand(m, 1150)))[0] in ("C", "D")
        fast = [(m, 30, GPS, 5)]  # 2 m before the zone, on both sides of the stand
        before, after = (go(A, m), []) if inward > 0 else (go(A, m - 1000), go(m, B)[1:])
        assert finish(before, fast, stand(m, 460), fast, after or go(m + 1000, B)) == []


def test_a_long_stand_that_moves_a_little_is_refused(finish):
    for field in (0, None):
        assert finish(*on_the_way(IN - 1.7, to_and_fro(IN - 1.7, 3000, 3.4, field))) == ["D"]


def test_a_short_stand_at_an_edge_passes(finish):
    for m in (IN + 1, IN - 2, OUT - 1, OUT + 2):
        for field in (0, None):
            assert finish(*on_the_way(m, stand(m, 170, field))) == []


def test_a_stand_in_the_end_station_is_refused(finish, g, lim, ends):
    end, start = 81236, 71175
    for seconds in (10, 30, 1150):
        for inside in (1, 2):
            assert "H" in finish(go(A, end + inside), stand(end + inside, seconds + 5))
            assert "H" in finish(stand(start - inside, seconds + 5), go(start - inside, B))
    assert "H" in finish(go(A, end + 8), stand(end + 8, 180))  # 175 s, 8 m inside
    # one fast sample 1 m inside is no stand: the filter may have placed it outside
    assert finish(go(A, end + 1), [(end + 1, 30, GPS, 5)]) == []


def test_two_track_stops_of_which_the_first_touches_a_zone(finish):
    m = IN - 1
    # the first ends on fast samples 2 m before the zone, the next sample lies past the whole zone
    first = [go(A, m - 100), stand(m, 465), [(m, 30, GPS, 15)]]
    assert finish(*first, go(OUT + 100, 77000), stand(77000, 465), go(77000, B)) in (["C"], ["D"])
    assert finish(*first, [(IN + 300, 30, GPS, 15)], go(OUT + 100, 77000), stand(77000, 465), go(77000, B)) == []


# ---- the checker's rides --------------------------------------------------------------------
def timed(g, rows):
    """A recording from rows (t_ms, m on the coast line, speed or None)."""
    ticks = []
    for t, m, speed in rows:
        lat, lon = g.latlon(("coast", m))
        fix = {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": t, "mock": False}
        ticks.append({"t_ms": t, "fix": fix if speed is None else {**fix, "speed_mps": float(speed)}})
    return {"filter_version": 1, "geom_version": g.geom_version, "wall_ms_at_t0": 1798000000000, "ticks": ticks}


def test_177_s_in_the_zone_with_ticks_under_half_a_second_pass(g, lim, ends):
    """The plan check, finding 1. Fixes without a speed go to and fro inside Caesarea at 9 m/s, stand for
    2 s, and leave by two fast steps, the last one of 0.29 s and outside the zone. All of them together
    are slow for certain, which is why the rule asks single steps. The filter publishes the ride."""
    seen = 0
    for phase in range(0, 1000, 50):  # where the whole seconds fall
        rows = [(5000 * k, OUT - 200 - 150 * (23 - k), 30) for k in range(24)]
        t = rows[-1][0] + phase
        for k in range(35):
            t += 5000
            rows.append((t, OUT - 43.4 - 45 * (k % 2), None))
        for ms, metres in ((2000, 2.5), (5000, 41.0), (290, 2.4)):
            t, m = t + ms, rows[-1][1] + metres
            rows.append((t, m, None))
        rows += [(t + 5000 * k, m + 150 * k, 30) for k in range(1, 52)]
        ride, = filter_recording(timed(g, rows), g, load_params())["rides"]
        track = RideTrack.place(g, ride["samples"], lim)
        assert checks.recheck(track, ends) == (None, (ride["from_station"], ride["to_station"])), refusals(track, ends)
        inside = [s for s in ride["samples"] if OUT - 201 <= s["m"] <= OUT]
        assert inside[-1]["t_offset_s"] - inside[0]["t_offset_s"] == 177
        last = next(i for i, s in enumerate(ride["samples"]) if s["m"] > OUT)
        row = Row(lim)
        whole = [row.add(track.step(i, i + 1)) for i in range(last - 2, last + 1)]
        assert not track.slow(last - 1, last) and not track.slow(last, last + 1)  # outside, or on the way there
        seen += whole == [True, True, False]
    assert seen > 0  # for some phases the steps are slow only as a row


def test_a_stand_in_kiryat_motzkin_before_kiryat_haim(g, lim, ends):
    """The one place where another stand passes at an end: up to 180 s in the nearer of two stations 207 m
    apart. The ride then goes to the farther one."""
    zones = {st.id: on["zone_m"] for st in g.stations for on in st.on if on["line"] == "coast"}
    motzkin, haim = next(z for sid, z in zones.items() if "motzkin" in sid), next(z for sid, z in zones.items() if "haim" in sid)
    near, far = (motzkin[1], haim[0]) if motzkin[1] < haim[0] else (motzkin[0], haim[1])
    way = 1 if far > near else -1
    assert abs(far - near) == 207
    akko = max(z[1] for z in zones.values() if z[1] < min(near, far) - 900) if way > 0 else min(
        z[0] for z in zones.values() if z[0] > max(near, far) + 900)

    def ride(inside, seconds):
        m = near - way * inside
        rows = go(akko + way * 50, m - way * 100), stand(m, seconds + 5)
        return RideTrack.place(g, samples_on(g, "coast", *rows), lim)
    for inside in (1, 50):
        names = refusals(ride(inside, 175), ends)
        check, pair = checks.recheck(ride(inside, 175), ends)
        assert names == [] and check is None and "haim" in pair[1], names
        assert refusals(ride(inside, 185), ends) == ["D"]


# ---- the limits, on the small network (zones to 1,400, 19,600 to 20,400 and 39,600 to 40,400) ---
FAST = (4, 5, 150, 30)
NETWORK_LINE = {"id": "a", "length_m": 100000.0, "v": [[34.0, 32.0, 0.0], [35.0, 32.0, 100000.0]]}


def through_q(lim, *steps, first=19601, after=None):
    """A train to `first`, steps (count, seconds, metres, speed) from there, and the train on. The
    speeds next to them are fast, so the steps and their neighbours are one part. One slow speed field
    in the train keeps the chain from the start away from them."""
    rows = along(0, first - 900, (1, 5, 150, 0), FAST, (1, 5, 150, 30), *steps)
    t, m = rows[-1][:2]
    return placed(lim, rows + along(t + 5, (after or m + 150), FAST))


def test_the_180_s_hold_at_the_edge(lim):
    """From the first to the last sample of the slow steps, wherever in the grown zone they lie."""
    def ride(seconds, m=19601, speed=0):
        n, rest = divmod(seconds, 5)
        return through_q(lim, (n, 5, 0, speed), *([(1, rest, 0, speed)] if rest else []), first=m, after=21000)
    for m in (19597, 19601, 20399, 20403):
        assert refused_by(ride(180, m)) == ""
        assert "D" in refused_by(ride(1000, m, None)) and "D" in refused_by(ride(1000, m)), m
    assert "C" in refused_by(ride(1000, 19596))  # out of the grown zone: the steps are no stands
    # with a stretch over the whole zone behind it the part is no track stop: 180 s and not a second more
    assert refused_by(ride(183, 19601)) == "D"


def test_a_step_of_26_m_in_5_s_is_the_first_that_can_be_a_train(lim):
    """26 + 6 = 8 * 4. A train against the chainage stands 24 m inside for 177 s and leaves by a step to 2 m
    before the edge. When that step is slow for certain, its last sample is in the station too: 182 s."""
    def ride(by):
        rows = along(0, 21000, (4, 5, -150, 30)) + [(t, 19598 + by, 0, GPS) for t in (*range(25, 200, 5), 202)]
        return placed(lim, rows + [(207, 19598, 0, GPS)] + along(212, 19400, (4, 5, -150, 30)))
    assert refused_by(ride(25.9)) == "D" and refused_by(ride(26.1)) == ""


def test_the_edge_and_deeper_in_one_part_add_up(lim):
    def ride(*middle):  # 100 s 1 m inside the edge, 100 s 50 m inside
        return through_q(lim, (20, 5, 0, 0), *middle, (20, 5, 0, 0), after=21000)
    assert refused_by(ride((1, 5, 49, 0))) == "D"
    assert refused_by(ride((3, 5, 50, 30))) == ""  # a moving group between them: two parts


def test_a_track_stop_at_the_exit_edge(lim):
    """Up to 3 m inside it may be a track stop that the phone placed outside, and then 480 s hold."""
    def ride(seconds, m=20398):  # from the fast sample before the stand to the one after it
        n, rest = divmod(seconds - 5, 5)
        steps = [(n, 5, 0, 0), *([(1, rest, 0, 0)] if rest else []), (1, 5, 100, 30)]
        before = placed_group(m)
        t, at = before[-1][:2]
        return placed(lim, before + along(t, at, *steps, FAST)[1:])

    def placed_group(m):  # three fast samples of which the last one lies at m
        return [(0, m - 19000, 30, GPS), (15, m - 60, 30, GPS), (20, m - 30, 30, GPS), (25, m, 30, GPS)]
    assert refused_by(ride(480)) == "" and refused_by(ride(481)) == "D"
    assert refused_by(ride(480, 20397)) == "D"  # 3 m inside is surely inside


def test_fast_fixes_without_a_speed_are_no_stand(lim):
    """600 s to and fro over the edge at 8 m/s, which the filter publishes."""
    rows = along(0, 18990, FAST) + [(20 + 2 * k, 19592 + 16 * (k % 2), None, GPS) for k in range(1, 301)]
    ride = placed(lim, rows + along(625, 21000, FAST))
    assert refused_by(ride) == "" and legs(ride).stood == frozenset()


def test_a_step_that_is_no_stand(lim):
    """Longer than 15 s, in two stations at once, or chain with a speed: it holds nothing."""
    def stood(*rows, g=NETWORK):
        return legs(placed(lim, rows, g)).stood
    assert stood((0, 1402, 0, GPS), (15, 1402, 0, GPS)) == {"p"} and stood((0, 1402, 0, GPS), (16, 1402, 0, GPS)) == set()
    assert stood((0, 1402, 0, GPS), (15, 1404, 0, GPS)) == set()  # one sample outside the 3 m
    touching = Bundle.from_json({
        "geom_version": "test", "junctions": [], "lines": [NETWORK_LINE], "stations": [
            {"id": sid, "underground": False, "on": [{"line": "a", "m": (lo + hi) / 2, "zone_m": [lo, hi]}]}
            for sid, lo, hi in (("p", 600, 1400), ("next", 1400, 2200))]})
    for m, station in ((1396, {"p"}), (1398, set()), (1402, set()), (1404, {"next"})):
        assert stood((0, m, 0, GPS), (15, m, 0, GPS), g=touching) == station, m
    assert stood((0, 1402, 9, GPS), (15, 1402, 9, GPS)) == set()  # one group, no part


def test_h_leaves_out_a_station_with_a_stand_at_its_edge(lim, ends):
    def ride(*rows):  # the first samples of a ride from P
        return placed(lim, [*rows, *along(rows[-1][0] + 5, 1600, FAST)])

    def from_p(*rows):
        return "p" in end_stations(ride(*rows), ends, False)
    assert from_p((0, 1397.1, 30, GPS)) and not from_p((0, 1397, 30, GPS))
    assert from_p((0, 1397.1, None, INTER)) and not from_p((0, 1397, None, INTER))
    assert not from_p((0, 1399, 0, GPS), (5, 1399, 0, GPS), (10, 1399, 0, GPS))
    assert from_p((0, 1404, 0, GPS), (5, 1404, 0, GPS), (10, 1404, 0, GPS))  # C asks there


def test_h_lets_a_track_stop_at_the_edge_stand_by_its_own_seconds(lim, ends):
    def ride(seconds):  # a fast sample 1 m inside P, a stand there, the train
        n, rest = divmod(seconds - 5, 5)
        steps = [(n, 5, 0, 0), *([(1, rest, 0, 0)] if rest else []), (1, 5, 100, 30), FAST]
        return along(0, 1399, *steps)
    for seconds, passes in ((470, True), (480, True), (481, False)):
        assert ("p" in end_stations(placed(lim, ride(seconds)), ends, False)) == passes, seconds
    # H does not add earlier stops: that is for C
    first = along(0, 5000, FAST, (60, 5, 0, 0), (1, 5, 100, 30), FAST)
    t = first[-1][0]
    last = [(t + 1000 - s, 21000 - m, v, src) for s, m, v, src in reversed(ride(300))]  # to 19,601
    track = placed(lim, first + last)
    assert "q" in end_stations(track, ends, True) and refused_by(track) == "D"
