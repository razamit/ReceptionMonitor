"""The nightly job (plan section 4 "Time, publication and identity", "Deletion by ride ID";
section 13 item 13). It publishes nothing. In order:

1. Deletions, before anything that can fail: the public ride file of every deleted
   released ride is removed and its cache entry purged, then the private objects of
   deleted rides and their app.ride_objects rows. The removal is the nightly job's one
   public act: rides/index.json, the aggregates and tombstones.json change only in the
   weekly run.
2. app.housekeeping() and app.gate_housekeeping().
3. Staging: for every finished ride without an archive, write the archive (the ride as
   uploaded) and, for a processed ride, the staged public part (read through the api
   views as exporter) to the private store under fresh random keys; then
   app.stage_ride records the keys and deletes the samples under the ride lock. When it
   answers 'gone' (deleted meanwhile) the objects just written are removed.
4. Deletions again, for rides deleted while the job was staging.
5. Orphan sweep: private objects that no app.ride_objects row names (a run that stopped
   between writing an object and recording it) are removed.
6. With measure=True: app.record_sizes(database size, private store size).

A step that fails does not stop the later ones, and one ride or object that fails does
not stop the rest of its step (W24 review, finding 4). The first error is raised at the
end, so the run still counts as failed.

The job prints nothing about rides: the summary it returns is for tests only.
"""

from __future__ import annotations

from collections import Counter

from . import publicfiles as P
from .stores import new_key, pack


def run(db, private, public, measure=False) -> dict:
    with db.job_lock():
        return _run(db, private, public, measure)


def _run(db, private, public, measure) -> dict:
    out, errors = Counter(), []

    def deletions():
        _each([None], lambda _: remove_deleted_public_files(db, public, out, errors), errors)
        _each([None], lambda _: remove_deleted_objects(db, private, out, errors), errors)

    def record_sizes(_):
        size = sum(len(private.get(k) or b"") for k in private.keys())
        db.one("select app.record_sizes(pg_catalog.pg_database_size(current_database()), %s)", (size,))

    deletions()
    _each(["select app.housekeeping()", "select app.gate_housekeeping()"], db.one, errors)
    _each([None], lambda _: stage(db, private, out, errors), errors)
    deletions()
    _each([None], lambda _: sweep_orphans(db, private, out, errors), errors)
    if measure:
        _each([None], record_sizes, errors)
    if errors:
        raise errors[0]
    return dict(out)


def _each(items, act, errors):
    """act on every item; an error is kept and the next item goes on."""
    for x in items:
        try:
            act(x)
        except Exception as e:  # noqa: BLE001
            errors.append(e)


def stage(db, private, out, errors):
    todo = db.rows("select r.ride_id, r.status from app.rides r "
                   "where r.status in ('processed', 'quarantined') and not exists ("
                   "  select 1 from app.ride_objects o where o.ride_id = r.ride_id and o.kind = 'archive') "
                   "order by r.ride_id")
    _each(todo, lambda x: out.update([stage_one(db, private, *x)]), errors)


def stage_one(db, private, rid, status) -> str:
    """'staged', 'archived' or 'gone'. Objects of a ride that fails halfway are orphans,
    which the sweep of the same run removes."""
    payload = None
    if status == "processed":
        with db.exporter() as q:
            samples = q("select * from api.samples_public where ride_id = %s order by idx", (rid,))
            events = q("select * from api.ride_events_public where ride_id = %s order by idx", (rid,))
        if not samples:  # staged or deleted meanwhile: the exporter cannot see it
            return "gone"
        payload = P.staged_payload(samples, events)
    archive = db.one("select app.ride_archive_json(%s)", (rid,))
    if archive is None:
        return "gone"
    akey, skey = new_key("archive"), None
    private.put(akey, pack(archive))
    if payload is not None:
        skey = new_key("staged")
        private.put(skey, pack(payload))
    answer = db.one("select app.stage_ride(%s, %s, %s)", (rid, akey, skey))
    if answer == "gone":
        private.delete(akey)
        if skey:
            private.delete(skey)
    return answer


def remove_deleted_objects(db, private, out, errors):
    def remove(row):
        private.delete(row[0])
        db.execute("delete from app.ride_objects where object_key = %s", row)
        out["removed_objects"] += 1

    _each(db.rows("select o.object_key from app.ride_objects o "
                  "where not exists (select 1 from app.rides r where r.ride_id = o.ride_id) "
                  "order by o.object_key"), remove, errors)


def remove_deleted_public_files(db, public, out, errors):
    def remove(key):
        public.delete(key)
        public.purge(key)
        out["removed_public"] += 1

    with db.exporter() as q:
        deleted = {f"rides/{r['ride_id']}.json" for r in q("select ride_id from api.deletions_public")}
    _each([k for k in public.keys("rides/") if k in deleted], remove, errors)


def sweep_orphans(db, private, out, errors):
    def remove(key):
        private.delete(key)
        out["orphans"] += 1

    known = {k for (k,) in db.rows("select object_key from app.ride_objects")}
    _each([k for k in private.keys() if k not in known], remove, errors)
