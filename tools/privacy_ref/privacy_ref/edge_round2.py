"""Cases for the second W04 fix round (docs/reviews/W04-review.md, re-check R4, and
SPEC.md "Changes in the second W04 fix round").

- The five mutants the re-check found alive: F7's tail check on the last chain fix
  only, the arrival heading from the group that starts at G, the departure heading from
  the group that ends at G (no leg can start there any more, see _turn_departure), the
  zone rule on F only (not the path), and the derived speed over 5 s instead of the
  real gap.
- The round's own rules: the train step at 8 m/s and the station step of 15 s (F5 step
  3), two stations at the clipped meeting point, F6 touches by a real fix only, the F7
  chain gap of 15 s and an off fix in it, the near station rule at 3,000 m open and at
  20,000 m of track, and the F7 stretch ended by a usable fix but not by a rejected one.

Most sit on equator bundles (exact in IEEE doubles; side "at" is exactly on the
threshold). Registered into edge_cases.CASES, which imports this module last."""

from __future__ import annotations

from .edge_cases import case, go, ms_range, rides, sample_at
from .edge_exact import EQ

# (tunnel_from, C's m[, extra stations]); see synth.equator_bundle
EQ.update({
    "synthetic.eq5": (39000.0, 38600.0),  # C's zone 38200 to 39000 lies on the path to U
    "synthetic.eq6": (50000.0, 46600.0),  # C's zone end 47000: 3,000 m open to U, near
    "synthetic.eq7": (50000.0, 46580.0),  # 3,020 m open, not near
    "synthetic.eq8": (39000.0, 37600.0),  # C's zone end 38000: 20,000 m of track to U, near
    "synthetic.eq9": (39000.0, 37580.0),  # 20,020 m, not near
    "synthetic.eq10": (50000.0, 40000.0, (("W", 20000.0, True),)),  # underground W, open track
})


def _from_a(tk):
    tk.dwell("s", 1000, 12, lateral=10)


def _to(tk, m_from, m_to, step, speed):
    """Fixes from m_from every step metres, ending exactly at m_to."""
    go(tk, ms_range(m_from, m_to - 1, step) + [m_to], speed)


def _register(rule, side, variant, name, fn):
    fn.__name__ = name
    case(rule, side, variant)(fn)


def _f7(r, leg, end):
    return r["legs"][leg].get(end) if len(r["legs"]) > leg else None


# ---- R4 mutants ---------------------------------------------------------------------
def _tail(tk, middle_speed):
    """F7 tail check on every chain fix: G, a fix at middle_speed, a fast fix, then
    1,000 s without a fix before U. A slow middle fix means the train may have stopped."""
    _from_a(tk)
    _to(tk, 1000, 47100, 150, 30.0)
    tk.on("s", 47100 + middle_speed * 5, 8.0, speed=middle_speed)
    tk.on("s", 47100 + middle_speed * 5 + 150, 8.0, speed=30.0)
    tk.none(200)
    return None, lambda r: rides(r) == ([("A", "U")] if middle_speed >= 8 else [("A", "C")])


_register("F7", "under", "synthetic.eq1", "tail_slow_middle_fix", lambda tk: _tail(tk, 5.0))
_register("F7", "over", "synthetic.eq1", "tail_slow_middle_fix", lambda tk: _tail(tk, 30.0))


def _turn_arrival(tk):
    """A to W's zone, 6 m before W (underground, on open track), one tick without a fix,
    then back towards A. G is shared by the forward group and the reversed one; the
    arrival heading comes from the forward group, so F7 fits W (T = 5 s)."""
    _from_a(tk)
    _to(tk, 1000, 19994, 150, 30.0)
    tk.none(1)
    go(tk, [19994 - 150 * k for k in range(1, 129)], 30.0)
    tk.dwell("s", 1000, 12, lateral=10)
    return None, lambda r: _f7(r, 0, "f7_end") == {"station": "W", "mode": "fit"}


_register("F7", "over", "synthetic.eq10", "arrival_heading_at_turn", _turn_arrival)


