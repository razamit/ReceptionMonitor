"""Two new rides race for the last place in the unattested budget (W06 fix round, review
finding 8, mutant M14: admission lock removed).

  tools/ingest_ref/.venv/bin/python supabase/harness/race_admission.py --rounds 40

Each round empties the ride tables, sets daily_budget so the unattested share is one ride
(rides 2, unattested_share 0.5), then sends chunk 0 of two different rides from two
address keys on two connections at once. Exactly one may be stored; the other must get
429 rate_limited, and the rides counter must read 1. Without the admission lock both
read the counter before either writes it and both get in. Run `supabase db reset` before
`supabase test db` afterwards: the harness leaves its config in app.config.
"""

from __future__ import annotations

import argparse
import random
import sys
import threading

from rpcdb import REPO, RpcDb, connect

sys.path.insert(0, str(REPO / "tools" / "ingest_ref"))

from ingest_gen import rides as R  # noqa: E402
from ingest_ref import checks  # noqa: E402
from ingest_ref.config import load_config, with_values  # noqa: E402

START = 1_799_125_200  # 2027-01-05 07:00 Israel time, on the hour


def one_round(db, cfg, g, rng) -> list[str]:
    db.reset(cfg, START + 3600)
    bodies = []
    for _ in range(2):
        ride = R.make_ride(rng, g, start_epoch=START, platform="android")
        bodies.append(R.chunks_of(ride, [len(ride["samples"])])[0])
    conns = [connect() for _ in bodies]
    answers = [None, None]
    errors = []
    barrier = threading.Barrier(2)

    def worker(i):
        try:
            barrier.wait()
            answers[i] = db.call("chunk", bodies[i], {"addr": f"10.0.0.{i + 1}"}, conn=conns[i])
        except Exception as exc:  # noqa: BLE001
            errors.append(f"call {i}: {type(exc).__name__}")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for c in conns:
        c.close()
    if errors:
        return errors
    got = sorted(a["body"]["status"] for a in answers)
    rides = db.conn.execute(
        "select coalesce(sum(value), 0)::int from app.ingest_counters where counter = 'rides'").fetchone()[0]
    out = []
    if got != ["rate_limited", "stored"]:
        out.append(f"answers {got}")
    if rides != 1:
        out.append(f"rides counter {rides}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    cfg = load_config()
    g = checks.bundle(cfg["accepted_geom_versions"][-1])
    cfg = with_values(cfg, daily_budget={"rides": 2, "unattested_share": 0.5})
    rng = random.Random(a.seed)
    db = RpcDb()
    failed = 0
    for k in range(a.rounds):
        problems = one_round(db, cfg, g, rng)
        if problems:
            failed += 1
            print(f"FAIL round {k}: {'; '.join(problems)}")
    print(f"race_admission: {a.rounds - failed}/{a.rounds} rounds admitted exactly one ride")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
