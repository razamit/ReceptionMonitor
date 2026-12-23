"""Cases for the review of the third W04 fix round (docs/reviews/W04-round3-review.md,
finding 1): the station stop of F5 rule 2 counts the time between the first and the last
on fix placed in one station, wherever the moving fixes before and after the stop lie. One
pair is from the re-check (docs/reviews/W04-round3-recheck.md, finding 6): which time counts.

All on the equator bundle `synthetic.eq1`, exact in IEEE doubles. The train runs from A
to C at 20 m/s. B's zone is km 29.6 to 30.4; the zones of E and F meet at km 10.5.
`speed=None` is a fix without a speed: it counts as slow (F4), so it is never a moving
fix. Registered into edge_cases.CASES."""

from __future__ import annotations

from .edge_cases import rides
from .edge_round2 import _from_a, _register, _to

WHOLE = [("A", "C")]
# After a split a leg ends at its last moving fix and the next one starts at its first. When
# that fix lies outside B's zone, that side does not reach B: the ride before ends at F, or
# the leg after touches C alone and gives no ride.
SPLIT = {"arrive": [("A", "F"), ("B", "C")], "leave": [("A", "B")], "both": [("A", "F")]}
SPLIT_E = [("A", "E"), ("B", "C")]


def _to_c(tk, m_from):
    _to(tk, m_from, 40000, 100, 20.0)
    tk.dwell("s", 40000, 12, lateral=5)


def _no_speed(tk, ms, last_gap_ms=5000):
    for m in ms:
        tk.on("s", m, 8.0, gap_ms=last_gap_ms if m == ms[-1] else None)


def stop_at_b(tk, side, extra_ms=0, stand=None):
    """A stop at B whose on fixes in the zone span 180 s plus extra_ms. side: where the
    fixes carry no speed, so that the moving fix there lies outside the zone. "arrive":
    from the zone's start (the last moving fix is 100 m before it); "leave": until 100 m
    past its end; "both". stand: ticks standing, when not 180 s in all. Returns (first,
    last) tick in the zone up to the next moving fix."""
    arrive, leave = side in ("arrive", "both"), side in ("leave", "both")
    _from_a(tk)
    _to(tk, 1000, 29500 if arrive else 30000, 100, 20.0)
    first = len(tk.ticks) - (0 if arrive else 1)
    if arrive:
        _no_speed(tk, [29600, 29700, 29800, 29900])
    n = stand if stand is not None else (29 if side == "both" else 32)
    tk.dwell("s", 30000, n, lateral=8.0)
    if leave:
        _no_speed(tk, [30100, 30200, 30300, 30400], 5000 + extra_ms)
        last = len(tk.ticks) - 1
        _no_speed(tk, [30500])
        _to_c(tk, 30600)
    else:
        last = tk.on("s", 30000, 8.0, speed=20.0, gap_ms=5000 + extra_ms)
        _to_c(tk, 30100)
    return first, last


def _at_b(tk, side, extra_ms):
    stop_at_b(tk, side, extra_ms)
    return None, lambda r: rides(r) == (WHOLE if extra_ms <= 0 else SPLIT[side])


for _side in ("arrive", "leave", "both"):
    for _edge, _ms in (("at", 0), ("over", 1)):
        _register("F5", _edge, "synthetic.eq1", f"station_stay_180s_no_speed_{_side}",
                  lambda tk, s=_side, x=_ms: _at_b(tk, s, x))


def _last_fix_aged(tk, extra_ms):
    """The time of a fix is the `t_ms` of its tick (SPEC.md section 1). The last fix in B's zone
    is 3 s old: by `fix_t_ms` the stay is 177 s, and a filter that takes that time in rule 2
    does not split the stay of 180,001 ms."""
    _, last = stop_at_b(tk, "leave", extra_ms)
    tk.ticks[last]["fix"]["fix_t_ms"] -= 3000
    return None, lambda r: rides(r) == (WHOLE if extra_ms <= 0 else SPLIT["leave"])


for _edge, _ms in (("at", 0), ("over", 1)):
    _register("F5", _edge, "synthetic.eq1", "station_stay_180s_last_fix_3s_old", lambda tk, x=_ms: _last_fix_aged(tk, x))


def stop_at_e_and_f(tk, ticks_e, ticks_f):
    """The last moving fix at km 10.4 in E, then a stand in E, a jump of 60 m (12 m/s, a
    train step) over the meeting point and a stand in F. The moving fix after it, at km
    11.4, is outside both zones."""
    _from_a(tk)
    _to(tk, 1000, 10400, 100, 20.0)
    first = len(tk.ticks) - 1
    tk.dwell("s", 10460, ticks_e, lateral=8.0)
    middle = len(tk.ticks)
    tk.dwell("s", 10520, ticks_f, lateral=8.0)
    _no_speed(tk, list(range(10600, 11301, 100)))
    last = len(tk.ticks) - 1
    _to_c(tk, 11400)
    return first, middle, last


def _two(tk, ticks_e, ticks_f, want):
    stop_at_e_and_f(tk, ticks_e, ticks_f)
    return None, lambda r: rides(r) == want


# 100 s in E and 100 s in F: more than 180 s together, but no one station has them
_register("F5", "under", "synthetic.eq1", "station_stay_two_stations_100s_each",
          lambda tk: _two(tk, 20, 12, WHOLE))
_register("F5", "over", "synthetic.eq1", "station_stay_only_the_second_station",
          lambda tk: _two(tk, 20, 40, SPLIT_E))
_register("F5", "over", "synthetic.eq1", "station_stay_two_stations_200s_each",
          lambda tk: _two(tk, 40, 40, SPLIT_E))


def _jumping(tk):
    """300 s at B's zone end; every second fix lies 60 m on, outside the zone. Each step
    is a train step, no run of fixes in the zone is longer than one."""
    _from_a(tk)
    _to(tk, 1000, 30300, 100, 20.0)
    for _ in range(30):
        tk.on("s", 30380, 8.0, speed=0.0)
        tk.on("s", 30440, 8.0, speed=0.0)
    _to_c(tk, 30500)
    return None, lambda r: rides(r) == SPLIT["leave"]


_register("F5", "over", "synthetic.eq1", "station_stay_fixes_jump_out_of_the_zone", _jumping)
