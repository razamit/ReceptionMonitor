"""Random publication histories against the W30 model (plan section 5 tests,
"Publication"): uploads, deletes, allowlist changes, nightly and weekly runs. After every
run the public and private files must equal the model's publication view (checks.py).
Three properties: no ride is public before its batch; a delete leaves no trace in the
next run; shuffling arrival order and times inside each week leaves every public file
byte-identical.

- test_history_equals_model: the W30 histories.
- test_withheld_history: histories made to withhold released rides, delete two of them
  while withheld, and bring the rest back (plans.py).
- test_stopped_runs_recover: the same histories with jobs killed at random file writes and
  deletes, then rerun. The public files must equal those of an undisturbed replay.

RM_REPLAY_HISTORIES sets the number of histories of each kind (default 3; one takes about
30 seconds), RM_REPLAY_SEED the first seed."""

import datetime as dt
import os
import random

import checks
import pytest
from ingest_gen import histories as H
from ingest_ref import clock
from plans import WEEKS, withholding_history
from replay import Faults, Replay

N = int(os.environ.get("RM_REPLAY_HISTORIES", "3"))
FIRST = int(os.environ.get("RM_REPLAY_SEED", "0"))
SEEDS = range(FIRST, FIRST + N)


def _before_batch_check(rp):
    today = clock.local_date(rp.m.now)
    for rid in rp.ride_file_ids():
        r = rp.m.server.rides[rid]
        assert today >= clock.week_monday(dt.date.fromisoformat(r["received_date"])) + dt.timedelta(days=14)


def _weekly(rp):
    checks.after_weekly(rp)
    _before_batch_check(rp)


def _replay(cfg, plan, time_seed, root, check=True, on_weekly=_weekly, faults=None):
    rp = Replay(cfg, H.timed(random.Random(time_seed), plan, WEEKS), root, faults=faults)
    try:
        rp.run(on_nightly=checks.after_nightly if check else None, on_weekly=on_weekly if check else None)
    finally:
        rp.close()
    return rp


def _same_bytes(first, second):
    assert len(second.weekly_snapshots) == len(first.weekly_snapshots)
    for a, b in zip(first.weekly_snapshots, second.weekly_snapshots):
        assert a.keys() == b.keys()
        assert [k for k in a if a[k] != b[k]] == []


@pytest.mark.parametrize("seed", SEEDS)
def test_history_equals_model_and_shuffle_changes_no_byte(database, g, cfg, tmp_path, seed):
    plan = H.plan_history(random.Random(2400 + seed), g, weeks=WEEKS)
    first = _replay(cfg, plan, seed, tmp_path / "a")
    assert any(first.m.publication.public["releases"]), "history released nothing"
    trusts = {r["trust"] for r in first.public_json("rides/index.json")["rides"]}
    assert trusts == {"attested", "unattested"}
    _same_bytes(first, _replay(cfg, plan, 9000 + seed, tmp_path / "b", check=False))


@pytest.mark.parametrize("seed", SEEDS)
def test_withheld_history_equals_model_and_shuffle_changes_no_byte(database, g, cfg, tmp_path, seed):
    plan, deleted = withholding_history(random.Random(7700 + seed), g, cfg)
    withheld_per_run = []

    def on_weekly(rp):
        _weekly(rp)
        withheld_per_run.append(checks.withheld(rp.m))

    first = _replay(cfg, plan, seed, tmp_path / "a", on_weekly=on_weekly)
    ever = set().union(*withheld_per_run)
    last = first.weekly_snapshots[-1]
    # the history did what it was made for: rides withheld, two of them deleted, the rest back
    assert deleted <= ever
    assert deleted <= set(first.public_json("tombstones.json")["ride_ids"])
    back = {rid for rid in ever if f"rides/{rid}.json" in last}
    assert back and not back & deleted
    # a ride that comes back has the same file as before it was withheld
    for rid in back:
        versions = {s[f"rides/{rid}.json"] for s in first.weekly_snapshots if f"rides/{rid}.json" in s}
        assert len(versions) == 1
    _same_bytes(first, _replay(cfg, plan, 9000 + seed, tmp_path / "b", check=False))


@pytest.mark.parametrize("seed", SEEDS)
def test_stopped_runs_recover(database, g, cfg, tmp_path, seed):
    plan, _ = withholding_history(random.Random(8800 + seed), g, cfg)
    clean = _replay(cfg, plan, seed, tmp_path / "a", check=False)
    faults = Faults(random.Random(seed))
    stopped = _replay(cfg, plan, seed, tmp_path / "b", faults=faults)
    assert faults.stops > 20
    _same_bytes(clean, stopped)
