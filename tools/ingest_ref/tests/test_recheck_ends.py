"""Rules A, B, E and H of the server re-check and the finish as a whole
(docs/plans/2026-12-23-server-recheck.md, sections 1 and 5): the tampered rides of the plan,
attacks on the whole finish, and each limit from both sides."""

import dataclasses

import pytest

from ingest_ref import checks
from ingest_ref.recheck_ends import EndLimits, end_stations, hold_s, path_meets_a_zone, rule_a0, rule_b, stations_pair
from ingest_ref.recheck_track import Limits, RideTrack

from privacy_ref.geo import Bundle

from recheck_rides import EXTRA, GPS, INTER, along, filtered, go, joined, placed, points_on, refusals, samples_on, stand


@pytest.fixture(scope="module")
def lim(cfg):
    return Limits.load(cfg)


@pytest.fixture(scope="module")
def ends(cfg):
    return EndLimits.load(cfg)


# ---- section 5: tampered rides. a1: Tel Aviv HaHagana to km 0.476, the airport km 10.554 to
# 11.413, Navon from km 53.533, Tunnel 3 from km 32.783 ---------------------------------
START, PLATFORM, F = 11500, 10950, 36480
SLOW_BEFORE_F = {
    "one gps sample": [(F, 20, GPS, 5)],
    "two gps samples": [(F - 120, 24, GPS, 5), (F, 24, GPS, 5)],
    "three gps samples without speeds": [(F - 240 + 120 * k, None, GPS, 5) for k in range(3)],
}


def run(m0, m1=53400, mps=30, dt=5):
    return go(m0, m1, mps, source=EXTRA, dt=dt)


TAMPERED = {
    "A0 300 s standing marked extrapolated": (["A0"], "coast", [
        go(71300, 74500), stand(74500, 300, source=EXTRA), go(74500, 80000, source=EXTRA), go(80000, 81100)]),
    "A0 a run beside an interpolated sample": (["A0"], "a1", [go(START, 36000), go(36000, 36400, source=INTER), run(36400)]),
    "A0 extrapolated samples only": (["A0"], "a1", [run(33950)]),
    "A1 a run to Hadera West": (["A1"], "coast", [go(71300, 80600), run(80600, 81100)]),
    "A2 F 21 km before Navon": (["A2"], "a1", [go(START, 32900), run(32900)]),
    "A2 3.5 km of open track before the airport": (["A2"], "a1", [run(10500, 7250), go(7100, 500)]),
    "A4 a run that turns back 100 m": (["A4", "A5"], "a1", [go(START, 36400), run(36400, 45000), run(44750)]),
    "A4 a run of 1 km that turns back 60 m": (["A4"], "a1", [go(START, 53033), run(53033, 53333), run(53120)]),
    "A5 a walk of 490 s marked as a run": (["A5"], "a1", [go(START, 52700), run(52700, mps=1.4)]),
    "A5 the same with a sample every second": (["A5"], "a1", [go(START, 52700), run(52700, mps=1.4, dt=1)]),
    "A5 a run that jumps ahead and stands 400 s": (["A5"], "a1", [
        go(START, 36400), run(36400, 53000, 50), stand(53000, 400, source=EXTRA), run(53000)]),
    "A5 a run that goes 5 m to and fro every second for 550 s": (["A5"], "a1", [
        go(START, F), [(36600 + k % 2 * 5, None, EXTRA, 1) for k in range(550)], run(36620)]),
    "B 600 s at 25 m/s without a fix before F": (["B"], "a1", [
        go(START, 21400), go(21400, F, 25, source=INTER), [(F, 20, GPS, 5)], run(36600)]),
    **{f"B {name} after 1,000 s without a fix": (["B"], "a1", [
        go(START, rows[0][0], 25, source=INTER), rows, run(36600, mps=25)]) for name, rows in SLOW_BEFORE_F.items()},
    # a rider without speeds who stood on the platform of the airport, or in traffic at Tunnel 3
    "B 130 s on a platform without speeds": (["B"], "a1", [
        go(500, PLATFORM), stand(PLATFORM, 130, None), go(PLATFORM, F, 40, None), run(36600)]),
    "B the same with a sample every second": (["B"], "a1", [
        go(500, PLATFORM), stand(PLATFORM, 130, None, dt=1), go(PLATFORM, F, 40, None, dt=1), run(36600)]),
    "B a stop of 300 s, then one fast fix": (["B"], "a1", [
        go(START, 36350), stand(36350, 300), [(F, 30, GPS, 5)], run(36600)]),
    "C a crawl every second without speeds before F": (["B", "C"], "a1", [
        go(START, 36000), go(36000, 36100, 1, None, dt=1), run(36250)]),
}


