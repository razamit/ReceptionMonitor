"""Exact threshold cases on the synthetic straight track: one just under and one just
over every threshold of F1 to F11 (plan section 4, review finding 10). Each case gives
a recording, the synthetic bundle it uses and a check on the result. The unit tests
assert the checks; the fixture writer stores the full results."""

from __future__ import annotations

from .geo import Bundle
from .synth import EqTicks, Ticks, equator_bundle, junction_bundle, many_tunnels_bundle, square_junction_bundle, \
    straight_bundle

VARIANTS = {"synthetic.1": 50000.0, "synthetic.2": 39000.0, "synthetic.3": 47000.0}
JUNCTION = "synthetic.4"  # an underground station past a junction (edge_round5)
SQUARE, TUNNELS = "synthetic.5", "synthetic.eq11"  # edge_round6
MADE = {JUNCTION: junction_bundle, SQUARE: square_junction_bundle, TUNNELS: many_tunnels_bundle}
_BUNDLES = {}


C_AT = {"synthetic.2": 37000.0}


def bundle_json(name):
    if name in EQ_VARIANTS:
        tunnel_from, c_m, *extra = EQ_VARIANTS[name]
        return equator_bundle(name, tunnel_from, c_m, extra=extra[0] if extra else ())
    if name in MADE:
        return MADE[name](name)
    return straight_bundle(name, VARIANTS[name], c_m=C_AT.get(name, 40000.0))


def bundle_names():
    return list(VARIANTS) + list(MADE) + list(EQ_VARIANTS)


def bundle(name):
    if name not in _BUNDLES:
        _BUNDLES[name] = Bundle.from_json(bundle_json(name))
    return _BUNDLES[name]


def ms_range(a, b, step):
    out, m = [], a
    while m <= b + 1e-9:
        out.append(round(m, 6))
        m += step
    return out


def evenly(a, b, n):
    """n points strictly between a and b."""
    return [a + (b - a) * (k + 1) / (n + 1) for k in range(n)]


def go(tk, ms, speed=30.0, lateral=8.0, **kw):
    return [tk.on("s", m, lateral, speed=speed, **kw) for m in ms]


def a_to_c(tk, speed=30.0, **kw):
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, 40000, speed * 5), speed, **kw)
    tk.dwell("s", 40000, 12, lateral=5)


def rides(r):
    return [(x["from_station"], x["to_station"]) for x in r["rides"]]


def sample_at(r, tick):
    for ride in r["rides"]:
        for s in ride["samples"]:
            if s["tick"] == tick:
                return s
    return None


CASES = []


def case(rule, side, variant="synthetic.1"):
    def deco(fn):
        CASES.append({"id": f"{rule.lower()}-{fn.__name__}-{side}", "rule": rule,
                      "side": side, "variant": variant, "build": fn})
        return fn
    return deco


def pair(rule, name, variant, under, over, build):
    """Register an under and an over case from one builder build(tk, value)."""
    for side, value in (("under", under), ("over", over)):
        def fn(tk, value=value):
            return build(tk, value)
        fn.__name__ = name
        case(rule, side, variant)(fn)


# ---- F1 ---------------------------------------------------------------------------
pair("F1", "accuracy_50", "synthetic.1", 50.0, 50.01,
     lambda tk, v: (a_to_c(tk, acc=v), lambda r: len(r["rides"]) == (1 if v <= 50 else 0)))
pair("F1", "age_5000ms", "synthetic.1", 5000, 5001,
     lambda tk, v: (a_to_c(tk, age_ms=v), lambda r: len(r["rides"]) == (1 if v <= 5000 else 0)))
pair("F1", "mock", "synthetic.1", False, True,
     lambda tk, v: (a_to_c(tk, mock=v), lambda r: len(r["rides"]) == (0 if v else 1)))


def _dup(tk, delta):
    tk.dwell("s", 1000, 12, lateral=10)
    ids = go(tk, ms_range(1000, 40000, 150))
    tk.dwell("s", 40000, 12, lateral=5)
    k = ids[130]
    prev = tk.ticks[k - 1]["fix"]["fix_t_ms"]
    tk.ticks[k]["fix"]["fix_t_ms"] = prev + delta
    want = "gps" if delta > 0 else "interpolated"
    return None, lambda r: sample_at(r, k)["loc_source"] == want


pair("F1", "duplicate_fix_time", "synthetic.1", 1, 0, _dup)
pair("F1", "out_of_order_fix", "synthetic.1", 1, -1, _dup)


