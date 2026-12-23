"""Shared setup of the W24 review scripts (docs/reviews/W24-review.md).

They need the local Supabase stack and empty its ride tables. Run from anywhere:
  RM_REPO=/path/to/checkout tools/ingest_ref/.venv/bin/python docs/reviews/W24-tests/<script>.py
RM_REPO defaults to the checkout this file lives in."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(os.environ.get("RM_REPO") or Path(__file__).resolve().parents[3])
for p in (REPO / "tools" / "export" / "tests", REPO / "tools" / "export", REPO / "tools" / "ingest_ref",
          REPO / "supabase" / "harness"):
    sys.path.insert(0, str(p))

from ingest_gen import histories as H  # noqa: E402
from ingest_gen import rides as R  # noqa: E402
from ingest_ref import checks as C  # noqa: E402
from ingest_ref.config import load_config, with_values  # noqa: E402
from ingest_ref.paths import latest_geom_version  # noqa: E402

DAY = 86400


def bundle_and_config():
    g = C.bundle(latest_geom_version())
    cfg = with_values(load_config(), accepted_geom_versions=[g.geom_version])
    return g, cfg


def week_start(w: int) -> int:
    d = H.START
    return H.clock.from_local(d.year, d.month, d.day) + 7 * DAY * w


def ride(rng, g, week, pair, *, platform="android", maker="samsung", model="SM-S921B", os="14",
         app="1.0.0", mccmnc="42501", budget="light", start_epoch=None):
    """A small valid ride on one station pair with a fixed header."""
    r = R.make_ride(rng, g, start_epoch=start_epoch or week_start(week) - rng.randint(2, 70) * 3600,
                    lean=True, step_s=30, pairs=[pair], platform=platform, mccmnc=mccmnc)
    r["header"].update(device_maker=maker, device_model=model, os_version=os, app_version=app,
                       budget_profile=budget)
    if platform == "android":
        r["header"].update(multi_sim=False, roaming=False)
    return r


def upload(week, r):
    return {"kind": "upload", "week": week, "ride": r, "sizes": [len(r["samples"])]}
