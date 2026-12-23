"""Ride states on the server, one rule per test (plan section 5)."""

import copy

from conftest import NOW, R, status, upload
from ingest_ref import clock
from ingest_ref.server import Server


def two_chunks(ride):
    n = len(ride["samples"])
    return [n // 2, n - n // 2]


def test_happy_path_and_repeats(cfg, ride):
    s = Server(cfg, NOW)
    sizes = two_chunks(ride)
    out, fin = upload(s, ride, sizes)
    assert [status(o) for o in out] == ["stored", "stored"]
    assert fin == {"http": 200, "body": {"status": "accepted", "release_not_before": "2027-01-18"}}
    bodies = R.chunks_of(ride, sizes)
    assert status(s.chunk(bodies[1])) == "duplicate"
    assert s.finish(R.finish_of(ride, 2)) == fin
    other = copy.deepcopy(bodies[1])
    R.other_content(other["samples"][0])
    assert s.chunk(other)["body"] == {"status": "conflict", "conflict": "ride_finished"}
    extra = dict(bodies[1], seq=2)
    assert s.chunk(extra)["body"]["conflict"] == "ride_finished"
    assert s.rides[ride["ride_id"]]["status"] == "processed"
    assert s.rides[ride["ride_id"]]["open_until"] is None


def test_open_ride_conflicts_and_counts(cfg, ride):
    s = Server(cfg, NOW)
    b = R.chunks_of(ride, two_chunks(ride))
    assert status(s.chunk(b[0])) == "stored"
    changed = copy.deepcopy(b[0])
    R.other_content(changed["samples"][1])
    assert s.chunk(changed)["body"]["conflict"] == "seq_content"
    assert s.finish(R.finish_of(ride, 2))["body"]["conflict"] == "missing_chunk"
    assert status(s.chunk(b[1])) == "stored"
    wrong = dict(R.finish_of(ride, 2), sample_count=ride["header"]["sample_count"] - 1)
    assert s.finish(wrong)["body"]["conflict"] == "count_mismatch"
    assert s.finish(R.finish_of(ride, 1))["body"]["conflict"] == "count_mismatch"
    assert s.rides[ride["ride_id"]]["status"] == "open"
    assert status(s.finish(R.finish_of(ride, 2))) == "accepted"


def test_unknown_ride(cfg, ride):
    s = Server(cfg, NOW)
    b = R.chunks_of(ride, two_chunks(ride))
    assert s.chunk(b[1])["http"] == 404
    assert s.finish(R.finish_of(ride, 2))["http"] == 404
    assert s.delete(R.delete_of(ride)) == {"http": 200, "body": {"status": "deleted"}}
    assert not s.rides and not s.tombstones and not s.stubs


def test_wrong_secret_changes_nothing(cfg, ride, rng):
    s = Server(cfg, NOW)
    b = R.chunks_of(ride, two_chunks(ride))
    s.chunk(b[0])
    bad = R.new_secret(rng)
    assert s.chunk(dict(b[1], ride_secret=bad))["http"] == 403
    assert s.finish(dict(R.finish_of(ride, 2), ride_secret=bad))["http"] == 403
    assert s.delete(dict(R.delete_of(ride), ride_secret=bad))["http"] == 403
    assert s.chunk(dict(b[0], ride_secret=bad))["http"] == 403
    assert list(s.rides[ride["ride_id"]]["chunks"]) == [0]


def test_envelope_invalid_touches_nothing(cfg, ride):
    s = Server(cfg, NOW)
    b = R.chunks_of(ride, [len(ride["samples"])])[0]
    for bad in [None, [], dict(b, ride_id="X"), dict(b, seq=8), dict(b, seq="0"),
                dict(b, ride_secret="short")]:
        assert s.chunk(bad) == {"http": 422, "body": {"status": "invalid", "check": "schema"}}
    assert s.finish(dict(R.finish_of(ride, 1), chunk_count=0))["body"]["check"] == "schema"
    assert s.delete({"ride_id": ride["ride_id"]})["body"]["check"] == "schema"
    assert not s.rides and not s.stubs


def test_hard_reject_on_late_chunk(cfg, ride):
    s = Server(cfg, NOW)
    sizes = two_chunks(ride)
    b = R.chunks_of(ride, sizes)
    s.chunk(b[0])
    bad = copy.deepcopy(b[1])
    bad["samples"][0]["lat"] = round(bad["samples"][0]["lat"] + 0.01, 5)
    assert s.chunk(bad)["body"] == {"status": "invalid", "check": "C1"}
    assert ride["ride_id"] not in s.rides and s.stubs[ride["ride_id"]]["check"] == "C1"
    assert s.chunk(b[1])["body"]["check"] == "C1"
    assert s.chunk(b[0])["body"]["check"] == "C1"
    assert s.finish(R.finish_of(ride, 2))["body"]["check"] == "C1"
    assert status(s.delete(R.delete_of(ride))) == "deleted"
    assert ride["ride_id"] in s.stubs and ride["ride_id"] not in s.tombstones
    s.now += 24 * 3600 - 1
    s.housekeeping()
    assert ride["ride_id"] in s.stubs
    s.now += 1
    s.housekeeping()
    assert not s.stubs
    assert s.chunk(b[1])["http"] == 404


def test_delete_in_every_state_writes_tombstone(cfg, ride_pool):
    for state in ["open", "processed", "quarantined", "published"]:
        ride = copy.deepcopy(ride_pool["android"])
        if state == "quarantined":
            ride["header"]["operator_mccmnc"] = "42599"
        s = Server(cfg, NOW)
        if state == "open":
            s.chunk(R.chunks_of(ride, [len(ride["samples"])])[0])
        else:
            upload(s, ride)
        if state == "published":
            s.rides[ride["ride_id"]].update(status="published", publish_batch="2027-W01")
        assert s.rides[ride["ride_id"]]["status"] == state
        assert status(s.delete(R.delete_of(ride))) == "deleted"
        t = s.tombstones[ride["ride_id"]]
        assert t["was_published"] == (state == "published")
        assert ride["ride_id"] not in s.rides and ride["ride_id"] not in s.files["archive"]
        assert s.chunk(R.chunks_of(ride, [len(ride["samples"])])[0])["http"] == 410
        assert s.finish(R.finish_of(ride, 1))["http"] == 410
        assert status(s.delete(R.delete_of(ride))) == "deleted"
        s.now += 400 * 86400
        s.housekeeping()
        assert ride["ride_id"] in s.tombstones


def test_housekeeping_drops_open_rides_after_24h(cfg, ride):
    s = Server(cfg, NOW)
    b = R.chunks_of(ride, two_chunks(ride))
    s.chunk(b[0])
    s.now += 24 * 3600 - 1
    s.housekeeping()
    assert ride["ride_id"] in s.rides
    s.now += 1
    s.housekeeping()
    assert not s.rides and not s.tombstones
    assert s.chunk(b[1])["http"] == 404
    assert status(s.chunk(b[0])) == "stored"


def test_housekeeping_keeps_finished_rides(cfg, ride):
    s = Server(cfg, NOW)
    upload(s, ride)
    s.now += 30 * 86400
    s.housekeeping()
    assert s.rides[ride["ride_id"]]["status"] == "processed"


def test_versions_answer_426(cfg, ride):
    for field, value in [("schema_version", 2), ("filter_version", 2), ("geom_version", "2020-01-01.1")]:
        r = copy.deepcopy(ride)
        r["header"][field] = value
        s = Server(cfg, NOW)
        b = R.chunks_of(r, [len(r["samples"])])[0]
        assert s.chunk(b) == {"http": 426, "body": {"status": "upgrade_required"}}
        assert not s.rides and not s.stubs
    r = copy.deepcopy(ride)
    r["header"]["schema_version"] = "1"
    s = Server(cfg, NOW)
    assert s.chunk(R.chunks_of(r, [len(r["samples"])])[0])["body"]["check"] == "schema"


def test_replay_is_quarantined(cfg, ride, rng):
    s = Server(cfg, NOW)
    upload(s, ride)
    copy_ride = dict(copy.deepcopy(ride), ride_id=R.new_id(rng), ride_secret=R.new_secret(rng))
    R.other_content(copy_ride["samples"][0])  # other radio values, same offsets and positions
    _, fin = upload(s, copy_ride)
    assert status(fin) == "quarantined"
    assert s.rides[copy_ride["ride_id"]]["quarantine"] == ["replay"]
    assert s.rides[copy_ride["ride_id"]]["content_hash"] is None
    s.delete(R.delete_of(ride))
    third = dict(copy.deepcopy(ride), ride_id=R.new_id(rng), ride_secret=R.new_secret(rng))
    assert status(upload(s, third)[1]) == "accepted"


def test_summary_cap(cfg, ride):
    for rows, expect in [((1000, 1000), "accepted"), ((1001, 0), "quarantined"), ((0, 1001), "quarantined")]:
        s = Server(cfg, NOW, summary_rows=lambda _r, rows=rows: rows)
        assert status(upload(s, copy.deepcopy(ride))[1]) == expect


def test_received_date_and_release_dates(cfg, ride):
    # Sunday 23:59 of ISO week 1 versus Monday 00:00 of week 2 (Israel time).
    for (d, h, mi), rnb in [((10, 23, 59), "2027-01-18"), ((11, 0, 0), "2027-01-25")]:
        now = clock.from_local(2027, 1, d, h, mi)
        r = copy.deepcopy(ride)
        r["header"]["started_hour"] = clock.started_hour_text(now - 3 * 3600)
        s = Server(cfg, now)
        assert upload(s, r)[1]["body"]["release_not_before"] == rnb
