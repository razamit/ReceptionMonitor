"""The phone's upload queue against the model server: unit rules and the properties of
plan section 5 ("Client queue") over generated scripts."""

import random

import pytest

from conftest import NOW
from ingest_gen import scripts as S
from ingest_ref.scripts import run_script


def script(g, rides=1, faults=(), steps=(), too_short=False):
    rng = random.Random(3)
    rs = [S._ride(rng, g, NOW, too_short=too_short) for _ in range(rides)]
    st = [{"op": "enqueue", "ride": i} for i in range(rides)] + list(steps)
    return {"start": NOW, "rides": rs, "faults": list(faults), "steps": st}


def calls(exp):
    return [(e["ride"], e["call"], e["seq"], e["attempt"], e["fault"], e["http"]) for e in exp["exchanges"]]


def test_happy_path(cfg, g):
    sc = script(g, steps=[{"op": "run"}])
    exp = run_script(cfg, sc)
    n = len(sc["rides"][0]["chunks"])
    assert [c[1] for c in calls(exp)] == ["chunk"] * n + ["finish"]
    assert exp["rides"][0]["status"] == "uploaded" and exp["rides"][0]["answer"] == "accepted"


def test_lost_response_then_duplicate(cfg, g):
    f = {"ride": 0, "call": "chunk", "seq": 0, "attempts": [1, 1], "fault": "lost"}
    exp = run_script(cfg, script(g, faults=[f], steps=[{"op": "run"}, {"op": "advance", "s": 59},
                                                        {"op": "run"}, {"op": "advance", "s": 1},
                                                        {"op": "run"}]))
    c = calls(exp)
    assert c[0][4] == "lost" and c[0][5] == 200 and len([x for x in c if x[0] == 0]) > 2
    assert exp["exchanges"][1]["run"] == 2 and exp["exchanges"][1]["response"]["status"] == "duplicate"
    assert exp["rides"][0]["status"] == "uploaded"


def test_retry_after_is_obeyed(cfg, g):
    f = {"ride": 0, "call": "chunk", "seq": 0, "attempts": [1, 1], "fault": "status",
         "status": 429, "retry_after_s": 900}
    exp = run_script(cfg, script(g, faults=[f], steps=[{"op": "run"}, {"op": "advance", "s": 899},
                                                        {"op": "run"}]))
    assert len(exp["exchanges"]) == 1 and exp["rides"][0]["status"] == "queued"


def test_426_waits_for_update(cfg, g):
    f = {"ride": 0, "call": "chunk", "seq": 0, "attempts": [1, 1], "fault": "status", "status": 426}
    steps = [{"op": "run"}, {"op": "advance", "s": 90000}, {"op": "run"}]
    exp = run_script(cfg, script(g, faults=[f], steps=steps))
    assert exp["rides"][0]["waiting_update"] and len(exp["exchanges"]) == 1
    exp = run_script(cfg, script(g, faults=[f], steps=steps + [{"op": "app_update"}, {"op": "run"}]))
    assert exp["rides"][0]["status"] == "uploaded"


def test_404_restarts_from_seq0(cfg, g):
    sc = script(g, steps=[{"op": "run"}])
    sc["faults"] = [{"ride": 0, "call": "finish", "seq": None, "attempts": [1, 1], "fault": "status", "status": 404}]
    exp = run_script(cfg, sc)
    n = len(sc["rides"][0]["chunks"])
    assert [c[1] for c in calls(exp)] == ["chunk"] * n + ["finish"] + ["chunk"] * n + ["finish"]
    assert exp["rides"][0]["status"] == "uploaded"


@pytest.mark.parametrize("code,days,status", [(503, 29, "queued"), (503, 31, "rejected"),
                                              (500, 13, "queued"), (500, 15, "rejected")])
def test_give_up_ages(cfg, g, code, days, status):
    f = {"ride": 0, "call": "chunk", "seq": 0, "attempts": [1, 999], "fault": "status", "status": code}
    steps = [{"op": "run"}] + [{"op": "advance", "s": 86400}, {"op": "run"}] * days
    exp = run_script(cfg, script(g, faults=[f], steps=steps + [{"op": "advance", "s": 3600}, {"op": "run"}]))
    assert exp["rides"][0]["status"] == status


def test_user_delete_during_upload(cfg, g):
    sc = script(g, steps=[{"op": "run"}, {"op": "user_delete", "ride": 0}, {"op": "run"},
                          {"op": "advance", "s": 600}, {"op": "run"}])
    sc["faults"] = [{"ride": 0, "call": "chunk", "seq": 1, "attempts": [1, 1], "fault": "network"},
                    {"ride": 0, "call": "delete", "seq": None, "attempts": [1, 1], "fault": "network"}]
    if len(sc["rides"][0]["chunks"]) < 2:
        pytest.skip("ride has one chunk")
    exp = run_script(cfg, sc)
    c = calls(exp)
    assert [x[1] for x in c] == ["chunk", "chunk", "delete", "delete"]
    assert exp["rides"][0]["status"] == "deleted" and not exp["rides"][0]["delete_pending"]
    assert not exp["server"]["rides"] and list(exp["server"]["tombstones"])


def test_too_short_is_never_sent(cfg, g):
    exp = run_script(cfg, script(g, too_short=True, steps=[{"op": "run"}, {"op": "user_delete", "ride": 0}, {"op": "run"}]))
    assert not exp["exchanges"] and exp["rides"][0]["status"] == "deleted"


def test_kill_after_send_resumes(cfg, g):
    f = {"ride": 0, "call": "chunk", "seq": 0, "attempts": [1, 1], "fault": "kill_after_send"}
    exp = run_script(cfg, script(g, faults=[f], steps=[{"op": "run"}, {"op": "run"}]))
    assert exp["exchanges"][1]["response"]["status"] == "duplicate"
    assert exp["rides"][0]["status"] == "uploaded"


@pytest.fixture(scope="module")
def generated(g, cfg):
    out, _, _ = S.make_set(random.Random(21), g, cfg, 60)
    return out


def test_properties_over_generated_scripts(generated):
    for s in generated:
        script, exp = s["script"], s["expected"]
        deleted_at = {st["ride"]: k for k, st in enumerate(script["steps"]) if st["op"] == "user_delete"}
        for e in exp["exchanges"]:
            if e["ride"] in deleted_at and e["step"] > deleted_at[e["ride"]]:
                assert e["call"] == "delete", "request after a user delete"
            if e["call"] == "chunk":
                assert not script["rides"][e["ride"]]["too_short"]
        for i, r in enumerate(exp["rides"]):
            seen = {e["http"] for e in exp["exchanges"] if e["ride"] == i}
            faults = {e["fault"] for e in exp["exchanges"] if e["ride"] == i}
            soft_only = seen <= {None, 200, 429, 503} and not (faults & {"status_500", "status_502"})
            if soft_only and i not in deleted_at and r["status"] == "rejected":
                assert r["reason"] == "expired"
            rid = script["rides"][i]["delete"]["ride_id"]
            if r["status"] == "deleted" and not r["delete_pending"]:
                assert rid not in exp["server"]["rides"]
            if r["status"] == "rejected" and r["reason"] == "expired" and not r["delete_pending"]:
                assert rid not in exp["server"]["rides"], "given up, yet kept by the server"
            if r["status"] == "delete_failed":
                assert any(e["ride"] == i and e["call"] == "delete" and e["http"] not in
                           (None, 200, 404, 410, 426, 429) and e["http"] < 500
                           for e in exp["exchanges"])
