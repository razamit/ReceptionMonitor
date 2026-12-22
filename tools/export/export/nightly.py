"""The nightly job (plan section 4 "Time, publication and identity", "Deletion by ride ID";
section 13 item 13). It publishes nothing. In order:

1. app.housekeeping() and app.gate_housekeeping().
2. Staging: for every finished ride without an archive, write the archive (the ride as
   uploaded) and, for a processed ride, the staged public part (read through the api
   views as exporter) to the private store under fresh random keys; then
   app.stage_ride records the keys and deletes the samples under the ride lock. When it
   answers 'gone' (deleted meanwhile) the objects just written are removed.
3. Private objects of deleted rides are removed, then their app.ride_objects rows.
4. The public ride file of every deleted released ride is removed and its cache entry
   purged. This is the nightly job's one public act: rides/index.json, the aggregates
   and tombstones.json change only in the weekly run.
5. Orphan sweep: private objects that no app.ride_objects row names (a run that stopped
   between writing an object and recording it) are removed.
6. With measure=True: app.record_sizes(database size, private store size).

The job prints nothing about rides: the summary it returns is for tests only.
"""

from __future__ import annotations

from . import publicfiles as P
from .stores import new_key, pack


def run(db, private, public, measure=False) -> dict:
    with db.job_lock():
        return _run(db, private, public, measure)


def _run(db, private, public, measure) -> dict:
    out = {}
    db.one("select app.housekeeping()")
    db.one("select app.gate_housekeeping()")
    out["staged"], out["archived"], out["gone"] = stage(db, private)
    out["removed_objects"] = remove_deleted_objects(db, private)
    out["removed_public"] = remove_deleted_public_files(db, public)
    out["orphans"] = sweep_orphans(db, private)
    if measure:
        size = sum(len(private.get(k) or b"") for k in private.keys())
        db.one("select app.record_sizes(pg_catalog.pg_database_size(current_database()), %s)", (size,))
    return out


def stage(db, private):
    todo = db.rows("select r.ride_id, r.status from app.rides r "
                   "where r.status in ('processed', 'quarantined') and not exists ("
                   "  select 1 from app.ride_objects o where o.ride_id = r.ride_id and o.kind = 'archive') "
                   "order by r.ride_id")
    if not todo:
        return 0, 0, 0
    processed = [rid for rid, st in todo if st == "processed"]
    payloads = {}
    if processed:
        with db.exporter() as q:
            samples = q("select * from api.samples_public where ride_id = any(%s) order by ride_id, idx",
                        (processed,))
            events = q("select * from api.ride_events_public where ride_id = any(%s) order by ride_id, idx",
                       (processed,))
        by_s, by_e = {}, {}
        for s in samples:
            by_s.setdefault(s["ride_id"], []).append(s)
        for e in events:
            by_e.setdefault(e["ride_id"], []).append(e)
        # A processed ride that the exporter cannot see (staged or deleted meanwhile)
        # gets no staged object; stage_ride below answers 'gone' for it.
        payloads = {rid: P.staged_payload(by_s[rid], by_e.get(rid, [])) for rid in processed if rid in by_s}
    staged = archived = gone = 0
    for rid, status in todo:
        archive = db.one("select app.ride_archive_json(%s)", (rid,))
        if archive is None or (status == "processed" and rid not in payloads):
            gone += 1
            continue
        akey = new_key("archive")
        private.put(akey, pack(archive))
        skey = None
        if status == "processed":
            skey = new_key("staged")
            private.put(skey, pack(payloads[rid]))
        answer = db.one("select app.stage_ride(%s, %s, %s)", (rid, akey, skey))
        if answer == "gone":
            private.delete(akey)
            if skey:
                private.delete(skey)
            gone += 1
        elif answer == "staged":
            staged += 1
        else:
            archived += 1
    return staged, archived, gone


def remove_deleted_objects(db, private) -> int:
    rows = db.rows("select o.object_key from app.ride_objects o "
                   "where not exists (select 1 from app.rides r where r.ride_id = o.ride_id) "
                   "order by o.object_key")
    for (key,) in rows:
        private.delete(key)
    if rows:
        db.execute("delete from app.ride_objects where object_key = any(%s)", ([k for (k,) in rows],))
    return len(rows)


def remove_deleted_public_files(db, public) -> int:
    with db.exporter() as q:
        deleted = [str(r["ride_id"]) for r in q("select ride_id from api.deletions_public")]
    n = 0
    for rid in sorted(deleted):
        key = f"rides/{rid}.json"
        if public.exists(key):
            public.delete(key)
            public.purge(key)
            n += 1
    return n


def sweep_orphans(db, private) -> int:
    known = {k for (k,) in db.rows("select object_key from app.ride_objects")}
    n = 0
    for key in private.keys():
        if key not in known:
            private.delete(key)
            n += 1
    return n
