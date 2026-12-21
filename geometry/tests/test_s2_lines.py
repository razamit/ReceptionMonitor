"""S2: lines, chainage, segments, tunnels, stations with zones, snapping."""

import math

import pytest
from shapely.geometry import Point

from rmgeo.projection import to_itm, to_wgs
from rmgeo.snap import Snapper

# OSM station node positions (lon, lat) from the 2026-12-20 extract.
KNOWN = {
    "haifa-hof-hacarmel": (34.9575, 32.7935),
    "tel-aviv-hahagana": (34.7848, 32.0541),
    "ben-gurion-airport": (34.8705, 32.0004),
    "jerusalem-navon": (35.2028, 31.7881),
}


def test_every_line_was_built(s1, s2):
    assert [ln["id"] for ln in s2.lines] == [ln["id"] for ln in s1.cfg["lines"]]
    assert not [w for w in s2.warnings if "on no line" in w]


def test_lines_are_continuous_and_do_not_double_back(s1, s2):
    for ln in s2.lines:
        lid = ln["id"]
        # Every pair of consecutive vertices is a real track edge (OSM has straight
        # tunnel edges over 3 km long, so a distance limit would be wrong).
        for a, b in zip(ln["nodes"], ln["nodes"][1:]):
            assert s1.graph.has_edge(a, b), f"{lid}: {a}-{b} is not a track edge"
        ref = s2.refs[lid]
        for p, q, r in zip(ref.coords, ref.coords[1:], ref.coords[2:]):
            v1 = (q[0] - p[0], q[1] - p[1])
            v2 = (r[0] - q[0], r[1] - q[1])
            n = math.hypot(*v1) * math.hypot(*v2)
            if n == 0:
                continue
            cos = (v1[0] * v2[0] + v1[1] * v2[1]) / n
            assert cos > -0.5, f"{lid}: sharp reversal near {q}"


def test_each_stretch_of_track_belongs_to_one_line(s2):
    """Sample every line every 100 m; a point within 10 m of an earlier line is
    shared track. Allow a little at junctions."""
    ids = [ln["id"] for ln in s2.lines]
    for i, lid in enumerate(ids):
        ref = s2.refs[lid]
        shared = 0.0
        for k in range(0, int(ref.length_m), 100):
            p = Point(*ref.point_at(k))
            if any(s2.refs[o].geom.distance(p) < 10 for o in ids[:i]):
                shared += 100
        assert shared <= 600, f"{lid} shares {shared:.0f} m with earlier lines"


def test_every_station_within_150m_of_its_line(s2):
    for rec in s2.stations_on_lines:
        if rec["platform_source"] == "carried":
            continue  # a zone carried over a junction sits at the line end
        assert rec["offset_m"] <= 150, rec


def test_stations_are_in_stop_order_along_each_line(s1, s2):
    for line in s1.cfg["lines"]:
        kms = [r["km"] for stop in line["stops"] for r in s2.stations_on_lines
               if r["station_id"] == stop and r["line_id"] == line["id"]]
        assert kms == sorted(kms), line["id"]


def test_segments_cover_lines_and_are_at_most_1km(s2):
    by_line = {}
    for seg in s2.segments:
        assert 0 < seg["length_m"] <= 1000.0 + 1e-6
        assert 0 <= seg["tunnel_share"] <= 1
        by_line.setdefault(seg["line_id"], []).append(seg)
    for lid, ref in s2.refs.items():
        segs = by_line[lid]
        assert sum(s["length_m"] for s in segs) == pytest.approx(ref.length_m, abs=1)
        assert [s["segment_id"] for s in segs] == [f"{lid}-{k}" for k in range(len(segs))]


def test_station_zones_do_not_overlap(s2):
    by_line = {}
    for rec in s2.stations_on_lines:
        lo, hi = rec["zone_m"]
        assert lo <= rec["platform_m"][0] <= rec["km"] + 1 or rec["platform_source"] != "platforms"
        assert lo < hi
        by_line.setdefault(rec["line_id"], []).append((lo, hi, rec["station_id"]))
    for lid, zones in by_line.items():
        zones.sort()
        for a, b in zip(zones, zones[1:]):
            assert a[1] <= b[0] + 1e-6, f"{lid}: {a[2]} and {b[2]} overlap"


def test_zone_is_platform_plus_300m_unless_clipped(s2):
    for rec in s2.stations_on_lines:
        if rec["zone_clipped"] or rec.get("carried_from"):
            continue
        length = s2.refs[rec["line_id"]].length_m
        assert rec["zone_m"][0] == pytest.approx(max(0, rec["platform_m"][0] - 300))
        assert rec["zone_m"][1] == pytest.approx(min(length, rec["platform_m"][1] + 300))


