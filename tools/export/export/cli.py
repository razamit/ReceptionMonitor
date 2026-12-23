"""Command line of the export jobs.

  python -m export nightly --private DIR --public DIR [--measure] [--r2]
  python -m export weekly  --private DIR --public DIR [--r2]

Database: RM_DB_URL (privileged) and RM_EXPORTER_DB_URL (the exporter login); both
default to the local stack, see db.py. Output in the public repo's CI logs: one line
naming the job and "ok", or the failing step and the error class. Never a ride ID, a
count or an error message (a database message can quote a value). --verbose prints the
traceback for local runs only.

Without --r2 both stores are directories. A directory on a CI runner is lost with the
runner, and the nightly job deletes samples once they are staged, so a database that is
not on this machine is refused unless --r2 is given.
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback

from psycopg.conninfo import conninfo_to_dict

from . import nightly, weekly
from .db import LOCAL_DSN, Db
from .stores import LocalStore, R2Store


class RemoteDatabaseNeedsR2(Exception):
    pass


def check_target(dsn: str, r2: bool):
    info = conninfo_to_dict(dsn)
    hosts = f"{info.get('hostaddr') or info.get('host') or ''}".split(",")
    if not r2 and any(h not in ("127.0.0.1", "::1", "localhost") for h in hosts):
        raise RemoteDatabaseNeedsR2()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="export")
    ap.add_argument("job", choices=["nightly", "weekly"])
    ap.add_argument("--private", required=True, help="local private store directory")
    ap.add_argument("--public", required=True, help="local public output directory")
    ap.add_argument("--r2", action="store_true", help="upload to R2 (stub, no account yet)")
    ap.add_argument("--measure", action="store_true", help="nightly: record database and store size")
    ap.add_argument("--verbose", action="store_true", help="print tracebacks (local only)")
    a = ap.parse_args(argv)
    try:
        check_target(os.environ.get("RM_DB_URL") or LOCAL_DSN, a.r2)
        private = LocalStore(a.private)
        public = R2Store(a.public) if a.r2 else LocalStore(a.public)
        db = Db()
        try:
            if a.job == "nightly":
                nightly.run(db, private, public, measure=a.measure)
            else:
                weekly.run(db, private, public)
        finally:
            db.close()
    except Exception as e:  # noqa: BLE001
        if a.verbose:
            traceback.print_exc()
        print(f"{a.job}: failed ({type(e).__name__})", file=sys.stderr)
        return 1
    print(f"{a.job}: ok")
    return 0
