"""Seed the local database with generated rides and run the real jobs, to get a local
export with the production thresholds (W24 S3: the website is built on it).

  ../ingest_ref/.venv/bin/python tests/seed_export.py --out /tmp/rm-export [--rides 60]

It empties every ride table of the LOCAL database first. The rides are generated, so the
numbers mean nothing; the pipeline is the real one: the ingest RPCs, export nightly every
night, export weekly every Monday, over six weeks. Two released rides are deleted before
the last weekly run. Output: <out>/public (the files the site reads) and <out>/private."""

from __future__ import annotations

import argparse
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent, HERE.parents[2] / "tools" / "ingest_ref", HERE.parents[2] / "supabase" / "harness"):
    sys.path.insert(0, str(p))

import checks  # noqa: E402
from ingest_gen import histories as H  # noqa: E402
from ingest_gen import rides as R  # noqa: E402
from ingest_ref import checks as C  # noqa: E402
from ingest_ref.config import load_config, with_values  # noqa: E402
from ingest_ref.paths import latest_geom_version  # noqa: E402
from replay import Replay  # noqa: E402

WEEKS = 4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--rides", type=int, default=60, help="rides a week")
    a = ap.parse_args()
    out = Path(a.out)
    shutil.rmtree(out, ignore_errors=True)
    g = C.bundle(latest_geom_version())
    cfg = with_values(load_config(), accepted_geom_versions=[g.geom_version])
    rng = random.Random(24)
    pairs = rng.sample(R.station_pairs(g, 25000, 90000), 6)
    plan = []
    for w in range(WEEKS):
        monday = H.clock.from_local(H.START.year, H.START.month, H.START.day) + 7 * 86400 * w
        for _ in range(a.rides):
            r = R.make_ride(rng, g, start_epoch=monday - rng.randint(2, 70) * 3600, step_s=15, pairs=pairs)
            plan.append({"kind": "upload", "week": w, "ride": r, "sizes": R.split_counts(rng, len(r["samples"]), max_chunks=2)})
    first_week = [p["ride"] for p in plan if p["week"] == 0]
    plan += [{"kind": "delete", "week": WEEKS, "ride": r} for r in rng.sample(first_week, 2)]
    rp = Replay(cfg, H.timed(random.Random(1), plan, WEEKS), out, publication=load_config()["publication"])
    try:
        rp.run(on_weekly=checks.after_weekly)
        index = rp.public_json("index.json")
        rides = rp.public_json("rides/index.json")["rides"]
        print("periods", len(index["periods"]), "rides", len(rides), "tombstones",
              len(rp.public_json("tombstones.json")["ride_ids"]), "routes",
              sorted({r["route_id"] for r in rides if r["route_id"]}), "without a route",
              sum(r["route_id"] is None for r in rides), "field rows", len(rp.public_json("field_stats.json")["rows"]),
              "MB", round(sum(len(v) for v in rp.tree().values()) / 1e6, 1))
    finally:
        rp.close()


if __name__ == "__main__":
    main()
