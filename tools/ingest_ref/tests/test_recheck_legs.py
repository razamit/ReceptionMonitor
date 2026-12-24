"""Rules C, D, F and G of the server re-check (docs/plans/2026-12-23-server-recheck.md,
sections 1 and 5): the tampered rides of the plan and each limit from both sides. Honest rides
are in test_recheck_honest.py, the comparison with a slow model in test_recheck_random.py."""

import dataclasses

import pytest

from ingest_ref.recheck_legs import chain_steps, held_times, slow_stretch_s
from ingest_ref.recheck_track import Limits, RideTrack, Row, Step, moving_groups, parts

from recheck_rides import EXTRA, GPS, INTER, along, go, placed, refused_by, samples_on, stand


@pytest.fixture(scope="module")
def lim(cfg):
    return Limits.load(cfg)


# ---- section 5: tampered rides, Binyamina (zone to km 71.175) to Hadera West (from km 81.236)
# past Caesarea (km 73.532 to 74.378) ---------------------------------------------------
A, B = 71300, 81100
CAESAREA = 73900
TAMPERED = {
    "C 600 s at 1 m/s": ("C", [go(A, 77000), go(77000, 77600, 1), go(77600, B)]),
    "C 490 s slow": ("C", [go(A, 77000), go(77000, 77490, 1), go(77490, B)]),
    "C two of 300 s": ("C", [go(A, 76000), go(76000, 76300, 1), go(76300, 78000), go(78000, 78300, 1), go(78300, B)]),
    "C a bike into a zone": ("C", [go(A, 72900), go(72900, 73800, 5), go(73800, B)]),
    "C a taxi, 600 s without a fix": ("C", [go(A, 77000), [(77000, 9, GPS, 600)], go(79000, B)]),
    "C an e-bike at 6.9 m/s without speeds": ("C", [go(A, 75000, field=None), go(75000, 79000, 6.9, None),
                                                    go(79000, B, field=None)]),
    "C 200 s of it, then 50 m/s": ("C", [go(A, 75000, field=None), go(75000, 76380, 6.9, None),
                                         go(76380, B, 50, None)]),
    "C 60 s of slow interpolated samples first": ("C", [go(A, 71360, 1, source=INTER), go(71360, B)]),
    "C no gps sample, 7 m/s": ("C", [go(A, 75300, 7, source=INTER)]),
    "D 300 s on a platform": ("D", [go(A, CAESAREA), stand(CAESAREA, 300), go(CAESAREA, B)]),
    "D 2,400 s in a zone without speeds": ("D", [go(A, CAESAREA, field=None), stand(CAESAREA, 2400, None, noise=20),
                                                 go(CAESAREA, B, field=None)]),
    "D the same with a sample every second": ("D", [go(A, CAESAREA, field=None),
                                                    stand(CAESAREA, 2400, None, dt=1, noise=3),
                                                    go(CAESAREA, B, field=None)]),
    "D a walk in the zone, every second, without speeds": (
        "D", [go(A, 73600, field=None), *[go(*way, 1.4, None, dt=1) for _ in range(2) for way in
                                         ((73600, 74100), (74100, 73600))], go(73600, B, field=None)]),
    "F 300 s standing marked interpolated, then fast": ("F", [go(A, 74500), stand(74500, 300, source=INTER),
                                                              go(74500, 80000, source=INTER), go(80000, B)]),
    "G 660 s at 1 m/s with a speed field of 9": ("G", [go(A, 77000), go(77000, 77660, 1, 9), go(77660, B)]),
}


@pytest.mark.parametrize("name", TAMPERED)
def test_a_tampered_ride_is_refused_by_its_rule_alone(g, lim, name):
    rule, stretches = TAMPERED[name]
    ride = RideTrack.place(g, samples_on(g, "coast", *stretches), lim)
    assert refused_by(ride) == rule