def test_underground_stations_pass_the_f7_reach_rule(s1, s2):
    flagged = {sid for sid, c in s1.cfg["stations"].items() if c["underground"]}
    seen = {sid for sid, _ in s2.underground}
    assert flagged == seen
    for (sid, lid), dirs in s2.underground.items():
        # From at least one side, open track starts within 20 km of the station.
        ok = [d for d in dirs if d["first_portal_m"] is not None
              and d["first_portal_m"] <= 20000]
        assert ok, f"{sid} on {lid}: no open track within 20 km"


def test_jerusalem_approach_matches_f7_example(s2):
    """Plan section 4: the last fix may be before Tunnel 3 and F7 still applies: the
    track from the open line west of Tunnel 3 to Navon is under 20 km with at most
    3 km open."""
    navon = s2.underground[("jerusalem-navon", "a1")]
    west = [d for d in navon if d["direction"] == "down"][0]
    assert west["reach_m"] >= 16000
    assert west["first_portal_m"] < 3000


@pytest.mark.parametrize("check_index", [0, 1])
def test_published_structure_lengths_within_2_percent(s1, s2, check_index):
    check = s1.cfg["published_checks"][check_index]
    ranges = (s2.tunnels if check["kind"] == "tunnel" else s2.bridges)[check["line"]]
    near = check["near_km"] * 1000
    hit = [b - a for a, b in ranges if a <= near <= b]
    assert hit, f"no {check['kind']} at km {check['near_km']}"
    assert hit[0] == pytest.approx(check["length_m"], rel=0.02), check["what"]


def test_snapping_known_stations(s2):
    snapper = Snapper(s2.refs)
    expect = {
        "haifa-hof-hacarmel": ("coast", 38.0, 39.5),
        "tel-aviv-hahagana": ("ayalon", 5.0, 6.5),
        "ben-gurion-airport": ("a1", 10.0, 11.5),
        "jerusalem-navon": ("a1", 53.0, 54.2),
    }
    for sid, (lon, lat) in KNOWN.items():
        hit = snapper.snap(lon, lat)
        line, lo, hi = expect[sid]
        assert hit["line_id"] == line, (sid, hit)
        assert lo <= hit["km"] <= hi, (sid, hit)
        assert hit["dist_m"] < 60
        assert hit["segment_id"] == f"{line}-{int(hit['km'])}"


def test_snapping_is_sticky_within_15m(s2):
    """HaHagana is where ayalon and a1 meet. A fix stays on the previous line unless
    the other line is 15 m closer."""
    snapper = Snapper(s2.refs)
    lon, lat = KNOWN["tel-aviv-hahagana"]
    x, y = to_itm(lon, lat)
    cands = snapper.candidates(x, y, 100)
    assert {c[1] for c in cands} >= {"ayalon", "a1"}
    d = dict((lid, dist) for dist, lid in cands)
    for prev in ("ayalon", "a1"):
        other = "a1" if prev == "ayalon" else "ayalon"
        hit = snapper.snap(lon, lat, prev_line=prev)
        expected = other if d[prev] - d[other] >= 15 else prev
        assert hit["line_id"] == expected


def test_snapping_offset_point_and_order_along_route(s2):
    """A point 80 m beside the track snaps back onto it, and the four known stations
    come out in route order along Haifa to Jerusalem."""
    snapper = Snapper(s2.refs)
    ref = s2.refs["coast"]
    m = 60_000.0
    x0, y0 = ref.point_at(m)
    x1, y1 = ref.point_at(m + 10)
    nx_, ny_ = -(y1 - y0) / 10, (x1 - x0) / 10
    lon, lat = to_wgs(x0 + 80 * nx_, y0 + 80 * ny_)
    hit = snapper.snap(lon, lat)
    assert hit["line_id"] == "coast"
    assert hit["km"] == pytest.approx(60.0, abs=0.01)
    assert hit["dist_m"] == pytest.approx(80, abs=1)

    route = [r for r in s2.routes if r["id"] == "haifa-jerusalem"][0]
    offsets, acc = {}, 0.0
    for part in route["parts"]:
        offsets[part["line_id"]] = (acc, part)
        acc += abs(part["km_to"] - part["km_from"])
    order = []
    for sid in ["haifa-hof-hacarmel", "tel-aviv-hahagana", "ben-gurion-airport",
                "jerusalem-navon"]:
        hit = snapper.snap(*KNOWN[sid])
        base, part = offsets[hit["line_id"]]
        order.append(base + abs(hit["km"] - part["km_from"]))
    assert order == sorted(order)
    assert 135 < route["length_km"] < 150


def test_routes_are_chains_of_lines(s2):
    for route in s2.routes:
        assert route["nodes_off_lines"] <= 5, route["id"]
        assert route["parts"], route["id"]
