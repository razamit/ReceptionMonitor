"""W24 re-check, ticket 0029: can a reader with every weekly copy still tell the upload
week of a held ride? The run a held ride leaves in no longer tells it. This script tries
the other way, by elimination, from the public files alone.

The small pair rule counts one cell per received ISO week and station pair. A pair that
has 5 rides in most weeks and fewer in one week gets week rides in the full weeks and held
rides in the thin week. A week ride shows its upload week by the first copy that lists it
(release date minus 14 days; the plan accepts that). So the reader knows in which weeks
of the month the pair had a full cell, and a held ride of that pair and month can only
come from one of the other weeks.

History, production thresholds (20 and 5), real jobs: 24 rides a week on a busy pair for
9 weeks; on the pair "edge" 5 rides in every ISO week of April 2027 (weeks 13 to 17) but
one, and 3 rides in ISO week 15; one ride in April on a pair nobody else uses.

Prints what the reader concludes for each held ride and whether it is true. Exit code 1
when the upload week of a held ride is narrowed to one week and that week is right."""

from __future__ import annotations

import datetime as dt
import json
import random
import sys
import tempfile
from pathlib import Path

from _recheck import H, R, bundle_and_config, load_config, ride, upload

from ingest_ref import clock
from replay import Replay

WEEKS = 9
EDGE = {1: 5, 2: 5, 3: 3, 4: 5, 5: 5}  # history week -> rides on the edge pair (weeks 1 to 5 are April)


def weeks_of_month(period: str) -> list[str]:
    """ISO week labels whose Thursday lies in the month 'YYYY-MM'."""
    year, month = map(int, period.split("-"))
    d, out = dt.date(year, month, 1), []
    while d.month == month:
        if d.isoweekday() == 4:
            out.append(clock.week_label(d))
        d += dt.timedelta(days=1)
    return out


def main():
    g, cfg = bundle_and_config()
    rng = random.Random(2412)
    busy, edge, lonely = rng.sample(R.station_pairs(g, 6000, 15000), 3)
    plan = []
    for w in range(WEEKS):
        plan += [upload(w, ride(rng, g, w, busy)) for _ in range(24)]
        plan += [upload(w, ride(rng, g, w, edge)) for _ in range(EDGE.get(w, 0))]
    plan.append(upload(2, ride(rng, g, 2, lonely)))
    received, snaps = {}, []

    def on_weekly(rp):
        for rid, r in rp.m.server.rides.items():
            received[rid] = clock.week_label(dt.date.fromisoformat(r["received_date"]))
        snaps.append(rp.tree())

    with tempfile.TemporaryDirectory() as tmp:
        rp = Replay(cfg, H.timed(random.Random(1), plan, WEEKS), Path(tmp), publication=load_config()["publication"])
        try:
            rp.run(on_weekly=on_weekly)
        finally:
            rp.close()

    # ---- from here on only the public files; `received` is the truth, used for checking ------
    first = {}
    for tree in (t for t in snaps if "index.json" in t):
        day = dt.date.fromisoformat(json.loads(tree["index.json"])["release"]["released_on"])
        for r in json.loads(tree["rides/index.json"])["rides"]:
            first.setdefault(r["ride_id"], (day, r))
    full = {}  # station pair -> upload weeks in which the pair had week rides
    for rid, (day, r) in first.items():
        if "-W" in r["period"]:
            pair = tuple(sorted((r["from_station"], r["to_station"])))
            full.setdefault(pair, set()).add(clock.week_label(day - dt.timedelta(days=14)))
    pinned = 0
    held = [(rid, day, r) for rid, (day, r) in sorted(first.items()) if "-W" not in r["period"]]
    for rid, day, r in held:
        pair = tuple(sorted((r["from_station"], r["to_station"])))
        month = weeks_of_month(r["period"])
        left = [w for w in month if w not in full.get(pair, set())]
        right = received[rid] in left
        one = len(left) == 1
        pinned += one and right
        print(f"{'PINNED  ' if one and right else 'open    '} held ride {rid[:8]} on {pair[0]} / {pair[1]}, period {r['period']}, "
              f"first listed {day}: the pair had week rides in {sorted(set(month) & full.get(pair, set()))}, "
              f"so the upload week is one of {left}; true week {received[rid]}")
    print(f"held rides: {len(held)}; upload week narrowed to one week and right: {pinned}")
    return 1 if pinned else 0


if __name__ == "__main__":
    sys.exit(main())