HONEST_NEIGHBOURS = {
    "the train": [go(A, B)],
    "the train without speeds": [go(A, B, field=None)],
    "465 s slow at a signal": [go(A, 77000), go(77000, 77460, 1), go(77460, B)],
    "175 s on a platform": [go(A, CAESAREA), stand(CAESAREA, 175), go(CAESAREA, B)],
    "590 s at 1 m/s with a speed field of 9": [go(A, 77000), go(77000, 77590, 1, 9), go(77590, B)],
    "no gps sample": [go(A, B, source=INTER)],
    "300 s without a fix": [go(A, 73000), [(73000, 30, GPS, 5)], go(73116.5, 80000, 23.3, source=INTER), go(80000, B)],
}


@pytest.mark.parametrize("name", HONEST_NEIGHBOURS)
def test_a_ride_beside_the_tampered_ones_passes(g, lim, name):
    ride = RideTrack.place(g, samples_on(g, "coast", *HONEST_NEIGHBOURS[name]), lim)
    assert refused_by(ride) == ""


# ---- each limit, at it and just over (line a of the test network, zones to 1,400, 19,600 to
# 20,400 and 39,600 to 40,400) ----------------------------------------------------------
FAST = (4, 5, 150, 30)


def stop(seconds, metres=0, step=15):
    """A stop between two moving samples that are `seconds` apart."""
    n, rest = divmod(seconds - 5, step)
    return [(n, step, metres, 0), *([(1, rest, metres, 0)] if rest else []), (1, 5, 100, 30)]


def test_one_track_stop(lim):
    assert refused_by(placed(lim, along(0, 5000, FAST, *stop(480), FAST))) == ""
    assert refused_by(placed(lim, along(0, 5000, FAST, *stop(481), FAST))) == "C"


def test_the_sum_of_track_stops_has_one_second_for_each_earlier_one(lim):
    def ride(*seconds):
        return placed(lim, along(0, 5000, FAST, *[x for s in seconds for x in (*stop(s), FAST)]))
    assert refused_by(ride(240, 241)) == "" and refused_by(ride(240, 242)) == "C"
    assert refused_by(ride(160, 161, 161)) == "" and refused_by(ride(160, 161, 162)) == "C"


def test_a_gps_sample_in_a_zone_starts_the_sum_again(lim):
    def ride(m):  # two stops of 300 s, 1,500 m before m and 2,600 m after it, one sample at m
        before = along(0, m - 2800, FAST, *stop(300), FAST)
        return placed(lim, before + along(before[-1][0] + 100, m, (1, 5, 2000, 30), FAST, *stop(300), FAST))
    assert refused_by(ride(19597)) == "" and refused_by(ride(19596)) == "C"
    assert refused_by(ride(20403)) == "" and refused_by(ride(20404)) == "C"


def test_a_track_stop_keeps_the_fixes_in_sight(lim):
    def ride(gap):  # one step of `gap` seconds at 8 m/s, so that only the track stop asks
        stand_ = (10, 5, 0, 0)
        return placed(lim, along(0, 5000, FAST, stand_, (1, gap, 8 * gap, 0), stand_, (1, 5, 100, 30), FAST))
    assert refused_by(ride(15)) == "" and refused_by(ride(16)) == "C"


def test_a_track_stop_touches_no_zone(lim):
    def ride(last):  # 100 s at a stand, the moving sample after it at `last`
        return placed(lim, along(0, last - 700, FAST, *stop(100), FAST))
    assert refused_by(ride(19602)) == "" and refused_by(ride(19603)) == "C"
    after = [placed(lim, along(0, first - 600, FAST, (1, 5, 100, 0), *stop(100), FAST)) for first in (20398, 20397)]
    assert [refused_by(r) for r in after] == ["", "C"]


def test_the_samples_of_a_stop_do_not_start_the_sum_again(lim):
    """Ticket 0050. Only a sample between the stops does, 3 m before a zone or farther in."""
    def ride(last, *between):  # 300 s up to a moving sample at `last`, a jump past the zone, 300 s more
        first = along(0, last - 700, FAST, *stop(300))
        t = first[-1][0]
        middle = [(t + 5 * k, m, 30, GPS) for k, m in enumerate(between, 1)]
        return placed(lim, first + middle + along(t + 5 * len(between) + 5, 20500, FAST, *stop(300), FAST))
    assert refused_by(ride(19597)) == refused_by(ride(19596)) == "C"
    assert refused_by(ride(19597, 19700)) == refused_by(ride(19500, 19597)) == "" and refused_by(ride(19500, 19596)) == "C"


