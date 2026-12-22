"""Seeded sequences for the ingest function's limits (plan section 5, tests: "Limits"):
addresses, attested and unattested rides, day changes, size measurements. Shares,
pressure mode and breaker steps come from the model. Each sequence carries a scaled
down config (its own app.config rows) so every limit is reached in a short sequence."""

from __future__ import annotations

from ingest_ref import clock
from ingest_ref.config import with_values
from ingest_ref.gate import body_sizes
from ingest_ref.model import Model

from . import rides as R
from .sequences import Recorder, resolve

ADDRS = ["10.0.0.1", "10.0.0.2", "192.0.2.7", "2001:db8:1:2::5", "2001:db8:1:2:ffff::9",
         "2001:db8:1:3::1"]
TAGS = ("hour_limit", "address_rides", "address_rides_pressure", "budget_rides",
        "budget_sample_rows", "budget_archive_bytes", "breaker_attested_only",
        "breaker_closed", "too_large", "attested_in_while_unattested_refused")
VARIANTS = {
    "rides": {"rides": 8, "sample_rows": 100000, "archive_bytes": 20971520},
    "sample_rows": {"rides": 100, "sample_rows": 90, "archive_bytes": 20971520},
    "archive_bytes": {"rides": 100, "sample_rows": 100000, "archive_bytes": 12000},
}


def scaled_config(cfg, variant):
    return with_values(cfg, per_address={"requests_per_hour": 30, "rides_per_day_unattested": 3,
                                         "rides_per_day_attested": 6, "rides_per_day_pressure": 1},
                       daily_budget=dict(VARIANTS[variant], unattested_share=0.4, pressure_at=0.6))


def ctx_for(body, addr, attested):
    j, z = body_sizes(body)
    return {"addr": addr, "attested": attested, "json_bytes": j, "gzip_bytes": z}


def make_limit_sequence(rng, g, cfg, variant=None):
    variant = variant or rng.choice(sorted(VARIANTS))
    c = scaled_config(cfg, variant)
    now0 = clock.from_local(2027, 1, 6, 8) + rng.randint(0, 10) * clock.DAY_S
    m = Model(c, now0, gate=True)
    rec = Recorder(m)
    tags, opened = set(), []
    refused_unattested_today = None
    addrs = rng.sample(ADDRS, rng.randint(2, len(ADDRS)))
    b = c["breaker"]
    levels = [(0, 0), (b["db_attested_only_bytes"], 0), (0, b["storage_attested_only_bytes"]),
              (b["db_closed_bytes"], 0), (b["db_attested_only_bytes"] - 1, b["storage_closed_bytes"] - 1)]
    for _ in range(rng.randint(30, 70)):
        a = rng.choice(["new"] * 10 + ["finish", "dup", "advance", "day", "oversize", "burst",
                                       "housekeeping"] + ["measure"] * (rng.random() < 0.3))
        addr = rng.choice(addrs) if rng.random() < 0.5 else f"203.0.113.{rng.randint(1, 254)}"
        if a == "new":
            attested = rng.random() < 0.35
            r = R.make_ride(rng, g, start_epoch=m.now - 3 * 3600, lean=True, step_s=rng.choice([20, 30]),
                            min_m=6000, max_m=12000, attest=attested,
                            platform="android" if attested or rng.random() < 0.7 else "ios")
            sizes = R.split_counts(rng, len(r["samples"]), max_chunks=3)
            r["bodies"], r["sizes"], r["addr"], r["attested"] = R.chunks_of(r, sizes), sizes, addr, attested
            body = r["bodies"][0]
            m.server.last = None
            out = rec.apply({"op": "chunk", "body": body, "ctx": ctx_for(body, addr, attested)})
            if out["body"]["status"] == "stored":
                opened.append(r)
                if attested and refused_unattested_today == clock.date_str(m.now):
                    tags.add("attested_in_while_unattested_refused")
            elif m.server.last:
                tags.add(m.server.last.replace("_unattested", "").replace("_attested", "")
                         if m.server.last.startswith("budget") else m.server.last)
                if not attested and m.server.last.startswith(("budget", "breaker_attested")):
                    refused_unattested_today = clock.date_str(m.now)
        elif a == "finish" and opened:
            r = opened.pop(rng.randrange(len(opened)))
            for body in r["bodies"][1:]:
                rec.apply({"op": "chunk", "body": body, "ctx": ctx_for(body, r["addr"], r["attested"])})
            fin = R.finish_of(r, len(r["sizes"]))
            rec.apply({"op": "finish", "body": fin, "ctx": ctx_for(fin, r["addr"], r["attested"])})
        elif a == "dup" and opened:
            r = rng.choice(opened)
            rec.apply({"op": "chunk", "body": r["bodies"][0], "ctx": ctx_for(r["bodies"][0], addr, r["attested"])})
        elif a == "measure":
            db, st = rng.choice(levels)
            rec.apply({"op": "measure", "db_bytes": db, "storage_bytes": st})
        elif a == "advance":
            rec.apply({"op": "advance", "s": rng.choice([60, 600, 1800, 3600, 2 * 3600 + 7])})
        elif a == "day":
            rec.apply({"op": "advance", "s": clock.next_local_midnight(m.now) - m.now + rng.randint(300, 6 * 3600)})
        elif a == "oversize":
            kind = rng.choice(["gzip", "json"])
            cap = c["payload"]["max_chunk_gzip_bytes" if kind == "gzip" else "max_chunk_json_bytes"]
            ctx = {"addr": addr, "attested": False, "json_bytes": 0, "gzip_bytes": 0}
            ctx[f"{kind}_bytes"] = cap + 1
            m.server.last = None
            rec.apply({"op": "chunk", "body": None, "oversize": kind, "ctx": ctx})
            if m.server.last:
                tags.add(m.server.last)
        elif a == "burst":
            for _ in range(rng.randint(5, 25)):
                body = R.delete_of({"ride_id": R.new_id(rng), "ride_secret": R.new_secret(rng)})
                m.server.last = None
                rec.apply({"op": "delete", "body": body, "ctx": ctx_for(body, addr, False)})
                if m.server.last:
                    tags.add(m.server.last)
        elif a == "housekeeping":
            rec.apply({"op": "housekeeping"})
        adm = m.server.admission
        if adm.pressure(m.server, "unattested") or adm.pressure(m.server, "attested"):
            tags.add("pressure")
    case = {"start": now0, "variant": variant, "config": c, "events": rec.events,
            "final": m.snapshot("http"), "tags": sorted(tags)}
    case["final_rpc"] = rpc_final(case)
    return case


