"""Deletions under faults and during a run (W24 review, findings 4 and 5), and a staged
object that is gone (note 16)."""

import random
import threading

import checks
import pytest
from export import nightly, weekly
from ingest_gen import histories as H
from ingest_gen import rides as R
from replay import Replay

DAY = 86400
START = H.clock.from_local(2027, 3, 22)


class Broken(Exception):
    pass


class World:
    """Eight rides of one week on one station pair, staged and due at the next weekly run."""

    def __init__(self, g, cfg, root):
        self.rng, self.g = random.Random(78), g
        self.pairs = R.station_pairs(g, 6000, 15000)[:1]
        self.rides = sorted((self.make(START + 3600) for _ in range(8)), key=lambda r: r["ride_id"])
        self.rp = Replay(cfg, [self.up(START + 12 * 3600 + i * 60, r) for i, r in enumerate(self.rides)], root)
        self.rp.run()
        self.at(START + DAY + 7200)
        nightly.run(self.rp.db, self.rp.private, self.rp.public)
        self.at(START + 14 * DAY + 4 * 3600)

    def make(self, start):
        return R.make_ride(self.rng, self.g, start_epoch=start, lean=True, step_s=30, pairs=self.pairs)

    @staticmethod
    def up(t, r):
        return (t, 0, 0, {"kind": "upload", "ride": r, "sizes": [len(r["samples"])]})

    def upload(self, r):
        self.rp.timeline = [self.up(self.rp.m.now + 60, r)]
        self.rp.run()

    def at(self, epoch):
        self.rp._both({"op": "advance", "s": epoch - self.rp.m.now})

    def delete(self, r):
        answer = self.rp.rpc.apply({"op": "delete", "body": R.delete_of(r)})
        assert "deleted" in str(answer)

    def nightly(self):
        return nightly.run(self.rp.db, self.rp.private, self.rp.public)

    def weekly(self):
        return weekly.run(self.rp.db, self.rp.private, self.rp.public)

    def left_of_deleted(self):
        """Private objects and public files of rides that no longer exist."""
        alive = {r for (r,) in self.rp.db.rows("select ride_id::text from app.rides")}
        rows = self.rp.db.rows("select ride_id::text from app.ride_objects")
        return {r for (r,) in rows if r not in alive} | (self.rp.ride_file_ids() - alive)


@pytest.fixture
def world(database, g, cfg, tmp_path):
    w = World(g, cfg, tmp_path)
    yield w
    w.rp.close()


# ---- finding 4: the nightly job --------------------------------------------------------------
@pytest.fixture
def after_release(world):
    """Released rides, two of them deleted, a staged ride deleted, two rides to stage."""
    assert world.weekly()["released"] == 8
    staged, *fresh = (world.make(world.rp.m.now - 5 * 3600) for _ in range(3))
    world.upload(staged)
    world.nightly()
    for r in (*world.rides[:2], staged):
        world.delete(r)
    for r in fresh:
        world.upload(r)
    assert len(world.left_of_deleted()) == 3
    world.fresh = fresh
    return world


def _unstaged(w):
    return w.rp.db.one("select count(*) from app.rides where status = 'processed' and staged_on is null")


def test_deletions_are_honoured_when_the_private_store_refuses_writes(after_release, monkeypatch):
    w = after_release

    def broken_put(*_a):
        raise Broken()

    monkeypatch.setattr(w.rp.private, "put", broken_put)
    for _ in range(2):
        with pytest.raises(Broken):
            w.nightly()
        assert not w.left_of_deleted() and _unstaged(w) == 2
    monkeypatch.undo()
    w.nightly()
    assert _unstaged(w) == 0


def test_deletions_are_honoured_when_housekeeping_fails(after_release, monkeypatch):
    w = after_release
    real = w.rp.db.one

    def one(sql, params=None):
        if "housekeeping" in sql:
            raise Broken()
        return real(sql, params)

    monkeypatch.setattr(w.rp.db, "one", one)
    with pytest.raises(Broken):
        w.nightly()
    monkeypatch.undo()
    assert not w.left_of_deleted() and _unstaged(w) == 0


def test_one_failing_ride_does_not_stop_the_rest(after_release, monkeypatch):
    w = after_release
    real, calls = nightly.P.staged_payload, []

    def first_fails(samples, events):
        calls.append(1)
        if len(calls) == 1:
            raise Broken()
        return real(samples, events)

    monkeypatch.setattr(nightly.P, "staged_payload", first_fails)
    with pytest.raises(Broken):  # the run still counts as failed
        w.nightly()
    assert len(calls) == 2 and _unstaged(w) == 1
    w.nightly()
    assert _unstaged(w) == 0


