"""The judge of the kind `recheck` (supabase/harness/recheck_checks.py) fails what it
should. No database: a model on the server's full track plays it, with a fault planted in what it
answers. The harness needs psycopg, which the CI job of this folder does not have, so the file is
skipped there."""

import copy
import functools
import pathlib
import sys
from unittest import mock

import pytest

from ingest_gen import cli, recheck_cases
from ingest_gen.make_fixtures import base_config
from ingest_ref import checks
from ingest_ref.model import Model

pytest.importorskip("psycopg")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "supabase" / "harness"))
import recheck_checks as judges  # noqa: E402


class ModelDb:
    """RpcDb as recheck_checks uses it, over a model. `faults` change an answer or the state."""

    def __init__(self, cfg, case, on_answer=None, on_view=None):
        self.cfg, self.model = cfg, Model(cfg, case["start"])
        self.on_answer, self.on_view = on_answer, on_view

    def apply(self, e):
        with mock.patch.object(checks, "bundle", judges._full):
            got = copy.deepcopy(self.model.apply(e))
        if e["op"] == "finish" and self.on_answer:
            self.on_answer(got)
        return got

    def rpc_view(self):
        view = copy.deepcopy(self.model.snapshot("rpc"))
        if self.on_view:
            self.on_view(view)
        return view


@functools.lru_cache(maxsize=None)
def one_case(kind, seed, index):
    (case_id, case), = cli.generate(kind, 1, seed, offset=index, resolve=True)
    return dict(case, case_id=case_id)


# ---- rounding ---------------------------------------------------------------------------------
def stand_moved(g, units):
    """recheck/21/1, tamper edge_stand, with the stand of its last six samples moved west by so many
    units of the fifth decimal. Two units: the model on the phone's track says C3 and the one on the
    full track takes the ride. Six units: both take it."""
    case = one_case("recheck", 21, 1)
    events, cfg = copy.deepcopy(case["events"]), base_config(g)
    samples = [s for e in events if e["op"] == "chunk" for s in e["body"]["samples"]]
    for s in samples[105:]:
        s["lon"] = round(s["lon"] - units * 1e-5, 5)
    model = Model(cfg, case["start"])
    for e in events:
        e["expect"] = model.apply(e)
    return cfg, dict(case, events=events, final=copy.deepcopy(model.snapshot("rpc")),
                     refused_by=recheck_cases.refused_by(g, samples, cfg),
                     near=recheck_cases.moved_answers(g, samples, cfg))


@pytest.fixture(scope="module")
def rounding_ride(g):
    return stand_moved(g, 2)


def judged(cfg, case, on_answer=None, on_view=None):
    report = judges.RecheckReport("recheck")
    return report.run(ModelDb(cfg, case, on_answer, on_view), case), report.n["rounding"]


def in_answer(**values):
    return lambda got: got["body"].update(values)


def in_row(**values):
    return lambda view: [ride.update(values) for ride in view["rides"].values()]


def swapped(view):
    for ride in view["rides"].values():
        ride.update(from_station=ride["to_station"], to_station=ride["from_station"])


FAULTS = {
    "the answer says quarantined": (in_answer(status="quarantined"), None),
    "the answer has http 500": (lambda got: got.update(http=500), None),
    "the answer names check C4": (in_answer(check="C4"), None),
    "the answer has another release date": (in_answer(release_not_before="2030-01-01"), None),
    "the answer and the row say quarantined": (in_answer(status="quarantined"), in_row(status="quarantined")),
    "the row has trust attested": (None, in_row(trust="attested")),
    "the row stays open": (None, in_row(status="open")),
    "the row says quarantined": (None, in_row(status="quarantined")),
    "the row is staged": (None, in_row(staged_on="2026-12-24")),
    "the row has no chunks": (None, in_row(chunks=[], samples=0)),
    "the counters are empty": (None, lambda view: view.update(counters={})),
    "a stub is written beside the ride": (None, lambda view: view["stubs"].update(dict.fromkeys(view["rides"], "C3"))),
    "the two stations are swapped": (None, swapped),
    "the from station is another": (None, in_row(from_station="ashkelon")),
}


def test_a_true_rounding_ride_passes(rounding_ride):
    cfg, case = rounding_ride
    assert case["events"][-1]["expect"]["body"]["check"] == "C3"
    assert judged(cfg, case) == ([], 1)


@pytest.mark.parametrize("name", FAULTS)
def test_a_rounding_ride_with_a_fault_fails(rounding_ride, name):
    problems, rounding = judged(*rounding_ride, *FAULTS[name])
    assert problems and not rounding


@pytest.mark.parametrize("name", FAULTS)
def test_the_same_fault_on_a_ride_both_tracks_take(g, name):
    cfg, case = stand_moved(g, 6)
    assert judged(cfg, case) == ([], 0)
    assert judged(cfg, case, *FAULTS[name])[0]
