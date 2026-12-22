"""Staging and weekly release, with the three properties of plan section 5: no ride is
public before its batch; a delete leaves no trace in the next run; shuffling uploads
inside each week changes no public byte."""

import datetime as dt
import json
import random

import pytest

from ingest_gen import histories as H
from ingest_ref import clock


@pytest.fixture(scope="module")
def runs(g, cfg):
    out = []
    for seed in range(4):
        rng = random.Random(100 + seed)
        plan = H.plan_history(rng, g, weeks=7)
        seen = []

        def check(m, seen=seen):
            today = clock.local_date(m.now)
            for rid in m.publication.public["rides"]:
                r = m.server.rides[rid]
                assert today >= clock.week_monday(dt.date.fromisoformat(r["received_date"])) \
                    + dt.timedelta(days=14)
            seen.append(json.dumps(m.publication.public, sort_keys=True))

        hist, m = H.run_history(cfg, H.timed(random.Random(seed), plan, 7), on_weekly=check)
        out.append((plan, hist, m, seen))
    return out


def test_releases_happen(runs):
    assert all(any(w["released"] for w in hist["weekly"]) for _, hist, _, _ in runs)


def test_delete_leaves_no_trace_in_the_next_run(runs):
    for plan, hist, m, _ in runs:
        for p in plan:
            if p["kind"] != "delete":
                continue
            rid = p["ride"]["ride_id"]
            pub = m.publication.public
            assert rid not in pub["rides"] and rid not in pub["ride_files"]
            assert (rid in pub["tombstones"]) == m.server.tombstones[rid]["was_published"]
            assert rid not in m.server.files["staged"] and rid not in m.server.files["archive"]


def test_shuffle_inside_weeks_changes_nothing(cfg, runs):
    for k, (plan, hist, _, seen) in enumerate(runs):
        other = []
        H.run_history(cfg, H.timed(random.Random(1000 + k), plan, 7),
                      on_weekly=lambda m: other.append(json.dumps(m.publication.public, sort_keys=True)))
        assert other == seen


def test_public_records_hold_only_public_fields(runs):
    allowed = {"ride_id", "from_station", "to_station", "period", "day_part", "network_group",
               "platform", "trust", "schema_version", "geom_version", "duration_s",
               "sample_count", "test_bytes_down", "test_bytes_up"}
    for _, _, m, _ in runs:
        for rec in m.publication.public["rides"].values():
            assert set(rec) == allowed
            assert rec["period"][:4].isdigit() and rec["period"][4:6] in ("-W", "-M")


def test_small_batch_waits_and_pools(g, cfg):
    rng = random.Random(5)
    plan = [p for p in H.plan_history(rng, g, weeks=3) if p["kind"] == "upload"]
    plan = [p for p in plan if p["week"] == 0][:5] + [p for p in plan if p["week"] == 1]
    hist, m = H.run_history(cfg, H.timed(random.Random(1), plan, 3),
                            publication={"small_pair_rides": 1})  # minimum only
    released = [w["released"] for w in hist["weekly"]]
    assert released[2] == 0 and sum(released) == len(m.publication.public["rides"]) > 5


def test_filter_allowlist_removes_and_restores(g, cfg):
    rng = random.Random(8)
    plan = [p for p in H.plan_history(rng, g, weeks=3) if p["kind"] == "upload"]
    for p in plan:
        p["ride"]["header"]["filter_version"] = 1
    hist, m = H.run_history(cfg, H.timed(random.Random(2), plan, 3),
                            publication={"small_pair_rides": 1})
    n = len(m.publication.public["rides"])
    assert n > 0
    m.apply({"op": "set_config", "key": "publish_filter_versions", "value": [2]})
    m.apply({"op": "advance", "s": 7 * 86400})
    m.apply({"op": "weekly"})
    assert not m.publication.public["rides"] and not m.publication.public["ride_files"]
    m.apply({"op": "set_config", "key": "publish_filter_versions", "value": [1]})
    m.apply({"op": "weekly"})
    assert len(m.publication.public["rides"]) == n


def test_no_device_or_sim_value_is_public(runs):
    """Decision 29: nothing public is keyed by a header field that stands only server side."""
    private = ("device_maker", "device_model", "os_version", "app_version", "sim_mccmnc")
    for _, _, m, _ in runs:
        assert set(m.publication.public) == {"rides", "ride_files", "tombstones", "releases"}
        text = json.dumps(m.publication.public)
        for r in m.server.rides.values():
            assert r["header"]["device_model"] not in text
        assert not any(k in text for k in private)
