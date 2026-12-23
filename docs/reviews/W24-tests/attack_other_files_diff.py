"""W24 fix round: the attack of findings 1 and 2 (attack_field_stats_diff.py), turned on
the files that are still public. An attacker keeps every weekly copy and compares
consecutive ones: rides/index.json, tombstones.json, index.json (release label and date),
route_stats.json and segment_stats.

Production thresholds. Questions:

N. Do the statistics say anything that the ride files do not? checks.statistics recomputes
   every number from the public ride files after every run; it raises when one differs.
   tools/export/tests/test_twins.py is the other half: histories that differ only in
   private values give the same bytes.
W. Received ISO week of a ride that carries its week as period (never public by name):
   first copy that lists the ride, minus 14 days. Expected: always readable. The plan
   accepts it ("All rides received in ISO week N form one batch").
H. Received ISO week of a HELD ride (small pair, public period is only the month): the
   ride appears in a later run than other held rides of the same month, although a run
   released rides in between. Then it was received in the last ISO week of that month.
F. Filter version: rides leave rides/index.json without a tombstone and come back later.

Prints one line per kind; exit code = number of kinds that pin a value on a ride ID beyond
what the plan accepts (H and F)."""

from __future__ import annotations

import datetime as dt
import random
import sys
import tempfile
from pathlib import Path

from _common import H, R, bundle_and_config, load_config, ride, upload

import json

import checks
from ingest_ref import clock
from replay import Replay

WEEKS = 8


def main():
    g, cfg = bundle_and_config()
    rng = random.Random(2402)
    pairs = rng.sample(R.station_pairs(g, 6000, 15000), 6)
    busy, rare = pairs[0], pairs[1:]
    plan = []
    for w in range(WEEKS):
        for i in range(24):
            r = ride(rng, g, w, busy)
            r["header"]["filter_version"] = 2 if i % 4 == 0 else 1
            plan.append(upload(w, r))
        plan.append(upload(w, ride(rng, g, w, rare[w % len(rare)])))  # alone on its pair: held
    plan += [{"kind": "allow", "week": 0, "value": [1, 2]}, {"kind": "allow", "week": 5, "value": [1]},
             {"kind": "allow", "week": 7, "value": [1, 2]}]
    filter_of = {p["ride"]["ride_id"]: p["ride"]["header"]["filter_version"] for p in plan if p["kind"] == "upload"}
    received, snaps = {}, []

    def on_weekly(rp):
        checks.after_weekly(rp)  # N
        for rid, r in rp.m.server.rides.items():
            received[rid] = clock.week_label(dt.date.fromisoformat(r["received_date"]))
        snaps.append(rp.tree())

    with tempfile.TemporaryDirectory() as tmp:
        rp = Replay(cfg, H.timed(random.Random(1), plan, WEEKS), Path(tmp), publication=load_config()["publication"])
        try:
            rp.run(on_weekly=on_weekly)
        finally:
            rp.close()
    print(f"N. {len(snaps)} weekly copies: every number of route_stats and segment_stats follows from the ride files")

    # ---- from here on only public files, truth (received, filter_of) for checking ------------
    copies = [t for t in snaps if "index.json" in t]
    first, gone_without_tombstone, months = {}, set(), {}
    prev = {}
    for tree in copies:
        day = dt.date.fromisoformat(json.loads(tree["index.json"])["release"]["released_on"])
        now = {r["ride_id"]: r for r in json.loads(tree["rides/index.json"])["rides"]}
        tomb = set(json.loads(tree["tombstones.json"])["ride_ids"])
        for rid, r in now.items():
            if rid not in first:
                first[rid] = (day, r["period"])
        gone_without_tombstone |= set(prev) - set(now) - tomb
        prev = now
    week = [r for r, (_, p) in first.items() if "-W" in p]
    right = sum(clock.week_label(first[r][0] - dt.timedelta(days=14)) == received[r] for r in week)
    print(f"W. week rides: received week read from the first copy, right for {right} of {len(week)} (accepted by the plan)")

    held = {r: v for r, v in first.items() if "-W" not in v[1]}
    for rid, (day, period) in held.items():
        months.setdefault(period, {}).setdefault(day, []).append(rid)
    pinned = wrong = 0
    for period, days in sorted(months.items()):
        year, month = map(int, period.split("-"))
        last = next(d for d in (dt.date(year + month // 12, month % 12 + 1, 1) - dt.timedelta(days=n) for n in range(1, 8))
                    if d.isoweekday() == 4)  # the last Thursday names the last ISO week of the month
        for day in sorted(days)[1:]:
            for rid in days[day]:
                ok = clock.week_label(last) == received[rid]
                pinned, wrong = pinned + ok, wrong + (not ok)
    print(f"H. held rides: {len(held)}; received week pinned although only the month is public: {pinned}, wrong guesses {wrong}")
    f_right = sum(filter_of[r] == 2 for r in gone_without_tombstone)
    print(f"F. rides that left without a tombstone: {len(gone_without_tombstone)}; filter version 2 is right for {f_right}")
    return bool(pinned) + bool(f_right)


if __name__ == "__main__":
    sys.exit(main())