# ---- F2 ---------------------------------------------------------------------------
def _probe(tk, m_probe, lateral, want):
    tk.dwell("s", 1000, 12, lateral=10)
    ms = ms_range(1000, 40000, 150)
    j = min(range(len(ms)), key=lambda i: abs(ms[i] - m_probe))
    ms[j] = m_probe
    ids = [tk.on("s", m, lateral if i == j else 8.0, speed=30.0) for i, m in enumerate(ms)]
    tk.dwell("s", 40000, 12, lateral=5)
    k = ids[j]
    return None, lambda r: sample_at(r, k)["loc_source"] == want


pair("F2", "corridor_100m", "synthetic.1", 99.99, 100.01,
     lambda tk, v: _probe(tk, 15100, v, "gps" if v <= 100 else "interpolated"))
pair("F2", "tunnel_portal_150m", "synthetic.1", 25149.99, 25150.01,
     lambda tk, v: _probe(tk, v, 8.0, "gps" if v - 25000 <= 150 else "interpolated"))


def _two_wide(tk, lateral):
    tk.dwell("s", 1000, 12, lateral=10)
    for m in ms_range(1000, 40000, 150):
        lat = lateral if 35000 <= m < 35300 else 8.0
        tk.on("s", m, lat, speed=30.0)
    tk.dwell("s", 40000, 12, lateral=5)
    want = [("A", "C")] if lateral <= 108 else [("A", "B")]
    return None, lambda r: rides(r) == want


pair("F2", "off_band_100_plus_acc", "synthetic.1", 107.99, 108.01, _two_wide)


# ---- F3 ---------------------------------------------------------------------------
def _offs(tk, n):
    tk.dwell("s", 1000, 12, lateral=10)
    for m in ms_range(1000, 40000, 150):
        lat = 400.0 if 35000 <= m < 35000 + 150 * n else 8.0
        tk.on("s", m, lat, speed=30.0)
    tk.dwell("s", 40000, 12, lateral=5)
    want = [("A", "C")] if n < 2 else [("A", "B")]
    return None, lambda r: rides(r) == want


pair("F3", "off_fixes_2", "synthetic.1", 1, 2, _offs)


def _gap(tk, gap_ms):
    """No fix for 20 minutes while the train covers 10 km (8.3 m/s on average, a train
    step by F5 step 3): the run gap alone decides whether the ride is cut."""
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, 19000, 150))
    tk.on("s", 29000, 8.0, speed=30.0, gap_ms=gap_ms)
    go(tk, ms_range(29150, 40000, 150))
    tk.dwell("s", 40000, 12, lateral=5)
    want = [("A", "C")] if gap_ms <= 1200000 else [("B", "C")]  # A to D is too short
    return None, lambda r: rides(r) == want


pair("F3", "on_gap_1200s", "synthetic.1", 1200000, 1200001, _gap)


# ---- F4 ---------------------------------------------------------------------------
def _pattern(tk, n_fast):
    tk.dwell("s", 1000, 12, lateral=10)
    for i, m in enumerate(ms_range(1000, 40000, 150)):
        tk.on("s", m, 8.0, speed=30.0 if i % (n_fast + 1) < n_fast else 1.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: len(r["rides"]) == (1 if n_fast >= 3 else 0)


pair("F4", "min_fixes_3", "synthetic.1", 3, 2, _pattern)


def _fixgap(tk, step):
    tk.step_ms = step
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, 40000, 450))
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: len(r["rides"]) == (1 if step <= 15000 else 0)


pair("F4", "fix_gap_15s", "synthetic.1", 15000, 15001, _fixgap)


def _speed(tk, v):
    tk.dwell("s", 1000, 12, lateral=10)
    for i, m in enumerate(ms_range(1000, 40000, 150)):
        tk.on("s", m, 8.0, speed=30.0 if i % 10 == 0 else v)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: len(r["rides"]) == (1 if v >= 8 else 0)


pair("F4", "speed_8", "synthetic.1", 8.0, 7.99, _speed)


def _advance(tk, adv):
    tk.dwell("s", 1000, 12, lateral=10)
    m = 1000.0
    while m < 39000:
        for j in range(3):
            tk.on("s", m + j * adv / 2, 8.0, speed=20.0)
        tk.on("s", m + adv + 340, 8.0, speed=1.0)
        m += adv + 680
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: len(r["rides"]) == (1 if adv >= 60 else 0)


