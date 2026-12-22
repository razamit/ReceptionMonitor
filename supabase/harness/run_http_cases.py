"""Run W30 reference model cases through the ingest function over HTTP (W07 S2, S3).

  RM_DB_URL=... RM_API_URL=... tools/ingest_ref/.venv/bin/python \
      supabase/harness/run_http_cases.py sequences --count 500 --seed 1
  ... limits | fixtures

sequences: the W06 cases (gate=False), every answer equal to `expect` and the final
`rpc` view equal to `final`. The hour limit is lifted for them (the model without the
gate has none), so only the function's plumbing is between the case and the RPCs.
limits: gate=True cases with their own config. Every answer equal to `expect`
(retry_after_s and the Retry-After header included), each call's `by` equal to the
answering side the function reports, and the final `http` view equal to `final`.
fixtures: the committed sequences and limits cases. Exit code 1 on any failure.
"""

from __future__ import annotations

import argparse
import collections
import copy
import sys

from httpdb import HttpDb
from rpcdb import diff
from run_model_cases import INGEST_REF, committed, generated, residue

NO_HOUR_LIMIT = 1_000_000


def run_case(db, kind, case, cfg):
    cfg = copy.deepcopy(cfg)
    if kind == "sequences":
        cfg["per_address"]["requests_per_hour"] = NO_HOUR_LIMIT
    db.reset(cfg, case["start"])
    problems = []
    for i, e in enumerate(case["events"]):
        got = db.apply(e)
        if e["op"] not in ("chunk", "finish", "delete"):
            continue
        if got != e.get("expect"):
            problems.append(f"event {i} {e['op']}: got {got} expected {e.get('expect')}")
            break
        if kind == "limits" and db.by[-1][1] != e.get("by"):
            problems.append(f"event {i} {e['op']}: answered by {db.by[-1][1]}, model says {e.get('by')}")
            break
        if got["body"].get("status") == "invalid" and isinstance(e.get("body"), dict):
            rid = e["body"].get("ride_id")
            if isinstance(rid, str) and len(rid) == 36:
                problems += [f"event {i} residue {r}" for r in residue(db, rid)]
    if not problems:
        if kind == "limits":
            problems += diff(db.http_view(), case["final"])
        else:
            problems += diff(db.rpc_view(), case["final"])
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["sequences", "limits", "fixtures"])
    ap.add_argument("--count", type=int, default=50)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--stop", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, str(INGEST_REF))
    if a.kind == "fixtures":
        sources = [(k, committed(k)) for k in ("sequences", "limits")]
    else:
        sources = [(a.kind, generated(a.kind, a.count, a.seed, a.offset))]
    db = HttpDb()
    total = failed = 0
    tags = collections.Counter()
    by = collections.Counter()
    for kind, cases in sources:
        for header, case in cases:
            problems = run_case(db, kind, case, case.get("config") or header["config"])
            total += 1
            tags.update(case.get("tags", []))
            by.update(f"{op}:{who}" for op, who in db.by)
            if problems:
                failed += 1
                print(f"FAIL {case['case_id']}: " + "; ".join(problems[:5]), flush=True)
                if a.stop:
                    break
    db.conn.execute("delete from app.test_clock")
    print(f"{a.kind}: {total - failed}/{total} cases pass")
    print("answered by: " + ", ".join(f"{k} {v}" for k, v in sorted(by.items())))
    if tags:
        print("tags: " + ", ".join(f"{k} {v}" for k, v in sorted(tags.items())))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
