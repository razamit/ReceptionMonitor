"""The W30 review's blockers 1, 2 and 4 and the mutations it found surviving (M06, M14,
M16, M28, M30). Each test names the finding it pins. Client queue fixes (blocker 3,
M38, M39, findings 9 and 10) are in test_client_deletes.py."""

import copy
import datetime as dt
import random

import pytest
from conftest import NOW, status, upload
from ingest_gen import histories as H
from ingest_gen import rides as R
from ingest_gen.limits import ctx_for
from ingest_gen.mutations import run_upload
from ingest_ref import checks, clock
from ingest_ref.config import with_values
from ingest_ref.model import Model
from ingest_ref.recheck_ends import EndLimits, stations_pair, stations_within
from ingest_ref.recheck_track import Limits, RideTrack
from ingest_ref.server import Server


# ---- blocker 1: expiry on the hour ---------------------------------------------------
def test_open_until_and_stub_expiry_are_on_the_hour(cfg, ride):
    s = Server(cfg, clock.hour_start(NOW) + 1234)
    body = R.chunks_of(ride, [len(ride["samples"])])[0]
    assert status(s.chunk(body)) == "stored"
    ou = s.rides[ride["ride_id"]]["open_until"]
    assert ou % 3600 == 0 and s.now + 24 * 3600 <= ou < s.now + 25 * 3600
    bad = copy.deepcopy(body)
    bad["ride_id"] = R.new_id(random.Random(1))
    bad["samples"][0]["lat"] = round(bad["samples"][0]["lat"] + 0.01, 5)
    assert s.chunk(bad)["http"] == 422
    ex = s.stubs[bad["ride_id"]]["expires_at"]
    hours = cfg["housekeeping"]["rejected_stub_hours"]
    assert ex % 3600 == 0 and s.now + hours * 3600 <= ex < s.now + (hours + 1) * 3600
    # a rounding server keeps both until the rounded time
    s.now = ou - 1
    s.housekeeping()
    assert ride["ride_id"] in s.rides
    s.now = ou
    s.housekeeping()
    assert ride["ride_id"] not in s.rides


def test_fixture_expiry_times_are_on_the_hour():
    import json
    from ingest_ref.paths import FIXTURES
    for path in FIXTURES.glob("*/*.json"):
        fx = json.loads(path.read_text())
        for key in ("final", "final_rpc"):
            for r in (fx.get(key) or {}).get("rides", {}).values():
                assert r["open_until"] is None or r["open_until"] % 3600 == 0, path.name


# ---- blocker 2: admission inside ingest_chunk, after the hard checks -------------------
def _off_track(ride):
    b = R.chunks_of(ride, [len(ride["samples"])])[0]
    b["samples"][0]["lat"] = round(b["samples"][0]["lat"] + 0.01, 5)
    return b


def test_hard_checks_come_before_admission(cfg, g, ride_pool):
    c = with_values(cfg, per_address={"rides_per_day_unattested": 1})
    rng = random.Random(4)
    for gate in (False, True):  # W06 alone and W07 in front: the same answers
        m = Model(c, NOW, gate=gate)
        first = R.make_ride(rng, g, start_epoch=NOW - 3 * 3600, lean=True, step_s=30, min_m=6000, max_m=9000)
        b0 = R.chunks_of(first, [len(first["samples"])])[0]
        assert status(m.apply({"op": "chunk", "body": b0, "ctx": ctx_for(b0, "10.0.0.1", False)})) == "stored"
        again = copy.deepcopy(ride_pool["android"])
        again["ride_id"] = R.new_id(rng)
        off = _off_track(again)
        out = m.apply({"op": "chunk", "body": off, "ctx": ctx_for(off, "10.0.0.1", False)})
        assert out["http"] == 422 and out["body"]["check"] == "C1"
        good = R.chunks_of(ride_pool["ios"], [len(ride_pool["ios"]["samples"])])[0]
        assert m.apply({"op": "chunk", "body": good, "ctx": ctx_for(good, "10.0.0.1", False)})["http"] == 429
        # a repeated chunk 0 of an open ride is a duplicate, never a refusal
        assert status(m.apply({"op": "chunk", "body": b0, "ctx": ctx_for(b0, "10.0.0.1", False)})) == "duplicate"
        m.apply({"op": "measure", "db_bytes": c["breaker"]["db_closed_bytes"], "storage_bytes": 0})
        assert m.apply({"op": "chunk", "body": off, "ctx": ctx_for(off, "10.0.0.2", False)})["http"] == 422
        assert m.apply({"op": "chunk", "body": good, "ctx": ctx_for(good, "10.0.0.2", False)})["http"] == 503
        snap = m.snapshot("rpc")
        assert snap["admission"]["breaker"] == "closed"
        assert snap["admission"]["rides_day"] == {f"10.0.0.1|{clock.date_str(NOW)}": 1}


