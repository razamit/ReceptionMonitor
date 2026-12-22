"""Seeded random call sequences against the core model (plan section 5, tests: "Call
sequences"): chunk, finish, delete, duplicate, conflicting content, wrong secret, bad
version, over-limit and housekeeping calls with clock steps, over several rides at once.
Each event carries the model's answer; the sequence ends with the model's state."""

from __future__ import annotations

import copy
import json

from ingest_ref import clock
from ingest_ref.model import Model

from . import rides as R

TAGS = ("chunk_after_finish", "finish_missing_chunk", "delete_during_upload",
        "reupload_deleted", "late_hard_reject", "delete_quarantined")
BASE = clock.from_local(2027, 1, 5, 9)
MARGIN_S = 120


class Recorder:
    """Applies events to a model, keeps their answers, and writes repeated bodies as
    {"body_of": index of the first event that sent the same body}."""

    def __init__(self, model):
        self.m = model
        self.events = []
        self.seen = {}

    def apply(self, event):
        out = self.m.apply(event)
        enc = dict(event)
        if "body" in event:
            key = json.dumps(event["body"], sort_keys=True)
            if key in self.seen:
                enc.pop("body")
                enc["body_of"] = self.seen[key]
            else:
                self.seen[key] = len(self.events)
        enc["expect"] = out
        if self.m.server.gate and event["op"] in ("chunk", "finish", "delete"):
            enc["by"] = self.m.server.by
        self.events.append(enc)
        return out


def resolve(events):
    """Replace body_of references by the bodies (for harnesses)."""
    out = []
    for e in events:
        e = dict(e)
        if "body_of" in e:
            e["body"] = out[e.pop("body_of")]["body"]
        out.append(e)
    return out


def _new_rides(rng, g, n, now):
    rides = []
    for _ in range(n):
        kw = {}
        if rng.random() < 0.35:
            kw["mccmnc"] = "42599"  # passes hard checks, quarantined by C5
        r = R.make_ride(rng, g, start_epoch=now - rng.randint(2, 40) * 3600, lean=True,
                        step_s=rng.choice([10, 15, 20]), min_m=6000, max_m=15000, **kw)
        r["sizes"] = R.split_counts(rng, len(r["samples"]))
        r["bodies"] = R.chunks_of(r, r["sizes"])
        r["next"] = 0
        rides.append(r)
    return rides


def _variant(rng, body):
    b = copy.deepcopy(body)
    s = rng.choice(b["samples"])
    s["rat"] = "2G" if s["rat"] != "2G" else "3G"
    return b


def _off_track(rng, body):
    b = copy.deepcopy(body)
    s = rng.choice(b["samples"])
    s["lat"] = round(s["lat"] + rng.choice([-1, 1]) * rng.uniform(0.001, 0.01), 5)
    return b


def _over_limit(body):
    b = copy.deepcopy(body)
    extra = dict(b["samples"][-1], t_offset_s=b["samples"][-1]["t_offset_s"] + 1)
    b["samples"].append(extra)
    return b


def _safe_advance(m, s):
    """Keep every open ride and stub at least MARGIN_S away from its expiry."""
    srv = m.server
    marks = [r["open_until"] for r in srv.rides.values() if r["open_until"]]
    marks += [st["expires_at"] for st in srv.stubs.values()]
    while any(abs(srv.now + s - t) < MARGIN_S for t in marks):
        s += MARGIN_S
    return s


def tags_of(m, event, out):
    srv, op = m.server, event["op"]
    body = event.get("body") if isinstance(event.get("body"), dict) else {}
    rid = body.get("ride_id")
    before = event.get("_before")
    tags = set()
    if op == "chunk" and before and before[0] in ("processed", "quarantined", "published"):
        tags.add("chunk_after_finish")
    if op == "finish" and out["body"].get("conflict") == "missing_chunk":
        tags.add("finish_missing_chunk")
    if op == "delete" and before and out["body"]["status"] == "deleted" and rid not in srv.rides:
        if before[0] == "open" and before[1] > 0:
            tags.add("delete_during_upload")
        if before[0] == "quarantined":
            tags.add("delete_quarantined")
    if op == "chunk" and out["http"] == 410:
        tags.add("reupload_deleted")
    if op == "chunk" and out["http"] == 422 and before and before[1] > 0:
        tags.add("late_hard_reject")
    return tags


