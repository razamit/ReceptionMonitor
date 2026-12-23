"""Command line output (the public repo's CI logs), the job lock and the target check."""

import os
import re
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from export import cli, nightly, weekly
from export.db import Db, JobRunning
from export.stores import LocalStore
from ingest_gen import histories as H
from ingest_gen import rides as R
from replay import Replay

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def seeded(database, g, cfg, tmp_path):
    """A database with finished rides of a past week, none staged yet."""
    import random
    rng = random.Random(77)
    start = H.clock.from_local(2027, 3, 22)
    pair = R.station_pairs(g, 6000, 15000)[:1]
    timeline = []
    for i in range(8):
        r = R.make_ride(rng, g, start_epoch=start + 3600, lean=True, step_s=30, pairs=pair)
        timeline.append((start + 12 * 3600 + i * 60, 0, i, {"kind": "upload", "ride": r, "sizes": [len(r["samples"])]}))
    rp = Replay(cfg, timeline, tmp_path / "unused")
    rp.run()
    rp.rpc.conn.execute("update app.test_clock set now_epoch = %s", (start + 14 * 86400 + 4 * 3600,))
    yield rp
    rp.close()


def _cli(job, root, env=None, *extra):
    return subprocess.run([sys.executable, "-m", "export", job, "--private", str(root / "private"),
                           "--public", str(root / "public"), *extra],
                          cwd=ROOT, env={**os.environ, **(env or {})}, capture_output=True, text=True)


def test_the_jobs_print_one_fixed_line(seeded, tmp_path):
    for job in ("nightly", "weekly", "nightly"):
        extra = ("--measure",) if job == "nightly" else ()
        r = _cli(job, tmp_path, None, *extra)
        assert (r.returncode, r.stdout, r.stderr) == (0, f"{job}: ok\n", "")
    rides = [k for k in LocalStore(tmp_path / "public").keys("rides/") if k != "rides/index.json"]
    assert len(rides) == 8  # the runs did real work


def test_a_failure_names_only_the_error_class(seeded, tmp_path, monkeypatch, capsys):
    rid = seeded.db.rows("select ride_id::text from app.rides limit 1")[0][0]

    def boom(*_a, **_k):
        raise RuntimeError(f"ride {rid}: 8 rides today")

    monkeypatch.setattr(nightly.P, "staged_payload", boom)
    code = cli.main(["nightly", "--private", str(tmp_path / "p"), "--public", str(tmp_path / "q")])
    out = capsys.readouterr()
    assert code == 1 and out.out == "" and out.err == "nightly: failed (RuntimeError)\n"


def test_a_database_error_does_not_reach_the_output(seeded, tmp_path):
    # a check violation whose message quotes the row
    seeded.db.execute("alter table app.rides add constraint w24_probe check (staged_on is null) not valid")
    try:
        r = _cli("nightly", tmp_path)
    finally:
        seeded.db.execute("alter table app.rides drop constraint w24_probe")
    assert (r.returncode, r.stdout) == (1, "")
    assert re.fullmatch(r"nightly: failed \(\w+\)\n", r.stderr)


def test_no_connection_prints_no_address(tmp_path):
    r = _cli("weekly", tmp_path, {"RM_DB_URL": "postgresql://someone:hunter2@127.0.0.1:1/postgres"})
    assert (r.returncode, r.stdout, r.stderr) == (1, "", "weekly: failed (OperationalError)\n")


def test_the_export_reads_with_the_exporter_role_only(database):
    """Review finding 19, P06: a read of the public files that ran as the privileged user
    would hide a missing or a wrong grant until something private is in a file."""
    db = Db()
    try:
        with db.exporter() as q:
            assert q("select current_user::text as who") == [{"who": "exporter"}]
            assert q("select count(*) as n from api.rides_public")[0]["n"] >= 0
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                q("select ride_id from app.rides")
        assert db.one("select current_user::text") == "postgres"
    finally:
        db.close()


def test_jobs_do_not_overlap(seeded, tmp_path):
    other = Db()
    private, public = LocalStore(tmp_path / "p"), LocalStore(tmp_path / "q")
    try:
        with other.job_lock():
            for job in (nightly.run, weekly.run):
                with pytest.raises(JobRunning):
                    job(seeded.db, private, public)
        nightly.run(seeded.db, private, public)
    finally:
        other.close()


@pytest.mark.parametrize("dsn", ["postgresql://u:p@db.example.org:5432/postgres", "host=10.0.0.4 dbname=x",
                                 "postgresql://u:p@127.0.0.1,db.example.org/postgres", "dbname=postgres"])
def test_a_remote_database_needs_r2(dsn, tmp_path):
    """Local directories on a CI runner vanish, and nightly deletes samples once staged."""
    r = _cli("nightly", tmp_path, {"RM_DB_URL": dsn})
    assert (r.returncode, r.stderr) == (1, "nightly: failed (RemoteDatabaseNeedsR2)\n")
    r = _cli("nightly", tmp_path, {"RM_DB_URL": dsn}, "--r2")
    assert (r.returncode, r.stderr) == (1, "nightly: failed (NotImplementedError)\n")