def test_without_address_each_ride_counts_alone(cfg, g):
    rng = random.Random(9)
    m = Model(cfg, NOW)
    for _ in range(cfg["per_address"]["rides_per_day_unattested"] + 2):
        r = R.make_ride(rng, g, start_epoch=NOW - 3 * 3600, lean=True, step_s=30, min_m=6000, max_m=9000)
        assert status(m.apply({"op": "chunk", "body": R.chunks_of(r, [len(r["samples"])])[0]})) == "stored"
    assert all(k.startswith("ride:") for k in m.snapshot("rpc")["admission"]["rides_day"])


# ---- blocker 4: the small pair rule is decided once per ride -------------------------
def _upload_at(t, ride):
    return (t, 1, 0, {"kind": "upload", "ride": ride, "sizes": [len(ride["samples"])]})


def _runs(first_day, days):
    out = []
    for d in range(days):
        day = first_day + dt.timedelta(days=d)
        out.append((clock.from_local(day.year, day.month, day.day, 2), 0, -1, {"kind": "nightly"}))
        if day.isoweekday() == 1:
            out.append((clock.from_local(day.year, day.month, day.day, 4), 0, -1, {"kind": "weekly"}))
    return out


def _small_pair_history(g, cfg, weeks, skip_runs=(), late_filter=0, n_big=22):
    """Weeks of 22 rides on four busy pairs plus n rides on one small pair, with the real
    thresholds. late_filter: that many small pair rides of week 0 carry filter version 2,
    which is allowed only from 20 January. Returns the public rides and the small IDs."""
    real = {k: cfg["publication"][k] for k in ("min_batch_rides", "small_pair_rides")}
    rng = random.Random(12)
    pairs = R.station_pairs(g, 6000, 15000)
    small, big = pairs[0], pairs[1:5]
    plan, small_ids = [], set()
    monday = dt.date(2027, 1, 4)
    for week, n_small in enumerate(weeks):
        base = clock.from_local(2027, 1, 4) + week * 7 * clock.DAY_S
        for k in range(n_small + n_big):
            on = small if k < n_small else big[k % len(big)]
            t = base + 9 * 3600 + k * 1800
            r = R.make_ride(rng, g, start_epoch=t - 3 * 3600, lean=True, step_s=30, pairs=[on])
            if k < n_small:
                small_ids.add(r["ride_id"])
                if week == 0 and k < late_filter:
                    r["header"]["filter_version"] = 2
            plan.append(_upload_at(t, r))
    runs = [x for x in _runs(monday, 45)
            if not (x[3]["kind"] == "weekly" and clock.date_str(x[0]) in skip_runs)]
    allow = clock.from_local(2027, 1, 20, 12)
    extra = [(allow, 1, 0, {"kind": "allow", "value": [1, 2]})] if late_filter else []
    timeline = sorted(plan + runs + extra, key=lambda x: (x[0], x[1]))
    rules = {}

    def check(m):
        for rid, r in m.server.rides.items():
            if r.get("period_rule"):
                assert rules.setdefault(rid, r["period_rule"]) == r["period_rule"], "recounted"

    c = with_values(cfg, accepted_filter_versions=[1, 2])
    _, m = H.run_history(c, timeline, on_weekly=check, publication=real)
    return m.publication.public["rides"], small_ids