def _turn_departure(tk):
    """1,494 m towards W (too little progress for a leg), a tick without a fix, the same
    position again, then back to A. Both groups hold the second of the two equal fixes. F5
    rule 1 splits there, not at the first, so the second leg starts at the next fix. That
    leg has a usable fix before it and no F7 at its start. Until the re-check of the third
    round the split fell on the first one and F7 fitted W into the one tick without a fix;
    the ride and its samples were the same."""
    _to(tk, 18500, 19994, 150, 30.0)
    tk.none(1)
    tk.on("s", 19994, 8.0, speed=30.0)
    go(tk, [19994 - 150 * k for k in range(1, 129)], 30.0)
    tk.dwell("s", 1000, 12, lateral=10)
    return None, lambda r: rides(r) == [("W", "A")] and r["legs"][1]["first_tick"] == 13 and _f7(r, 1, "f7_start") is None


_register("F7", "over", "synthetic.eq10", "departure_heading_at_turn", _turn_departure)


def _zone_on_path(tk):
    """Last fix at km 38.02, 180 m before C's zone, then 1,000 s without a fix: the path
    to U crosses C's zone (a train stops there), so F7 does not apply. F itself is in
    no zone, and no fix is in C's zone, so only the path test decides."""
    _from_a(tk)
    _to(tk, 1000, 38020, 150, 30.0)
    tk.none(200)
    return None, lambda r: rides(r) == [("A", "B")]


_register("F7", "over", "synthetic.eq5", "other_zone_on_path", _zone_on_path)


def _derived(tk, dp):
    """G at km 47.1, then a fix 15 s later dp metres on with no speed (-1): its derived
    speed is dp / 15 s (8 m/s at dp 120), not dp / 5 s."""
    _from_a(tk)
    _to(tk, 1000, 47100, 150, 30.0)
    tk.none(2)
    tk.on("s", 47100 + dp, 8.0, speed=-1)
    tk.none(200)
    return None, lambda r: rides(r) == ([("A", "U")] if dp >= 120 else [("A", "C")])


_register("F7", "at", "synthetic.eq1", "derived_speed_real_gap", lambda tk: _derived(tk, 120))
_register("F7", "under", "synthetic.eq1", "derived_speed_real_gap", lambda tk: _derived(tk, 100))


