"""Cases for what the ports asked of SPEC.md (docs/reports/W11-leg-port.md) and this model did another way:

- F7 step 4 and the tunnel lengths of step 2 are added from left to right, without a corrected sum.
  Python's `sum` corrects its rounding since 3.12. On equator bundles, where all else is exact.
- The junction sign takes the scales at the latitude of the point `a_m` on line a, whichever way
  the train goes. Shown on `synthetic.5`, whose two lines meet at a right angle.
- F10: a leg that is both too long and too short is `too_long`.

Registered into edge_cases.CASES."""

from __future__ import annotations

from .edge_cases import SQUARE, TUNNELS, go, ms_range, rides
from .edge_round2 import _register

# The mean is 10 m/s, D = 11,900 / 10 + 10 = 1,200 s and F7 applies. From left to right the sum is
# 119.99999999999999, so D is just over 1,200 and F7 does not apply. From right to left it is 120.
SPEEDS = [10.93, 10.93, 9.71, 9.63, 9.68, 9.28, 10.59, 9.47, 9.88, 9.74, 9.17, 10.99]


def _mean_speed(tk, leaving):
    """The last (first) 12 fixes before (after) U with SPEEDS in tick order, 1,500 s without a fix."""
    last = 46100.0
    before = ms_range(1000, last - 12 * 150, 150)
    near = [last - 150.0 * k for k in range(11, -1, -1)]
    if leaving:
        tk.none(300)
        for m, v in zip(reversed(near), SPEEDS):
            tk.on("s", m, 8.0, speed=v)
        go(tk, before[::-1])
        tk.dwell("s", 1000, 12, lateral=10)
    else:
        tk.dwell("s", 1000, 12, lateral=10)
        go(tk, before)
        for m, v in zip(near, SPEEDS):
            tk.on("s", m, 8.0, speed=v)
        tk.none(300)
    return None, lambda r: rides(r) == [("C", "A") if leaving else ("A", "C")]


_register("F7", "over", "synthetic.eq3", "mean_speed_added_in_tick_order_arrive", lambda tk: _mean_speed(tk, False))
_register("F7", "over", "synthetic.eq3", "mean_speed_added_in_tick_order_leave", lambda tk: _mean_speed(tk, True))


def _open_length(tk):
    """From C to F at km 12.5, 11,000 m before W, 8,000 of them in five tunnels."""
    tk.dwell("s", 40000, 12, lateral=10)
    go(tk, ms_range(12500, 40000, 100)[::-1], 20.0)
    tk.none(240)
    return None, lambda r: rides(r) == [("C", "B")]


_register("F7", "over", TUNNELS, "tunnel_lengths_added_in_bundle_order", _open_length)


def _square(tk, from_t):
    """A to T over the junction, or back, with a fix 60 m from it on either line: one leg."""
    at = tk.bundle.junctions[0][1]
    way = [("s", 8000.0)] * 12 + [("s", m) for m in ms_range(8000, at - 100, 125)] + [("s", at - 60.0)] \
        + [("t", m) for m in ms_range(60, 12000, 125)] + [("t", 12000.0)] * 12
    for line, m in reversed(way) if from_t else way:
        tk.on(line, m, 3.0, speed=0.0 if (line, m) in (way[0], way[-1]) else 25.0)
    return None, lambda r: rides(r) == [("T", "A") if from_t else ("A", "T")]


_register("F5", "under", SQUARE, "junction_sign_from_a_to_b", lambda tk: _square(tk, False))
_register("F5", "under", SQUARE, "junction_sign_from_b_to_a", lambda tk: _square(tk, True))


def _too_long_and_short(tk):
    """3,601 samples at one a second, the first and the last 4,999 m apart."""
    tk.step_ms = 1000
    tk.dwell("s", 1000, 12, lateral=10)
    pts = [1450 + 4999 * k / 3600 for k in range(3601)]
    go(tk, [1000, 1100, 1200, 1300, 1399.9] + pts + [6600.1, 6700], speed=16.0)
    tk.dwell("s", 7000, 12, lateral=5)
    return None, lambda r: [x["outcome"] for x in r["legs"]] == ["too_long"]


_register("F10", "over", "synthetic.1", "too_long_and_too_short", _too_long_and_short)
