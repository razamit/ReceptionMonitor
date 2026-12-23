"""F7 step 6, the profile (ticket 0036): cruise at v, then brake to a stop. Along every F7 run
the train never goes back, no step is faster than v, and it slows down only in the braking part."""

import json
import math

import pytest

from gen import edge_f7_run
from gen.codec import decode_case
from privacy_ref import edge_cases
from privacy_ref.ends import profile_s
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import SCHEMA, bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, f7_failures, f7_profile, ni4, slow_stretch_s

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))
A = 0.5


def _run(dist, v, D, every=5.0, phase=0.0):
    taus = [t for t in (phase + every * k for k in range(1, int(D / every) + 2)) if 0 < t <= D] + [D]
    return {"v": v, "a": A, "D": D, "dist": dist, "points": [(t, profile_s(t, dist, v, A, D)) for t in dict.fromkeys(taus)]}


@pytest.mark.parametrize("v", [8.0, 12.0, 16.0, 19.0, 25.0, 33.0, 40.0, 50.0])
@pytest.mark.parametrize("dist", [5.0, 60.0, 400.0, 1500.0, 2500.0, 5000.0, 10000.0, 17000.0, 20000.0])
def test_shape(dist, v):
    D = dist / v + v / (2 * A)
    for phase in (-4.5, -1.0, 0.0):
        run = _run(dist, v, D, phase=phase)
        assert f7_profile(run) == []
        assert run["points"][-1][1] == pytest.approx(dist)


@pytest.mark.parametrize("dist", [60.0, 400.0, 2500.0, 10000.0, 17000.0])
@pytest.mark.parametrize("more", [0.0, 0.01, 1.0, 20.0, 200.0])
def test_shape_of_a_fit(dist, more):
    """v' of step 5: the run is never shorter than its braking distance, so it has no stand."""
    T = math.sqrt(2 * dist / A) + more
    v = A * (T - math.sqrt(max(0.0, T * T - 2 * dist / A)))
    assert v * v / (2 * A) <= dist + 1e-6 and dist / v + v / (2 * A) == pytest.approx(T)
    run = _run(dist, v, T, every=1.0)
    assert f7_profile(run) == [] and run["points"][0][1] > 0


def test_a_run_shorter_than_the_braking_distance_stands_first():
    dist, v = 400.0, 30.0
    D = dist / v + v / (2 * A)
    stand = D - math.sqrt(2 * dist / A)
    assert stand > 0 and profile_s(stand - 0.01, dist, v, A, D) == 0.0 and profile_s(stand + 1, dist, v, A, D) > 0


@pytest.mark.parametrize("c", edge_f7_run.CASES, ids=[c["id"] for c in edge_f7_run.CASES])
def test_run_case(c, params):
    rec, _, check = c["build"](BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert check(r), ([(x["from_station"], x["to_station"]) for x in r["rides"]], r["legs"])
    assert f7_failures(debug) == []
    assert check_invariants(rec, BUNDLE, params, r) == []
    assert ni4(rec, BUNDLE, params, r, debug) == []
    if "navon" in c["id"]:
        run = debug[0]["f7"][0]
        assert run["dist"] > 15000 and len(run["points"]) > 80
        assert slow_stretch_s(r["rides"][0]["samples"], BUNDLE, params["filter"]) <= 20


def test_modes(params):
    modes = {}
    for c in edge_f7_run.CASES:
        rec, _, _ = c["build"](BUNDLE, GEOM)
        leg = filter_recording(rec, BUNDLE, params)["legs"][0]
        modes[c["id"]] = [(k, leg[k]["mode"]) for k in ("f7_start", "f7_end") if k in leg]
    fits = {i for i, m in modes.items() if m and m[0][1] == "fit"}
    assert fits == {"f7run-navon-arrive-stop-at-once", "f7run-navon-leave-start-at-once"}
    assert all(m == [("f7_start" if "leave" in i else "f7_end", m[0][1])] for i, m in modes.items() if "f7run" in i)


def test_leaving_mirrors_arriving(params):
    """A recording and the same one backwards in time give the same F7 positions."""
    rec, _, _ = edge_f7_run.navon(25.0, False)(BUNDLE, GEOM)
    end = rec["ticks"][-1]["t_ms"]
    back = dict(rec, ticks=[])
    for t in reversed(rec["ticks"]):
        fix = {"fix": dict(t["fix"], fix_t_ms=end - t["t_ms"])} if "fix" in t else {}
        back["ticks"].append({"t_ms": end - t["t_ms"], **fix})
    n = len(rec["ticks"]) - 1
    one, two = (filter_recording(x, BUNDLE, params)["rides"][0]["samples"] for x in (rec, back))
    a = {s["tick"]: (s["line"], s["m"]) for s in one if s["loc_source"] == "extrapolated"}
    b = {n - s["tick"]: (s["line"], s["m"]) for s in two if s["loc_source"] == "extrapolated"}
    assert len(a) > 100 and a == b


def _stored():
    d = SCHEMA / "fixtures" / "privacy"
    if not (d / "manifest.json").exists():
        return
    for cid in json.loads((d / "manifest.json").read_text())["cases"]:
        text = (d / "cases" / f"{cid}.json").read_text()
        if '"f7_' in text:
            yield decode_case(text)


def test_every_stored_run(params):
    bundles, runs, long_runs, drawn = {}, 0, 0, 0
    for c in _stored():
        name = c["case"]["geometry"]
        if name not in bundles:
            bundles[name] = edge_cases.bundle(name) if name in edge_cases.bundle_names() else Bundle.load(bundle_path(name))
        debug = []
        filter_recording(c["recording"], bundles[name], params, None, debug)
        assert f7_failures(debug) == [], c["case"]["case_id"]
        runs += sum(len(cut["f7"]) for cut in debug)
        n = sum(run["dist"] > 10000 for cut in debug for run in cut["f7"])
        long_runs += n
        drawn += n if any(x.startswith("long_run:") for x in c["case"].get("parts", [])) else 0
    assert runs > 50 and long_runs >= 20 and drawn >= 10  # drawn: by gen/long_run.py


@pytest.mark.parametrize("name", ["zone-end-herzliya-kiryat-arye-28mps", "zone-end-herzliya-kiryat-arye-33mps"])
def test_the_ride_tells_geometry_2_from_3(name, params):
    """On 2026-12-20.2, whose zone ends at 42466.0 m, the same fixes give two rides."""
    assert GEOM == "2026-12-20.3"
    c = next(c for c in edge_f7_run.CASES if c["id"] == name)
    rec, _, _ = c["build"](BUNDLE, GEOM)
    old = Bundle.load(bundle_path("2026-12-20.2"))
    r = filter_recording(dict(rec, geom_version="2026-12-20.2"), old, params)
    assert [x["to_station"] for x in r["rides"]] == ["rosh-haayin-north", "petah-tikva-kiryat-arye"]