def test_a_track_stop_lies_on_one_line(lim):
    """A stand 250 m before the junction of a and b, the moving samples after it past it."""
    def ride(position):
        rows = along(0, 49150, FAST, (6, 15, 0, 0))
        return placed(lim, rows + [(110 + 5 * k, position(150 * k), 30, GPS) for k in range(1, 5)])
    assert refused_by(ride(lambda d: 50000 + d)) == ""
    assert refused_by(ride(lambda d: ("b", d))) == "C"
    assert refused_by(ride(lambda d: [("b", d), ("a", 50000 + d)])) == ""  # each sample keeps line a


def test_a_step_slow_for_certain(lim):
    def slow(seconds, metres):
        return not Row(lim).add(Step(seconds, metres, "a", 1))
    assert not slow(20, 146) and slow(20, 145.9)  # 146 + 6 = 8 * 19
    assert not slow(1, 0) and slow(2, 1.9) and not slow(2, 2)


def test_the_gap_rule(lim):
    def ride(seconds, metres):  # the step lies inside the moving samples' own speeds
        return placed(lim, along(0, 5000, FAST, (1, seconds, metres, 30), FAST))
    assert refused_by(ride(16, 114)) == "" and refused_by(ride(16, 113)) == "C"
    assert refused_by(ride(15, 0)) == ""  # a step of 15 s inside a moving group goes by the speed


def test_a_row_counts_6_m_for_each_stretch_and_not_for_each_step(lim):
    def slow(*steps):
        row = Row(lim)
        return not all([row.add(Step(s[0] if s else 5, abs(m), line, (m > 0) - (m < 0))) for line, m, *s in steps])
    assert not slow(*[("a", 35)] * 2) and slow(*[("a", 35)] * 3)  # 105 + 6 < 8 * 14
    assert not slow(*[("a", 35), ("a", -35)] * 9)  # each step is a stretch: 41 m a step
    assert not slow(*[("a", 35), ("c", 35)] * 9)
    assert not slow(*[(None, 35)] * 9)  # over a junction
    for way in (1, -1):  # 39 m in 6 s; a step without length has no direction of its own
        assert not slow(("a", 0, 1), ("a", 39 * way)) and slow(*[("a", 0, 1), ("a", 39 * way)] * 3)
    # 74 m in 11 s: enough only when the turn makes two stretches of it, before or after the stand
    assert slow(("a", 37), ("a", 0, 1), ("a", 36)) and not slow(("a", 37), ("a", 0, 1), ("a", -36))


def test_a_fast_stretch_does_not_pay_for_a_slow_one(lim):
    row = Row(lim)
    assert [row.add(Step(5, m, "a", 1)) for m in (250, 250, 35, 35)] == [True] * 4
    assert not row.add(Step(5, 35, "a", 1))
    row.clear()
    assert row.add(Step(5, 35, "a", 1))


def test_more_seconds_for_a_row(lim):
    assert Row(lim, 3).add(Step(6, 10, "a", 1)) and not Row(lim, 3).add(Step(6, 9.9, "a", 1))


