"""The case stream (ingest_gen.cli): format, determinism, shards, and every streamed case
replays through the public interface the same way the fixtures do."""

import io
import json

import pytest

from ingest_gen import cli
from ingest_gen.sequences import resolve
from ingest_ref.concurrency import serial_orders
from ingest_ref.model import Model
from ingest_ref.scripts import run_script


def stream(*argv):
    buf = io.StringIO()
    assert cli.main(list(argv), out=buf) == 0
    return [json.loads(line) for line in buf.getvalue().splitlines()]


def replay(kind, case, cfg):
    if kind == "client":
        exp = run_script(cfg, case["script"])
        del exp["near_boundaries"]
        assert exp == case["expected"]
        return
    if kind == "concurrency":
        got = serial_orders(cfg, case["start"], case["prefix"], case["calls"])
        assert [{"order": o, "responses": r, "final": f} for o, r, f in got] == case["outcomes"]
        return
    gate = kind == "limits"
    view = {"limits": "http", "publication": "publication"}.get(kind, "rpc")
    m = Model(case.get("config", cfg), case["start"], gate=gate)
    for e in resolve(case["events"]):
        assert m.apply({k: v for k, v in e.items() if k != "expect"}) == e["expect"]
    assert m.snapshot(view) == case["final"]


@pytest.mark.parametrize("kind", cli.KINDS)
def test_stream_replays(kind):
    lines = stream(kind, "--count", "2", "--seed", "5")
    head, rows = lines[0], lines[1:]
    assert head["header"] is True and head["kind"] == kind and head["count"] == 2
    assert [r["case_id"] for r in rows] == [f"{kind}/5/0", f"{kind}/5/1"]
    for r in rows:
        replay(kind, r, head["config"])


def test_same_seed_same_cases_and_shards_agree():
    whole = stream("validation", "--count", "4", "--seed", "9", "--no-header")
    again = stream("validation", "--count", "4", "--seed", "9", "--no-header")
    shard = stream("validation", "--count", "2", "--seed", "9", "--offset", "2", "--no-header")
    other = stream("validation", "--count", "4", "--seed", "10", "--no-header")
    assert whole == again
    assert whole[2:] == shard
    assert whole != other


def test_resolve_writes_bodies_in_full():
    plain = stream("sequences", "--count", "3", "--seed", "2", "--no-header")
    full = stream("sequences", "--count", "3", "--seed", "2", "--no-header", "--resolve")
    assert any("body_of" in e for c in plain for e in c["events"])
    assert not any("body_of" in e for c in full for e in c["events"])
    assert [resolve(c["events"]) for c in plain] == [c["events"] for c in full]


def test_bad_arguments():
    with pytest.raises(SystemExit):
        cli.main(["nope", "--seed", "1"], out=io.StringIO())
    with pytest.raises(SystemExit):
        cli.main(["validation", "--seed", "1", "--count", "-1"], out=io.StringIO())
