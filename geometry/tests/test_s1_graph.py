"""S1: the extract and the track graph."""

import math

from rmgeo.line_router import place_stations
from rmgeo.track_graph import EdgeLocator


def test_extract_cites_source(s1):
    src = s1.osm["source"]
    assert src["url"].startswith("https://download.geofabrik.de/")
    assert src["replication_timestamp"]
    assert "OpenStreetMap" in src["license"]


def test_only_heavy_rail_track(s1):
    for way in s1.osm["ways"]:
        assert way["tags"].get("service") not in {"yard", "spur", "siding"}
    assert len(s1.osm["ways"]) > 1000


def test_graph_size_is_plausible(s1):
    # Israel Railways runs about 1,500 km of route; OSM maps each track of a double
    # line separately, minus yards and sidings.
    assert 1000 < s1.summary["track_km"] < 3000
    assert s1.summary["tunnel_km"] > 30
    # Nearly all track is one connected network.
    assert s1.summary["largest_component_km"] / s1.summary["track_km"] > 0.98


def test_every_configured_station_is_in_the_extract(s1):
    placed = place_stations(s1.cfg["stations"], s1.osm)
    assert set(placed) == set(s1.cfg["stations"])


def test_every_station_is_near_track(s1):
    placed = place_stations(s1.cfg["stations"], s1.osm)
    loc = EdgeLocator(s1.graph)
    for sid, st in placed.items():
        _, dist = loc.nearest(st["x"], st["y"])
        assert dist < 150, f"{sid} is {dist:.0f} m from the nearest track"


def test_edges_have_metric_lengths(s1):
    g = s1.graph
    for a, b, d in list(g.edges(data=True))[:2000]:
        na, nb = g.nodes[a], g.nodes[b]
        assert math.isclose(d["length_m"], math.hypot(na["x"] - nb["x"], na["y"] - nb["y"]))
