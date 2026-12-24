"""The judge of `prefix` (supabase/harness/older_filters.py with older_predicates.py and slow_end.py)
with one rule of the database off.

  python -B judge_prefix.py <worktree> <database url> <dump of the clean run> <folder for kept rides> [fault ...]

The dump: `run_privacy_fixtures.py prefix --dump FILE` on the unchanged database. The rides of the
three older filters are made once and kept in the folder. For each fault (the same ones as in
judge_broken.py) every ride that the unchanged database refused is uploaded again, with the
runner's own upload. A ride that is now taken gets the verdict of `older_filters.judge` from the
predicates of the clean run, as `run_prefix` gives it. The run of the harness ends with a failure
exactly when one verdict is FAIL."""

from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import judges_common  # noqa: F401  the paths
from judge_broken import FAULTS, planted, restore

import older_filters
import run_privacy_fixtures as runner
from rpcdb import RpcDb


def rides_of(rev, folder):
    path = folder / f"old-{rev.replace('^', '_')}.json"
    if not path.exists():
        path.write_text(json.dumps(older_filters.old_rides(rev)))
    return json.loads(path.read_text())["rides"]


def main():
    dump, folder = json.loads(Path(sys.argv[3]).read_text()), Path(sys.argv[4])
    db = RpcDb()
    restore(db.conn)
    clean = collections.defaultdict(list)
    for row in dump:
        clean[row["rev"]].append(row)
    rides = {rev: rides_of(rev, folder) for rev in clean}
    for rev, rows in clean.items():
        assert [(r["case"], r["ride"]) for r in rows] == [(r["case"], r["ride"]) for r in rides[rev]], rev
        condemned = [r for r in rows if r["condemned"]]
        print(f"clean {rev}: {len(rows)} rides differ, {len(condemned)} condemned, of them taken {sum(r['answer'] == 'taken' for r in condemned)}; "
              f"not condemned {len(rows) - len(condemned)}, of them refused {sum(r['answer'] != 'taken' for r in rows if not r['condemned'])}")
    for fault in sys.argv[5:] or FAULTS:
        print(f"\n{fault}")
        total = collections.Counter()
        with planted(db.conn, fault):
            for rev, rows in clean.items():
                n, kinds = collections.Counter(), collections.Counter()
                for k, (row, ride) in enumerate(zip(rows, rides[rev])):
                    if row["answer"] == "taken":
                        continue
                    outcome, check = runner.upload_old(db, k, ride["geom"], ride["started_hour"], ride["samples"])
                    if outcome != "accept":
                        continue
                    n["let through"] += 1
                    if not row["condemned"]:
                        n["not condemned, the judge only lists it"] += 1
                        kinds[row["kind"]] += 1
                        continue
                    verdict = older_filters.judge(rev, ride, row["condemned"], outcome, row["slow_end_s"])
                    n[f"condemned, {verdict}"] += 1
                    print(f"  {verdict} {rev} {ride['case']} ride {ride['ride']}: was {row['answer']}, {json.dumps(row['condemned'])[:160]}, slow end {row['slow_end_s']}")
                print(f"  {rev}: {dict(n)}; the kinds of the not condemned: {dict(kinds)}")
                total.update(n)
        print(f"  all three: {dict(total)}. The run {'ENDS WITH A FAILURE' if total['condemned, FAIL'] else 'PASSES'}")
    db.conn.execute("delete from app.test_clock")


if __name__ == "__main__":
    main()