pair("F4", "advance_60m", "synthetic.1", 60.01, 59.99, _advance)


# ---- F5 ---------------------------------------------------------------------------
def _stop(tk, extra_ms):
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, 30000, 125), speed=25.0)
    tk.dwell("s", 30000, 35, lateral=6)
    tk.on("s", 30000, 8.0, speed=25.0, gap_ms=5000 + extra_ms)
    go(tk, ms_range(30125, 40000, 125), speed=25.0)
    tk.dwell("s", 40000, 12, lateral=5)
    want = [("A", "C")] if extra_ms <= 0 else [("A", "B"), ("B", "C")]
    return None, lambda r: rides(r) == want


pair("F5", "station_stop_180s", "synthetic.1", 0, 1, _stop)


def _progress(tk, end_m):
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, 2900, 100) + [end_m], speed=20.0)
    tk.dwell("s", 3200, 12, lateral=10)
    want = "one_station" if end_m - 1000 >= 2000 else "no_progress"
    return None, lambda r: [x["outcome"] for x in r["legs"]] == [want]


pair("F5", "progress_2000m", "synthetic.1", 3000.01, 2999.99, _progress)
pair("F5", "peak_15", "synthetic.1", 15.0, 14.99,
     lambda tk, v: (a_to_c(tk, speed=v), lambda r: [x["outcome"] for x in r["legs"]]
                    == (["kept"] if v >= 15 else ["no_peak"])))


# ---- F6 ---------------------------------------------------------------------------
def _over_start(tk, m2):
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, [1000, 1150, 1300, 1399.9, m2] + ms_range(1850, 40000, 150))
    tk.dwell("s", 40000, 12, lateral=5)
    want = [("A", "C")] if m2 - 1400 <= 300 else [("D", "C")]
    return None, lambda r: rides(r) == want


def _over_end(tk, m2):
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, 39000, 150) + [m2, 39600.1, 39750, 39900])
    tk.dwell("s", 40000, 12, lateral=5)
    want = [("A", "C")] if 39600 - m2 <= 300 else [("A", "B")]
    return None, lambda r: rides(r) == want


pair("F6", "overshoot_start_300m", "synthetic.1", 1699.99, 1700.01, _over_start)
pair("F6", "overshoot_end_300m", "synthetic.1", 39300.01, 39299.99, _over_end)


# ---- F7 ---------------------------------------------------------------------------
def _approach(tk, last_m, nofix_s, speed=30.0, slow_last=None, last_gap_ms=None):
    tk.dwell("s", 1000, 12, lateral=10)
    ms = ms_range(1000, last_m - 1, 150) + [last_m]
    for i, m in enumerate(ms):
        sp = slow_last if slow_last and i >= len(ms) - 12 else speed
        tk.on("s", m, 8.0, speed=sp)
    n = int(nofix_s // 5)
    tk.none(n)
    if last_gap_ms is not None:
        tk.none(1, gap_ms=last_gap_ms)


pair("F7", "track_20000m", "synthetic.2", 38000.01, 37999.99,
     lambda tk, v: (_approach(tk, v, 1000),
                    lambda r: rides(r) == ([("A", "U")] if v >= 38000 else [("A", "C")])))
pair("F7", "open_3000m", "synthetic.1", 47000.01, 46999.99,
     lambda tk, v: (_approach(tk, v, 1000),
                    lambda r: rides(r) == ([("A", "U")] if v >= 47000 else [("A", "C")])))
pair("F7", "extension_1200s", "synthetic.3", 46100.01, 46099.99,
     lambda tk, v: (_approach(tk, v, 1500, slow_last=10.0),
                    lambda r: rides(r) == ([("A", "U")] if v >= 46100 else [("A", "C")])))
pair("F7", "fit_speed_50", "synthetic.1", 10, -10,
     lambda tk, v: (_approach(tk, 47250.0, 260, last_gap_ms=5000 + v),
                    lambda r: rides(r) == ([("A", "U")] if v > 0 else [("A", "C")])
                    and (v < 0 or r["legs"][0]["f7_end"]["mode"] == "fit")))


# ---- F8 ---------------------------------------------------------------------------
def _switch(tk, lateral):
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, 19900, 150), lateral=0.0)
    k = tk.on("t", 40.0, lateral, speed=30.0)
    go(tk, ms_range(20200, 40000, 150), lateral=0.0)
    tk.dwell("s", 40000, 12, lateral=5)
    want = "t" if lateral < 25 else "s"
    return None, lambda r: sample_at(r, k)["line"] == want


