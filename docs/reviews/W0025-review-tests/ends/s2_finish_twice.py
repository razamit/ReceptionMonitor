"""W0025 review, ends half, S2: the finish of one ride called three times at once, then once more.

For kept harness cases (run_model_cases.py --save) whose last event is the finish: every call before
it is made, then the finish goes out on three connections at the same moment, then a fourth time alone.
All four answers must be the answer of a single finish, and the tables must hold what a single finish
leaves (the file that s2_old_new.py wrote with `new`).

  RM_DB_URL=... python -B s2_finish_twice.py CASES SINGLE_FINISH_OUT [how many cases]
"""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "supabase" / "harness"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpcdb import RpcDb, connect  # noqa: E402
from s2_old_new import TABLES  # noqa: E402


def main(cases, single, limit):
    want = {}
    for line in open(single):
        r = json.loads(line)
        want[r["case"]] = r
    db = RpcDb()
    bad = n = 0
    kinds = {}
    with open(cases) as f:
        header = json.loads(next(f))
        for line in f:
            case = json.loads(line)
            events = [e for e in case["events"] if e.get("by") != "function"]
            if case["case_id"] not in want or events[-1]["op"] != "finish" or n >= limit:
                continue
            n += 1
            db.reset(case.get("config") or header["config"], case["start"])
            before = [db.apply(e) for e in events[:-1]]
            conns = [connect() for _ in range(3)]
            answers = [None] * 3
            gate = threading.Barrier(3)

            def worker(i):
                gate.wait()
                answers[i] = db.apply(events[-1], conn=conns[i])

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            for c in conns:
                c.close()
            again = db.apply(events[-1])
            rec = {"case": case["case_id"], "answers": before + [again]}
            for name, sql in TABLES.items():
                rec[name] = [list(r) for r in db.conn.execute(sql).fetchall()]
            rec = json.loads(json.dumps(rec, sort_keys=True, default=str))
            w = want[case["case_id"]]
            # A repeated finish of a refused ride answers from the stub, without the body's other keys.
            ok = all(a == again for a in answers) and rec == w
            kinds[json.dumps(again.get("body"), sort_keys=True)[:60]] = kinds.get(json.dumps(again.get("body"), sort_keys=True)[:60], 0) + 1
            if not ok:
                bad += 1
                print("DIFFERENT", case["case_id"], answers, again, [k for k in rec if rec[k] != w[k]])
    db.conn.execute("delete from app.test_clock")
    print(f"{n - bad} of {n} rides: three finishes at once and a fourth give one answer and the tables of one finish")
    print(kinds)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10 ** 9))