@pytest.mark.parametrize("name", TAMPERED)
def test_a_tampered_ride_is_refused_by_its_rule_alone(g, lim, ends, name):
    rules, line, stretches = TAMPERED[name]
    ride = RideTrack.place(g, samples_on(g, line, *stretches), lim)
    assert refusals(ride, ends) == rules and checks.recheck(ride, ends) == ("C3", None)
    if rules != ["A0"]:  # the same ride backwards
        last = ride.t[-1]
        back = [{**s, "t_offset_s": last - s["t_offset_s"]} for s in reversed(samples_on(g, line, *stretches))]
        assert refusals(RideTrack.place(g, back, lim), ends) == rules


def test_a_run_to_modiin_center_past_paatei_modiin(g, lim, ends):
    """E: gps samples in Paatei Modiin (to km 2.515) and F beyond it."""
    def ride(*modiin):
        return RideTrack.place(g, joined(g, ("a1", go(START, 24391, 25)), ("modiin", *modiin)), lim)
    past = ride(go(0, 2660, 25), run(2660, 6500, 25))
    assert refusals(past, ends) == ["E"] and checks.recheck(past, ends) == ("C3", None)
    # no gps sample in the zone, then F in front of it: the path of the run meets the zone
    assert "A3" in refusals(ride(go(0, 1430, 25), run(1430, 6500, 25)), ends)
    assert refusals(ride(go(0, 1430, 25)), ends) == []


def test_hamifratz_is_one_station(g, lim, ends):
    """H: out of the coast line's zone, over to the Emek line, 9 km out and back."""
    back = ("emek", go(720, 9000), go(9000, 700))
    ride = RideTrack.place(g, joined(g, ("coast", [(26440, 30, GPS, 5)]), back, dt=25), lim)
    assert refusals(ride, ends) == ["H"] and checks.recheck(ride, ends) == ("C3", None)
    apart = dataclasses.replace(lim, same_place=())
    ride = RideTrack.place(g, joined(g, ("coast", [(26440, 30, GPS, 5)]), back, dt=25), apart)
    assert stations_pair(ride, ends) == ("hamifratz-central", "hamifratz-central-emek")


def test_honest_rides_from_to_and_through_hamifratz(g, lim, ends):
    """The filter's own station pair, on both lines of the place and over their junction."""
    emek = go(0, 16100, 28)
    ways = {
        ("hamifratz-central", "yokneam"): points_on(g, "coast", stand(25800, 60), go(25800, 26360, 20)) + points_on(g, "emek", emek),
        ("haifa-center", "yokneam"): points_on(g, "coast", go(31000, 26360, 20)) + points_on(g, "emek", emek)}
    ways["yokneam", "hamifratz-central"] = ways["hamifratz-central", "yokneam"][::-1]
    ways["hamifratz-central", "yokneam", "emek"] = points_on(g, "emek", stand(206, 60), go(206, 16100, 28))
    for pair, way in ways.items():
        ride, = filtered(g, way)
        track = RideTrack.place(g, ride["samples"], lim)
        assert (ride["from_station"], ride["to_station"]) == pair[:2]
        assert checks.recheck(track, ends) == (None, pair[:2]), refusals(track, ends)


# ---- the finish as a whole ------------------------------------------------------------
def every_second(m0, m1, mps, field=None, source=GPS):
    return go(m0, m1, mps, field, source, dt=1)


ATTACKS = {  # name: (refused by, stretches on the coast line, Binyamina to Hadera West)
    "a walk all the way, every second, no speeds": ("CDG", [every_second(71300, 74900, 1.4), go(74900, 81100)]),
    "the same marked interpolated": ("CG", [every_second(71300, 74900, 1.4, source=INTER), go(74900, 81100)]),
    "one even walk marked interpolated": ("CG", [every_second(71300, 74800, 1, source=INTER)]),
    "a home beside the track, every second, 3 m of noise": ("CG", [
        go(71300, 77000), stand(77000, 1500, None, dt=1, noise=3), go(77000, 81100)]),
    "a home, 10 m of noise, every 5 s": ("CG", [go(71300, 77000), stand(77000, 1500, None, noise=10), go(77000, 81100)]),
    "a bike at 7.5 m/s, every second, no speeds": ("C", [every_second(71300, 73500, 7.5), every_second(73500, 81100, 30)]),
    "every second sample without a speed, at a stand": ("C", [
        go(71300, 77000), [(77000, (0, None)[k % 2], GPS, 1) for k in range(520)], go(77000, 81100)]),
    "one sample": ("", [[(71300, 30, GPS, 5)]]),
    "two samples, 600 s apart": ("C", [[(71300, 30, GPS, 600), (81100, 30, GPS, 5)][:1], [(75000, 30, GPS, 5)]]),
}


