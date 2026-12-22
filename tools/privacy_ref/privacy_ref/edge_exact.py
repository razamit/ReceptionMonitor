"""More threshold cases, after the W04 review's mutation runs.

- Side "at": a case exactly on a threshold, on the equator bundles of synth.py, where
  the SPEC formula is exact in IEEE doubles. They pin which side of each comparison the
  equal value falls on (the 13 `<=` against `<` mutants the review found unkilled).
- Cases for rules no earlier case reached: a fix from the future (M03), an off fix
  between two fast fixes (M24), the clipped zone meeting point (M34), the F7 fit's
  1,200 s cap (M41), a departure stretch after an arrival extension (M47), and F6's
  300 m rule when F7 sets the end station (review finding 5).
Registered into edge_cases.CASES, which imports this module last."""

from __future__ import annotations

from .edge_cases import _approach, _over_end, _over_start, _probe, _progress, a_to_c, case, go, ms_range, \
    pair, rides
from .synth import offset_near

EQ = {"synthetic.eq1": (50000.0, 40000.0), "synthetic.eq2": (39000.0, 37000.0),
      "synthetic.eq3": (47000.0, 40000.0), "synthetic.eq4": (56000.0, 40000.0)}


def at(rule, variant="synthetic.eq1"):
    return case(rule, "at", variant)


def f7_mode(r, mode):
    return bool(r["legs"]) and r["legs"][0].get("f7_end", {}).get("mode") == mode


# ---- F2 ---------------------------------------------------------------------------
@at("F2")
def corridor_100m(tk):  # d = 100 is on
    return _probe(tk, 15100.0, 100.0, "gps")


@at("F2")
def tunnel_portal_150m(tk):  # 150 m from the portal is not inside: on
    return _probe(tk, 25160.0, 8.0, "gps")


@at("F2")
def off_band_100_plus_acc(tk):  # d = 100 + acc is not off: no fix, the run goes on
    lat, d = offset_near(108.0)
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, 34850, 150))
    for m in (35000.0, 35140.0, 35280.0):
        tk.on("s", m, 108.0, lat=lat, acc=d - 100.0, speed=30.0)
    go(tk, ms_range(35420, 40000, 150))
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == [("A", "C")]


# ---- F4, F5 -----------------------------------------------------------------------
@at("F4")
def advance_60m(tk):  # groups advancing exactly 60 m are moving groups
    tk.dwell("s", 1000, 12, lateral=10)
    m = 1000
    while m < 39000:
        for off in (0, 40, 60):
            tk.on("s", float(m + off), 8.0, speed=20.0)
        tk.on("s", float(m + 400), 8.0, speed=1.0)
        m += 740
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: len(r["rides"]) == 1


@at("F5")
def progress_2000m(tk):  # exactly 2,000 m of progress is enough
    return _progress(tk, 3000.0)


def _off_between(tk, lateral):
    tk.dwell("s", 1000, 12, lateral=10)
    for i, m in enumerate(ms_range(1000, 40000, 150)):
        k = i % 6
        tk.on("s", m, lateral if k == 2 else 8.0, speed=1.0 if k == 5 else 30.0)
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: len(r["rides"]) == (1 if lateral < 100 else 0)


pair("F4", "off_fix_between", "synthetic.1", 8.0, 400.0, _off_between)
pair("F1", "fix_from_future", "synthetic.1", 0, -1,
     lambda tk, v: (a_to_c(tk, age_ms=v), lambda r: len(r["rides"]) == (1 if v >= 0 else 0)))


# ---- F6 ---------------------------------------------------------------------------
@at("F6")
def overshoot_start_300m(tk):
    return _over_start(tk, 1700.0)


@at("F6")
def overshoot_end_300m(tk):
    return _over_end(tk, 39300.0)


