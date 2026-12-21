"""The ingest function's limits (plan section 5): request limit, payload cap, rides per
address, budgets with the attested share, pressure mode, breaker."""

import copy

from conftest import NOW, R, status
from ingest_gen.limits import ctx_for
from ingest_ref import clock
from ingest_ref.model import Model


def new_ride(rng, g, attest=False):
    return R.make_ride(rng, g, start_epoch=NOW - 3 * 3600, lean=True, step_s=30, min_m=6000,
                       max_m=9000, platform="android", attest=attest)


def chunk0(m, r, addr, attested=False):
    b = R.chunks_of(r, [len(r["samples"])])[0]
    return m.apply({"op": "chunk", "body": b, "ctx": ctx_for(b, addr, attested)})


def test_hour_limit_and_payload_cap(cfg, rng):
    m = Model(cfg, clock.hour_start(NOW) + 600, gate=True)
    for _ in range(60):
        body = R.delete_of({"ride_id": R.new_id(rng), "ride_secret": R.new_secret(rng)})
        assert status(m.apply({"op": "delete", "body": body, "ctx": {"addr": "10.0.0.1"}})) == "deleted"
    out = m.apply({"op": "delete", "body": body, "ctx": {"addr": "10.0.0.1"}})
    assert out == {"http": 429, "body": {"status": "rate_limited", "retry_after_s": 3000}}
    assert status(m.apply({"op": "delete", "body": body, "ctx": {"addr": "10.0.0.2"}})) == "deleted"
    m.apply({"op": "advance", "s": 3000})
    assert status(m.apply({"op": "delete", "body": body, "ctx": {"addr": "10.0.0.1"}})) == "deleted"
    for k in ("gzip_bytes", "json_bytes"):
        cap = cfg["payload"]["max_chunk_" + k.replace("_bytes", "") + "_bytes"]
        assert m.apply({"op": "chunk", "body": None, "ctx": {"addr": "10.0.0.3", k: cap}})["http"] == 422
        assert m.apply({"op": "chunk", "body": None, "ctx": {"addr": "10.0.0.3", k: cap + 1}})["http"] == 413


def test_ipv6_shares_a_64(cfg, rng):
    m = Model(cfg, clock.hour_start(NOW), gate=True)
    for k in range(60):
        m.apply({"op": "delete", "body": None, "ctx": {"addr": f"2001:db8:1:2::{k + 1:x}"}})
    assert m.apply({"op": "delete", "body": None, "ctx": {"addr": "2001:db8:1:2:abcd::1"}})["http"] == 429
    assert m.apply({"op": "delete", "body": None, "ctx": {"addr": "2001:db8:1:3::1"}})["http"] == 422


def test_rides_per_address(cfg, g, rng):
    m = Model(cfg, NOW, gate=True)
    for _ in range(6):
        assert status(chunk0(m, new_ride(rng, g), "10.0.0.1")) == "stored"
    out = chunk0(m, new_ride(rng, g), "10.0.0.1")
    assert out["http"] == 429 and out["body"]["retry_after_s"] == clock.next_local_midnight(NOW) - NOW
    assert status(chunk0(m, new_ride(rng, g, attest=True), "10.0.0.1", True)) == "stored"
    m.apply({"op": "advance", "s": clock.next_local_midnight(NOW) - NOW})
    assert status(chunk0(m, new_ride(rng, g), "10.0.0.1")) == "stored"


def test_attestation_needs_token_and_verdict(cfg, g, rng):
    m = Model(cfg, NOW, gate=True)
    chunk0(m, new_ride(rng, g, attest=True), "10.0.0.1", False)
    chunk0(m, new_ride(rng, g, attest=False), "10.0.0.2", True)
    chunk0(m, new_ride(rng, g, attest=True), "10.0.0.3", True)
    assert sorted(r["trust"] for r in m.server.rides.values()) == [1, 1, 2]


def test_unattested_share_and_pressure(cfg, g, rng):
    m = Model(cfg, NOW, gate=True)
    for k in range(24):
        assert status(chunk0(m, new_ride(rng, g), f"10.1.0.{k + 1}")) == "stored"
    # pressure: 24 of the 40 unattested rides used, the per address limit is now 2
    for _ in range(2):
        assert status(chunk0(m, new_ride(rng, g), "10.2.0.1")) == "stored"
    assert chunk0(m, new_ride(rng, g), "10.2.0.1")["http"] == 429
    for k in range(14):
        assert status(chunk0(m, new_ride(rng, g), f"10.3.0.{k + 1}")) == "stored"
    assert chunk0(m, new_ride(rng, g), "10.4.0.1")["http"] == 429  # share full
    assert m.server.gate.last == "budget_rides_unattested"
    for k in range(5):
        assert status(chunk0(m, new_ride(rng, g, attest=True), f"10.5.0.{k + 1}", True)) == "stored"


def test_whole_budget_and_finish_after_refusal(cfg, g, rng):
    c = copy.deepcopy(cfg)
    c["daily_budget"]["rides"] = 5
    m = Model(c, NOW, gate=True)
    opened = []
    for k in range(5):
        r = new_ride(rng, g, attest=True)
        assert status(chunk0(m, r, f"10.0.{k}.1", True)) == "stored"
        opened.append(r)
    assert chunk0(m, new_ride(rng, g, attest=True), "10.9.0.1", True)["http"] == 429
    fin = R.finish_of(opened[0], 1)
    assert status(m.apply({"op": "finish", "body": fin, "ctx": ctx_for(fin, "10.0.0.1", True)})) == "accepted"


def test_breaker_steps(cfg, g, rng):
    b = cfg["breaker"]
    m = Model(cfg, NOW, gate=True)
    r_open = new_ride(rng, g)
    sizes = [len(r_open["samples"]) - 1, 1]
    bodies = R.chunks_of(r_open, sizes)
    m.apply({"op": "chunk", "body": bodies[0], "ctx": ctx_for(bodies[0], "10.0.0.9", False)})
    m.apply({"op": "measure", "db_bytes": b["db_attested_only_bytes"] - 1, "storage_bytes": 0})
    assert status(chunk0(m, new_ride(rng, g), "10.0.0.1")) == "stored"
    m.apply({"op": "measure", "db_bytes": 0, "storage_bytes": b["storage_attested_only_bytes"]})
    out = chunk0(m, new_ride(rng, g), "10.0.0.2")
    assert out["http"] == 503 and out["body"]["retry_after_s"] > 0
    assert status(chunk0(m, new_ride(rng, g, attest=True), "10.0.0.3", True)) == "stored"
    m.apply({"op": "measure", "db_bytes": b["db_closed_bytes"], "storage_bytes": 0})
    assert chunk0(m, new_ride(rng, g, attest=True), "10.0.0.4", True)["http"] == 503
    assert status(m.apply({"op": "chunk", "body": bodies[1], "ctx": ctx_for(bodies[1], "10.0.0.9", False)})) == "stored"
    fin = R.finish_of(r_open, 2)
    assert status(m.apply({"op": "finish", "body": fin, "ctx": ctx_for(fin, "10.0.0.9", False)})) == "accepted"
