"""Delete calls and given-up rides in the phone's queue (W30 review blocker 3, findings 8
to 10, mutations M38 and M39). The plan property under test: the server holds no
finished ride that the phone shows as deleted."""

import pytest

from ingest_ref.scripts import run_script
from test_client import calls, script

UPLOAD_THEN_DELETE = [{"op": "run"}, {"op": "user_delete", "ride": 0}, {"op": "run"}]


def _delete_fault(code, attempts=(1, 1), **kw):
    f = {"ride": 0, "call": "delete", "seq": None, "attempts": list(attempts)}
    f.update({"fault": "status", "status": code, **kw} if isinstance(code, int) else {"fault": code})
    return f


def _deletes(exp):
    return [c for c in calls(exp) if c[1] == "delete"]


def _rid(sc):
    return sc["rides"][0]["delete"]["ride_id"]


@pytest.mark.parametrize("code", [404, 410])
def test_404_and_410_count_as_already_deleted(cfg, g, code):
    sc = script(g, faults=[_delete_fault(code)], steps=UPLOAD_THEN_DELETE)
    exp = run_script(cfg, sc)
    assert len(_deletes(exp)) == 1
    assert exp["rides"][0]["status"] == "deleted" and not exp["rides"][0]["delete_pending"]


@pytest.mark.parametrize("code", [403, 413, 422, 409])
def test_other_4xx_gives_up_and_says_so(cfg, g, code):
    sc = script(g, faults=[_delete_fault(code)], steps=UPLOAD_THEN_DELETE + [
        {"op": "advance", "s": 90000}, {"op": "run"}])
    exp = run_script(cfg, sc)
    r = exp["rides"][0]
    assert len(_deletes(exp)) == 1 and not r["delete_pending"]
    assert r["status"] == "delete_failed" and r["reason"] == str(code)
    assert _rid(sc) in exp["server"]["rides"]  # honest: the phone does not claim deleted


def test_426_on_delete_waits_for_the_update(cfg, g):
    """Reviewer's probe: ride uploaded, rider deletes, the delete call gets 426."""
    steps = UPLOAD_THEN_DELETE + [{"op": "advance", "s": 90000}, {"op": "run"}]
    sc = script(g, faults=[_delete_fault(426)], steps=steps)
    exp = run_script(cfg, sc)
    r = exp["rides"][0]
    assert len(_deletes(exp)) == 1 and r["delete_pending"] and r["waiting_update"]
    sc = script(g, faults=[_delete_fault(426)], steps=steps + [{"op": "app_update"}, {"op": "run"}])
    exp = run_script(cfg, sc)
    assert len(_deletes(exp)) == 2 and not exp["rides"][0]["delete_pending"]
    assert _rid(sc) not in exp["server"]["rides"] and _rid(sc) in exp["server"]["tombstones"]


@pytest.mark.parametrize("fault", [429, 503, 500, "network", "lost"])
def test_soft_failures_retry_the_delete(cfg, g, fault):
    """M39: a 429 (or 5xx, or no answer) never ends a delete call."""
    kw = {"retry_after_s": 120} if fault in (429, 503) else {}
    steps = UPLOAD_THEN_DELETE + [{"op": "advance", "s": 30}, {"op": "run"}]
    exp = run_script(cfg, script(g, faults=[_delete_fault(fault, (1, 1), **kw)], steps=steps))
    assert len(_deletes(exp)) == 1 and exp["rides"][0]["delete_pending"]
    sc = script(g, faults=[_delete_fault(fault, (1, 1), **kw)], steps=steps + [{"op": "advance", "s": 900}, {"op": "run"}])
    exp = run_script(cfg, sc)
    assert len(_deletes(exp)) == 2 and not exp["rides"][0]["delete_pending"]
    assert exp["rides"][0]["status"] == "deleted" and _rid(sc) not in exp["server"]["rides"]


def test_delete_is_owed_once_a_chunk_was_handed_over(cfg, g):
    """M38: chunk 0 reached the server but its answer was lost, so nothing was
    acknowledged. The delete call is still owed."""
    f = {"ride": 0, "call": "chunk", "seq": 0, "attempts": [1, 1], "fault": "lost"}
    sc = script(g, faults=[f], steps=UPLOAD_THEN_DELETE)
    exp = run_script(cfg, sc)
    assert [c[1] for c in calls(exp)] == ["chunk", "delete"]
    assert _rid(sc) not in exp["server"]["rides"] and _rid(sc) in exp["server"]["tombstones"]


def test_given_up_ride_owes_a_delete(cfg, g):
    """Finding 9: finish handled, every answer lost until the give-up age. The phone shows
    rejected and sends a delete, so the server does not keep the ride."""
    f = {"ride": 0, "call": "finish", "seq": None, "attempts": [1, 999], "fault": "lost"}
    steps = [{"op": "run"}] + [{"op": "advance", "s": 86400}, {"op": "run"}] * 31 + [
        {"op": "advance", "s": 3600}, {"op": "run"}]
    sc = script(g, faults=[f], steps=steps)
    exp = run_script(cfg, sc)
    r = exp["rides"][0]
    assert r["status"] == "rejected" and r["reason"] == "expired" and not r["delete_pending"]
    assert calls(exp)[-1][1] == "delete"
    assert _rid(sc) not in exp["server"]["rides"]


def test_lasting_404_on_chunk_0_backs_off(cfg, g):
    """Finding 10: one request per run, not a restart loop."""
    f = {"ride": 0, "call": "chunk", "seq": 0, "attempts": [1, 999], "fault": "status", "status": 404}
    steps = [{"op": "run"}, {"op": "run"}, {"op": "advance", "s": 3600}, {"op": "run"}]
    exp = run_script(cfg, script(g, faults=[f], steps=steps))
    assert [e["run"] for e in exp["exchanges"]] == [0, 2]
    assert exp["rides"][0]["status"] == "queued"
