"""Log grep after a run through the ingest function (plan section 4 and threat T10: the
function and the RPCs log no ride ID and no payload value; review item 13).

  tools/ingest_ref/.venv/bin/python supabase/harness/grep_http_logs.py --since <UTC time> \
      validation:500:41 sequences:500:31 limits:500:32

Regenerates the cases of each kind:count:seed run, collects the ride IDs, secrets and
sample coordinates of every payload sent (accepted ones too, not only rejected ones),
and searches the logs of the W07 stack since the given time: the database, the gateway
(Kong), PostgREST, the edge runtime container and the `functions serve` output file.
Positive controls: a WARNING marker in the database log, the gateway's access lines for
the ingest routes, and the runtime's "serving the request" lines must be present, so an
empty or wrong log cannot pass.
"""

from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys

from grep_logs import needles_of
from rpcdb import connect
from run_model_cases import generated

PID = os.environ.get("RM_W07_PROJECT_ID", "rmw07ingest")
SERVE_LOG = os.environ.get("RM_W07_SERVE_LOG", "/tmp/rm-w07-serve.log")


def docker_log(name, since):
    p = subprocess.run(["docker", "logs", "--since", since, f"supabase_{name}_{PID}"], capture_output=True, text=True)
    return p.stdout + p.stderr


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="kind:count:seed")
    ap.add_argument("--since", required=True)
    a = ap.parse_args()
    needles, payloads = set(), 0
    for run in a.runs:
        kind, count, seed = run.split(":")
        for _, case in generated(kind, int(count), int(seed)):
            events = case.get("events", []) + case.get("prefix", []) + case.get("calls", [])
            for e in events:
                if e.get("op") in ("chunk", "finish", "delete") and isinstance(e.get("body"), dict):
                    payloads += 1
                    needles |= needles_of(e["body"])
    marker = "w07-log-control-" + secrets.token_hex(8)
    with connect() as c:
        c.execute(f"do $$ begin raise warning '{marker}'; end $$")
    logs = {n: docker_log(n, a.since) for n in ("db", "kong", "rest", "edge_runtime")}
    with open(SERVE_LOG, encoding="utf-8", errors="replace") as f:
        logs["serve"] = f.read()
    controls = {"db": marker in logs["db"], "kong": "/functions/v1/ingest/v1/" in logs["kong"],
                "serve": "serving the request" in logs["serve"]}
    failed = False
    for name, text in logs.items():
        hits = sorted(n for n in needles if n in text)
        lines = text.splitlines()
        errors = [ln for ln in lines if "ERROR" in ln or "[Error]" in ln]
        print(f"{name}: {len(lines)} lines, {len(errors)} error lines, {len(hits)} payload values found")
        for ln in errors[:5]:
            print("  " + ln[:200])
        for h in hits[:5]:
            print("  FOUND " + h)
        failed |= bool(hits)
    print(f"{payloads} payloads, {len(needles)} values; controls {controls}")
    if not all(controls.values()):
        print("FAIL a positive control is missing: wrong log or nothing logged")
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
