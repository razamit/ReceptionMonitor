"""The judge of `legs` (supabase/harness/legs_checks.py) with one rule of the database off.

  python -B judge_legs.py <worktree> <database url> [count]

One of the ten parts of `run_privacy_fixtures.py legs` on one connection: a tenth of `count` made
rides and a tenth of the stored rides, as they are and changed. The faults are those of
judge_broken.py. Printed: the rides compared, those the judge calls unexplained, the ties of floats."""

from __future__ import annotations

import sys

import judges_common  # noqa: F401  the paths
from judge_broken import CHANGES, planted, restore

import legs_checks
from rpcdb import connect

VERSION = "2026-12-20.3"


def main():
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    conn = connect()
    restore(conn)
    for fault in (None, "C off", "D off", "H.2 off"):
        with planted(conn, fault) if fault else open("/dev/null"):
            n, bad = legs_checks._part((VERSION, 1, 0, legs_checks.WORKERS, count))
        rides = sum(v for k, v in n.items() if k[0] == "rides")
        ties = sum(v for k, v in n.items() if k[0] == "tie of floats")
        refused = {k[1]: v for k, v in sorted(n.items()) if k[0] == "refused by"}
        stood = {k[1]: v for k, v in sorted(n.items()) if k[0] == "stood in"}
        print(f"{fault or 'no fault'}: {rides} rides, {len(bad)} unexplained, {ties} ties of floats; the model refuses by {refused}, stood in {stood}")
        for text, _ in bad[:2]:
            print(f"    FAIL {text[:200]}")
    assert set(CHANGES) >= {"C off", "D off", "H.2 off"}


if __name__ == "__main__":
    main()