def test_held_rides_never_go_out_in_week_cells(g, cfg):
    """Reviewer's probe with the real thresholds: 3 rides on one pair in week 1 are held;
    2 more arrive in week 2. All 5 must carry a month, none a week label. Weeks 3 and 4
    fill the runs up to 8 February, the first one where all of January is due."""
    pub, small_ids = _small_pair_history(g, cfg, (3, 2, 0, 0))
    _assert_held(pub, small_ids)


def test_a_missed_weekly_run_counts_each_batch_alone(g, cfg):
    """No run on 18 January: both batches are first due on 25 January, yet each is
    counted in its own batch (3 and 2), so neither makes a week cell."""
    pub, small_ids = _small_pair_history(g, cfg, (3, 2, 0, 0), skip_runs=("2027-01-18",))
    _assert_held(pub, small_ids)


def test_a_ride_due_later_does_not_recount_held_rides(g, cfg):
    """4 rides of week 0 are held; a 5th of the same batch becomes due when its filter
    version is allowed on 20 January. The held 4 stay held and the 5th counts alone.
    40 rides a week on the busy pairs, so the first due run (18 January) releases and
    decides (since W24 a run under the minimum batch decides nothing)."""
    pub, small_ids = _small_pair_history(g, cfg, (5, 0, 0, 0), late_filter=1, n_big=40)
    _assert_held(pub, small_ids)


def test_a_run_under_the_minimum_decides_nothing(g, cfg):
    """W30 re-check, ticket 0020 (changed by W24): 5 rides on one pair are first due in a
    run that releases nothing (under the 20 ride minimum). 3 are deleted before the next
    run. The 2 left are counted then, as a cell of 2, so they are held and go out with
    the month, never as a (pair, week) cell of 2."""
    real = {k: cfg["publication"][k] for k in ("min_batch_rides", "small_pair_rides")}
    rng = random.Random(14)
    pairs = R.station_pairs(g, 6000, 15000)
    small, big = pairs[0], pairs[1:5]
    plan, small_rides = [], []
    for week, (n_small, n_big) in enumerate(((5, 0), (0, 22), (0, 22), (0, 22))):
        base = clock.from_local(2027, 1, 4) + week * 7 * clock.DAY_S
        for k in range(n_small + n_big):
            on = small if k < n_small else big[k % len(big)]
            t = base + 9 * 3600 + k * 1800
            r = R.make_ride(rng, g, start_epoch=t - 3 * 3600, lean=True, step_s=30, pairs=[on])
            if k < n_small:
                small_rides.append(r)
            plan.append(_upload_at(t, r))
    gone = clock.from_local(2027, 1, 20, 12)
    plan += [(gone, 1, 0, {"kind": "delete", "ride": r}) for r in small_rides[:3]]
    timeline = sorted(plan + _runs(dt.date(2027, 1, 4), 45), key=lambda x: (x[0], x[1]))
    hist, m = H.run_history(cfg, timeline, publication=real)
    first = next(w for w in hist["weekly"] if w["at"] >= clock.from_local(2027, 1, 18))
    assert first["released"] == 0
    pub = m.publication.public["rides"]
    left = {r["ride_id"] for r in small_rides[3:]}
    assert left <= set(pub)
    assert {pub[rid]["period"] for rid in left} == {"2027-M01"}


def _assert_held(pub, small_ids):
    assert small_ids <= set(pub), "held rides were released at month end"
    assert {pub[rid]["period"] for rid in small_ids} == {"2027-M01"}
    weeks = [rec for rec in pub.values() if "-W" in rec["period"]]
    assert weeks and all(rec["ride_id"] not in small_ids for rec in weeks)


