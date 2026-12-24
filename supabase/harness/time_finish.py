"""How long the finish of a ride of 3,600 samples takes (docs/plans/2026-12-23-server-recheck.md,
section 3 "Cost"; W0025 stage S6b).

  tools/ingest_ref/.venv/bin/python -B supabase/harness/time_finish.py [--runs 10] [--rides honest,gap]
      [--stats stale|analyzed]

For each ride of finish_rides.py: eight chunks through rpc.ingest_chunk, then rpc.finish_ride ten times on
one connection that was opened for it, as service_role. Each run is rolled back, so every one does the
whole work on the same rows; the commit is not in the time. Then one run with track_functions, which tells
which functions ran and how often, and each step of the check alone, three times.

--stats: what the planner knows of the ride tables. stale: they were analyzed while they held another ride
only, which is gone, so a query by ride_id expects one row (the state of a new ride on a server that deletes
the samples of each ride it has processed). analyzed: they were analyzed after the upload. Autovacuum is off on these
tables meanwhile, and they are vacuumed before each run, since a run that is rolled back leaves dead rows.

It empties the ride tables of the local database. Run it when nothing else runs on the machine."""

from __future__ import annotations

import argparse
import os
import statistics
import time
import uuid

from psycopg.types.json import Jsonb

from finish_rides import GEOM, RIDES, samples
from rpcdb import RIDE_TABLES, connect, key_hash

NOW = 1799128800  # 2027-01-05 08:00 in Israel
SECRET = "A" * 43
CHUNK = 450
TABLES = ("app.rides", "app.ride_chunks", "app.samples", "app.ride_segments", "app.ride_events")

ALONE = {
    "ride_positions": "select app.ride_positions(%(v)s, app.ride_samples_json(%(rid)s))",
    "chain, both ends (B)": "select app.filter_recheck_chain(%(v)s, p, true), app.filter_recheck_chain(%(v)s, p, false) from s6b_positions",
    "filter_recheck_ends (A0, A, B, E, H)": "select app.filter_recheck_ends(%(v)s, p, (app.leg_recheck(%(v)s, p)).stood) from s6b_positions",
    "leg_recheck (C, D, F)": "select app.leg_recheck(%(v)s, p) from s6b_positions",
    "slow_stretch_s (G)": "select app.slow_stretch_s(%(v)s, p) from s6b_positions",
    "soft_checks (C4, C5)": "select app.soft_checks(%(rid)s)",
    "process_ride": "select app.process_ride(%(rid)s)",
}


def load():
    return " ".join(f"{x:.2f}" for x in os.getloadavg())