pair("F8", "line_switch_15m", "synthetic.1", 24.95, 25.05, _switch)


# ---- F9 ---------------------------------------------------------------------------
def _hour(tk, shift_ms):
    a_to_c(tk)
    t0 = tk.ticks[15]["t_ms"]  # first kept: 12 dwell ticks, then m 1000, 1150, 1300
    tk.wall = 1797926400000 - t0 + shift_ms  # 2026-12-22 10:00 Israel time
    want = "2026-12-22T10:00:00+02:00" if shift_ms >= 0 else "2026-12-22T09:00:00+02:00"
    return None, lambda r: r["rides"][0]["started_hour"] == want


pair("F9", "hour_boundary", "synthetic.1", 0, -1, _hour)


# ---- F10 --------------------------------------------------------------------------
def _count(tk, n):
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, [1000, 1100, 1200, 1300, 1399.9] + evenly(1400, 6600, n) + [6600.1, 6700], speed=20.0)
    tk.dwell("s", 7000, 12, lateral=5)
    return None, lambda r: [x["outcome"] for x in r["legs"]] == (["kept"] if n >= 60 else ["too_short"])


def _length(tk, length):
    tk.dwell("s", 1000, 12, lateral=10)
    pts = [1450 + length * k / 69 for k in range(70)]
    go(tk, [1000, 1100, 1200, 1300, 1399.9] + pts + [6600.1, 6700], speed=20.0)
    tk.dwell("s", 7000, 12, lateral=5)
    return None, lambda r: [x["outcome"] for x in r["legs"]] == (["kept"] if length >= 5000 else ["too_short"])


def _many(tk, n):
    tk.step_ms = 1000
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, [1000, 1100, 1200, 1300, 1399.9] + evenly(1400, 39600, n) + [39600.1, 39700], speed=16.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: [x["outcome"] for x in r["legs"]] == (["kept"] if n <= 3600 else ["too_long"])


pair("F10", "min_ticks_60", "synthetic.1", 60, 59, _count)
pair("F10", "min_length_5000m", "synthetic.1", 5000.01, 4999.99, _length)
pair("F10", "max_ticks_3600", "synthetic.1", 3600, 3601, _many)


# ---- F11 --------------------------------------------------------------------------
def _span(tk, end_t):
    a_to_c(tk)
    tk.ticks.append({"t_ms": end_t})
    return None, lambda r: r["status"] == ("ok" if end_t <= 18000000 else "error")


pair("F11", "recording_18000s", "synthetic.1", 18000000, 18000001, _span)


def _mangle(kind):
    def fn(tk):
        a_to_c(tk)
        if kind == "geom_version":
            tk.geom_override = "synthetic.9"
        elif kind == "filter_version":
            tk.filter_override = 2
        elif kind == "tick_order":
            tk.ticks[40]["t_ms"] = tk.ticks[39]["t_ms"]
        elif kind == "bad_fix":
            tk.ticks[40]["fix"]["lat"] = None
        return None, lambda r: r["status"] == "error" and r["error"] == kind
    fn.__name__ = kind
    return fn


for _kind in ("geom_version", "filter_version", "tick_order", "bad_fix"):
    case("F11", "over")(_mangle(_kind))


def build(c):
    """Return (recording, bundle, check) for a registered case."""
    tk = (EqTicks if c["variant"] in EQ_VARIANTS or c["variant"] == TUNNELS else Ticks)(bundle(c["variant"]))
    _, check = c["build"](tk)
    rec = tk.recording(getattr(tk, "geom_override", c["variant"]))
    if hasattr(tk, "wall"):
        rec["wall_ms_at_t0"] = tk.wall
    if hasattr(tk, "filter_override"):
        rec["filter_version"] = tk.filter_override
    return rec, bundle(c["variant"]), check


from .edge_exact import EQ as EQ_VARIANTS  # noqa: E402  registers the exact cases
from . import edge_round2  # noqa: E402,F401  registers the second fix round cases
from . import edge_round3  # noqa: E402,F401  registers the third fix round cases
from . import edge_round4  # noqa: E402,F401  registers the cases of the third round's review
from . import edge_round5  # noqa: E402,F401  registers the cases of the F7 profile and tie review
from . import edge_round6  # noqa: E402,F401  registers the cases of the Android port's review
