"""Cases for the third W04 fix round (decision 24, ticket 0024): the track stop of F5
step 3 on every one of its conditions, the reversal split when the turn has no fix, and
the orientation of a line first used after a junction.

Most sit on the equator bundle `synthetic.eq1` (exact in IEEE doubles; side "at" is
exactly on the threshold). The train runs from A to C at 20 m/s and stops at km 20, on
open track between F (zone to km 11.3) and B (zone from km 29.6). When the track stop
holds the ride is A to C; when it does not, the ride is cut there: A to F and B to C.
Registered into edge_cases.CASES, which imports this module last."""

from __future__ import annotations

from .edge_cases import case, go, rides, sample_at
from .edge_round2 import _from_a, _register, _to
from .synth import offset_near

WHOLE, CUT = [("A", "C")], [("A", "F"), ("B", "C")]
SLOW = 20020  # the train stands here, one step after its last moving fix at km 20


def _train(tk, stand, resume=20100, stop_after=20000):
    """A to stop_after, stand(tk), then from resume to C."""
    _from_a(tk)
    _to(tk, 1000, stop_after, 100, 20.0)
    stand(tk)
    _to(tk, resume, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)


def _holds(tk, stand, whole, **kw):
    _train(tk, stand, **kw)
    return None, lambda r: rides(r) == (WHOLE if whole else CUT)


def _slow(tk, n, lateral=8.0, **kw):
    tk.dwell("s", SLOW, n, lateral=lateral, **kw)


def _pair(name, at, over, build, variant="synthetic.eq1", sides=("at", "over")):
    """build(tk, value, holds): the track stop holds at `at` and not at `over`."""
    for side, value, holds in ((sides[0], at, True), (sides[1], over, False)):
        _register("F5", side, variant, name, lambda tk, v=value, h=holds: build(tk, v, h))


# ---- time: 480 s from the last moving fix to the next one ---------------------------
_pair("track_stop_480s", 0, 1, lambda tk, extra_ms, h: _holds(
    tk, lambda t: (_slow(t, 94), t.on("s", SLOW, 8.0, speed=0.0, gap_ms=5000 + extra_ms)), h))


def _two_stops(tk, second_ticks, holds):
    """Two stops, 240 s and then 240 or 245 s, with 1 km at speed and no station
    between them: their times add up."""
    def stand(t):
        _slow(t, 47)
        _to(t, 20100, 21100, 100, 20.0)
        t.dwell("s", 21120, second_ticks, lateral=8.0)
    return _holds(tk, stand, holds, resume=21200)


_pair("track_stop_sum_480s", 47, 48, _two_stops)


