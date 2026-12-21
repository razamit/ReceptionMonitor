"""The privacy filter's shared fixtures through the server checks (plan section 4, tests:
"Server"): every expected ride passes C1 to C3, and raw traces uploaded unfiltered are
refused whenever any of their fixes lies off the track."""

import json

import pytest

from ingest_gen.mutations import run_upload
from ingest_ref import clock
from ingest_ref.config import with_values
from ingest_ref.paths import SCHEMA
from ingest_ref.server import Server

CASES = SCHEMA / "fixtures" / "privacy" / "cases"
RADIO = {"rat": "LTE", "in_service": True, "data_state": "connected", "transport": "cellular"}
LIMIT = 60  # cases read per run; the set has 300


def header(geom, started_hour, samples):
    return {"schema_version": 1, "geom_version": geom, "platform": "ios", "app_version": "1.0.0",
            "os_version": "18", "filter_version": 1, "budget_profile": "light",
            "consent_version": 1, "device_maker": "Apple", "device_model": "iPhone16,2",
            "operator_mccmnc": "42502", "operator_source": "user", "started_hour": started_hour,
            "duration_s": samples[-1]["t_offset_s"], "sample_count": len(samples),
            "test_bytes_down": 0, "test_bytes_up": 0}


def as_ride(rid, samples, geom, started_hour):
    return {"ride_id": rid, "ride_secret": "A" * 43, "samples": samples,
            "header": header(geom, started_hour, samples)}


def sizes_for(n):
    return [min(500, n - k) for k in range(0, n, 500)]


def load_cases():
    out = []
    for path in sorted(CASES.glob("g*.json"))[:LIMIT]:
        out.append(json.loads(path.read_text()))
    return out


@pytest.fixture(scope="module")
def cases():
    return load_cases()


def test_expected_rides_pass_hard_checks(cfg, cases):
    n = 0
    for k, case in enumerate(cases):
        geom = case["recording"]["geom_version"]
        c = with_values(cfg, accepted_geom_versions=[geom])
        for j, ride in enumerate(case["expected"]["rides"]):
            samples = []
            for a in ride["samples"]:
                s = {"t_offset_s": a[1], "lat": a[2], "lon": a[3], "loc_source": a[4]}
                if a[7] is not None:
                    s["accuracy_m"] = a[7]
                if a[8] is not None:
                    s["speed_mps"] = a[8]
                s.update(RADIO)
                samples.append(s)
            start, _ = clock.parse_started_hour(ride["started_hour"])
            r = as_ride(f"00000000-0000-4000-8000-{k:06d}{j:06d}", samples, geom, ride["started_hour"])
            _, outcome, check = run_upload(Server(c, start + 6 * 3600), r, sizes_for(len(samples)))
            assert outcome in ("accept", "soft"), (case["case"]["case_id"], check)
            n += 1
    assert n >= 20


def test_raw_traces_off_track_are_refused(cfg, cases, g):
    refused = 0
    for k, case in enumerate(cases):
        rec = case["recording"]
        fixes = [t for t in rec["ticks"] if len(t) > 1 and isinstance(t[1], float)]
        if len(fixes) < 2 or rec["geom_version"] != g.geom_version:
            continue
        fixes = fixes[:3600]
        t0 = fixes[0][0]
        samples, last = [], -1
        for t in fixes:
            off = (t[0] - t0) // 1000
            if off <= last:
                continue
            last = off
            samples.append(dict(RADIO, t_offset_s=off, lat=round(t[1], 5), lon=round(t[2], 5),
                                loc_source="gps", accuracy_m=min(50, t[3])))
        hour = clock.started_hour_text(rec["wall_ms_at_t0"] // 1000 + t0 // 1000)
        start, _ = clock.parse_started_hour(hour)
        r = as_ride(f"00000000-0000-4000-9000-{k:012d}", samples, rec["geom_version"], hour)
        c = with_values(cfg, accepted_geom_versions=[rec["geom_version"]])
        _, outcome, check = run_upload(Server(c, start + 12 * 3600), r, sizes_for(len(samples)))
        if any(g.nearest(s["lat"], s["lon"])[0] > 10 for s in samples):
            assert outcome == "hard" and check in ("C1", "C2", "C3", "limits"), case["case"]["case_id"]
            refused += 1
    assert refused >= 30
