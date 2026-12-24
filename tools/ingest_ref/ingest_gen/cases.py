"""Validation cases (W06 S1) and concurrency groups (W06 S3)."""

from __future__ import annotations

from ingest_ref.concurrency import serial_orders
from ingest_ref.model import Model

from . import rides as R
from .mutations import MUTATIONS, mutate
from .sequences import BASE, Recorder, _over_limit, _variant

OUTCOMES = ("accept", "soft", "hard", "upgrade")


def make_validation_case(rng, g, cfg, name=None):
    pairs = R.pairs_past_a_station(g, 6000, 11000) if name == "edge_way" else None
    base = R.make_ride(rng, g, start_epoch=BASE - rng.randint(2, 30) * 3600, min_m=6000,
                       max_m=11000, lean=rng.random() < 0.5, pairs=pairs)
    name, ride, sizes = mutate(rng, base, g, BASE, name)
    m = Model(cfg, BASE)
    rec = Recorder(m)
    for body in R.chunks_of(ride, sizes):
        if rec.apply({"op": "chunk", "body": body})["http"] != 200:
            break
    else:
        rec.apply({"op": "finish", "body": R.finish_of(ride, len(sizes))})
    last = rec.events[-1]["expect"]["body"]
    outcome = {"accepted": "accept", "quarantined": "soft", "invalid": "hard",
               "upgrade_required": "upgrade"}[last["status"]]
    rid = ride["ride_id"]
    return {"start": BASE, "mutation": name, "outcome": outcome, "check": last.get("check"),
            "quarantine": m.server.rides[rid]["quarantine"] if rid in m.server.rides else [],
            "events": rec.events, "final": m.snapshot("rpc")}


def make_validation_set(rng, g, cfg, count):
    names = ["none"] + sorted(MUTATIONS)
    cases = [make_validation_case(rng, g, cfg, names[k % len(names)]) for k in range(count)]
    hits = {}
    for c in cases:
        key = c["outcome"] + (f":{c['check']}" if c["check"] else "")
        hits[key] = hits.get(key, 0) + 1
    for need in ("accept", "soft", "upgrade", "hard:schema", "hard:limits", "hard:C1",
                 "hard:C2", "hard:C3"):
        if not hits.get(need):
            raise AssertionError(f"validation coverage: {need} missing ({hits})")
    return cases, hits


def make_concurrency_group(rng, g, cfg):
    """A prefix that leaves one ride in some state, then 2 or 3 calls on it at once."""
    r = R.make_ride(rng, g, start_epoch=BASE - 3 * 3600, lean=True, step_s=20, min_m=6000,
                    max_m=10000, mccmnc=rng.choice(["42502", "42599"]))
    sizes = R.split_counts(rng, len(r["samples"]), max_chunks=4)
    bodies = R.chunks_of(r, sizes)
    fin, dele = R.finish_of(r, len(sizes)), R.delete_of(r)
    stored = rng.randint(0, len(bodies))
    prefix = [{"op": "chunk", "body": b} for b in bodies[:stored]]
    if stored == len(bodies) and rng.random() < 0.5:
        prefix.append({"op": "finish", "body": fin})
    pool = [{"op": "chunk", "body": b} for b in bodies] + [
        {"op": "chunk", "body": _variant(rng, rng.choice(bodies))},
        {"op": "chunk", "body": _over_limit(rng.choice(bodies))},
        {"op": "finish", "body": fin}, {"op": "finish", "body": fin},
        {"op": "delete", "body": dele}]
    calls = rng.sample(pool, rng.choice([2, 2, 3]))
    m = Model(cfg, BASE)
    for e in prefix:
        m.apply(e)
    outcomes = serial_orders(cfg, BASE, prefix, calls)
    distinct = {repr((o[1], o[2])) for o in outcomes}
    return {"start": BASE, "prefix": prefix, "calls": calls,
            "outcomes": [{"order": o, "responses": rs, "final": f} for o, rs, f in outcomes],
            "distinct_outcomes": len(distinct)}