def test_one_failing_delete_does_not_stop_the_rest(after_release, monkeypatch):
    w = after_release
    stuck = f"rides/{min(r['ride_id'] for r in w.rides[:2])}.json"
    real = w.rp.public.delete

    def delete(key):
        if key == stuck:
            raise Broken()
        real(key)

    monkeypatch.setattr(w.rp.public, "delete", delete)
    with pytest.raises(Broken):
        w.nightly()
    assert w.left_of_deleted() == {stuck[len("rides/"):-len(".json")]} and _unstaged(w) == 0
    monkeypatch.undo()
    w.nightly()
    assert not w.left_of_deleted()


# ---- finding 5: a delete during the weekly run ------------------------------------------------
class Watch:
    """Runs act once at the first put of a key that ends with `at`, and keeps every put."""

    def __init__(self, store, monkeypatch, at, act):
        self.puts, self.real, self.at, self.act = [], store.put, at, act
        monkeypatch.setattr(store, "put", self.put)

    def put(self, key, data):
        if self.act and key.endswith(self.at):
            act, self.act = self.act, None
            act()
        self.puts.append((key, data))
        self.real(key, data)


def _assert_not_published(w, victim):
    rid = victim["ride_id"]
    named = {k for k, v in w.rp.tree().items() if rid in k or rid.encode() in v}
    assert named <= {"tombstones.json"}
    rides = w.rp.public_json("rides/index.json")["rides"]
    assert len(rides) == 7
    checks.statistics(w.rp, rides)  # its values are in no number either


def test_a_ride_deleted_after_the_release_transaction_is_never_written(world, monkeypatch):
    victim, real = world.rides[3], weekly._snapshot
    todo = [victim]

    def snapshot_then_delete(db):
        snap = real(db)
        if todo:
            world.delete(todo.pop())
        return snap

    monkeypatch.setattr(weekly, "_snapshot", snapshot_then_delete)
    watch = Watch(world.rp.public, monkeypatch, "", None)
    world.weekly()
    _assert_not_published(world, victim)
    assert not [k for k, v in watch.puts if k != "tombstones.json" and (victim["ride_id"] in k or victim["ride_id"].encode() in v)]


@pytest.mark.parametrize("at", ["first ride", "segment_stats/all/all.json", "rides/index.json", "tombstones.json", "/index.json"])
def test_a_ride_deleted_while_files_are_written_is_in_no_file_at_the_end(world, monkeypatch, at):
    victim = world.rides[-1]
    key = f"{world.rides[0]['ride_id']}.json" if at == "first ride" else at
    watch = Watch(world.rp.public, monkeypatch, key, lambda: world.delete(victim))
    world.weekly()
    assert watch.act is None
    _assert_not_published(world, victim)
    if at == "first ride":  # deleted before its own file: that file was never written
        assert not [k for k, _ in watch.puts if victim["ride_id"] in k]


def test_a_delete_waits_for_the_file_being_written_and_then_wins(world, monkeypatch):
    """The ride lock leaves no gap between the look at the ride and the write."""
    victim, waited = world.rides[4], []
    thread = threading.Thread(target=world.delete, args=(victim,))

    def delete_from_the_side():
        thread.start()
        thread.join(1.0)
        waited.append(thread.is_alive())

    Watch(world.rp.public, monkeypatch, f"{victim['ride_id']}.json", delete_from_the_side)
    # the next ride's file waits until the delete is answered, so the run must notice it
    real = weekly._put_ride_file

    def put(db, public, rid, key, data):
        if waited:
            thread.join()
        return real(db, public, rid, key, data)

    monkeypatch.setattr(weekly, "_put_ride_file", put)
    world.weekly()
    assert waited == [True]
    _assert_not_published(world, victim)


def test_endless_deletions_fail_the_run(world, monkeypatch):
    n = iter(range(10**6))
    monkeypatch.setattr(weekly, "_deletions", lambda db: {next(n)})
    with pytest.raises(weekly.DeletionsKeepComing):
        world.weekly()


# ---- note 16 -----------------------------------------------------------------------------------
def test_a_ride_without_its_staged_object_is_not_listed_and_fails_the_run(world):
    key = world.rp.db.one("select object_key from app.ride_objects where kind = 'staged' order by ride_id limit 1")
    world.rp.private.delete(key)
    with pytest.raises(weekly.StagedObjectMissing):
        world.weekly()
    listed = {r["ride_id"] for r in world.rp.public_json("rides/index.json")["rides"]}
    assert listed == world.rp.ride_file_ids() and len(listed) == 7