# ---- F5 step 3: train stretches -----------------------------------------------------
def _train_step(tk, step_m):
    """A slow fix (1 m/s reported) between two groups, step_m after the last moving
    fix and step_m before the next: at 40 m in 5 s both steps are 8 m/s, train steps,
    so one stretch; at 20 m the stretch is cut there. The slow fix is 60 m from the
    track, too far for a track stop (third fix round)."""
    _from_a(tk)
    _to(tk, 1000, 20000, 100, 20.0)
    tk.on("s", 20000 + step_m, 60.0, speed=1.0)
    _to(tk, 20000 + 2 * step_m, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == ([("A", "C")] if step_m >= 40 else [("A", "F"), ("B", "C")])


_register("F5", "at", "synthetic.eq1", "train_step_8mps", lambda tk: _train_step(tk, 40))
_register("F5", "over", "synthetic.eq1", "train_step_8mps", lambda tk: _train_step(tk, 20))


def _station_step(tk, gap_ticks):
    """The train stands at B; two standing fixes are 5 (gap_ticks + 1) s apart. 15 s is
    still the train standing there; 20 s is not, the stretch is cut at B."""
    _from_a(tk)
    _to(tk, 1000, 30000, 100, 20.0)
    tk.dwell("s", 30000, 3, lateral=8)
    tk.none(gap_ticks)
    tk.dwell("s", 30000, 3, lateral=8)
    _to(tk, 30100, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == ([("A", "C")] if gap_ticks <= 2 else [("A", "B"), ("B", "C")])


_register("F5", "at", "synthetic.eq1", "station_step_15s", lambda tk: _station_step(tk, 2))
_register("F5", "over", "synthetic.eq1", "station_step_15s", lambda tk: _station_step(tk, 3))


def _meeting(tk, m1):
    """Two standing fixes 20 m apart at the E and F meeting point (km 10.5 is F's). At
    10,480 and 10,500 they lie in different stations: no train step, the stretch is cut.
    At 10,500 and 10,520 both are F's."""
    _from_a(tk)
    _to(tk, 1000, 10300, 100, 20.0)
    tk.on("s", m1, 8.0, speed=0.0)
    tk.on("s", m1 + 20, 8.0, speed=0.0)
    _to(tk, m1 + 40, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == ([("A", "C")] if m1 >= 10500 else [("A", "E"), ("F", "C")])


_register("F5", "at", "synthetic.eq1", "station_step_meeting_point", lambda tk: _meeting(tk, 10500))
_register("F5", "over", "synthetic.eq1", "station_step_meeting_point", lambda tk: _meeting(tk, 10480))


# ---- F6 touches ---------------------------------------------------------------------
def _touch_end(tk, real):
    """No fix over C's zone, the run goes on past it and stops on open track: only
    interpolated ticks are in C, so the ride ends at B; with one real fix in C, at C."""
    _from_a(tk)
    _to(tk, 1000, 39500, 100, 20.0)
    if real:
        tk.none(4)
        tk.on("s", 40000, 8.0, speed=20.0)
        tk.none(4)
    else:
        tk.none(9)
    _to(tk, 40500, 42000, 100, 20.0)
    tk.dwell("s", 42000, 12, lateral=5)
    return None, lambda r: rides(r) == ([("A", "C")] if real else [("A", "B")])


_register("F6", "under", "synthetic.eq1", "touch_end_real_fix", lambda tk: _touch_end(tk, False))
_register("F6", "over", "synthetic.eq1", "touch_end_real_fix", lambda tk: _touch_end(tk, True))


def _touch_start(tk, real):
    """The run starts on open track before B, with no fix over B's zone: only
    interpolated ticks are in B, so no start station (one station); with one real fix in
    B the ride is B to C."""
    _to(tk, 28500, 29500, 100, 20.0)
    if real:
        tk.none(4)
        tk.on("s", 30000, 8.0, speed=20.0)
        tk.none(4)
    else:
        tk.none(9)
    _to(tk, 30500, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == ([("B", "C")] if real else [])


_register("F6", "under", "synthetic.eq1", "touch_start_real_fix", lambda tk: _touch_start(tk, False))
_register("F6", "over", "synthetic.eq1", "touch_start_real_fix", lambda tk: _touch_start(tk, True))


# ---- F7 chain, near station, stretch ------------------------------------------------
def _chain_gap(tk, gap_ticks):
    """G at km 47.1, the next chain fix 5 (gap_ticks + 1) s later, 30 m/s on but with no
    speed (a reported 30 m/s would join F4's group, as F4's gap is 15 s too), then no
    fix: 15 s keeps the chain, 20 s does not."""
    _from_a(tk)
    _to(tk, 1000, 47100, 150, 30.0)
    tk.none(gap_ticks)
    k = tk.on("s", 47100 + 150 * (gap_ticks + 1), 8.0, speed=-1)
    tk.none(200)
    if gap_ticks > 2:
        return None, lambda r: rides(r) == [("A", "C")]
    # the leg's range ends at F and F is a real fix of the ride
    return None, lambda r: rides(r) == [("A", "U")] and r["legs"][0]["last_tick"] == k and \
        sample_at(r, k)["loc_source"] == "gps"


_register("F7", "at", "synthetic.eq1", "chain_gap_15s", lambda tk: _chain_gap(tk, 2))
_register("F7", "over", "synthetic.eq1", "chain_gap_15s", lambda tk: _chain_gap(tk, 3))


def _chain_off(tk, lateral):
    """Between G and the next chain fix, one fix lateral metres from the track: at
    104 m (accuracy 8) it is no fix and the chain holds; at 400 m it is off and the
    chain breaks."""
    _from_a(tk)
    _to(tk, 1000, 47100, 150, 30.0)
    tk.on("s", 47250, lateral, speed=30.0)
    tk.on("s", 47400, 8.0, speed=30.0)
    tk.none(200)
    return None, lambda r: rides(r) == ([("A", "U")] if lateral < 108 else [("A", "C")])


_register("F7", "under", "synthetic.eq1", "chain_off_fix_between", lambda tk: _chain_off(tk, 104.0))
_register("F7", "over", "synthetic.eq1", "chain_off_fix_between", lambda tk: _chain_off(tk, 400.0))


def _near(c_m, f_m, near):
    """The train stands 60 s at C, goes on to f_m and loses its fix for 1,000 s. When
    C is near U (a bus could take the rider on from C) F7 does not apply."""
    def fn(tk):
        _from_a(tk)
        _to(tk, 1000, c_m, 150, 30.0)
        tk.dwell("s", c_m, 12, lateral=8)
        _to(tk, c_m + 150, f_m, 150, 30.0)
        tk.none(200)
        return None, lambda r: rides(r) == ([("A", "C")] if near else [("A", "U")])
    return fn


_register("F7", "at", "synthetic.eq6", "near_station_open_3000m", _near(46600, 47500, True))
_register("F7", "over", "synthetic.eq7", "near_station_open_3000m", _near(46580, 47500, False))
_register("F7", "at", "synthetic.eq8", "near_station_track_20000m", _near(37600, 38500, True))
_register("F7", "over", "synthetic.eq9", "near_station_track_20000m", _near(37580, 38500, False))


def _stretch_arrival(tk, acc):
    """100 s after F one fix above the tunnel 30 m from the line: accuracy 8 is usable
    (class no fix) and ends the stretch, too short for F7; accuracy 60 is rejected by F1
    and the stretch goes on."""
    _from_a(tk)
    _to(tk, 1000, 47250, 150, 30.0)
    tk.none(20)
    tk.on("s", 50500, 30.0, acc=acc, speed=0.0)
    tk.none(200)
    return None, lambda r: rides(r) == ([("A", "U")] if acc > 50 else [("A", "C")])


def _stretch_departure(tk, acc):
    tk.none(180)
    tk.on("s", 50500, 30.0, acc=acc, speed=0.0)
    tk.none(20)
    go(tk, [47250 - 150 * k for k in range(int((47250 - 30000) / 150) + 1)])
    tk.dwell("s", 30000, 12, lateral=6)
    return None, lambda r: rides(r) == ([("U", "B")] if acc > 50 else [("C", "B")])


_register("F7", "under", "synthetic.eq1", "stretch_ends_at_usable_fix_arrival", lambda tk: _stretch_arrival(tk, 8.0))
_register("F7", "over", "synthetic.eq1", "stretch_ends_at_usable_fix_arrival", lambda tk: _stretch_arrival(tk, 60.0))
_register("F7", "under", "synthetic.eq1", "stretch_ends_at_usable_fix_departure",
          lambda tk: _stretch_departure(tk, 8.0))
_register("F7", "over", "synthetic.eq1", "stretch_ends_at_usable_fix_departure",
          lambda tk: _stretch_departure(tk, 60.0))


def _near_chain(tk):
    """No speed (-1) from km 46.25 on: the leg's fixes end before C's zone and its chain
    runs through the zone and out of it; F, past the zone, has a clear path to U. A chain
    fix in a near station's zone stops F7 too."""
    _from_a(tk)
    _to(tk, 1000, 46100, 150, 30.0)
    for m in ms_range(46250, 47150, 150):
        tk.on("s", m, 8.0, speed=-1)
    tk.none(200)
    return None, lambda r: rides(r) == [("A", "B")]


_register("F7", "over", "synthetic.eq6", "near_station_chain_fix", _near_chain)


def _outer(tk, departure):
    """One stuck fix (10 m back, speed 30 reported, 60 m from the track so that it is no
    track stop) splits a run of fixes at 30 m/s into
    two train stretches between B and C, with no group break by time or speed. F7 is
    tried only on the outer end of the split range: the arrival on the second stretch,
    the departure on the first. The chain of the inner stretch would run through the
    other one (it must stay clear of the km 25 tunnel, where the chain has a gap)."""
    if departure:
        tk.none(200)
        go(tk, [47250 - 150 * k for k in range(95)], 30.0)
        tk.on("s", 33160, 60.0, speed=30.0)
        go(tk, [33010 - 150 * k for k in range(214)], 30.0)
        tk.dwell("s", 1000, 12, lateral=10)
        return None, lambda r: rides(r) == [("U", "C"), ("B", "A")]
    _from_a(tk)
    go(tk, ms_range(1000, 32950, 150), 30.0)
    tk.on("s", 32940, 60.0, speed=30.0)
    go(tk, ms_range(33090, 47040, 150), 30.0)
    tk.none(200)
    return None, lambda r: rides(r) == [("A", "B"), ("C", "U")]


_register("F7", "over", "synthetic.eq1", "outer_stretch_arrival", lambda tk: _outer(tk, False))
_register("F7", "over", "synthetic.eq1", "outer_stretch_departure", lambda tk: _outer(tk, True))
