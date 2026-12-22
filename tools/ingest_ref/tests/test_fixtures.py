"""The committed fixture set replays to the same answers through the public interface,
and the generators reach their coverage."""

import json

import pytest

from ingest_gen.sequences import resolve
from ingest_ref.concurrency import serial_orders
from ingest_ref.model import Model
from ingest_ref.paths import FIXTURES
from ingest_ref.scripts import run_script

MANIFEST = json.loads((FIXTURES / "manifest.json").read_text())


def load(name):
    return json.loads((FIXTURES / name).read_text())


def replay(fx, cfg, gate=False, view="rpc"):
    m = Model(fx.get("config", cfg), fx["start"], gate=gate)
    for e in resolve(fx["events"]):
        assert m.apply({k: v for k, v in e.items() if k != "expect"}) == e["expect"]
    return m.snapshot(view)


@pytest.mark.parametrize("kind", ["validation", "sequences", "limits"])
def test_replay(kind):
    cfg = MANIFEST["config"]
    by = set()
    for name in MANIFEST["files"]:
        if name.startswith(kind + "/"):
            fx = load(name)
            assert replay(fx, cfg, gate=kind == "limits", view="http" if kind == "limits" else "rpc") == fx["final"]
            if kind == "limits":  # W06 alone: only the calls the function passed on
                rpc = dict(fx, events=[e for e in resolve(fx["events"]) if e.get("by") != "function"])
                rpc["events"] = [{k: v for k, v in e.items() if k != "by"} for e in rpc["events"]]
                assert replay(rpc, cfg) == fx["final_rpc"]
                by |= {e["by"] for e in fx["events"] if e["op"] in ("chunk", "finish", "delete")}
    assert kind != "limits" or by == {"function", "rpc"}


def test_replay_publication():
    for name in MANIFEST["files"]:
        if name.startswith("publication/"):
            fx = load(name)
            m = Model(fx["config"], fx["start"])
            removed = []
            for e in resolve(fx["events"]):
                before = set(m.publication.public["ride_files"])
                assert m.apply({k: v for k, v in e.items() if k != "expect"}) == e["expect"]
                if e["op"] == "nightly" and before - set(m.publication.public["ride_files"]):
                    removed.append({"at": m.now, "removed": sorted(before - set(m.publication.public["ride_files"]))})
            assert removed == fx["nightly"]
            assert m.snapshot("publication") == fx["final"]


def test_replay_client_and_concurrency():
    cfg = MANIFEST["config"]
    for name in MANIFEST["files"]:
        fx = load(name) if name.startswith(("client/", "concurrency/")) else None
        if fx and name.startswith("client/"):
            exp = run_script(cfg, fx["script"])
            del exp["near_boundaries"]
            assert exp == fx["expected"]
        elif fx:
            got = serial_orders(cfg, fx["start"], fx["prefix"], fx["calls"])
            assert [{"order": o, "responses": r, "final": f} for o, r, f in got] == fx["outcomes"]


def test_coverage_recorded():
    cov = MANIFEST["coverage"]
    assert all(v >= 3 for v in cov["sequences"].values())
    assert all(v >= 1 for v in cov["limits"].values())
    assert all(v >= 1 for v in cov["client"].values())
    assert {"accept", "soft", "upgrade", "hard:C1", "hard:C2", "hard:C3", "hard:schema",
            "hard:limits"} <= set(cov["validation"])
