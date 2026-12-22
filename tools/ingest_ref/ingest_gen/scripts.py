"""Seeded client queue scripts (plan section 5, tests: "Client queue"): lost responses,
429, 503, other 5xx, 404, 409, 422, 426, app kills between any two steps, clock jumps,
user deletes and deletes through the privacy page form. Every script ends with a settle
phase without new faults, then server housekeeping."""

from __future__ import annotations

from ingest_ref import clock
from ingest_ref.scripts import run_script

from . import rides as R

FAULTS = ["network", "lost", "kill_before_send", "kill_after_send", "status"]
CODES = [429, 503, 500, 502, 404, 409, 422, 426, 413]
# Codes the server can send to a delete call (W30 review blocker 3): no 404, 409, 410 or
# 426 (a delete is never version gated). 403, 413 and 422 end in delete_failed.
DELETE_CODES = [429, 503, 500, 502, 429, 503, 413, 422, 403]
DELETE_RETRY_FAULTS = ["network", "lost", "status", "status"]
OUTAGE_STEP_S = 86400 + 600  # clear of the 60 s timing margin around the daily retry
TAGS = ("lost", "kill_before_send", "kill_after_send", "status_429", "status_503",
        "status_500", "status_404", "status_409", "status_422", "status_426",
        "user_delete", "form_delete", "clock_jump", "long_outage", "restart_after_404",
        "expired", "delete_retry", "delete_failed")


def _ride(rng, g, now, too_short=False):
    r = R.make_ride(rng, g, start_epoch=now - rng.randint(1, 5) * 3600, lean=True,
                    step_s=rng.choice([20, 30]), min_m=6000, max_m=14000)
    sizes = R.split_counts(rng, len(r["samples"]), max_chunks=4)
    return {"chunks": R.chunks_of(r, sizes), "finish": R.finish_of(r, len(sizes)),
            "delete": R.delete_of(r), "too_short": too_short}


def _fault(rng, rides, long_outage=False):
    ride = rng.randrange(len(rides))
    call = rng.choice(["chunk", "chunk", "chunk", "finish", "delete"])
    seq = rng.randrange(len(rides[ride]["chunks"])) if call == "chunk" else None
    f = {"ride": ride, "call": call, "seq": seq,
         "fault": rng.choice(FAULTS + ["status"] * 4)}
    first = rng.randint(1, 2)
    f["attempts"] = [first, first + (rng.randint(0, 2) if rng.random() < 0.3 else 0)]
    if long_outage:
        f.update(fault="status", status=rng.choice([429, 503, 500]), attempts=[1, 60],
                 call="chunk", seq=0, retry_after_s=rng.choice([60, 3600, 86400]))
    elif f["fault"] == "status":
        f["status"] = rng.choice(DELETE_CODES if call == "delete" else CODES)
        if f["status"] in (429, 503):
            f["retry_after_s"] = rng.choice([30, 120, 900, 7200])
    return f


def _delete_retry_fault(rng, ride):
    """A fault the delete call must survive by retrying (finding 8)."""
    first = rng.randint(1, 2)
    f = {"ride": ride, "call": "delete", "seq": None, "fault": rng.choice(DELETE_RETRY_FAULTS),
         "attempts": [first, first + rng.randint(0, 2)]}
    if f["fault"] == "status":
        f["status"] = rng.choice([429, 503, 500])
        if f["status"] in (429, 503):
            f["retry_after_s"] = rng.choice([30, 120, 900])
    return f


