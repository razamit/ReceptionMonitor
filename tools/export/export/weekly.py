"""The weekly job (plan section 4 "Time, publication and identity"). In order:

1. app.weekly_release() and app.refresh_public_stats() in one transaction: the batch is
   released and the statistics are rebuilt from the visible rides, or neither.
2. One exporter snapshot of every api view the public files need.
3. Ride files, in ride_id order: a newly visible ride gets its file from its staged
   object, which is then removed; a ride already public keeps its samples and events.
   A released ride that is no longer visible (its filter version left
   publish_filter_versions) has its file moved back to the private store as a staged
   object, so it can return when its version is allowed again. Files of deleted rides
   go (normally the nightly job has removed them already).
4. The aggregate files, rides/index.json, tombstones.json, field_stats.json, the
   geometry the visible rides need, and index.json last (only once a release exists).
   A file is rewritten only when its bytes change; public files that are no longer
   part of the release are removed.

The job is idempotent: a second run on the same day releases nothing new and writes
the same bytes. Like the nightly job it prints nothing about rides.
"""

from __future__ import annotations

import json
import re

from . import publicfiles as P
from .stores import new_key, pack, unpack

RIDE_FILE = re.compile(r"^rides/([0-9a-f-]{36})\.json$")


def run(db, private, public) -> dict:
    with db.job_lock():
        return _run(db, private, public)


def _run(db, private, public) -> dict:
    with db.transaction() as c:
        released = c.execute("select app.weekly_release()").fetchone()[0]
        c.execute("select app.refresh_public_stats()")
    out = sync(db, private, public)
    out["released"] = released["released"]
    return out


def _snapshot(db):
    with db.exporter() as q:
        return {
            "rides": q("select * from api.rides_public order by ride_id"),
            "segment_stats": q("select * from api.segment_stats_public"),
            "route_stats": q("select * from api.route_stats_public"),
            "field_stats": q("select * from api.field_stats_public"),
            "deletions": q("select ride_id from api.deletions_public order by ride_id"),
            "releases": q("select batch, released_on from api.releases_public order by released_on"),
        }


def sync(db, private, public) -> dict:
    gv = db.one("select c.value #>> '{}' from app.config c where c.key = 'current_geom_version'")
    snap = _snapshot(db)
    records = {str(r["ride_id"]): P.public_record(r) for r in snap["rides"]}
    published = {str(r) for (r,) in db.rows("select ride_id from app.rides where status = 'published'")}
    staged = {str(rid): key for rid, key in
              db.rows("select ride_id, object_key from app.ride_objects where kind = 'staged'")}
    out = {"ride_files_written": 0, "withheld": 0, "removed": 0, "missing": 0}

    # 3. ride files, in ride_id order
    used = []
    for rid in sorted(records):
        key = f"rides/{rid}.json"
        current = public.get(key)
        if current is not None:
            old = json.loads(current)
            body = {"samples": old["samples"], "events": old["events"]}
            if rid in staged:  # left over by a run that stopped after writing the file
                used.append(staged[rid])
        elif rid in staged:
            body = unpack(private.get(staged[rid]))
            used.append(staged[rid])
        else:
            out["missing"] += 1
            continue
        data = P.dumps(P.ride_file(records[rid], body))
        if data != current:
            public.put(key, data)
            public.purge(key)
            out["ride_files_written"] += 1
    if used:
        db.execute("delete from app.ride_objects where object_key = any(%s)", (used,))
        for k in used:
            private.delete(k)

    for key in public.keys("rides/"):
        m = RIDE_FILE.match(key)
        if not m or m.group(1) in records:
            continue
        rid = m.group(1)
        if rid in published and rid not in staged:
            old = json.loads(public.get(key))
            skey = new_key("staged")
            private.put(skey, pack({"samples": old["samples"], "events": old["events"]}))
            db.execute("insert into app.ride_objects (object_key, kind, ride_id) values (%s, 'staged', %s)",
                       (skey, rid))
            out["withheld"] += 1
        public.delete(key)
        public.purge(key)
        out["removed"] += 1

    # 4. aggregates and index
    files = aggregate_files(snap, records, gv)
    for key, data in files.items():
        if public.get(key) != data:
            public.put(key, data)
            public.purge(key)
    keep = set(files) | {f"rides/{rid}.json" for rid in records}
    for key in public.keys():
        if key not in keep and not RIDE_FILE.match(key):
            public.delete(key)
            public.purge(key)
    return out


def aggregate_files(snap, records, gv) -> dict:
    """path -> bytes of every public file except the ride files; index.json last."""
    periods = P.periods_of(snap["segment_stats"], snap["route_stats"])
    files = {}
    seg = [r for r in snap["segment_stats"] if r["geom_version"] == gv]
    for path, obj in P.segment_stats(seg, gv, periods).items():
        files[path] = P.dumps(obj)
    files["route_stats.json"] = P.dumps(P.route_stats(snap["route_stats"], gv))
    files["field_stats.json"] = P.dumps(P.field_stats(snap["field_stats"]))
    files["rides/index.json"] = P.dumps(P.rides_index(list(records.values())))
    files["tombstones.json"] = P.dumps(P.tombstones(r["ride_id"] for r in snap["deletions"]))
    for v in sorted({gv} | {r["geom_version"] for r in records.values()}):
        files.update(P.geometry_files(v))
    if snap["releases"]:
        last = snap["releases"][-1]
        rel = {"batch": last["batch"], "released_on": last["released_on"].isoformat()}
        files["index.json"] = P.dumps(P.index(rel, gv, periods))
    return files
