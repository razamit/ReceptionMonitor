"""Run W30 reference model cases against the W06 RPCs on the local database.

  tools/ingest_ref/.venv/bin/python supabase/harness/run_model_cases.py validation --count 500 --seed 1
  ... sequences | limits | concurrency | fixtures

Generated kinds stream from `python -m ingest_gen.cli <kind> --resolve`; `fixtures` runs
the committed cases in schema/fixtures/ingest/ (validation, sequences, limits,
concurrency). Every answer must equal the model's `expect`, and the final `rpc` view
must equal `final` (limit cases: the calls marked `by: rpc` only, against `final_rpc`).
Concurrency cases run `prefix`, then their `calls` on separate connections at once; the
answers and the final state must equal one of the serial `outcomes`. After a hard
reject, no table holds anything of the ride but its stub. Exit code 1 on any failure;
each failure names its case_id.
"""

from __future__ import annotations

import argparse
import collections
import json
import subprocess
import sys
import threading
from pathlib import Path

from rpcdb import REPO, RpcDb, connect, diff

INGEST_REF = REPO / "tools" / "ingest_ref"
FIXTURES = REPO / "schema" / "fixtures" / "ingest"


def generated(kind, count, seed, offset=0):
    cmd = [sys.executable, "-m", "ingest_gen.cli", kind, "--count", str(count), "--seed", str(seed),
           "--offset", str(offset), "--resolve"]
    proc = subprocess.Popen(cmd, cwd=INGEST_REF, stdout=subprocess.PIPE, text=True)
    header = None
    for line in proc.stdout:
        obj = json.loads(line)
        if obj.get("header"):
            header = obj
            continue
        yield header, obj
    if proc.wait() != 0:
        raise SystemExit(f"generator failed: {' '.join(cmd)}")


def committed(kind):
    from ingest_gen.sequences import resolve  # noqa: WPS433
    manifest = json.loads((FIXTURES / "manifest.json").read_text())
    header = {"config": manifest.get("config"), "geom_version": manifest.get("geom_version")}
    for path in sorted((FIXTURES / kind).glob("*.json")):
        case = json.loads(path.read_text())
        case.setdefault("case_id", f"{kind}/{path.stem}")
        for key in ("events", "prefix", "calls"):
            if key in case:
                case[key] = resolve(case[key])
        yield header, case


def residue(db, rid):
    """Rows that still mention a rejected ride, other than its stub."""
    out = []
    for table in ("app.rides", "app.ride_chunks", "app.samples", "app.ride_segments", "app.ride_events"):
        n = db.conn.execute(f"select count(*) from {table} where ride_id = %s", (rid,)).fetchone()[0]
        if n:
            out.append(f"{table}: {n}")
    return out


def run_events(db, case, events, final_key="final"):
    problems = []
    for i, e in enumerate(events):
        if e.get("by") == "function":
            continue
        got = db.apply(e)
        if e["op"] in ("chunk", "finish", "delete") and got != e.get("expect"):
            problems.append(f"event {i} {e['op']}: got {got} expected {e.get('expect')}")
            break
        if got and got.get("body", {}).get("status") == "invalid" and isinstance(e["body"], dict):
            rid = e["body"].get("ride_id")
            if isinstance(rid, str) and len(rid) == 36:
                problems += [f"event {i} residue {r}" for r in residue(db, rid)]
    if not problems:
        problems += diff(db.rpc_view(), case[final_key])
    return problems


def run_concurrency(db, case):
    for e in case["prefix"]:
        db.apply(e)
    calls = case["calls"]
    conns = [connect() for _ in calls]
    answers = [None] * len(calls)
    errors = []
    barrier = threading.Barrier(len(calls))

    def worker(i):
        try:
            barrier.wait()
            answers[i] = db.apply(calls[i], conn=conns[i])
        except Exception as exc:  # noqa: BLE001
            errors.append(f"call {i}: {type(exc).__name__}")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(len(calls))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for c in conns:
        c.close()
    if errors:
        return errors
    view = db.rpc_view()
    for o in case["outcomes"]:
        if [o["responses"][str(i)] if isinstance(o["responses"], dict) else o["responses"][i]
                for i in range(len(calls))] == answers and not diff(view, o["final"]):
            return []
    return [f"no serial order matches: answers {answers}"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["validation", "sequences", "limits", "concurrency", "fixtures"])
    ap.add_argument("--count", type=int, default=50)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--stop", action="store_true", help="stop at the first failure")
    a = ap.parse_args()
    sys.path.insert(0, str(INGEST_REF))

    if a.kind == "fixtures":
        sources = [(k, committed(k)) for k in ("validation", "sequences", "limits", "concurrency")]
    else:
        sources = [(a.kind, generated(a.kind, a.count, a.seed, a.offset))]
    db = RpcDb()
    total = failed = 0
    tags = collections.Counter()
    for kind, cases in sources:
        for header, case in cases:
            cfg = case.get("config") or header["config"]
            db.reset(cfg, case["start"])
            if kind == "concurrency":
                problems = run_concurrency(db, case)
            elif kind == "limits":
                problems = run_events(db, case, case["events"], "final_rpc")
            else:
                problems = run_events(db, case, case["events"])
            total += 1
            tags.update(case.get("tags", []))
            if problems:
                failed += 1
                print(f"FAIL {case['case_id']}: " + "; ".join(problems[:5]))
                if a.stop:
                    break
    # Leave no test clock behind: pgTAP files insert their own.
    db.conn.execute("delete from app.test_clock")
    print(f"{a.kind}: {total - failed}/{total} cases pass")
    if tags:
        # The situations the cases reached (plan section 5, call sequences), with counts.
        print("tags: " + ", ".join(f"{k} {v}" for k, v in sorted(tags.items())))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
