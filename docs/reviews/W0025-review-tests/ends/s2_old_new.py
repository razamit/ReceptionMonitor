"""W0025 review, ends half, S2: migration 20261223300400 against the functions it replaces.

Runs kept harness cases (a file written by run_model_cases.py --save) through the RPCs and writes,
per case, every answer and what the finish left in the tables: idx, line_id, track_km and segment_id
of each sample, the ride row, its segments and its events. With `old` it first puts back the bodies
that 300400 replaced (rpc.finish_ride of 20261222100900, app.snap_ride of 20261222100400,
app.track_nearest of 20261222100200), and when it is done it runs 300400 again and checks that the
three functions read as before. Two runs, `new` and `old`, are then compared with `diff`.

  RM_DB_URL=... python -B s2_old_new.py new CASES OUT
  RM_DB_URL=... python -B s2_old_new.py old CASES OUT
  python -B s2_old_new.py diff OUT_NEW OUT_OLD

Only for a local review database: `old` changes three functions for the length of the run.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
MIG = REPO / "supabase" / "migrations"
# File, first line of the function, its name. The body ends at the next line "$$;".
OLD = (("20261222100200_w06_geometry_functions.sql", 104, "app.track_nearest"),
       ("20261222100400_w06_process_ride.sql", 32, "app.snap_ride"),
       ("20261222100900_w06_fix_round.sql", 432, "rpc.finish_ride"))
NEW = "20261223300400_w0025_finish_cost.sql"
DEFS = ("select p.oid::regprocedure::text, md5(pg_get_functiondef(p.oid)) from pg_proc p "
        "where p.oid in ('rpc.finish_ride(jsonb)'::regprocedure, 'app.snap_ride(uuid)'::regprocedure, "
        "'app.track_nearest(text, double precision, double precision)'::regprocedure) order by 1")
TABLES = {
    "samples": "select seq, pos, idx, line_id, track_km, segment_id from app.samples order by ride_id, seq, pos",
    "rides": "select ride_id::text, status, line_ids, encode(content_hash, 'hex'), quarantine_reasons, from_station, "
             "to_station, chunk_count, sample_count, finish_answer from app.rides order by ride_id",
    "segments": "select to_jsonb(x) from app.ride_segments x order by to_jsonb(x)::text",
    "events": "select to_jsonb(x) from app.ride_events x order by to_jsonb(x)::text",
    "stubs": "select ride_id::text, check_name from app.ride_stubs order by 1",
    "counters": "select day::text, counter, trust_class, value from app.ingest_counters order by 1, 2, 3",
}


def old_sql():
    parts = []
    for name, a, fn in OLD:
        lines = (MIG / name).read_text().splitlines()[a - 1:]
        lines = lines[:lines.index("$$;") + 1]
        assert lines[0].startswith("create") and fn + "(" in lines[0], (name, lines[0])
        lines[0] = lines[0].replace("create function", "create or replace function")
        parts.append("\n".join(lines))
    return "\n".join(parts)


def run(mode, cases, out):
    sys.path.insert(0, str(REPO / "supabase" / "harness"))
    from rpcdb import RpcDb
    db = RpcDb()
    before = db.conn.execute(DEFS).fetchall()
    if mode == "old":
        db.conn.execute(old_sql())
        assert db.conn.execute(DEFS).fetchall() != before
    t0 = time.time()
    n = 0
    try:
        with open(cases) as f, open(out, "w") as o:
            header = json.loads(next(f))
            for line in f:
                case = json.loads(line)
                db.reset(case.get("config") or header["config"], case["start"])
                answers = []
                for key in ("prefix", "events", "calls"):
                    for e in case.get(key, []):
                        if e.get("by") == "function":
                            continue
                        answers.append(db.apply(e))
                rec = {"case": case["case_id"], "answers": answers}
                for name, sql in TABLES.items():
                    rec[name] = [list(r) for r in db.conn.execute(sql).fetchall()]
                o.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
                n += 1
    finally:
        db.conn.execute("delete from app.test_clock")
        if mode == "old":
            db.conn.execute((MIG / NEW).read_text())
        after = db.conn.execute(DEFS).fetchall()
        print("functions as before the run:", after == before)
    print(f"{mode}: {n} cases in {time.time() - t0:.0f} s")


def diff(a, b):
    same = differ = samples = with_samples = 0
    kinds = {}
    for la, lb in zip(open(a), open(b), strict=True):
        ra, rb = json.loads(la), json.loads(lb)
        assert ra["case"] == rb["case"]
        samples += len(ra["samples"])
        with_samples += bool(ra["samples"])
        for r in ra["rides"]:
            kinds[r[1]] = kinds.get(r[1], 0) + 1
        kinds["stub"] = kinds.get("stub", 0) + len(ra["stubs"])
        if ra == rb:
            same += 1
        else:
            differ += 1
            print("DIFFERENT", ra["case"], [k for k in ra if ra[k] != rb[k]])
    print(f"{same} cases the same, {differ} different; {with_samples} cases left samples, {samples} sample rows "
          f"compared; rides at the end: {kinds}")
    return 1 if differ else 0


if __name__ == "__main__":
    if sys.argv[1] == "diff":
        sys.exit(diff(sys.argv[2], sys.argv[3]))
    run(sys.argv[1], sys.argv[2], sys.argv[3])
