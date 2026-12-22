"""Unit tests for two rules the fixtures cannot reach exactly (W04 review M17, M53)."""

from privacy_ref import edge_cases as E
from privacy_ref.classify import TickInfo, place
from privacy_ref.ends import clip
from privacy_ref.geo import Bundle, scales
from privacy_ref.legs import Leg


def _pair_15m(kx, ky):
    """lat, lon where the SPEC distances to s (lat * ky) and to t ((lon - 35.005) * kx)
    differ by exactly 15 m (searched over neighbouring doubles)."""
    import math
    lon = 35.005 + 35.0 / kx
    for _ in range(200):
        target = (lon - 35.005) * kx - 15.0
        lat = target / ky
        for _ in range(40):
            got = (lat - 0.0) * ky
            if got == target:
                return lat, lon
            lat = math.nextafter(lat, math.inf if got < target else -math.inf)
        lon = math.nextafter(lon, math.inf)
    raise ValueError("no exact pair")


def test_line_switch_at_exactly_15m_takes_the_nearest(params):
    """F8a: the previous line is kept only when it is less than 15 m farther. Line s runs
    east on the equator, line t crosses it north-south at 35.005 E; both distances are
    exact there (20 m to s, 35 m to t)."""
    kx, ky = scales(0.0)
    b = Bundle.from_json({"format": 1, "geom_version": "u", "crs": "EPSG:4326", "stations": [],
                          "junctions": [], "lines": [
                              {"id": "s", "length_m": 1113.2, "v": [[35.0, 0.0, 0.0], [35.01, 0.0, 1113.2]],
                               "tunnels_m": []},
                              {"id": "t", "length_m": 222.6, "v": [[35.005, -0.001, 0.0], [35.005, 0.001, 222.6]],
                               "tunnels_m": []}]})
    lat, lon = _pair_15m(kx, ky)
    d_s, d_t = b.by_id["s"].distance(lat, lon)[0], b.by_id["t"].distance(lat, lon)[0]
    assert d_t - d_s == 15.0 and b.nearest(lat, lon)[1] == "s"
    info = TickInfo(0, 0, "on", fix={"lat": lat, "lon": lon})
    p = params["filter"]
    assert place(info, b, "t", p)[0] == "s"  # 35 - 20 = 15 is not less than 15
    p2 = dict(p, f8_line_switch_m=15.01)
    assert place(info, b, "t", p2)[0] == "t"


def test_same_station_at_both_ends_is_one_station():
    """F6 step 3: S1 = Sn drops the leg. Reachable only when F7 names the same station
    at both ends, so it is built by hand."""
    b = E.bundle("synthetic.1")
    leg = Leg(None, 11, 11)
    placed = {10: (("s", 57450.0), "extrapolated"), 11: (("s", 57300.0), "gps"),
              12: (("s", 57450.0), "extrapolated")}
    leg.ext_start = {"station": "U", "ticks": {10: placed[10][0]}, "stretch": (10, 10)}
    leg.ext_end = {"station": "U", "ticks": {12: placed[12][0]}, "stretch": (12, 12)}
    assert clip(leg, placed, b, {"f6_max_overshoot_m": 300}, set()) is None