def test_small_pair_decisions_never_change_in_generated_histories(g, cfg):
    for seed in range(3):
        rules = {}

        def check(m):
            for rid, r in m.server.rides.items():
                if r.get("period_rule"):
                    assert rules.setdefault(rid, r["period_rule"]) == r["period_rule"]
                if r["status"] == "published":
                    assert (r["period"][4:6] == "-M") == (r["period_rule"] == "month")

        plan = H.plan_history(random.Random(300 + seed), g, weeks=6)
        H.run_history(cfg, H.timed(random.Random(seed), plan, 6), on_weekly=check)
        assert "month" in rules.values() and "week" in rules.values()


# ---- finding 5, M28: month of the batch's Thursday -----------------------------------
def test_batch_month_is_the_thursday_month():
    for d in (dt.date(2027, 3, 29), dt.date(2027, 4, 1), dt.date(2027, 4, 4)):
        assert clock.month_label(clock.batch_month(d)) == "2027-M04"
    assert clock.month_label(clock.batch_month(dt.date(2027, 3, 28))) == "2027-M03"


def test_held_ride_received_before_the_month_waits_for_the_thursday_month(g, cfg):
    rng = random.Random(14)
    t = clock.from_local(2027, 3, 29, 10)  # Monday; Thursday is 1 April
    r = R.make_ride(rng, g, start_epoch=t - 3 * 3600, lean=True, step_s=30)
    timeline = sorted([_upload_at(t, r)] + _runs(dt.date(2027, 3, 29), 50), key=lambda x: (x[0], x[1]))
    seen = []
    H.run_history(cfg, timeline, publication={"min_batch_rides": 1, "small_pair_rides": 5},
                  on_weekly=lambda m: seen.append((clock.local_date(m.now).isoformat(),
                                                   dict(m.publication.public["rides"]))))
    released = [(day, recs[r["ride_id"]]["period"]) for day, recs in seen if r["ride_id"] in recs]
    assert released[0] == ("2027-05-10", "2027-M04")  # 3 May: the week of 26 April is not due


# ---- ticket 0029: all held rides of a month leave in the same weekly run --------------
@pytest.mark.parametrize("weekday", [1, 4, 7])  # the Monday run, and a run that is late
def test_held_rides_of_a_month_leave_in_one_run(g, cfg, weekday):
    """One rare ride a week over the ends of 2026 (an ISO year of 53 weeks) and of January
    2027. The run a held ride leaves in must not tell its week."""
    rng = random.Random(29)
    first, plan, month_of = dt.date(2026, 11, 30), [], {}
    for week in range(10):
        day = first + dt.timedelta(days=7 * week + rng.randrange(7))
        t = clock.from_local(day.year, day.month, day.day, 10)
        r = R.make_ride(rng, g, start_epoch=t - 3 * 3600, lean=True, step_s=30)
        plan.append(_upload_at(t, r))
        month_of[r["ride_id"]] = clock.month_label(clock.batch_month(day))
    runs = [(clock.from_local(d.year, d.month, d.day, h), 0, -1, {"kind": k})
            for d in (first + dt.timedelta(days=n) for n in range(90))
            for h, k in ((2, "nightly"), (4, "weekly")) if k == "nightly" or d.isoweekday() == weekday]
    left = {}

    def check(m):
        for rid, rec in m.publication.public["rides"].items():
            left.setdefault(rid, (rec["period"], clock.date_str(m.now)))

    H.run_history(cfg, sorted(plan + runs, key=lambda x: (x[0], x[1])), on_weekly=check,
                  publication={"min_batch_rides": 1, "small_pair_rides": 5})
    late = weekday - 1
    days = {"2026-M12": dt.date(2027, 1, 11), "2027-M01": dt.date(2027, 2, 8)}
    expected = {rid: (month, (days[month] + dt.timedelta(days=late)).isoformat())
                for rid, month in month_of.items() if month in days}
    assert len(expected) == 9
    assert {rid: left[rid] for rid in expected} == expected