@case("F5", "over", "synthetic.eq1")
def track_stop_sum_starts_again_at_a_station(tk):
    """300 s at km 20 and 300 s at km 35, with B between them: the rider was seen at a
    station on the way, so the time counts from there again and the ride stays whole."""
    _from_a(tk)
    _to(tk, 1000, 20000, 100, 20.0)
    _slow(tk, 59)
    _to(tk, 20100, 35000, 100, 20.0)
    tk.dwell("s", 35020, 59, lateral=8.0)
    _to(tk, 35100, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == WHOLE


@case("F5", "over", "synthetic.eq1")
def track_stop_sum_starts_again_after_a_cut(tk):
    """Three stops of 300 s between F and B, 1 km at speed between them. The second one
    passes 480 s in total and cuts; the sum is 0 after a cut, so the third holds. Two
    legs, the second from the first moving fix after the second stop."""
    _from_a(tk)
    _to(tk, 1000, 20000, 100, 20.0)
    _slow(tk, 59)
    _to(tk, 20100, 21100, 100, 20.0)
    tk.dwell("s", 21120, 59, lateral=8.0)
    after = len(tk.ticks)
    _to(tk, 21200, 22200, 100, 20.0)
    tk.dwell("s", 22220, 59, lateral=8.0)
    _to(tk, 22300, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == CUT and len(r["legs"]) == 2 and r["legs"][1]["first_tick"] == after


# ---- distance: 20 m plus the accuracy, at most 40 m ---------------------------------
def _one_far(lat, lateral, acc):
    def stand(t):
        _slow(t, 5)
        t.on("s", SLOW, lateral, lat=lat, acc=acc, speed=0.0)
        _slow(t, 5)
    return stand


def _plus_acc(tk, beyond, holds):
    """No latitude gives exactly 28 m, so the accuracy is what makes d = 20 + acc."""
    lat, d = offset_near(28.0)
    return _holds(tk, _one_far(lat, 28.0, d - 20.0 - beyond), holds)


_pair("track_stop_20m_plus_acc", 0.0, 0.01, _plus_acc)
_pair("track_stop_40m", 40.0, 40.01, lambda tk, d, h: _holds(tk, _one_far(None, d, 45.0), h))


# ---- the rider stays in sight ---------------------------------------------------------
def _dark(tk, gap_ticks, holds):
    return _holds(tk, lambda t: (_slow(t, 3), t.none(gap_ticks), _slow(t, 3)), holds)


_pair("track_stop_gap_15s", 2, 3, _dark)


@case("F5", "over", "synthetic.eq1")
def track_stop_fast_step_20s(tk):
    """20 s without a fix at the train's speed (400 m), then a slow fix: the step alone is
    a train step, but in a track stop no step may be longer than 15 s."""
    return _holds(tk, lambda t: (t.none(3), t.dwell("s", 20400, 3, lateral=8.0)), False, resume=20500)


def _band_fix(lateral, acc):
    return lambda t: (_slow(t, 3), t.on("s", SLOW, lateral, acc=acc, speed=0.0), _slow(t, 3))


# one fix at 104 m (F2 class no fix, but usable: the rider is away from the track), one at
# 400 m (off); the same place with accuracy 60 is rejected by F1 and does not count
_register("F5", "over", "synthetic.eq1", "track_stop_band_fix", lambda tk: _holds(tk, _band_fix(104.0, 8.0), False))
_register("F5", "over", "synthetic.eq1", "track_stop_off_fix", lambda tk: _holds(tk, _band_fix(400.0, 8.0), False))
_register("F5", "under", "synthetic.eq1", "track_stop_rejected_fix",
          lambda tk: _holds(tk, _band_fix(400.0, 60.0), True))


# ---- no station zone in the stretch ---------------------------------------------------
def _near_b(tk, farthest, holds):
    """The train stops 40 m before B's zone (from km 29.6); one fix drifts on to
    `farthest`. At 29,580 no zone is touched; at 29,600, its end, one is."""
    def stand(t):
        t.dwell("s", 29560, 4, lateral=8.0)
        t.on("s", farthest, 8.0, speed=0.0)
        t.dwell("s", 29560, 4, lateral=8.0)
    return _holds(tk, stand, holds, resume=29580, stop_after=29540)


_pair("track_stop_zone_end", 29580, 29600, _near_b, sides=("under", "at"))


@case("F5", "over", "synthetic.eq1")
def track_stop_zone_between_fixes(tk):
    """The last moving fix before B's zone, the next fix 15 s later past it, slow: no
    fix is in the zone, but the stretch crosses it, and the rider may have left there."""
    _from_a(tk)
    _to(tk, 1000, 29500, 100, 20.0)
    tk.none(2)
    tk.dwell("s", 30500, 6, lateral=8.0)
    _to(tk, 30600, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == [("A", "F")]


# ---- one line, one direction ----------------------------------------------------------
@case("F5", "over", "synthetic.1")
def track_stop_other_line(tk):
    """A slow stretch over the junction at km 20, from line s onto line t: cut. The leg
    before it (A to D) is too short for a ride, the one after it touches only T."""
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, list(range(1000, 19901, 100)), 20.0)
    for m in (19920.0, 19940.0, 19960.0, 19980.0):
        tk.on("s", m, 0.0, speed=4.0)
    for m in (20.0, 40.0, 60.0, 80.0):
        tk.on("t", m, 0.0, speed=4.0)
    for m in range(180, 15001, 100):
        tk.on("t", float(m), 8.0, speed=20.0)
    tk.dwell("t", 15000, 12, lateral=5)
    return None, lambda r: rides(r) == [] and len(r["legs"]) == 2


@case("F5", "over", "synthetic.eq1")
def track_stop_other_direction(tk):
    """Two equal moving fixes at km 20, a stop, then back to A. The reversal split falls
    on the first of the two; the second is in the next split range with the stop and the
    way back, but its group went the other way, so the way back starts after the stop."""
    _from_a(tk)
    _to(tk, 1000, 20000, 100, 20.0)
    tk.on("s", 20000, 8.0, speed=20.0)
    tk.dwell("s", 19980, 6, lateral=8.0)
    back = len(tk.ticks)
    go(tk, list(range(19900, 999, -100)), 20.0)
    tk.dwell("s", 1000, 12, lateral=10)
    return None, lambda r: rides(r) == [("A", "F"), ("F", "A")] and r["legs"][-1]["first_tick"] == back


# ---- the reversal split and the orientation of a line -----------------------------------
@case("F5", "over", "synthetic.eq1")
def reversal_turn_without_fix(tk):
    """To km 20, 60 s without a fix over the turn, first seen again on the way back, 100 m
    farther out: the turn lies before that fix, so the way back holds it."""
    _from_a(tk)
    _to(tk, 1000, 20000, 100, 20.0)
    tk.none(11)
    back = len(tk.ticks)
    go(tk, list(range(20100, 999, -100)), 20.0)
    tk.dwell("s", 1000, 12, lateral=10)
    return None, lambda r: rides(r) == [("A", "F"), ("F", "A")] and r["legs"][-1]["first_tick"] == back


@case("F5", "over", "synthetic.1")
def line_sign_after_fix_past_junction(tk):
    """A to T over the junction at km 20 of s, with the last fix on s snapped 300 m past
    it: the step goes back on s and then onto t. T is still ahead (W04 re-check 2, N4)."""
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, list(range(1000, 19801, 150)), 30.0)
    k = tk.on("s", 20300.0, 0.0, speed=30.0)
    for m in range(150, 15001, 150):
        tk.on("t", float(m), 8.0, speed=30.0)
    tk.dwell("t", 15000, 12, lateral=5)
    return None, lambda r: rides(r) == [("A", "T")] and sample_at(r, k) is not None


# ---- turn-off without a track (ticket 0028) ---------------------------------------------
def _turn_off(tk, k0, l1, holds):
    """C to B on s, down to `k0`, 5 s later on line t at `l1`, on to T. Both ends lie on the
    side where s and t rise together (their sign is +1), so the way over the junction is a
    turn-around (C to B, T alone gives no ride) unless it counts as a turn-off."""
    tk.dwell("s", 40000, 12, lateral=5)
    go(tk, [float(m) for m in range(39900, 20600, -150)] + [k0 + 300.0, k0 + 150.0], 30.0)
    tk.on("s", k0, 0.0, speed=30.0)
    for i in range(80):
        tk.on("t", l1 + 150.0 * i, 0.0 if i == 0 else 8.0, speed=30.0)
    for m in range(int(l1) + 12000, 15001, 150):
        tk.on("t", float(m), 8.0, speed=30.0)
    tk.dwell("t", 15000, 12, lateral=5)
    return None, lambda r: rides(r) == ([("C", "T")] if holds else [("C", "B")])


for _name, _under, _over, _held in (
        ("turn_off_100m_from_the_new_line", (20099.5, 200.0), (20100.5, 200.0), "over"),
        ("turn_off_100m_from_the_old_line", (20200.0, 99.5), (20200.0, 100.5), "over"),
        ("turn_off_50mps", (20150.0, 199.5), (20150.0, 200.5), "under")):
    for _side, _at in (("under", _under), ("over", _over)):
        _register("F5", _side, "synthetic.1", _name,
                  lambda tk, v=_at, h=_side == _held: _turn_off(tk, v[0], v[1], h))