@pytest.mark.parametrize("name", ATTACKS)
def test_an_attack_on_the_whole_finish(g, lim, ends, name):
    rules, stretches = ATTACKS[name]
    ride = RideTrack.place(g, samples_on(g, "coast", *stretches), lim)
    names = refusals(ride, ends)
    assert set(rules) <= set(names) and names, names
    assert checks.recheck(ride, ends)[0] in ("C3", "C7")


# ---- the limits on a small network ----------------------------------------------------
def network(u_m, tunnel_from, q=None):
    """Line a, 100 km with a tunnel from tunnel_from to km 90; station P at km 1, the
    underground station U at u_m, Q where asked. Zones are 400 m to each side."""
    def station(name, m, underground=False):
        return {"id": name, "underground": underground, "on": [{"line": "a", "m": m, "zone_m": [m - 400, m + 400]}]}
    return Bundle.from_json({
        "geom_version": "test", "junctions": [],
        "lines": [{"id": "a", "length_m": 100000.0, "v": [[34.0, 32.0, 0.0], [35.0, 32.0, 100000.0]],
                   "tunnels_m": [[tunnel_from, 90000.0]]}],
        "stations": [station("p", 1000), *([station("q", q)] if q else []), station("u", u_m, True)]})


NET = network(40000, 10000)


def with_run(lim, f, *run_, g=NET, before=None):
    """A train from P to F at `f`, then extrapolated samples (seconds, metres) apart."""
    t, m = 1000, f
    rows = [(0, 1450, None, INTER)] + (before or [(t - 5 * k, f - 150 * k, 30, GPS) for k in (3, 2, 1, 0)])
    for seconds, metres in run_:
        t, m = t + seconds, m + metres
        rows.append((t, m, None, EXTRA))
    return placed(lim, rows, g)


def to(f, end, mps=30, dt=5):
    n = round((end - f) / (mps * dt))
    return [(dt, (end - f) / n)] * n


def test_a1_and_h_300_m_and_the_slack(lim, ends):
    assert refusals(with_run(lim, 30000, *to(30000, 39294)), ends) == []
    assert refusals(with_run(lim, 30000, *to(30000, 39293.9)), ends) == ["H"]

    def ride(first):
        return placed(lim, [(0, first, None, GPS), *along(5, 1800, (9, 5, 150, 30))], NET)
    assert "p" in end_stations(ride(1706), ends, False) and "p" not in end_stations(ride(1706.1), ends, False)


def test_h_leaves_out_a_station_with_a_sample_inside(lim, ends):
    def ride(inside):
        return placed(lim, [(0, 1450, 30, GPS), (5, 1400 - inside, 30, GPS), (10, 1700, 30, GPS)], NET)
    assert "p" in end_stations(ride(9.9), ends, False) and "p" not in end_stations(ride(10), ends, False)
    both = placed(lim, [(0, 1450, 30, GPS), (5, [("a", 1000), ("a", 3000)], 30, GPS)], NET)
    assert "p" in end_stations(both, ends, False)  # one kept position outside is enough


def test_a2_length_and_open_length(lim, ends):
    assert refusals(with_run(lim, 19994, *to(19994, 39500)), ends) == []
    assert refusals(with_run(lim, 19993.9, *to(19993.9, 39500)), ends) == ["A2"]
    near = network(30000, 23000)
    assert refusals(with_run(lim, 19994, *to(19994, 29500), g=near), ends) == []
    assert refusals(with_run(lim, 19993.9, *to(19993.9, 29500), g=near), ends) == ["A2"]


def test_a3_the_path_meets_no_other_zone(lim):
    ride = with_run(lim, 30000, g=network(40000, 10000, q=30000))
    assert path_meets_a_zone(ride, [("a", 30397, 39000)], "u") and not path_meets_a_zone(ride, [("a", 30397.1, 39000)], "u")
    assert path_meets_a_zone(ride, [("a", 39000, 30397)], "u") and not path_meets_a_zone(ride, [("a", 39000, 41000)], "u")
    assert path_meets_a_zone(ride, [("a", 29000, 29603)], "u") and not path_meets_a_zone(ride, [("b", 29000, 39000)], "u")


def test_a4_a_run_does_not_go_back(lim, ends):
    def ride(f, back):
        return with_run(lim, f, (5, 150), (1, -back), *to(f + 150 - back, 39500))
    assert refusals(ride(39000, 6), ends) == [] and refusals(ride(39000, 6.1), ends) == ["A4"]
    assert refusals(ride(30000, 6), ends) == [] and refusals(ride(30000, 6.1), ends) == ["A4", "A5"]  # no hold there


