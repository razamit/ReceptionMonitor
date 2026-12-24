"""What the judge of `broken` does not count: time off the train that the ride shows only as
interpolated samples.

  python -B judge_broken_stays.py <worktree> <database url> <cases.jsonl> <case id> ...

The database is not used. Each ride is made again from its case id, with the generator's labels, and
checked against the kept case. Printed: the longest time off the train between gps samples in a row
(`off_s`, what the judge counts), the longest time in samples of any source in a row whose label is
off the train, what the rider did there, and how far apart the first and last place of that stretch
are in the upload."""

from __future__ import annotations

import json
import random
import sys

from judges_common import G, RC

from ingest_gen.switched_off import SWITCHES
from ingest_ref.checks import chord_m


def longest(rows):
    """(seconds, first row, last row) of the longest stretch of rows in a row off the train. It is
    measured from the last sample on the train before it to the first one after it, or to the
    ride's own end where there is none."""
    best, k = (0, None, None), 0
    while k < len(rows):
        if rows[k]["label"] in G.ON_TRAIN:
            k += 1
            continue
        a = k
        while k < len(rows) and rows[k]["label"] not in G.ON_TRAIN:
            k += 1
        s = rows[min(k, len(rows) - 1)]["t"] - rows[max(a - 1, 0)]["t"]
        best = max(best, (s, a, k - 1), key=lambda x: x[0])
    return best


def main():
    wanted = sys.argv[4:]
    with open(sys.argv[3]) as lines:
        next(lines)
        cases = [c for c in map(json.loads, lines) if c["case_id"] in wanted]
    for case in cases:
        index = int(case["case_id"].rsplit("/", 1)[1])
        rows, facts = G.broken_ride(random.Random(case["case_id"]), SWITCHES[index % len(SWITCHES)])
        assert json.loads(json.dumps(facts)) == case["facts"], case["case_id"]
        s, a, b = longest(rows)
        labels = sorted({(r["label"], r["src"]) for r in rows[a:b + 1]}) if a is not None else []
        apart = chord_m(rows[max(a - 1, 0)], rows[min(b + 1, len(rows) - 1)]) if a is not None else float("nan")
        print(f"{case['case_id']} {facts['switch']}: off_s {facts['off_s']} s; off the train in samples of any source {s} s, "
              f"{b - a + 1 if a is not None else 0} samples {labels}, the train samples around it {apart:.0f} m apart; "
              f"the judge's kind: {RC.kind_of_pass(facts)}")


if __name__ == "__main__":
    main()
