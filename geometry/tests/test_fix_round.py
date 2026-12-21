"""Fix round of the W02 review: junctions, zones across line ends, station placement,
pinned inputs and the version overwrite guard."""

import hashlib
import json
import subprocess

import pytest

from rmgeo import paths, pipeline
from rmgeo.routes import junction_index
from rmgeo.writers import VersionExists


def _rec(s2, sid, lid):
    found = [r for r in s2.stations_on_lines if r["station_id"] == sid and r["line_id"] == lid]
    return found[0] if found else None


def test_a1_joins_ayalon_at_hahagana(s2):
    idx = junction_index(s2.junctions)
    km_a1, km_ayalon = idx[("a1", "ayalon")]
    assert km_a1 == 0.0
    hahagana = _rec(s2, "tel-aviv-hahagana", "ayalon")
    assert hahagana["platform_m"][0] <= km_ayalon * 1000 <= hahagana["platform_m"][1]


def test_every_consecutive_route_part_pair_has_a_junction(s2):
    idx = junction_index(s2.junctions)
    for route in s2.routes:
        ids = [p["line_id"] for p in route["parts"]]
        for a, b in zip(ids, ids[1:]):
            assert (a, b) in idx, f"{route['id']}: no junction between {a} and {b}"


def test_committed_routes_have_junctions():
    root = paths.OUTPUT_ROOT
    version = (root / "LATEST").read_text().strip()
    routes = json.loads((root / version / "routes.json").read_text())
    idx = junction_index(json.loads((root / version / "junctions.json").read_text()))
    for route in routes:
        ids = [p["line_id"] for p in route["parts"]]
        for a, b in zip(ids, ids[1:]):
            assert (a, b) in idx, f"{route['id']}: no junction between {a} and {b}"


def test_line_ends_near_a_station_are_in_its_zone(s2):
    # Values from the W02 review: these stretches had no zone in 2026-12-20.1.
    for sid, lid, lo_m, hi_m in [("tel-aviv-university", "ayalon", 0, 328),
                                 ("ashkelon", "negev-west", 0, 311)]:
        rec = _rec(s2, sid, lid)
        assert rec is not None, (sid, lid)
        assert rec["zone_m"][0] <= lo_m and rec["zone_m"][1] >= hi_m - 1, rec
    pt = s2.refs["petah-tikva"].length_m
    rec = _rec(s2, "tel-aviv-university", "petah-tikva")
    assert rec["zone_m"][1] == pytest.approx(pt)
    assert pt - rec["zone_m"][0] == pytest.approx(66, abs=2)


def test_station_off_its_lines_is_not_placed_on_a_parallel_line(s1, s2):
    rec = _rec(s2, "hamifratz-central-emek", "coast")
    assert rec is None
    assert _rec(s2, "hamifratz-central-emek", "emek") is not None
    for r in s2.stations_on_lines:
        if r["platform_source"] == "carried":
            continue
        stops = next(ln["stops"] for ln in s1.cfg["lines"] if ln["id"] == r["line_id"])
        assert r["station_id"] in stops or r["offset_m"] <= 40, r


def test_extract_is_pinned(s1):
    src = s1.osm["source"]
    assert paths.EXTRACT_DATE in src["url"] and "latest" not in src["url"]
    assert src["pbf_sha256"] == paths.EXTRACT_SHA256
    h = hashlib.sha256(paths.RAW_PBF.read_bytes()).hexdigest()
    assert h == paths.EXTRACT_SHA256


def test_version_is_not_overwritten_with_other_content(s1, s2, tmp_path):
    out = pipeline.stage3(s1, s2, version="guard.1", out_root=tmp_path)
    # Same content again is allowed.
    pipeline.stage3(s1, s2, version="guard.1", out_root=tmp_path)
    sums = (out / "SHA256SUMS").read_text().replace("routes.json", "routes.old")
    (out / "SHA256SUMS").write_text(sums)
    with pytest.raises(VersionExists):
        pipeline.stage3(s1, s2, version="guard.1", out_root=tmp_path)


def test_manifest_records_inputs(s1, s2, tmp_path):
    out = pipeline.stage3(s1, s2, version="inputs.1", out_root=tmp_path)
    inputs = json.loads((out / "manifest.json").read_text())["inputs_sha256"]
    assert inputs["extract_pbf"] == paths.EXTRACT_SHA256
    for p in (paths.LINES_YAML, paths.ROUTES_YAML):
        assert inputs[p.name] == hashlib.sha256(p.read_bytes()).hexdigest()
    assert len(inputs["code_commit"]) == 40


def test_committed_versions_match_their_checksums():
    for folder in sorted(paths.OUTPUT_ROOT.iterdir()):
        if folder.is_dir():
            res = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=folder,
                                 capture_output=True, text=True)
            assert res.returncode == 0, (folder.name, res.stdout, res.stderr)