def make_script(rng, g):
    start = clock.from_local(2027, 1, 5, 9) + rng.randint(0, 30) * 3600
    n = rng.randint(1, 4)
    rides = [_ride(rng, g, start, too_short=rng.random() < 0.1) for _ in range(n)]
    long_outage = rng.random() < 0.15
    faults = [_fault(rng, rides) for _ in range(rng.randint(1, 6))]
    if long_outage:
        faults.insert(0, _fault(rng, rides, long_outage=True))
    steps = [{"op": "enqueue", "ride": i} for i in range(n)]
    for _ in range(rng.randint(6, 25)):
        a = rng.choice(["run"] * 6 + ["advance"] * 5 + ["user_delete", "form_delete",
                       "server_housekeeping", "app_update", "clock_jump", "big_advance"])
        if a == "advance":
            steps.append({"op": "advance", "s": rng.choice([30, 90, 400, 2000, 8000])})
        elif a == "big_advance":
            steps.append({"op": "advance", "s": rng.randint(20, 40) * 3600})
        elif a in ("user_delete", "form_delete"):
            if rng.random() < 0.4:
                steps.append({"op": a, "ride": rng.randrange(n)})
        elif a == "clock_jump":
            steps.append({"op": "clock_jump", "s": rng.choice([-86400, -3600, 3600, 7 * 86400])})
        else:
            steps.append({"op": a})
    for st in steps:
        if st["op"] == "user_delete":
            x = rng.random()
            if x < 0.55:
                faults.append(_delete_retry_fault(rng, st["ride"]))
            elif x < 0.9:
                faults.append({"ride": st["ride"], "call": "delete", "seq": None, "fault": "status",
                               "status": rng.choice([413, 422, 403]), "attempts": [1, 1]})
    if long_outage:
        for _ in range(rng.choice([10, 40])):
            steps += [{"op": "advance", "s": OUTAGE_STEP_S}, {"op": "run"}]
    # settle: retries come due, the app is updated, the server cleans up
    for s in (400, 2000, 8000, 90000, 90000):
        steps += [{"op": "advance", "s": s}, {"op": "run"}]
    steps += [{"op": "app_update"}, {"op": "run"}, {"op": "advance", "s": 25 * 3600},
              {"op": "server_housekeeping"}, {"op": "run"}]
    return {"start": start, "rides": rides, "faults": faults, "steps": steps}


def tags_of(script, expected):
    tags = {e["fault"] for e in expected["exchanges"] if e["fault"]}
    tags |= {s["op"] for s in script["steps"] if s["op"] in ("user_delete", "form_delete", "clock_jump")}
    if any(f["attempts"][1] >= 60 for f in script["faults"]):
        tags.add("long_outage")
    if any(r["reason"] == "expired" for r in expected["rides"]):
        tags.add("expired")
    if any(r["status"] == "delete_failed" for r in expected["rides"]):
        tags.add("delete_failed")
    deletes = {}
    for e in expected["exchanges"]:
        if e["call"] == "delete":
            deletes[e["ride"]] = deletes.get(e["ride"], 0) + 1
    if any(n > 1 for n in deletes.values()):
        tags.add("delete_retry")
    seen = {}
    for e in expected["exchanges"]:
        if e["call"] == "chunk" and e["seq"] == 0 and seen.get(e["ride"]) == 404:
            tags.add("restart_after_404")
        if e["http"] is not None:
            seen[e["ride"]] = e["http"]
    return sorted(tags)


def make_set(rng, g, cfg, count, min_hits=1):
    """count scripts, more (up to 3 x count) until every tag is reached min_hits times."""
    out, redrawn = [], 0

    def covered():
        return all(sum(t in s["tags"] for s in out) >= min_hits for t in TAGS)

    while len(out) < count or (len(out) < 3 * count and not covered()):
        script = make_script(rng, g)
        expected = run_script(cfg, script)
        if expected["near_boundaries"]:
            redrawn += 1
            continue
        del expected["near_boundaries"]
        out.append({"script": script, "expected": expected, "tags": tags_of(script, expected)})
    hits = {t: sum(t in s["tags"] for s in out) for t in TAGS}
    missing = [t for t, k in hits.items() if k < min_hits]
    if missing:
        raise AssertionError(f"script coverage too low: {missing} ({hits})")
    return out, hits, redrawn