def test_standing_in_a_station_is_a_train_step_up_to_15_s(lim):
    def ride(m, seconds):
        rows = along(0, m - 600, FAST, (1, seconds, 0, 0), (1, seconds, 0, 0), (1, 5, 100, 30), FAST)
        return placed(lim, rows)
    assert refused_by(ride(20000, 15)) == "" and refused_by(ride(20000, 16)) == "C"

    # 3 m before the zone counts as inside. Without speeds there is no track stop to allow it.
    def no_speeds(m):
        rows = along(0, m - 600, FAST, (2, 15, 0, 0), (1, 5, 600, 0), FAST)
        return placed(lim, [(t, at, None, source) for t, at, _, source in rows])
    assert refused_by(no_speeds(19597)) == "" and refused_by(no_speeds(19596.9)) == "C"
    # one kept position in the zone is enough
    both = [(t, [("a", 19590), ("a", 19597)] if m == 19597 else m, None, source)
            for t, m, _, source in along(0, 18997, FAST, (2, 15, 0, 0), (1, 5, 600, 0), FAST)]
    assert refused_by(placed(lim, both)) == ""


def test_a_step_inside_a_station_ends_the_row(lim):
    """Without speeds: two steps of 35 m in 5 s into the zone, some inside, two out of it. Two
    of them are not slow for certain, four in a row are."""
    def ride(seconds, metres):
        inside = (806 - metres, 5) if metres else (806, 5)
        rows = along(0, 18927, FAST, (2, 5, 35, 0), *([(1, seconds, metres, 0)] if metres else []),
                     (1, inside[1], inside[0], 0), (2, 5, 35, 0), FAST)
        return placed(lim, [(t, m, None, source) for t, m, _, source in rows])
    slow_out = ride(5, 0)
    assert slow_out.kept[6] == [("a", 19597)] and slow_out.kept[7] == [("a", 20403)]
    assert refused_by(slow_out) == ""
    # a step of 114 m in the zone: with 15 s it is not looked at, with 16 s it joins the row
    assert refused_by(ride(15, 114)) == "" and refused_by(ride(16, 114)) == "C"


def test_the_two_ids_of_hamifratz_are_one_station(g, lim):
    ids = lim.same_place[0]
    ends = [(on["line"], on["m"]) for st in g.stations if st.id in ids for on in st.on]
    assert len(ends) >= 2 and len({st.id for st in g.stations if st.id in ids}) == 2
    ride = placed(lim, [(5 * k, end, None, GPS) for k, end in enumerate(ends)], g)
    assert all(ride.certain_stations(i) == {ids[0]} for i in range(len(ends)))


def test_f7_chain_goes_by_the_speed_up_to_15_s_and_8_mps(lim):
    def ride(step=15, speed=8, last_none=False):
        rows = along(0, 5000, FAST, (1, 5, 150, None), (1, step, 0, speed), (1, 5, 40, None if last_none else 30))
        return placed(lim, rows)
    # the sample without a speed is slow neither in its own step nor in a row
    assert refused_by(ride()) == "" and chain_steps(ride(), True)[-3:] == [True] * 3
    assert chain_steps(ride(step=16), True)[-3:] == [False, False, True]
    assert not any(chain_steps(ride(speed=7.9), True))  # rule S1: the last step starts from a slow fix
    assert refused_by(ride(step=16)) == "C" and chain_steps(ride(last_none=True), True)[-3:] == [True] * 3
    rows = along(0, 5000, FAST, (1, 5, 150, None), (1, 15, 0, 8), (1, 5, 40, 30))
    mirror = placed(lim, [(rows[-1][0] - t, m, v, s) for t, m, v, s in reversed(rows)])
    assert chain_steps(mirror, False)[:3] == [True] * 3 and refused_by(mirror) == ""


def test_a_chain_without_speeds_is_tested_as_a_row(lim):
    """A step of one second is never slow for certain, but two of them are."""
    ride = placed(lim, [(t, 20000, None, GPS) for t in range(30)])
    assert chain_steps(ride, True) == [False] * 28 + [True] and chain_steps(ride, False) == [True] + [False] * 28
    # 35 m in 5 s passes twice, not three times; a step with a fast speed field ends the row
    steps = [(1, 5, 35, None), (1, 5, 35, 9)] * 5
    assert all(chain_steps(placed(lim, along(0, 5000, *steps)), True))
    assert chain_steps(placed(lim, along(0, 5000, (10, 5, 35, None))), True) == [False] * 8 + [True] * 2


