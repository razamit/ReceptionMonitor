"""W24 review, S2: deletion under faults. Each case prints FINDING or ok.

F1. The nightly job stages before it honours deletions. A store error while staging one
    new ride (every night, as with a broken bucket) stops the run before steps 3 and 4:
    the public file and the private objects of deleted rides stay.
F2. A delete that arrives while the weekly job is between its database transaction and
    its file writes: the ride file of the deleted ride is written to the public store
    after the delete was answered.
F3. The weekly job dies after its database transaction, before any file. A ride of that
    batch is deleted in the week. It is listed in tombstones.json although it never had
    a public file.

Exit code: number of FINDING lines."""

from __future__ import annotations

import random
import sys
import tempfile
from pathlib import Path

from _common import DAY, H, R, bundle_and_config, ride, upload, week_start

from export import nightly, weekly
from replay import Replay

findings = 0


def say(found, text):
    global findings
    findings += bool(found)
    print(("FINDING  " if found else "ok       ") + text)


def setup(tmp, weeks_of_uploads=1, stop_before_release=False):
    g, cfg = bundle_and_config()
    rng = random.Random(77)
    pairs = rng.sample(R.station_pairs(g, 6000, 15000), 2)
    plan = []
    for w in range(weeks_of_uploads):
        for pair in pairs:
            plan += [upload(w, ride(rng, g, w, pair)) for _ in range(4)]
    timeline = H.timed(random.Random(1), plan, weeks_of_uploads)
    if stop_before_release:  # stop before the Monday 04:00 run that releases week 0
        timeline = [x for x in timeline if x[0] < week_start(2) + 3 * 3600]
    rp = Replay(cfg, timeline, Path(tmp))
    rp.run()
    return rp, rng, g, pairs, [p["ride"] for p in plan]


def do(rp, kind, r):
    rp.timeline = [(rp.m.now + 60, 0, 0, {"kind": kind, "ride": r, "sizes": [len(r["samples"])]})]
    rp.run()


def step(rp, kind, after):
    rp.timeline = [(rp.m.now + after, 0, 0, {"kind": kind})]
    rp.run()


def f1():
    with tempfile.TemporaryDirectory() as tmp:
        rp, rng, g, pairs, rides = setup(tmp)
        try:
            released = sorted(rp.ride_file_ids())
            assert released, "setup: nothing released"
            victim = next(r for r in rides if r["ride_id"] == released[0])
            fresh = ride(rng, g, 0, pairs[0], start_epoch=rp.m.now - 5 * 3600)
            staged_then_deleted = ride(rng, g, 0, pairs[0], start_epoch=rp.m.now - 6 * 3600)
            do(rp, "upload", staged_then_deleted)
            step(rp, "nightly", DAY)
            do(rp, "upload", fresh)          # waits for staging
            do(rp, "delete", victim)         # released ride
            do(rp, "delete", staged_then_deleted)
            objects_before = len(rp.private.keys())

            class Broken(Exception):
                pass

            real_put = rp.private.put

            def broken_put(key, data):
                raise Broken()
            for night in (1, 2, 3):
                rp.private.put = broken_put
                rp._both({"op": "advance", "s": DAY})
                try:
                    nightly.run(rp.db, rp.private, rp.public)
                    raised = False
                except Broken:
                    raised = True
                still_public = rp.public.exists(f"rides/{victim['ride_id']}.json")
                rows = rp.db.one("select count(*) from app.ride_objects o where not exists "
                                 "(select 1 from app.rides r where r.ride_id = o.ride_id)")
                say(raised and still_public,
                    f"F1 night {night}: staging failed ({raised}); deleted released ride's public file "
                    f"still there: {still_public}; private objects of deleted rides left: {rows} "
                    f"(store holds {len(rp.private.keys())} of {objects_before})")
            rp.private.put = real_put
            nightly.run(rp.db, rp.private, rp.public)
            say(rp.public.exists(f"rides/{victim['ride_id']}.json"), "F1 control: a healthy night removes the file")
        finally:
            rp.close()


def f2():
    with tempfile.TemporaryDirectory() as tmp:
        rp, rng, g, pairs, rides = setup(tmp, stop_before_release=True)
        try:
            assert not rp.ride_file_ids(), "setup: released too early"
            victim = rides[0]
            real = weekly._snapshot
            state = {}

            def snapshot_then_delete(db):
                snap = real(db)
                state["answer"] = rp.rpc.apply({"op": "delete", "body": R.delete_of(victim)})
                return snap
            weekly._snapshot = snapshot_then_delete
            try:
                rp._both({"op": "advance", "s": week_start(2) + 4 * 3600 - rp.m.now})
                out = weekly.run(rp.db, rp.private, rp.public)
            finally:
                weekly._snapshot = real
            key = f"rides/{victim['ride_id']}.json"
            in_index = victim["ride_id"] in rp.public.get("rides/index.json").decode()
            say(rp.public.exists(key), f"F2: released {out['released']}; delete answered {state['answer'].get('status', state['answer'])!r} "
                f"during the run; the deleted ride's file was written afterwards: {rp.public.exists(key)}; "
                f"in rides/index.json: {in_index}")
            rp.db.execute("update app.test_clock set now_epoch = now_epoch + %s", (DAY,))
            nightly.run(rp.db, rp.private, rp.public)
            say(rp.public.exists(key), f"F2: after the next nightly run the file is still there: {rp.public.exists(key)}")
            say(victim["ride_id"] in rp.public.get("rides/index.json").decode(),
                "F2: rides/index.json still lists the deleted ride until the next weekly run (plan: allowed), "
                "but here the ride was deleted before its first file existed")
        finally:
            rp.close()


def f3():
    with tempfile.TemporaryDirectory() as tmp:
        rp, rng, g, pairs, rides = setup(tmp, stop_before_release=True)
        try:
            victim = rides[1]
            real = weekly.sync

            class Died(Exception):
                pass

            def die(*a, **k):
                raise Died()
            weekly.sync = die
            rp.db.execute("update app.test_clock set now_epoch = %s", (week_start(2) + 4 * 3600,))
            try:
                weekly.run(rp.db, rp.private, rp.public)
            except Died:
                pass
            finally:
                weekly.sync = real
            published = rp.db.one("select count(*) from app.rides where status = 'published'")
            files = len(rp.ride_file_ids())
            rp.rpc.apply({"op": "delete", "body": R.delete_of(victim)})
            rp.db.execute("update app.test_clock set now_epoch = now_epoch + %s", (DAY,))
            nightly.run(rp.db, rp.private, rp.public)
            rp.db.execute("update app.test_clock set now_epoch = %s", (week_start(3) + 4 * 3600,))
            weekly.run(rp.db, rp.private, rp.public)
            tomb = rp.public.get("tombstones.json").decode()
            ever_public = rp.public.exists(f"rides/{victim['ride_id']}.json")
            say(victim["ride_id"] in tomb,
                f"F3: weekly died after its transaction ({published} rides published in the database, {files} files); "
                f"a ride deleted that week never had a public file ({ever_public}) and is named in tombstones.json: "
                f"{victim['ride_id'] in tomb}")
            left = rp.db.one("select count(*) from app.ride_objects where ride_id = %s", (victim["ride_id"],))
            say(left, f"F3: private objects of the deleted ride left: {left}")
        finally:
            rp.close()


if __name__ == "__main__":
    for case in (f1, f2, f3):
        try:
            case()
        except AssertionError as e:
            print("SETUP FAILED", case.__name__, e)
    print("findings:", findings)
    sys.exit(findings)