# ---- finding 6, M30: the nightly job removes a deleted ride's file -------------------
def test_nightly_removes_the_file_of_a_deleted_published_ride(g, cfg):
    rng = random.Random(15)
    plan = [p for p in H.plan_history(rng, g, weeks=3) if p["kind"] == "upload"]
    _, m = H.run_history(cfg, H.timed(random.Random(3), plan, 3), publication={"small_pair_rides": 1})
    rid = sorted(m.publication.public["ride_files"])[0]
    ride = next(p["ride"] for p in plan if p["ride"]["ride_id"] == rid)
    assert status(m.apply({"op": "delete", "body": R.delete_of(ride)})) == "deleted"
    m.apply({"op": "nightly"})
    pub = m.publication.public
    assert rid not in pub["ride_files"]
    assert rid in pub["rides"] and rid not in pub["tombstones"]  # dumps change weekly only
    m.apply({"op": "weekly"})
    assert rid not in pub["rides"] and rid in pub["tombstones"]


def test_publication_fixtures_record_nightly_removals():
    import json
    from ingest_ref.paths import FIXTURES
    removed = []
    for path in sorted((FIXTURES / "publication").glob("*.json")):
        removed += [x for n in json.loads(path.read_text())["nightly"] for x in n["removed"]]
    assert removed


# ---- finding 11: M06, M14, M16 -------------------------------------------------------
def test_finish_compares_the_header_sample_count(cfg, ride):
    """M06: chunks hold fewer samples than the header declares; finish names the stored
    count, which still differs from the header."""
    r = copy.deepcopy(ride)
    r["header"]["sample_count"] += 1
    s = Server(cfg, NOW)
    chunks, _ = upload(s, r)
    assert all(status(c) == "stored" for c in chunks)
    body = dict(R.finish_of(r, 1), sample_count=len(r["samples"]))
    out = s.finish(body)
    assert out["http"] == 409 and out["body"]["conflict"] == "count_mismatch"


def test_same_station_at_both_ends_is_no_pair(g, cfg):
    """M14: a ride that starts and ends at one station has no station pair (C3)."""
    limits, ends = Limits.load(cfg), EndLimits.load(cfg)
    for st in g.stations:
        on = st.on[0]
        lat, lon = g.by_id[on["line"]].point_at(on["m"])
        smp = {"lat": round(lat, 5), "lon": round(lon, 5), "t_offset_s": 0, "loc_source": "gps"}
        ride = RideTrack.place(g, [smp, dict(smp, t_offset_s=5)], limits)
        if len(stations_within(ride, ends, 0)) == 1:
            assert stations_pair(ride, ends) is None
            return
    raise AssertionError("no lone station found")


def test_stop_is_measured_over_consecutive_slow_steps(cfg, ride):
    """M16: three still steps of 500 s make one 1,500 s stop (soft C4); two make
    1,000 s (none). No single step passes the 1,200 s limit. Asked of the soft checks alone:
    rule C refuses both rides before them (ticket 0025)."""
    i = len(ride["samples"]) // 2
    for still, expect in [(2, []), (3, ["C4"])]:
        r = copy.deepcopy(ride)
        s = r["samples"]
        for x in s[i + 1:]:
            x["t_offset_s"] += 500 * still
        for k in range(still):
            s.insert(i + 1 + k, dict(copy.deepcopy(s[i]), t_offset_s=s[i]["t_offset_s"] + 500 * (k + 1)))
        r["header"].update(duration_s=s[-1]["t_offset_s"], sample_count=len(s))
        assert checks.soft_checks({"header": r["header"], "chunks": {0: {"samples": s}}}, cfg) == expect
        assert run_upload(Server(cfg, NOW), r, [len(s)])[1:] == ("hard", "C3")
