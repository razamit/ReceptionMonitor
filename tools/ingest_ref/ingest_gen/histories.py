"""Seeded publication histories (plan section 5, tests: "Publication"): uploads, deletes,
nightly and weekly runs, filter allowlist changes, over several weeks. Uploads of one
ISO week can be re-timed inside that week (shuffle) without changing any public output.
Each history carries a scaled down publication config so releases happen with few rides."""

from __future__ import annotations

import datetime as dt

from ingest_ref import clock
from ingest_ref.config import with_values
from ingest_ref.model import Model

from . import rides as R
from .sequences import Recorder

# A Monday. The weeks of 29 March and 26 April 2027 span a month end, so the month of a
# batch (its Thursday's month) differs from the month of receipt for some uploads (W30
# review finding 5).
START = dt.date(2027, 3, 22)


def scaled_config(cfg):
    return with_values(cfg, accepted_filter_versions=[1, 2], publish_filter_versions=[1],
                       publication={"min_batch_rides": 6, "small_pair_rides": 3,
                                    "field_value_min_rides": 4, "field_value_min_pairs": 2,
                                    "field_value_min_batches": 2, "count_round_to": 2})


def plan_history(rng, g, weeks=8):
    """The rides and actions of a history, before times inside each week are fixed."""
    pairs = rng.sample(R.station_pairs(g, 6000, 15000), 5)
    plan = []
    for w in range(weeks):
        monday = START + dt.timedelta(days=7 * w)
        week_start = clock.from_local(monday.year, monday.month, monday.day)
        for _ in range(rng.randint(2, 12)):
            r = R.make_ride(rng, g, start_epoch=week_start - rng.randint(2, 70) * 3600, lean=True,
                            step_s=30, pairs=[rng.choice(pairs)],
                            mccmnc=rng.choice(["42501", "42502", "42503"]))
            if rng.random() < 0.1:
                r["header"]["filter_version"] = 2
            plan.append({"kind": "upload", "week": w, "ride": r,
                         "sizes": R.split_counts(rng, len(r["samples"]), max_chunks=3)})
        earlier = [p for p in plan if p["kind"] == "upload" and p["week"] < w]
        for p in rng.sample(earlier, min(len(earlier), rng.randint(0, 2))):
            plan.append({"kind": "delete", "week": w, "ride": p["ride"]})
        if rng.random() < 0.15:
            plan.append({"kind": "allow", "week": w, "value": rng.choice([[1], [1, 2]])})
    return plan


def timed(rng, plan, weeks):
    """(time, order, item) for every action plus nightly (02:00) and weekly (Monday 04:00)
    runs. Uploads get a random time in their week; deletes and allowlist changes happen on
    the Wednesday at noon."""
    out = []
    for i, p in enumerate(plan):
        monday = START + dt.timedelta(days=7 * p["week"])
        base = clock.from_local(monday.year, monday.month, monday.day)
        if p["kind"] == "upload":
            t = base + rng.randint(5 * 3600, 7 * clock.DAY_S - 3600)
        else:
            t = base + 2 * clock.DAY_S + 12 * 3600
        out.append((t, 1, i, p))
    for d in range(7 * weeks + 15):
        day = START + dt.timedelta(days=d)
        out.append((clock.from_local(day.year, day.month, day.day, 2), 0, -1, {"kind": "nightly"}))
        if day.isoweekday() == 1:
            out.append((clock.from_local(day.year, day.month, day.day, 4), 0, -1, {"kind": "weekly"}))
    return sorted(out, key=lambda x: (x[0], x[1], x[2]))


def run_history(cfg, timeline, on_weekly=None, publication=None):
    c = scaled_config(cfg)
    if publication:  # tests change single publication values
        c = with_values(c, publication=publication)
    start = timeline[0][0] - 60
    m = Model(c, start)
    rec = Recorder(m)
    weekly, nightly = [], []
    for t, _, _, p in timeline:
        if t > m.now:
            rec.apply({"op": "advance", "s": t - m.now})
        k = p["kind"]
        if k == "upload":
            r = p["ride"]
            for body in R.chunks_of(r, p["sizes"]):
                rec.apply({"op": "chunk", "body": body})
            rec.apply({"op": "finish", "body": R.finish_of(r, len(p["sizes"]))})
        elif k == "delete":
            rec.apply({"op": "delete", "body": R.delete_of(p["ride"])})
        elif k == "allow":
            rec.apply({"op": "set_config", "key": "publish_filter_versions", "value": p["value"]})
        elif k == "nightly":
            before = set(m.publication.public["ride_files"])
            rec.apply({"op": "nightly"})
            removed = sorted(before - set(m.publication.public["ride_files"]))
            if removed:  # the nightly job's one public act (finding 6)
                nightly.append({"at": m.now, "removed": removed})
        elif k == "weekly":
            rec.apply({"op": "weekly"})
            pub = m.publication.public
            if on_weekly:
                on_weekly(m)
            weekly.append({"at": m.now, "released": rec.events[-1]["expect"]["released"],
                           "rides": sorted(pub["rides"]), "tombstones": list(pub["tombstones"])})
    return {"start": start, "config": c, "events": rec.events, "weekly": weekly,
            "nightly": nightly, "final": m.snapshot("publication")}, m


def make_history(rng, g, cfg, weeks=8):
    plan = plan_history(rng, g, weeks)
    seed = rng.getrandbits(32)
    hist, m = run_history(cfg, timed(__import__("random").Random(seed), plan, weeks))
    hist["shuffle_seed"] = seed
    return hist, plan, m