def make_sequence(rng, g, cfg, steps=None):
    now0 = BASE + rng.randint(0, 20) * clock.DAY_S + rng.randint(0, 12) * 3600
    m = Model(cfg, now0)
    rec = Recorder(m)
    rides = _new_rides(rng, g, rng.randint(2, 5), now0)
    tags = set()
    actions = ["next"] * 10 + ["finish"] * 3 + ["dup", "dup", "conflict", "skip", "finish_bad",
               "delete", "wrong_secret", "bad_version", "late_invalid", "over_limit",
               "reupload", "housekeeping", "advance", "advance", "big_advance"]
    for _ in range(steps or rng.randint(15, 60)):
        r = rng.choice(rides)
        a = rng.choice(actions)
        ev = None
        if a == "next":
            if r["next"] >= len(r["bodies"]):
                a = "finish"
            else:
                ev = {"op": "chunk", "body": r["bodies"][r["next"]]}
                r["next"] += 1
        if a == "skip":
            ev = {"op": "chunk", "body": rng.choice(r["bodies"])}
        elif a == "dup" and r["next"]:
            ev = {"op": "chunk", "body": r["bodies"][rng.randrange(r["next"])]}
        elif a == "conflict":
            ev = {"op": "chunk", "body": _variant(rng, rng.choice(r["bodies"]))}
        elif a == "finish":
            ev = {"op": "finish", "body": R.finish_of(r, len(r["sizes"]))}
        elif a == "finish_bad":
            body = R.finish_of(r, len(r["sizes"]))
            if rng.random() < 0.5 and len(r["sizes"]) < 8:
                body["chunk_count"] += 1
            else:
                body["sample_count"] = max(1, body["sample_count"] - 1)
            ev = {"op": "finish", "body": body}
        elif a == "delete":
            ev = {"op": "delete", "body": R.delete_of(r)}
        elif a == "wrong_secret":
            op = rng.choice(["chunk", "finish", "delete"])
            body = {"chunk": rng.choice(r["bodies"]), "finish": R.finish_of(r, len(r["sizes"])),
                    "delete": R.delete_of(r)}[op]
            ev = {"op": op, "body": dict(body, ride_secret=R.new_secret(rng))}
        elif a == "bad_version":
            b = copy.deepcopy(r["bodies"][0])
            field, value = rng.choice([("schema_version", 2), ("filter_version", 9),
                                       ("geom_version", "2025-01-01.1")])
            b["ride"][field] = value
            ev = {"op": "chunk", "body": b}
        elif a == "late_invalid":
            ev = {"op": "chunk", "body": _off_track(rng, rng.choice(r["bodies"][1:] or r["bodies"]))}
        elif a == "over_limit":
            ev = {"op": "chunk", "body": _over_limit(rng.choice(r["bodies"]))}
        elif a == "reupload":
            ev = {"op": "chunk", "body": r["bodies"][0]}
            r["next"] = 1
        elif a == "housekeeping":
            ev = {"op": "housekeeping"}
        elif a == "advance":
            ev = {"op": "advance", "s": _safe_advance(m, rng.randint(1, 900))}
        elif a == "big_advance":
            ev = {"op": "advance", "s": _safe_advance(m, rng.randint(20, 30) * 3600)}
        if ev is None:
            continue
        rid = ev.get("body", {}).get("ride_id") if "body" in ev else None
        ride = m.server.rides.get(rid)
        before = (ride["status"], len(ride["chunks"])) if ride else None
        out = rec.apply(ev)
        tags |= tags_of(m, dict(ev, _before=before), out) if out else set()
    return {"start": now0, "events": rec.events, "final": m.snapshot("rpc"),
            "tags": sorted(tags)}


def make_set(rng, g, cfg, count, min_hits=3):
    seqs = [make_sequence(rng, g, cfg) for _ in range(count)]
    hits = {t: sum(t in s["tags"] for s in seqs) for t in TAGS}
    missing = [t for t, n in hits.items() if n < min_hits]
    if missing:
        raise AssertionError(f"sequence coverage too low: {missing} ({hits})")
    return seqs, hits
