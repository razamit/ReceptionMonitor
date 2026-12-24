"""The privacy filter's shared fixtures through the W06 RPCs (plan section 4, tests:
"Server"), the database twin of tools/ingest_ref/tests/test_privacy_fixtures.py.

  tools/ingest_ref/.venv/bin/python supabase/harness/run_privacy_fixtures.py expected
  ... raw | prefix [--rev f7648b7] | config | near [--count 5000 --seed 1] | ends [--count 3000 --seed 1] | legs [--count 300 --seed 1]

- expected: every expected ride of every case on a real geometry version is accepted
  (processed or quarantined, never a hard check).
- raw: each recording's fixes uploaded unfiltered as gps samples are refused with a hard
  check whenever one of them lies more than 15 m from the bundle track (the server's C1
  limit is 10 m on the full resolution track; the 5 m margin covers the difference).
- prefix: three older filters, each with the params.json of its commit, on the same
  recordings. Their rides that differ from today's are uploaded: one that SPEC.md condemns
  must be refused, the others are listed by kind (older_filters.py).
- config: app.config filter_recheck (its keys are listed here) and server_checks equal
  schema/params.json.
- near: the geometry relations of the re-check equal the reference model on every geometry
  version (geometry_checks.py). Reads the database only.
- ends: rules A, B, E and H on generated rides equal the reference model (ends_checks.py).
  Reads the database only, on ten processes.
- legs: rules C, D, F and G on generated rides equal the reference model (legs_checks.py).
  Reads the database only, on ten processes.

Each ride runs on emptied ride tables (budgets and per address limits are not under test
here) with the clock 6 hours after its started_hour. Exit code 1 on any failure.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from ends_checks import run_ends
from geometry_checks import run_near
from legs_checks import run_legs
from older_filters import FILTERS, run_prefix
from rpcdb import REPO, RpcDb

CASES = REPO / "schema" / "fixtures" / "privacy" / "cases"
PARAMS = json.loads((REPO / "schema" / "params.json").read_text())
RADIO = {"rat": "LTE", "in_service": True, "data_state": "connected", "transport": "cellular"}
SAMPLE = ["tick", "t_offset_s", "lat", "lon", "loc_source", "line", "m", "accuracy_m", "speed_mps"]


def real_cases():
    for path in sorted(CASES.glob("*.json")):
        case = json.loads(path.read_text())
        if (REPO / "schema" / "geometry" / case["case"]["geometry"] / "phone_bundle.json").exists():
            yield path.stem, case


def epoch_of_hour(text: str) -> int:
    return int(dt.datetime.fromisoformat(text).timestamp())


def hour_text(epoch: int) -> str:
    """started_hour in Israel time (winter or summer offset, as the fixtures' recordings)."""
    from zoneinfo import ZoneInfo
    t = dt.datetime.fromtimestamp(epoch, ZoneInfo("Asia/Jerusalem")).replace(minute=0, second=0, microsecond=0)
    return t.isoformat()


def as_sample(a):
    s = {"t_offset_s": a[1], "lat": a[2], "lon": a[3], "loc_source": a[4]}
    if a[7] is not None:
        s["accuracy_m"] = a[7]
    if a[8] is not None:
        s["speed_mps"] = a[8]
    return dict(s, **RADIO)


def header(geom, started_hour, samples):
    return {"schema_version": 1, "geom_version": geom, "platform": "ios", "app_version": "1.0.0",
            "os_version": "18", "filter_version": 1, "budget_profile": "light",
            "consent_version": 1, "device_maker": "Apple", "device_model": "iPhone16,2",
            "operator_mccmnc": "42502", "operator_source": "user", "started_hour": started_hour,
            "duration_s": samples[-1]["t_offset_s"], "sample_count": len(samples),
            "test_bytes_down": 0, "test_bytes_up": 0}


def upload(db: RpcDb, rid: str, geom: str, started_hour: str, samples: list) -> tuple[str, str | None]:
    """('accept' | 'hard' | 'other', check). Uploads in chunks of 500, then finishes."""
    db.reset({}, epoch_of_hour(started_hour) + 6 * 3600)
    secret = "A" * 43
    chunks = [samples[k:k + 500] for k in range(0, len(samples), 500)]
    for seq, part in enumerate(chunks):
        body = {"ride_id": rid, "ride_secret": secret, "seq": seq, "samples": part}
        if seq == 0:
            body["ride"] = header(geom, started_hour, samples)
        out = db.call("chunk", body)
        if out["http"] == 422:
            return "hard", out["body"].get("check")
        if out["http"] != 200:
            return "other", json.dumps(out)[:200]
    out = db.call("finish", {"ride_id": rid, "ride_secret": secret, "chunk_count": len(chunks),
                             "sample_count": len(samples)})
    if out["http"] == 200:
        return "accept", None
    if out["http"] == 422:
        return "hard", out["body"].get("check")
    return "other", json.dumps(out)[:200]


def rid_of(k: int, j: int, kind: int) -> str:
    return f"00000000-0000-4000-{8 + kind:x}000-{k:06d}{j:06d}"


def run_expected(db) -> int:
    n = fails = 0
    for k, (name, case) in enumerate(real_cases()):
        geom = case["recording"]["geom_version"]
        for j, ride in enumerate(case["expected"]["rides"]):
            samples = [as_sample(a) for a in ride["samples"]]
            outcome, check = upload(db, rid_of(k, j, 0), geom, ride["started_hour"], samples)
            n += 1
            if outcome != "accept":
                fails += 1
                print(f"FAIL expected {name} ride {j}: {outcome} {check}")
    print(f"expected: {n - fails}/{n} rides accepted")
    return fails


def run_raw(db) -> int:
    sys.path.insert(0, str(REPO / "tools" / "privacy_ref"))
    from privacy_ref.geo import Bundle  # noqa: E402
    bundles = {}
    refused = must = fails = 0
    for k, (name, case) in enumerate(real_cases()):
        rec = case["recording"]
        g = rec["geom_version"]
        if g != case["case"]["geometry"]:
            continue  # a recording made for another geometry version (F11 cases)
        b = bundles.setdefault(g, Bundle.load(REPO / "schema" / "geometry" / g / "phone_bundle.json"))
        fixes = [t for t in rec["ticks"] if len(t) > 1 and isinstance(t[1], float)
                 and isinstance(t[2], float) and isinstance(t[3], (int, float)) and t[3] is not None]
        if len(fixes) < 2:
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
                                loc_source="gps", accuracy_m=max(0, min(50, t[3]))))
        if any(not (29.4 <= s["lat"] <= 33.4 and 34.2 <= s["lon"] <= 35.95) for s in samples):
            continue  # outside the schema's box: a schema refusal, not a filter question
        hour = hour_text(rec["wall_ms_at_t0"] // 1000 + t0 // 1000)
        outcome, check = upload(db, rid_of(k, 0, 1), g, hour, samples)
        far = any(b.nearest(s["lat"], s["lon"])[0] > 15 for s in samples)
        if outcome == "hard":
            refused += 1
        if far:
            must += 1
            if outcome != "hard" or check not in ("C1", "C2", "C3", "C7", "limits"):
                fails += 1
                print(f"FAIL raw {name}: {outcome} {check}")
    print(f"raw: {must - fails}/{must} far traces refused ({refused} refused in all)")
    return fails + (must < 30)


def upload_old(db, k, geom, started_hour, samples):
    return upload(db, rid_of(k, 0, 2), geom, started_hour, [as_sample(a) for a in samples])


RECHECK_KEYS = {
    "filter_recheck": ("filter", ("f4_min_speed_mps", "f4_max_fix_gap_s", "f4_min_fixes", "f4_min_advance_m",
                                  "f5_station_stop_split_s", "f5_track_stop_max_s", "f6_same_place",
                                  "f7_max_extension_s", "f7_max_track_m", "f7_max_open_m")),
    "server_checks": ("server_checks", tuple(PARAMS["server_checks"])),
}


def run_config(db) -> int:
    fails = 0
    for key, (group, names) in RECHECK_KEYS.items():
        got = db.conn.execute("select value from app.config where key = %s", (key,)).fetchone()[0]
        want = {k: PARAMS[group][k] for k in names}
        diff = sorted(k for k in got.keys() | want.keys() if got.get(k) != want.get(k))
        fails += bool(diff)
        print(f"config: {key} {'DIFFERS from' if diff else 'equals'} params.json, {len(want)} values{f' {diff}' if diff else ''}")
    return fails


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["expected", "raw", "prefix", "config", "near", "ends", "legs", "all"])
    ap.add_argument("--rev", action="append", help="prefix: only this older filter (all three)")
    ap.add_argument("--count", type=int, default=None,
                    help="near: random points and random pairs per version (5000); ends: built rides per version (3000); legs: made rides per version (300)")
    ap.add_argument("--seed", type=int, default=1, help="near, ends, legs: seed of the random numbers")
    ap.add_argument("--dump", type=Path, help="ends, legs: write the unexplained rides to this file; prefix: every ride")
    a = ap.parse_args()
    db = RpcDb()
    fails = 0
    for kind in (["config", "near", "ends", "legs", "expected", "raw", "prefix"] if a.kind == "all" else [a.kind]):
        fails += {"expected": run_expected, "raw": run_raw, "config": run_config,
                  "near": lambda d: run_near(d, a.seed, a.count or 5000),
                  "ends": lambda d: run_ends(d, a.seed, a.count or 3000, a.dump),
                  "legs": lambda d: run_legs(d, a.seed, a.count or 300, a.dump),
                  "prefix": lambda d: run_prefix(d, upload_old, a.rev or tuple(FILTERS), a.dump)}[kind](db)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
