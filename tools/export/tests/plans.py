"""Publication histories that are sure to withhold rides. ingest_gen.histories changes the
filter allowlist at random and gives few rides filter version 2, so most of its histories
never withhold a released ride. Here half the rides carry version 2, and version 2 is
allowed, withdrawn and allowed again. Two rides are deleted while they are withheld: they
are picked by running the model alone first."""

from __future__ import annotations

import random

from checks import withheld
from ingest_gen import histories as H
from ingest_ref import clock

WITHDRAW, RETURN = 4, 6  # weeks; both on the Wednesday
WEEKS = 7


def withholding_history(rng, g, cfg):
    """(plan, ride IDs deleted while withheld)."""
    while True:
        plan = [p for p in H.plan_history(rng, g, weeks=WEEKS) if p["kind"] != "allow"]
        for p in plan:
            if p["kind"] == "upload":
                p["ride"]["header"]["filter_version"] = rng.choice([1, 2])
        plan += [{"kind": "allow", "week": 0, "value": [1, 2]},
                 {"kind": "allow", "week": WITHDRAW, "value": [1]},
                 {"kind": "allow", "week": RETURN, "value": [1, 2]}]
        # The Monday run of the week after WITHDRAW withholds; the deletes come that Wednesday.
        monday = clock.week_monday(H.START).toordinal() + 7 * (WITHDRAW + 1)
        seen = {}

        def on_weekly(m):
            if clock.local_date(m.now).toordinal() == monday:
                seen["ids"] = withheld(m)

        H.run_history(cfg, H.timed(random.Random(0), plan, WEEKS), on_weekly)
        gone = {p["ride"]["ride_id"] for p in plan if p["kind"] == "delete"}
        free = sorted(seen["ids"] - gone)
        if len(free) < 4:
            continue
        chosen = set(rng.sample(free, 2))
        plan += [{"kind": "delete", "week": WITHDRAW + 1, "ride": p["ride"]} for p in plan
                 if p["kind"] == "upload" and p["ride"]["ride_id"] in chosen]
        return plan, chosen
