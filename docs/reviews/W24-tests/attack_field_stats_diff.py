"""W24 review, findings 1 and 2: an attacker who keeps every weekly release compares
consecutive copies of field_stats.json, rides/index.json and tombstones.json.

Production thresholds (20 rides, 5 pairs, 4 batches, counts rounded down to 5, batch
minimum 20). The script acts only on the public files of each release.

A. A release that adds 20 rides, exactly one of them from an iPhone (platform is public
   beside the ride). A count that only iOS rides can raise goes up: the value is pinned
   on that ride ID.
B. One released ride is deleted. The next weekly run (releasing or not) rebuilds
   field_stats. Counts never fall for any other reason, so every row that falls names a
   header value of the one tombstoned ride.

Exit code 1 when a value is pinned on a ride (the finding stands), 0 when not."""

from __future__ import annotations

import json
import random
import sys
import tempfile
from pathlib import Path

from _common import H, R, bundle_and_config, ride, upload

from replay import Replay


def field_rows(tree):
    if "field_stats.json" not in tree:  # not published since decision 29
        return {}
    doc = json.loads(tree["field_stats.json"])
    return {(r[0], r[1]): r[2] for r in doc["rows"]}


def main():
    g, cfg = bundle_and_config()
    rng = random.Random(2401)
    pairs = rng.sample(R.station_pairs(g, 6000, 15000), 5)
    plan, pixel, truth = [], [], {}
    for w in range(4):
        for i, pair in enumerate(pairs):
            # 5 rides per pair and week, so every ride goes out with its week
            batch = [ride(rng, g, w, pair, maker="Google", model="Pixel 9", os="15")]
            batch += [ride(rng, g, w, pair, platform="ios", maker="Apple", model="iPhone16,2", os="18")]
            if i == 0:
                batch += [ride(rng, g, w, pair, platform="ios", maker="Apple", model="iPhone16,2", os="18")]
            while len(batch) < 5:
                batch.append(ride(rng, g, w, pair))
            pixel.append(batch[0])
            plan += [upload(w, r) for r in batch]
    # week 4: 19 Android rides and ONE iPhone ride
    lone = ride(rng, g, 4, pairs[0], platform="ios", maker="Apple", model="iPhone16,2", os="18")
    plan.append(upload(4, lone))
    for i in range(19):
        plan.append(upload(4, ride(rng, g, 4, pairs[i % 4 if i >= 4 else 0])))
    # week 6: one released Pixel ride is deleted (nothing else happens that week)
    victim = pixel[3]
    plan.append({"kind": "delete", "week": 6, "ride": victim})
    for p in plan:
        if p["kind"] == "upload":
            h = p["ride"]["header"]
            truth[p["ride"]["ride_id"]] = (h["device_maker"], h["device_model"], h["platform"] + " " + h["os_version"])

    with tempfile.TemporaryDirectory() as tmp:
        rp = Replay(cfg, H.timed(random.Random(1), plan, 6), Path(tmp), publication=load_publication())
        try:
            rp.run()
        finally:
            rp.close()
        snaps = rp.weekly_snapshots

    pinned = 0
    prev = None
    for n, tree in enumerate(snaps):
        if prev is not None:
            ids = lambda t: {r["ride_id"]: r for r in json.loads(t["rides/index.json"])["rides"]}  # noqa: E731
            new = {k: v for k, v in ids(tree).items() if k not in ids(prev)}
            tomb = set(json.loads(tree["tombstones.json"])["ride_ids"]) - set(json.loads(prev["tombstones.json"])["ride_ids"])
            a, b = field_rows(prev), field_rows(tree)
            up = {k: (a.get(k, 0), b.get(k, 0)) for k in set(a) | set(b) if b.get(k, 0) > a.get(k, 0)}
            down = {k: (a.get(k, 0), b.get(k, 0)) for k in set(a) | set(b) if b.get(k, 0) < a.get(k, 0)}
            ios_new = [k for k, v in new.items() if v["platform"] == "ios"]
            print(f"release {n}: +{len(new)} rides ({len(ios_new)} ios), {len(tomb)} new tombstones, "
                  f"{len(up)} rows up, {len(down)} rows down")
            if len(ios_new) == 1:
                for (field, value), (x, y) in sorted(up.items()):
                    if field in ("device_model", "os_version") and ("iPhone" in value or value.startswith("ios ")):
                        print(f"  A. PINNED by an increase: ride {ios_new[0]} has {field} = {value!r} ({x} -> {y}); "
                              f"truth {truth[ios_new[0]]}")
                        pinned += 1
            if len(tomb) == 1:
                rid = next(iter(tomb))
                for (field, value), (x, y) in sorted(down.items()):
                    if value != "other":
                        print(f"  B. PINNED by a decrease: deleted ride {rid} had {field} = {value!r} ({x} -> {y}); "
                              f"truth {truth[rid]}")
                        pinned += 1
        prev = tree
    print("values pinned on a ride ID:", pinned)
    return 1 if pinned else 0


def load_publication():
    from _common import load_config
    return load_config()["publication"]


if __name__ == "__main__":
    sys.exit(main())
