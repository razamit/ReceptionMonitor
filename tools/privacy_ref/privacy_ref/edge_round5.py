"""Cases for the review of the F7 profile fix (docs/reviews/W04-f7-tie-review.md, findings 2 and 3).

- The time of a fix is the `t_ms` of its tick, also in the 15 s gap of F4 and in the one of the F7
  chain (step 1). In each pair one fix beside the gap is 3 s old, so that both sides come out
  wrong with `fix_t_ms`: at 15,000 ms the fix before the gap (18 s by `fix_t_ms`), at 15,001 ms
  the one after it (12.001 s). On the equator bundle `synthetic.eq1`, exact.
- An F7 run over a junction, from line 's' to the underground station V on line 't' and back, on
  `synthetic.4`. Every extrapolated sample must lie at its distance from F along both lines.

Registered into edge_cases.CASES."""

from __future__ import annotations

from .edge_cases import JUNCTION, rides
from .edge_round2 import _from_a, _register, _to

OLD_MS = 3000


def _age(tk, k):
    tk.ticks[k]["fix"]["fix_t_ms"] -= OLD_MS


def _f4_gap(tk, gap_ms):
    """A to C in blocks of three fast fixes and a slow one, the gap before the third fast fix.
    With the gap in one candidate the three are a moving group; closed there, no block has one."""
    _from_a(tk)
    for m in range(1000, 39401, 600):
        tk.on("s", m, 8.0, speed=20.0)
        before = tk.on("s", m + 100, 8.0, speed=20.0)
        after = tk.on("s", m + 400, 8.0, speed=20.0, gap_ms=gap_ms)
        tk.on("s", m + 500, 8.0, speed=1.0)
        _age(tk, before if gap_ms <= 15000 else after)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == ([("A", "C")] if gap_ms <= 15000 else [])


def _chain_gap(tk, gap_ms):
    """G at km 47.1, one fix without a speed 450 m on after the gap, then no fix for 1,000 s. In
    the chain that fix is F and the ride goes to U; without it F7 does not apply."""
    _from_a(tk)
    _to(tk, 1000, 47100, 150, 30.0)
    before = len(tk.ticks) - 1
    after = tk.on("s", 47550, 8.0, speed=-1, gap_ms=gap_ms)
    _age(tk, before if gap_ms <= 15000 else after)
    tk.none(200)
    return None, lambda r: rides(r) == [("A", "U" if gap_ms <= 15000 else "C")]


for _side, _ms in (("at", 15000), ("over", 15001)):
    _register("F4", _side, "synthetic.eq1", "fix_gap_15s_fix_3s_old", lambda tk, x=_ms: _f4_gap(tk, x))
    _register("F7", _side, "synthetic.eq1", "chain_gap_15s_fix_3s_old", lambda tk, x=_ms: _chain_gap(tk, x))


# ---- an F7 run over a junction ---------------------------------------------------------------------
V, BRAKE = 22.0, 0.5
JUNCTION_M, V_M = 20000.0, 4000.0


def _over_junction(tk, start, end, leaving):
    """At 22 m/s along 's' between the station at `start` (D at km 7, B at km 30) and `end`, 1 km
    from the junction; 400 s without a fix on the other side of `end`."""
    d = 1 if end > start else -1
    ms = [start + d * V * 5 * k for k in range(1, int(abs(end - start) / (V * 5)) + 1)]
    if leaving:
        tk.none(80)
        for m in reversed(ms):
            tk.on("s", m, 5.0, speed=V)
        tk.dwell("s", start, 6, 5.0)
    else:
        tk.dwell("s", start, 6, 5.0)
        for m in ms:
            tk.on("s", m, 5.0, speed=V)
        tk.none(80)
    f_tick = 80 if leaving else 5 + len(ms)
    to_junction = abs(JUNCTION_M - ms[-1])
    dist = to_junction + V_M
    last = dist / V + V / (2 * BRAKE)

    want = {}  # tick: (line, m) of every tick that F6 leaves, those before V's zone
    for k in range(1, int(last / 5) + 1):
        left = last - 5.0 * k
        s = V * 5.0 * k if left > V / BRAKE else dist - BRAKE / 2 * left ** 2
        if s < dist - 400.0:
            on_s = s < to_junction
            want[f_tick - k if leaving else f_tick + k] = ("s", ms[-1] + d * s) if on_s else ("t", s - to_junction)

    def check(r):
        name = "D" if d > 0 else "B"
        if rides(r) != [("V", name) if leaving else (name, "V")]:
            return False
        got = {x["tick"]: (x["line"], x["m"]) for x in r["rides"][0]["samples"] if x["loc_source"] == "extrapolated"}
        return set(got) == set(want) and {line for line, _ in got.values()} == {"s", "t"} and \
            all(got[k][0] == line and abs(got[k][1] - m) < 0.02 for k, (line, m) in want.items())
    return None, check


for _from, _start, _end in (("below", 7000.0, 19000.0), ("above", 30000.0, 21000.0)):
    for _way in ("arrive", "leave"):
        _register("F7", "over", JUNCTION, f"profile_over_junction_{_from}_{_way}",
                  lambda tk, a=_start, b=_end, w=_way: _over_junction(tk, a, b, w == "leave"))