def rpc_final(case):
    """The state W06 must reach when it runs only the events the function passed on
    (`by` is "rpc") through the RPCs, with the other events as they are. Checks on the
    way that every passed-on call gets the same answer without the function in front."""
    m = Model(case["config"], case["start"])
    for e in resolve(case["events"]):
        if e.get("by") == "function":
            continue
        out = m.apply({k: v for k, v in e.items() if k not in ("expect", "by")})
        assert out == e["expect"], (e, out)
    return m.snapshot("rpc")


def fill_unattested_share(g, cfg, rng):
    """The named test: with the real config, unattested rides from many addresses fill
    their 40 percent share; the next unattested ride waits and an attested ride gets in."""
    now0 = clock.from_local(2027, 1, 6, 8)
    m = Model(cfg, now0, gate=True)
    rec = Recorder(m)
    share = int(cfg["daily_budget"]["rides"] * cfg["daily_budget"]["unattested_share"])
    for k in range(share + 1):
        r = R.make_ride(rng, g, start_epoch=now0 - 3 * 3600, lean=True, step_s=30,
                        min_m=6000, max_m=9000, platform="android")
        body = R.chunks_of(r, [len(r["samples"])])[0]
        rec.apply({"op": "chunk", "body": body, "ctx": ctx_for(body, f"10.1.{k // 200}.{k % 200 + 1}", False)})
    r = R.make_ride(rng, g, start_epoch=now0 - 3 * 3600, lean=True, step_s=30, min_m=6000,
                    max_m=9000, platform="android", attest=True)
    body = R.chunks_of(r, [len(r["samples"])])[0]
    rec.apply({"op": "chunk", "body": body, "ctx": ctx_for(body, "10.9.9.9", True)})
    case = {"start": now0, "variant": "real", "config": cfg, "events": rec.events,
            "final": m.snapshot("http"), "tags": ["named:fill_unattested_share"]}
    case["final_rpc"] = rpc_final(case)
    return case


def make_set(rng, g, cfg, count):
    """count sequences, more (up to 3 x count) until every tag is reached once."""
    seqs = []
    while len(seqs) < 3 * count:
        seqs.append(make_limit_sequence(rng, g, cfg, sorted(VARIANTS)[len(seqs) % 3]))
        hits = {t: sum(t in s["tags"] for s in seqs) for t in TAGS}
        if len(seqs) >= count and all(hits.values()):
            return seqs, hits
    raise AssertionError(f"limit coverage too low: {hits}")