def test_a5_a_run_keeps_8_mps_but_for_the_hold(lim, ends):
    def ride(seconds):  # a stand of so many seconds at F, 30 m/s before and after it: 6 m of slack
        return with_run(lim, 30000, (seconds, 0), *to(30000, 39500))
    assert refusals(ride(1), ends) == [] and refusals(ride(2), ends) == ["A5"]
    assert hold_s(3600) == 0 and hold_s(900) == pytest.approx(15) and hold_s(0) == hold_s(-5) == pytest.approx(60)

    def short(seconds):  # 906 m to the platform: 15 s more
        return with_run(lim, 39094, (seconds, 0), *to(39094, 39590))
    assert refusals(short(16), ends) == [] and refusals(short(17), ends) == ["A5"]


def test_the_span_of_a_run(lim, ends):
    def ride(seconds):  # 40 steps of 30 s and one more
        step = 19500 / 41
        return with_run(lim, 20000, *[(30, step)] * 40, (seconds, step))
    assert refusals(ride(1), ends) == [] and refusals(ride(2), ends) == ["span"]


def test_e_a_gps_sample_in_a_station_before_the_target(lim, ends):
    g = network(40000, 10000, q=30000)

    def ride(inside):
        return with_run(lim, 30700, *to(30700, 39500), g=g, before=[
            (985, 30400 - inside, 30, GPS), (990, 30500, 30, GPS), (995, 30600, 30, GPS), (1000, 30700, 30, GPS)])
    assert refusals(ride(2.9), ends) == [] and refusals(ride(3), ends) == ["E"]


def test_b_the_chain_reaches_a_moving_group(lim, ends):
    def ride(*rows):  # rows before F: (seconds before F, metres before F, speed)
        return with_run(lim, 30000, *to(30000, 39500), before=[(1000 - t, 30000 - m, v, GPS) for t, m, v in rows])
    fast = [(35, 1050, 30), (30, 900, 30), (25, 750, 30)]
    assert rule_b(ride(*fast, (15, 450, None), (0, 0, None))) is None
    assert rule_b(ride(*fast, (15, 450, None), (0, 0, 8))) is None and rule_b(ride(*fast, (15, 450, None), (0, 0, 7.9)))
    assert rule_b(ride(*fast, (15, 450, 7.9), (0, 0, 30))) and rule_b(ride(*fast, (15, 450, 8), (0, 0, None))) is None
    assert rule_b(ride(*fast, (16, 450, None), (0, 0, None)))  # 16 s
    assert rule_b(ride(*fast[1:], (15, 450, None), (0, 0, None)))  # a group of two
    assert rule_b(ride((10, 54, 9), (5, 27, 9), (0, 0, 9))) is None  # 54 + 6 = 60 m
    assert rule_b(ride((10, 53.9, 9), (5, 27, 9), (0, 0, 9)))
    # without speeds: 106 m in 15 s are enough (106 + 6 = 8 * 14), and 5 m a second for 14 s are not

    def without(metres):
        return ride(*[(t, m + metres, v) for t, m, v in fast], (15, metres, None), (0, 0, None))
    assert rule_b(without(106)) is None and rule_b(without(105.9))
    assert rule_b(ride((25, 375, 30), (20, 225, 30), (15, 75, 30), *[(k, 5 * k, None) for k in range(14, -1, -1)]))


def test_b_a_group_that_was_cut_lies_at_the_other_end(lim, ends):
    def ride(first):  # two gps samples and a run, the ride's first sample `first` seconds before them
        rows = [(0, 34000, None, INTER), (first, 34300, None, GPS), (first + 5, 34450, None, GPS)]
        return placed(lim, rows + [(first + 5 + 5 * k, 34450 + 150 * k, None, EXTRA) for k in range(1, 33)], NET)
    assert rule_b(ride(15)) is None and rule_b(ride(16))
    alone = placed(lim, [(0, 34450, None, GPS), (5, 34600, None, EXTRA)], NET)
    assert rule_b(alone) is None


def test_a0_one_row_at_each_end(lim):
    def ride(sources):
        names = {"g": GPS, "i": INTER, "e": EXTRA}
        return placed(lim, [(5 * k, 5000 + 100 * k, None, names[c]) for k, c in enumerate(sources)], NET)
    for good in ("g", "eg", "gee", "eegigee", "igi", "iii"):
        assert rule_a0(ride(good)) is None, good
    for bad in ("e", "eee", "geg", "eige", "gie", "ei", "geeg", "egege", "iei"):
        assert rule_a0(ride(bad)), bad
