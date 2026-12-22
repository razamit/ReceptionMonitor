"""W24 S3: a deletion removes the ride from every file, at each stage of a ride's life:
before staging, staged and not released, released. (Withheld rides: test_replay.py.)"""

import gzip
import random

import checks
from ingest_gen import histories as H
from ingest_gen import rides as R
from replay import Replay

DAY = 86400


def _night(rp):
    rp.timeline = [(rp.m.now + DAY, 0, 0, {"kind": "nightly"})]
    rp.run(on_nightly=checks.after_nightly)


def _week(rp):
    rp.timeline = [(rp.m.now + 7 * DAY, 0, 0, {"kind": "nightly"}), (rp.m.now + 7 * DAY + 7200, 0, 1, {"kind": "weekly"})]
    rp.run(on_nightly=checks.after_nightly, on_weekly=checks.after_weekly)


def _do(rp, kind, ride):
    rp.timeline = [(rp.m.now + 60, 0, 0, {"kind": kind, "ride": ride, "sizes": [len(ride["samples"])]})]
    rp.run()


def _private_text(rp):
    return b"".join(gzip.decompress(rp.private.get(k)) for k in rp.private.keys()).decode()


def _database_mentions(rp, rid):
    """Tables of schema app with a row that holds the ride ID, any column."""
    tables = [t for (t,) in rp.db.rows("select format('%I.%I', schemaname, tablename) from pg_tables where schemaname = 'app'")]
    return {t for t in tables
            if rp.db.one(f"select exists (select 1 from {t} x where to_jsonb(x)::text like %s)", (f"%{rid}%",))}


def test_a_deletion_removes_the_ride_from_every_file(database, g, cfg, tmp_path):
    rng = random.Random(33)
    plan = [p for p in H.plan_history(rng, g, weeks=4) if p["kind"] == "upload"]
    rp = Replay(cfg, H.timed(random.Random(1), plan, 4), tmp_path)
    try:
        rp.run(on_nightly=checks.after_nightly, on_weekly=checks.after_weekly)
        by_id = {p["ride"]["ride_id"]: p["ride"] for p in plan}
        public = sorted(rp.ride_file_ids())
        staged = sorted(rp.private_ids()["staged"])
        assert len(public) > 6 and staged
        routed = [r["ride_id"] for r in rp.public_json("rides/index.json")["rides"] if r["route_id"]]
        released, waiting = by_id[routed[0]], by_id[staged[0]]
        fresh, fresh_staged = (R.make_ride(rng, g, start_epoch=rp.m.now - 5 * 3600, lean=True, step_s=30) for _ in range(2))

        # deleted before staging: no object is ever written for it
        _do(rp, "upload", fresh)
        _do(rp, "delete", fresh)
        # deleted while staged and not released
        _do(rp, "upload", fresh_staged)
        _night(rp)
        assert fresh_staged["ride_id"] in rp.private_ids()["staged"]
        _do(rp, "delete", fresh_staged)
        _do(rp, "delete", waiting)
        _do(rp, "delete", released)

        before = rp.tree()
        stats_before = rp.public_json("route_stats.json")
        _night(rp)
        after = rp.tree()
        # the nightly job's one public act
        assert set(before) - set(after) == {f"rides/{released['ride_id']}.json"}
        assert all(after[k] == before[k] for k in after)

        _week(rp)
        gone = [fresh, fresh_staged, waiting, released]
        text = {k: v.decode() for k, v in rp.tree().items()}
        private = _private_text(rp)
        for ride in gone:
            rid = ride["ride_id"]
            assert rid not in private
            named_in = {k for k, t in text.items() if rid in t}
            assert named_in == ({"tombstones.json"} if ride is released else set())
            assert "app.ride_objects" not in _database_mentions(rp, rid)
            assert _database_mentions(rp, rid) <= {"app.deletions"}
            # the secret and its hash are in no file either
            assert ride["ride_secret"] not in private and not any(ride["ride_secret"] in t for t in text.values())
        assert rp.public_json("route_stats.json") != stats_before
    finally:
        rp.close()


def test_archive_and_staged_objects_name_no_ride_or_secret(database, g, cfg, tmp_path):
    rng = random.Random(5)
    ride = R.make_ride(rng, g, start_epoch=H.clock.from_local(2027, 3, 22) + 6 * 3600, lean=True, step_s=30)
    rp = Replay(cfg, [(H.clock.from_local(2027, 3, 22) + 12 * 3600, 0, 0, {"kind": "upload", "ride": ride, "sizes": [len(ride["samples"])]})], tmp_path)
    try:
        rp.run()
        _night(rp)
        text = _private_text(rp)
        assert '"samples"' in text
        assert ride["ride_id"] not in text and ride["ride_secret"] not in text
        assert not any(ride["ride_id"] in k for k in rp.private.keys())
    finally:
        rp.close()