def upload(conn, name, rows):
    rid = str(uuid.uuid4())
    for seq in range(0, (len(rows) + CHUNK - 1) // CHUNK):
        body = {"ride_id": rid, "ride_secret": SECRET, "seq": seq, "samples": rows[seq * CHUNK:(seq + 1) * CHUNK]}
        if seq == 0:
            body["ride"] = {
                "schema_version": 1, "geom_version": GEOM, "platform": "android", "app_version": "1.0.0",
                "os_version": "16", "filter_version": 1, "budget_profile": "light", "consent_version": 1,
                "device_maker": "samsung", "device_model": "SM-S921B", "operator_mccmnc": "42502",
                "operator_source": "api", "sim_mccmnc": "42502", "roaming": False, "multi_sim": False,
                "started_hour": "2027-01-05T06:00:00+02:00", "duration_s": rows[-1]["t_offset_s"],
                "sample_count": len(rows), "test_bytes_down": 0, "test_bytes_up": 0}
        with conn.transaction():
            conn.execute("set local role service_role")
            r = conn.execute("select rpc.ingest_chunk(%s, %s, false, 1000)", (Jsonb(body), key_hash(name))).fetchone()[0]
        if r["http"] != 200:
            raise SystemExit(f"{name}: chunk {seq} answered {r}")
    return rid, {"ride_id": rid, "ride_secret": SECRET, "chunk_count": seq + 1, "sample_count": len(rows)}


def finish(conn, body, functions=False):
    """One finish, rolled back: seconds, answer, and what ran."""
    conn.execute("begin")
    try:
        if functions:
            conn.execute("set local track_functions = 'all'")
        conn.execute("set local role service_role")
        start = time.perf_counter()
        answer = conn.execute("select rpc.finish_ride(%s)", (Jsonb(body),)).fetchone()[0]
        took = time.perf_counter() - start
        conn.execute("reset role")
        why = conn.execute("select check_name from app.ride_stubs where ride_id = %s", (body["ride_id"],)).fetchone() or \
            conn.execute("select quarantine_reasons from app.rides where ride_id = %s", (body["ride_id"],)).fetchone()
        ran = conn.execute("select funcname, calls, total_time, self_time from pg_stat_xact_user_functions "
                           "where schemaname = 'app' order by total_time desc").fetchall() if functions else []
    finally:
        conn.execute("rollback")
    return took, (answer["http"], answer["body"].get("status"), why[0]), ran


def alone(conn, rid):
    args = {"v": GEOM, "rid": rid}
    conn.execute("create temp table s6b_positions (p app.ride_position[])")
    conn.execute("insert into s6b_positions select app.ride_positions(%(v)s, app.ride_samples_json(%(rid)s))", args)
    kept = conn.execute("select count(*) filter (where cardinality(x.line_ids) = 2) from s6b_positions, unnest(p) x").fetchone()[0]
    out = {}
    for name, sql in ALONE.items():
        times = []
        for _ in range(3):
            conn.execute("vacuum " + ", ".join(TABLES))
            conn.execute("begin")
            if name == "process_ride":  # as the finish does before it
                conn.execute("update app.samples set idx = seq * %s + pos where ride_id = %s", (CHUNK, rid))
            start = time.perf_counter()
            answer = conn.execute(sql, args).fetchone()
            times.append(time.perf_counter() - start)
            conn.execute("rollback")
        out[name] = (max(times), "" if name == "ride_positions" else str(answer))
    return kept, out


def prepare(conn, name, stats):
    conn.execute("truncate " + ", ".join(RIDE_TABLES) + " cascade")
    conn.execute("insert into app.test_clock (id, now_epoch) values (true, %s)", (NOW,))
    rows = samples(conn, name)
    if stats == "stale":
        other, _ = upload(conn, "another ride", rows)
        conn.execute("analyze " + ", ".join(TABLES))
        conn.execute("delete from app.rides where ride_id = %s", (other,))
    rid, body = upload(conn, name, rows)
    if stats == "analyzed":
        conn.execute("analyze " + ", ".join(TABLES))
    return rid, body


def measure(admin, name, stats, count):
    rid, body = prepare(admin, name, stats)
    runs = []
    before = load()
    with connect() as conn:
        for _ in range(count):
            admin.execute("vacuum " + ", ".join(TABLES))
            runs.append(finish(conn, body))
    after = load()
    times = [r[0] for r in runs]
    admin.execute("vacuum " + ", ".join(TABLES))
    with connect() as conn:
        _, _, ran = finish(conn, body, functions=True)
    with connect() as conn:
        kept, steps = alone(conn, rid)
    positions, middle = steps["ride_positions"][0], statistics.median(times)
    print(f"\n{name}: {runs[0][1]}, {kept} samples keep two lines; load {before} -> {after}")
    print("  runs " + " ".join(f"{t:.2f}" for t in times))
    print(f"  first {times[0]:.2f}  median {middle:.2f}  slowest {max(times):.2f}  "
          f"ride_positions {positions:.2f} = {positions / middle:.0%} of the median")
    print("  alone, slowest of 3:")
    for step, (t, answer) in steps.items():
        print(f"    {t:6.2f} s  {step}  {answer}")
    print("  functions of one run, calls and ms with what they call:")
    print("    " + ", ".join(f"{f} {n} {total:.0f}" for f, n, total, _ in ran if total >= 1), flush=True)
    return max(times)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--rides", default=",".join(RIDES))
    ap.add_argument("--stats", choices=("stale", "analyzed"), default="stale")
    a = ap.parse_args()
    with connect() as admin:
        try:
            for t in TABLES:
                admin.execute(f"alter table {t} set (autovacuum_enabled = false)")
            slowest = max(measure(admin, name, a.stats, a.runs) for name in a.rides.split(","))
        finally:
            for t in TABLES:
                admin.execute(f"alter table {t} reset (autovacuum_enabled)")
    print(f"\nstatistics {a.stats}: slowest run {slowest:.2f} s" + (", ABOVE 4 s" if slowest > 4 else ""))
    return slowest > 4


if __name__ == "__main__":
    raise SystemExit(main())
