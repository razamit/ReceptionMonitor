"""Zones at line ends (finding 7 of the third W04 review). Chainage in the output is
rounded to 1 m, a line's length to 0.1 m. A fix past the end of a line is placed at the
line's length, so a zone that reaches the end must end there, not up to 0.5 m short."""

import json

import pytest

from rmgeo import pipeline
from rmgeo.chainage import LineRef


@pytest.fixture(scope="module")
def out(s1, s2, tmp_path_factory):
    return pipeline.stage3(s1, s2, version="ends.1", out_root=tmp_path_factory.mktemp("ends"))


@pytest.fixture(scope="module")
def bundle(out):
    return json.loads((out / "phone_bundle.json").read_text())


def _reaching_end(s2):
    """(station, line) of every zone that reaches the end of its line, before rounding."""
    return {(r["station_id"], r["line_id"]) for r in s2.stations_on_lines
            if r["zone_m"][1] >= s2.refs[r["line_id"]].length_m - 1e-6}


def test_zone_that_reaches_the_line_end_ends_at_the_line_length(s2, bundle):
    ends = {ln["id"]: ln["length_m"] for ln in bundle["lines"]}
    last_vertex = {ln["id"]: ln["v"][-1][2] for ln in bundle["lines"]}
    assert ends == last_vertex
    want = _reaching_end(s2)
    # The five the review measured 0.1 to 0.5 m short in 2026-12-20.2.
    assert want >= {("rosh-haayin-north", "east"), ("jerusalem-navon", "a1"),
                    ("modiin-center", "modiin"), ("bet-shemesh", "jerusalem-old"),
                    ("beit-shean", "emek")}
    got = {(st["id"], on["line"]): on["zone_m"][1] for st in bundle["stations"] for on in st["on"]}
    assert {k: got[k] for k in want} == {k: ends[k[1]] for k in want}


def test_nothing_of_a_station_lies_past_its_line(bundle):
    ends = {ln["id"]: ln["length_m"] for ln in bundle["lines"]}
    for st in bundle["stations"]:
        for on in st["on"]:
            lo, hi = on["zone_m"]
            assert 0 <= lo <= on["m"] <= hi <= ends[on["line"]], (st["id"], on)


def test_server_zones_hold_the_line_end(s2, out):
    """The server multiplies zone_km by 1000 in double precision and compares it with the
    chainage of the last vertex; its table also wants the platform inside the zone."""
    lines = json.loads((out / "lines.geojson").read_text())["features"]
    ends = {f["properties"]["line_id"]: f["properties"]["chainage_m"][-1] for f in lines}
    want = _reaching_end(s2)
    seen = set()
    for f in json.loads((out / "stations.geojson").read_text())["features"]:
        for r in f["properties"]["lines"]:
            key = (f["properties"]["station_id"], r["line_id"])
            assert r["zone_km"][0] <= r["platform_km"][0] <= r["platform_km"][1] <= r["zone_km"][1] \
                or r["zone_clipped"], (key, r)
            if key in want:
                seen.add(key)
                assert r["zone_km"][1] * 1000 >= ends[r["line_id"]] - 1e-9, (key, r)
                assert r["zone_km"][1] * 1000 == pytest.approx(ends[r["line_id"]], abs=1e-6)
    assert seen == want


@pytest.mark.parametrize("length", [1000.27, 1000.5, 1000.72, 1000.96, 1000.0])
def test_chainage_km_at_and_near_a_line_end(length):
    from rmgeo.writers import chainage_km

    ref = LineRef("x", [(0.0, 0.0), (length, 0.0)])
    end = round(length, 1)
    assert chainage_km(ref, length) * 1000 == pytest.approx(end, abs=1e-6)
    # Elsewhere the output stays on whole metres, and never past the line.
    assert chainage_km(ref, 0.0) == 0.0
    assert chainage_km(ref, 512.4) == 0.512
    for back in (0.1, 0.3, 0.6, 2.0):
        assert chainage_km(ref, length - back) * 1000 <= end + 1e-6
