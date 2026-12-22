"""Database access of the export jobs (plan section 1 "Export jobs", W24).

Two connections:
- privileged (RM_DB_URL): runs the app functions the jobs own (housekeeping, stage_ride,
  weekly_release, refresh_public_stats) and reads the job's own bookkeeping tables
  (app.ride_objects, the ride states it acts on). It never reads sample values.
- exporter (RM_EXPORTER_DB_URL): reads only the api views. Every read happens in one
  read only, repeatable read transaction, so the files of one run come from one
  snapshot.

The local stack has no exporter login (the role is nologin). Without RM_EXPORTER_DB_URL
the exporter connection logs in as the privileged user and, inside each read
transaction, grants itself the exporter role, switches to it with SET LOCAL ROLE, and
rolls the transaction back at the end, so the grant never persists. The reads then run
with exactly the exporter's privileges.
"""

from __future__ import annotations

import contextlib
import os

import psycopg

LOCAL_DSN = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


JOB_LOCK = (6062, 1)  # one export job at a time; weekly_release itself uses (6062, 0)


class JobRunning(Exception):
    """Another export job holds the lock."""


class Db:
    def __init__(self, dsn: str | None = None, exporter_dsn: str | None = None):
        dsn = dsn or os.environ.get("RM_DB_URL") or LOCAL_DSN
        exporter_dsn = exporter_dsn or os.environ.get("RM_EXPORTER_DB_URL")
        self.conn = psycopg.connect(dsn, autocommit=True)
        self.assume_role = exporter_dsn is None
        self.exp = psycopg.connect(exporter_dsn or dsn, autocommit=True)

    def close(self):
        self.conn.close()
        self.exp.close()

    # ---- privileged ----------------------------------------------------------------------
    def one(self, sql, params=None):
        row = self.conn.execute(sql, params).fetchone()
        return row[0] if row else None

    def execute(self, sql, params=None):
        self.conn.execute(sql, params)

    def rows(self, sql, params=None):
        return self.conn.execute(sql, params).fetchall()

    @contextlib.contextmanager
    def transaction(self):
        with self.conn.transaction():
            yield self.conn

    @contextlib.contextmanager
    def job_lock(self):
        """Nightly and weekly never overlap: the orphan sweep of one would remove an object
        the other has written and not yet recorded. A session lock, so RM_DB_URL must be a
        direct connection or a session mode pooler."""
        if not self.one("select pg_catalog.pg_try_advisory_lock(%s, %s)", JOB_LOCK):
            raise JobRunning()
        try:
            yield
        finally:
            if not self.conn.closed:
                self.execute("select pg_catalog.pg_advisory_unlock(%s, %s)", JOB_LOCK)

    # ---- exporter ------------------------------------------------------------------------
    @contextlib.contextmanager
    def exporter(self):
        """A read only, repeatable read transaction with the exporter's privileges.
        Yields a function q(sql, params) -> list of dict rows."""
        with self.exp.transaction(force_rollback=True):
            self.exp.execute("set transaction isolation level repeatable read")
            if self.assume_role:
                self.exp.execute("grant exporter to current_user with inherit false, set true")
                self.exp.execute("set local role exporter")
            self.exp.execute("set transaction read only")

            def q(sql, params=None):
                cur = self.exp.execute(sql, params)
                names = [d.name for d in cur.description]
                return [dict(zip(names, r)) for r in cur.fetchall()]

            yield q
