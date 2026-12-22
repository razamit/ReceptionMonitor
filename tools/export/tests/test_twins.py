"""Decision 29, for every public file: two histories that differ only in values which are
not public beside a ride give the same bytes after every weekly run. So neither a file nor
a change between two weekly copies can tell those values apart.

Changed in the twin: phone maker, model, OS and app version, budget, SIM, roaming, second
SIM, operator inside its network group, cell IDs, the start hour inside its part of the
day, the start day inside its ISO week, and the time of the upload inside its week.
Not covered, because it does show: the filter version (a withdrawn version takes its rides
out together) and the ISO week of the upload (rides go out by week). See
docs/reviews/W24-tests/attack_other_files_diff.py."""

import copy
import random

from ingest_gen import histories as H
from ingest_ref import checks as C
from ingest_ref import clock
from replay import Replay

WEEKS = 6


def twin_of(rng, plan):
    out = copy.deepcopy(plan)
    plmns = C.operators()[0]
    for ride in [p["ride"] for p in out if p["kind"] == "upload"]:
        h = ride["header"]
        android = h["platform"] == "android"
        group = C.network_group(h["operator_mccmnc"])
        h.update(device_maker=f"Maker{rng.randint(0, 9)}", device_model=f"Model {rng.randint(0, 99)}",
                 os_version=str(rng.randint(11, 40)), app_version=f"2.{rng.randint(0, 9)}.0",
                 budget_profile=rng.choice(["light", "detailed"]),
                 operator_mccmnc=rng.choice(sorted(m for m in plmns if C.network_group(m) == group)))
        if android:
            h.update(sim_mccmnc=rng.choice(sorted(plmns)), roaming=rng.random() < 0.5, multi_sim=rng.random() < 0.5)
        for s in ride["samples"]:
            if s.get("cell_id") is not None:
                s["cell_id"] ^= 1
        start, _ = clock.parse_started_hour(h["started_hour"])
        local = clock.to_local(start)
        # any hour of the same part of the day and any earlier day of the same ISO week
        same = [e for e in range(start - 6 * 86400, start + 1, 3600)
                if clock.week_label(clock.to_local(e).date()) == clock.week_label(local.date())
                and clock.day_part(clock.to_local(e).hour) == clock.day_part(local.hour)]
        h["started_hour"] = clock.started_hour_text(rng.choice(same))
    return out


def test_private_values_change_no_public_byte(database, g, cfg, tmp_path):
    plan = H.plan_history(random.Random(2900), g, weeks=WEEKS)
    other = twin_of(random.Random(1), plan)
    snaps = []
    for name, p, seed in (("a", plan, 1), ("b", other, 2)):
        rp = Replay(cfg, H.timed(random.Random(seed), p, WEEKS), tmp_path / name)
        try:
            rp.run()
        finally:
            rp.close()
        snaps.append(rp.weekly_snapshots)
    headers = [[p["ride"]["header"]["device_model"] for p in x if p["kind"] == "upload"] for x in (plan, other)]
    assert headers[0] != headers[1]
    assert sum(k.startswith("rides/") for k in snaps[0][-1]) > 10
    for a, b in zip(*snaps, strict=True):
        assert a.keys() == b.keys()
        assert [k for k in a if a[k] != b[k]] == []
