"""Log grep after rejected payloads (plan section 4: "A test greps the Postgres log ...
after the rejected fixtures have run").

  tools/ingest_ref/.venv/bin/python supabase/harness/grep_logs.py --since 2026-12-22T03:00:00Z \
      validation --count 500 --seed 21

Regenerates the same cases the runner used (same kind, count and seed), collects the
values of every payload the model rejects with a hard check (422): ride IDs, secrets and
each sample's coordinates as text. Then reads the database container's log since the
given time and fails when any of them appears. It also prints the log's line count and
its ERROR lines, so a run that logged nothing at all is visible as such.
The function log (the edge function) is W07's.
"""

from __future__ import annotations

import argparse
import secrets
import subprocess
import sys

from rpcdb import connect
from run_model_cases import generated

CONTAINER = "supabase_db_receptionmonitor"


def needles_of(body) -> set[str]:
    out = set()
    if not isinstance(body, dict):
        return out
    for key in ("ride_id", "ride_secret"):
        if isinstance(body.get(key), str) and len(body[key]) >= 20:
            out.add(body[key])
    for s in body.get("samples") or []:
        if isinstance(s, dict):
            for key in ("lat", "lon"):
                v = s.get(key)
                if isinstance(v, float):
                    out.add(f"{v:.5f}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["validation", "sequences"])
    ap.add_argument("--count", type=int, default=500)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--since", required=True, help="UTC time the run started, as docker logs --since")
    a = ap.parse_args()
    needles = set()
    rejected = 0
    for _, case in generated(a.kind, a.count, a.seed):
        for e in case.get("events", []):
            exp = e.get("expect") or {}
            if e.get("op") in ("chunk", "finish") and exp.get("http") == 422:
                rejected += 1
                needles |= needles_of(e.get("body"))
    # Positive control: a marker written to the log as a WARNING must be found, so the
    # grep reads the right log.
    marker = "w06-log-control-" + secrets.token_hex(8)
    with connect() as c:
        c.execute(f"do $$ begin raise warning '{marker}'; end $$")
    logs = subprocess.run(["docker", "logs", "--since", a.since, CONTAINER],
                          capture_output=True, text=True)
    text = logs.stdout + logs.stderr
    lines = text.splitlines()
    if marker not in text:
        print("FAIL the control marker is not in the log: wrong container or log")
        return 1
    hits = sorted(n for n in needles if n in text)
    errors = [ln for ln in lines if "ERROR" in ln]
    lines = [ln for ln in lines if marker not in ln]
    print(f"{a.kind}: {rejected} rejected payloads, {len(needles)} values; log since {a.since}: "
          f"{len(lines)} lines besides the control, {len(errors)} ERROR lines, {len(hits)} payload values found")
    for ln in errors[:10]:
        print("  " + ln[:200])
    for h in hits[:10]:
        print("  FOUND " + h)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