@at("F6")
def zone_end_inclusive(tk):  # a tick exactly on the zone end is in the station
    tk.dwell("s", 1000, 12, lateral=10)
    ids = go(tk, [1000.0, 1150.0, 1300.0, 1400.0] + ms_range(1550, 40000, 150))
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: r["rides"][0]["samples"][0]["tick"] == ids[4]


@at("F6")
def meeting_point_nearer_m(tk):  # km 10.5 is in E and F; F's m is nearer
    go(tk, [10500.0] + ms_range(10650, 40000, 150))
    tk.dwell("s", 40000, 12, lateral=5)
    return None, lambda r: rides(r) == [("F", "C")]


def _f7_end_gap(tk, last_tau_s):
    """F7 profile to U (D = 388.3 s); regular ticks up to last_tau_s, then one at 400 s."""
    _approach(tk, 47250.0, 0)
    tk.none(int(last_tau_s // 5))
    tk.none(1, gap_ms=int((400 - last_tau_s) * 1000))
    want = [("A", "U")] if last_tau_s >= 380 else [("A", "C")]
    return None, lambda r: rides(r) == want and "f7_end" in r["legs"][0]


pair("F6", "f7_end_within_300m", "synthetic.1", 385, 330, _f7_end_gap)


# ---- F7 ---------------------------------------------------------------------------
@at("F7", "synthetic.eq2")
def track_20000m(tk):
    return _approach(tk, 38000.0, 1000), lambda r: rides(r) == [("A", "U")]


@at("F7")
def open_3000m(tk):
    return _approach(tk, 47000.0, 1000), lambda r: rides(r) == [("A", "U")]


@at("F7", "synthetic.eq3")
def extension_1200s(tk):  # D = 11900 / 10 + 10 = 1200
    return _approach(tk, 46100.0, 1500, slow_last=10.0), lambda r: f7_mode(r, "profile")


@at("F7")
def stretch_equals_profile(tk):  # T = D = 10740 / 20 + 20 = 557 s: the profile applies
    return _approach(tk, 47260.0, 555, speed=20.0, last_gap_ms=2000), lambda r: f7_mode(r, "profile")


@at("F7")
def tick_at_profile_end(tk):  # the only stretch tick is at tau = D: an extension tick
    return _approach(tk, 47260.0, 0, speed=20.0, last_gap_ms=557000), lambda r: f7_mode(r, "profile")


@at("F7")
def fit_speed_50(tk):  # dist 10000, T 250: v' = 0.5 (250 - 150) = 50
    return _approach(tk, 48000.0, 245, last_gap_ms=5000), lambda r: f7_mode(r, "fit")


@at("F7", "synthetic.eq4")
def fit_root_zero(tk):  # dist 2500, T 100: T^2 = 2 dist / a, v' = 50
    return _approach(tk, 55500.0, 95, last_gap_ms=5000), lambda r: f7_mode(r, "fit")


def _fit_cap(tk, gap_ms):  # dist 11000, v 8.2 (D 1349 s), T = 1195 s + gap
    _approach(tk, 47000.0, 1195, slow_last=8.2, last_gap_ms=gap_ms)
    if gap_ms <= 5000:
        return None, lambda r: f7_mode(r, "fit")
    return None, lambda r: rides(r) == [("A", "C")]


@at("F7", "synthetic.eq3")
def fit_cap_1200s(tk):  # T = 1200 s: the fit applies
    return _fit_cap(tk, 5000)


@case("F7", "over", "synthetic.eq3")
def fit_cap_1200s_(tk):  # T = 1200.01 s: it does not (the id ends in "-over")
    return _fit_cap(tk, 5010)


def departure_after_arrival_extension(tk):
    """Arrive at U, 500 s underground, leave: the departure stretch starts after the
    arrival extension, so it is too short for F7 and the second ride starts at C."""
    _approach(tk, 47250.0, 0)
    tk.none(100)
    go(tk, [47250 - 150 * k for k in range(int((47250 - 30000) / 150) + 1)])
    tk.dwell("s", 30000, 12, lateral=6)
    return None, lambda r: rides(r) == [("A", "U"), ("C", "B")] and "f7_start" not in r["legs"][1]


case("F7", "over")(departure_after_arrival_extension)


# ---- F10 --------------------------------------------------------------------------
@at("F10")
def min_length_5000m(tk):  # first kept km 1.46, last km 6.46: exactly 5,000 m
    tk.dwell("s", 1000, 12, lateral=10)
    pts = [1460.0 + 5000.0 * k / 69 for k in range(70)]
    go(tk, [1000, 1100, 1200, 1300, 1399.9] + pts + [6600.1, 6700], speed=20.0)
    tk.dwell("s", 7000, 12, lateral=5)
    return None, lambda r: [x["outcome"] for x in r["legs"]] == ["kept"]


# ---- rules added in the W04 fix round ---------------------------------------------
def _above_tunnel(tk, lateral):
    """Two fixes with good accuracy above the km 25 tunnel: 60 m beside it they are no
    fix; 400 m beside it they are off, even though the nearest track is in the tunnel."""
    tk.dwell("s", 1000, 12, lateral=10)
    for m in ms_range(1000, 40000, 150):
        tk.on("s", m, lateral if 25400 <= m < 25700 else 8.0, speed=30.0)
    tk.dwell("s", 40000, 12, lateral=5)
    want = [("A", "C")] if lateral < 100 else [("B", "C")]  # A to D is too short
    return None, lambda r: rides(r) == want


pair("F2", "far_above_tunnel", "synthetic.1", 60.0, 400.0, _above_tunnel)


def _slow_before_portal(tk, departure):
    """Four slow on fixes (7.5 m/s) among the 12 nearest the tunnel. F7's speed counts
    moving fixes only (30 m/s, D = 388 s), so a 450 s stretch takes the profile; with
    the slow fixes counted it would be a fit."""
    speeds = [30.0] * 8 + [7.5] * 4 + [30.0] * 8
    ms = [47250.0 - 150 * k for k in range(len(speeds))][::-1]
    if departure:
        tk.none(90)
        for m, sp in zip(reversed(ms), speeds[::-1]):
            tk.on("s", m, 8.0, speed=sp)
        go(tk, [ms[0] - 150 * k for k in range(1, int((ms[0] - 30000) / 150) + 1)])
        tk.dwell("s", 30000, 12, lateral=6)
        return None, lambda r: r["legs"][0].get("f7_start", {}).get("mode") == "profile"
    tk.dwell("s", 1000, 12, lateral=10)
    go(tk, ms_range(1000, ms[0] - 1, 150))
    for m, sp in zip(ms, speeds):
        tk.on("s", m, 8.0, speed=sp)
    tk.none(90)
    return None, lambda r: f7_mode(r, "profile")


def speed_of_moving_fixes_arrival(tk):
    return _slow_before_portal(tk, False)


def speed_of_moving_fixes_departure(tk):
    return _slow_before_portal(tk, True)


case("F7", "over")(speed_of_moving_fixes_arrival)
case("F7", "over")(speed_of_moving_fixes_departure)


def _f7_start_gap(tk, first_tau_s):
    """Departure from U (D = 388.3 s): the recording starts 400 s before the first fix,
    then nothing until first_tau_s before it, then regular ticks."""
    tk.none(1)
    tk.none(1, gap_ms=int((400 - first_tau_s) * 1000))
    tk.none(int(first_tau_s // 5) - 1)
    go(tk, [47250 - 150 * k for k in range(int((47250 - 30000) / 150) + 1)])
    tk.dwell("s", 30000, 12, lateral=6)
    want = [("U", "B")] if first_tau_s >= 380 else [("C", "B")]
    return None, lambda r: rides(r) == want and "f7_start" in r["legs"][0]


pair("F6", "f7_start_within_300m", "synthetic.1", 385, 330, _f7_start_gap)
