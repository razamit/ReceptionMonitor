"""S3: phone bundle, server import files, attribution, checksums, preview."""

import gzip
import hashlib
import json

import pytest
from shapely.geometry import LineString, Point

from rmgeo import pipeline
from rmgeo.projection import to_itm


@pytest.fixture(scope="module")
def built(s1, s2, tmp_path_factory):
    root = tmp_path_factory.mktemp("geom")
    out = pipeline.stage3(s1, s2, version="test.1", out_root=root)
    return root, out


def _load(out, name):
    return json.loads((out / name).read_text())


def test_all_files_written(built):
    _, out = built
    for name in ["lines.geojson", "segments.geojson", "stations.geojson", "junctions.json",
                 "routes.json", "underground.json", "phone_bundle.json",
                 "phone_bundle.json.gz", "ATTRIBUTION.md", "manifest.json", "SHA256SUMS",
                 "preview.html"]:
        assert (out / name).stat().st_size > 0, name


def test_checksums_match(built):
    _, out = built
    manifest = _load(out, "manifest.json")
    for line in (out / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ")
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
        assert manifest["sha256"][name] == digest


def test_attribution_and_source(built, s1):
    root, out = built
    for path in (root / "ATTRIBUTION.md", out / "ATTRIBUTION.md"):
        text = path.read_text()
        assert "© OpenStreetMap contributors" in text
        assert "ODbL" in text and "opendatacommons.org" in text
        assert s1.osm["source"]["url"] in text
    manifest = _load(out, "manifest.json")
    assert manifest["license"] == "ODbL-1.0"
    assert manifest["source"]["replication_timestamp"]
    assert _load(out, "phone_bundle.json")["attribution"] == "© OpenStreetMap contributors"


def test_bundle_within_3m_and_chainage_exact(built, s2):
    _, out = built
    bundle = _load(out, "phone_bundle.json")
    assert bundle["geom_version"] == "test.1"
    assert json.loads(gzip.decompress((out / "phone_bundle.json.gz").read_bytes())) == bundle
    for ln in bundle["lines"]:
        ref = s2.refs[ln["id"]]
        pts = [to_itm(v[0], v[1]) for v in ln["v"]]
        simple = LineString(pts)
        # Every full resolution vertex stays within the tolerance (plus rounding).
        worst = max(simple.distance(Point(p)) for p in ref.coords)
        assert worst <= 3.0 + 0.2, (ln["id"], worst)
        chain = [v[2] for v in ln["v"]]
        assert chain[0] == 0 and chain == sorted(chain)
        assert chain[-1] == pytest.approx(ref.length_m, abs=0.1)
        for (x, y), m in zip(pts, chain):
            assert ref.project(x, y)[0] == pytest.approx(m, abs=1.0)


def test_bundle_is_small(built):
    _, out = built
    assert (out / "phone_bundle.json.gz").stat().st_size < 200_000


def test_bundle_stations_have_zones_and_flags(built, s1):
    _, out = built
    bundle = _load(out, "phone_bundle.json")
    ids = {s["id"] for s in bundle["stations"]}
    assert ids == set(s1.cfg["stations"])
    for st in bundle["stations"]:
        assert st["he"]
        assert st["underground"] == s1.cfg["stations"][st["id"]]["underground"]
        for on in st["on"]:
            assert on["zone_m"][0] <= on["m"] <= on["zone_m"][1]


def test_server_files_are_consistent(built, s2):
    _, out = built
    lines = _load(out, "lines.geojson")["features"]
    assert len(lines) == len(s2.lines)
    for f in lines:
        assert len(f["properties"]["chainage_m"]) == len(f["geometry"]["coordinates"])
        for t in f["properties"]["tunnels"]:
            assert len(t["portals"]) == 2
    segs = _load(out, "segments.geojson")["features"]
    assert len({f["properties"]["segment_id"] for f in segs}) == len(segs) == len(s2.segments)
    stations = _load(out, "stations.geojson")["features"]
    for f in stations:
        assert f["properties"]["lines"]
        assert f["properties"]["osm"].startswith(("node/", "way/"))


def test_build_is_reproducible(s1, s2, tmp_path, built):
    _, first = built
    second = pipeline.stage3(s1, s2, version="test.1", out_root=tmp_path)
    assert (first / "SHA256SUMS").read_text() == (second / "SHA256SUMS").read_text()


def test_preview_holds_the_data(built):
    _, out = built
    html = (out / "preview.html").read_text()
    assert 'lang="he" dir="rtl"' in html
    assert "OpenStreetMap contributors" in html
    assert "jerusalem-navon" in html and "haifa-hof-hacarmel" in html
    assert "__DATA__" not in html