def test_a_stay_in_a_zone(lim):
    def ride(seconds, m=20000):
        stay = [(35 + k, m, 0, GPS) for k in (*range(0, seconds, 5), seconds)]
        return placed(lim, along(0, 18900, FAST) + stay + along(50 + seconds, 21000, FAST))
    assert refused_by(ride(180)) == "" and refused_by(ride(181)) == "D"
    assert refused_by(ride(181, 20397)) == "D" and "D" not in refused_by(ride(181, 20397.1))


def test_a_stay_is_left_out_only_where_one_chain_covers_the_part(lim):
    """Without speeds, 35 m to and fro is not slow for certain, three times 35 m one way is."""
    fro = [(1, 5, 35, None), (1, 5, -35, None)] * 20
    assert refused_by(placed(lim, along(0, 20000, *fro))) == ""
    ride = placed(lim, [(t, m, None, s) for t, m, _, s in along(0, 20000, *fro, (3, 5, 35, None), *fro)])
    to_start, to_end = chain_steps(ride, False), chain_steps(ride, True)
    assert all(a or b for a, b in zip(to_start, to_end)) and refused_by(ride) == "D"


def test_a_stay_does_not_need_every_sample_in_the_zone(lim):
    stay = [(30 + 5 * k, 20390 if k % 9 else 20410, 0, GPS) for k in range(1, 60)]
    # the steps out of the zone are no stands, and slow: C speaks for the part, D would refuse it too
    ride = placed(lim, along(0, 18900, FAST) + stay + along(340, 21000, FAST))
    assert refused_by(ride) == "C"
    part, = [p for p in parts(ride) if len(p.samples) > 50]
    nowhere = [{}.fromkeys(ride.gps, False)] * 2
    assert held_times(ride, part, [], nowhere) == {"q": 290}


