"""Shared by the judge tests (review of W0025, "The judges"): the worktree's harness on the path,
one case by its id, and a case built from a list of upload samples the way the generator does it.

  python -B <script> <worktree> <database url> ...
"""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

WORKTREE = Path(sys.argv[1]).resolve()
os.environ["RM_DB_URL"] = sys.argv[2]
sys.path[:0] = [str(WORKTREE / "supabase" / "harness"), str(WORKTREE / "tools" / "ingest_ref")]
os.chdir(WORKTREE / "tools" / "ingest_ref")

import recheck_checks as RC  # noqa: E402
from rpcdb import RpcDb  # noqa: E402

from ingest_gen import cli, recheck_cases as G, rides as R, sequences  # noqa: E402
from ingest_gen.make_fixtures import base_config  # noqa: E402
from ingest_gen.sequences import BASE, Recorder  # noqa: E402
from ingest_ref import checks  # noqa: E402
from ingest_ref.config import load_config  # noqa: E402
from ingest_ref.model import Model  # noqa: E402
from ingest_ref.paths import latest_geom_version  # noqa: E402
from ingest_ref.recheck_ends import EndLimits  # noqa: E402
from ingest_ref.recheck_track import Limits, RideTrack  # noqa: E402


def bundle():
    return checks.bundle(latest_geom_version())


def one_case(kind, seed, index):
    (case_id, case), = cli.generate(kind, 1, seed, offset=index, resolve=True)
    return dict(case, case_id=case_id)


def config():
    return base_config(bundle())


def case_of(samples, case_id, tags=("made by hand",), facts=None, kind="recheck"):
    """One upload of these samples with the model's answers, as recheck_cases.make_recheck_case."""
    g, cfg, rng = bundle(), config(), random.Random(case_id)
    ride, m = G._ride(rng, g, samples), Model(cfg, BASE)
    rec, sizes = Recorder(m), G._sizes(rng, len(samples))
    for body in R.chunks_of(ride, sizes):
        if rec.apply({"op": "chunk", "body": body})["http"] != 200:
            break
    else:
        rec.apply({"op": "finish", "body": R.finish_of(ride, len(sizes))})
    last = rec.events[-1]["expect"]["body"]
    return {"start": BASE, "kind": kind, "tags": list(tags), "facts": facts or {}, "case_id": case_id,
            "refused_by": G.refused_by(g, samples, cfg),
            "outcome": {"accepted": "accept", "quarantined": "soft", "invalid": "hard"}[last["status"]],
            "check": last.get("check"), "near": G.moved_answers(g, samples, cfg),
            "events": sequences.resolve(rec.events), "final": m.snapshot("rpc")}


def answers(samples):
    """(the model on the phone's track, the model on the server's full track), each [check, from, to]."""
    cfg = load_config()
    out = []
    for g in (bundle(), RC._full(bundle().geom_version)):
        check, pair = checks.recheck(RideTrack.place(g, samples, Limits.load(cfg)), EndLimits.load(cfg))
        out.append([check, *(pair or (None, None))])
    return out


def run_case(db, case, kind="recheck"):
    """(problems, the report) of one case on this database object, as run_model_cases.run does."""
    report = RC.RecheckReport(kind)
    db.reset(config(), case["start"])
    return report.run(db, case), report