def test_a_stay_counts_only_when_every_kept_line_is_in_the_zone(lim):
    def ride(kept, dt=1):  # a step of 1 s is never a stand that is slow for certain
        rows = along(0, 18900, FAST) + [(30 + dt * k, kept, 0, GPS) for k in range(1, 300 // dt)]
        return placed(lim, rows + along(340, 21000, FAST))
    two = [("a", 20000), ("c", 20000)]
    assert refused_by(ride([("a", 20000)])) == "D" and "D" not in refused_by(ride(two))
    assert refused_by(ride(two, 5)) == "D"  # a step keeps its line (rule J), so each is a stand in Q


def test_a_visible_moving_group(lim):
    def groups(*rows):  # between slow samples at both ends, so no row holds an end of the ride
        rows = [(0, 5000, 0, GPS), *rows, (900, 9000, 0, GPS)]
        return sorted(moving_groups(placed(lim, rows)))

    def three(metres, gap=5, speed=8):
        return [(100 + gap * k, 6000 + metres * k / 2, speed, GPS) for k in range(3)]
    assert groups(*three(54)) == [1, 2, 3] and groups(*three(53.9)) == []  # 54 + 6 = 60
    assert groups(*three(54, speed=7.9)) == [] and groups(*three(500)[:2]) == []
    assert groups(*three(500, gap=15)) == [1, 2, 3] and groups(*three(500, gap=16)) == []
    # to and fro is two stretches
    assert groups((100, 6000, 9, GPS), (105, 6024, 9, GPS), (110, 6000, 9, GPS)) == [1, 2, 3]
    assert groups((100, 6000, 9, GPS), (105, 6023.9, 9, GPS), (110, 6000, 9, GPS)) == []
    # an interpolated sample between two gps samples does not end the row, a slow one does
    assert groups(three(54)[0], (102, 6010, None, INTER), *three(54)[1:]) == [1, 3, 4]
    assert groups(three(54)[0], (102, 6010, None, GPS), *three(54)[1:]) == []


def test_a_row_at_the_end_of_the_ride_is_moving_with_any_length(lim):
    rows = [(0, 5000, 9, GPS), (5, 5001, 0, GPS), (10, 5002, 9, GPS), (15, 5003, 0, GPS), (20, 5004, 9, GPS)]
    ride = placed(lim, rows)
    assert sorted(moving_groups(ride)) == [0, 4]
    assert [(p.samples, p.between) for p in parts(ride)] == [([0, 1, 2, 3, 4], True)]
    ride = placed(lim, [(t, m, 0, s) for t, m, _, s in rows])
    assert [(p.samples, p.between) for p in parts(ride)] == [([0, 1, 2, 3, 4], False)]


def test_interpolated_samples_at_the_share_of_the_time(lim):
    def ride(off, m=5000, line="a"):  # 1,000 m in 101 s: slack 10 + 6 m
        rows = along(0, m, FAST)
        t, at = rows[-1][:2]
        rows.append((t + 50, (line, at + 1000 * 50 / 101 + off), None, INTER))
        return placed(lim, rows + along(t + 101, at + 1000, FAST))
    assert refused_by(ride(15.9)) == refused_by(ride(-15.9)) == ""
    assert refused_by(ride(16.1)) == refused_by(ride(-16.1)) == "F"
    assert refused_by(ride(0, line="c")) == "F"  # another line, far from it by track


def test_interpolated_samples_use_one_pair_of_kept_lines(lim):
    def ride(first, second):
        x, y = [("a", 5000), ("a", 5100)], [("a", 6000)]
        return placed(lim, [(0, x, 30, GPS), (30, first, None, INTER), (70, second, None, INTER), (101, y, 30, GPS)])
    assert refused_by(ride(5000 + 1000 * 30 / 101, 5000 + 1000 * 70 / 101)) == ""
    assert refused_by(ride(5100 + 900 * 30 / 101, 5100 + 900 * 70 / 101)) == ""
    assert refused_by(ride(5000 + 1000 * 30 / 101, 5130 + 900 * 70 / 101)) == "F"


def test_the_ends_of_the_ride_stand_in_for_a_missing_neighbour(lim):
    first = [(0, 5000, None, INTER), (25, 5600, None, INTER), (50, 6200, None, INTER)]
    ride = placed(lim, first + along(75, 6800, FAST))
    assert refused_by(ride) == ""
    late = placed(lim, [first[0], (25, 5100, None, INTER), *first[2:]] + along(75, 6800, FAST))
    assert refused_by(late) == "F"
    mirror = [(t, m, None, INTER) for t, m in ((200, 9000), (225, 9200), (250, 10200))]
    assert refused_by(placed(lim, along(180, 7800, FAST) + mirror)) == "F"


def test_the_slow_stretch_of_c7(lim):
    def ride(seconds, m=5000, metres=1):  # speed field 9, so only C7 can see it
        rows = along(0, m, FAST)
        n = seconds // 5
        return placed(lim, rows + along(rows[-1][0], rows[-1][1], (n, 5, metres, 9), FAST)[1:])
    assert slow_stretch_s(ride(600)) == 600 and refused_by(ride(600)) == "" and refused_by(ride(605)) == "G"
    assert slow_stretch_s(ride(700, metres=40)) == 0 and slow_stretch_s(ride(700, metres=39.9)) == 700
    # samples in a zone, its ends included, end the stretch: the one at 19,600 is the 121st
    assert slow_stretch_s(ride(900, m=18880)) == 595 and slow_stretch_s(ride(900, m=18879)) == 600


def test_the_slow_stretch_counts_samples_of_every_source(lim):
    rows = [(5 * k, 5000 + k, 9 if k < 44 else None, (GPS, INTER, EXTRA)[k // 44]) for k in range(130)]
    assert slow_stretch_s(placed(lim, rows)) == 645


def test_limits_come_from_the_config(cfg, lim):
    assert dataclasses.astuple(lim)[:9] == (8, 15, 3, 60, 180, 480, 600, 3, 4)
    sc = {**cfg["server_checks"], "position_tol_m": 5, "c7_max_slow_stretch_s": 7}
    assert Limits.load({**cfg, "server_checks": sc}) == dataclasses.replace(lim, position_tol_m=5, slow_stretch_s=7)
