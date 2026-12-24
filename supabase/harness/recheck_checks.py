"""Whole rides through the RPCs against the reference model: the kinds `honest`, `recheck` and
`broken` of run_model_cases.py (docs/plans/2026-12-23-server-recheck.md, sections 4 and 5; the
cases are made in tools/ingest_ref/ingest_gen/recheck_cases.py).

Compared for every ride: each answer in full, with the name of the check, and the state after it,
with the status, the trust and the two stations. Nothing is left out.

The model places the samples on the phone's simplified track, the database on the full one. So a
difference counts as rounding, and is printed, only when two things hold: the database's answer
is one that the model gives with its limits moved by what the two tracks differ (`near` of the
case), and the model on the full track gives the database's answer. Any other difference is a
failure. The plan's ceiling: at most 2 percent of the rides may lie so close to a limit that the
moved limits change the answer, whether the two sides agree on them or not.

`honest` also asks what the model is not asked: the database must accept the ride with the
filter's own pair of stations. The one refusal allowed is ticket 0032's: C7, for a slow stretch of
more than 600 s that the filter does not see, because a fast speed field lies in it.

`broken` judges by the generator's labels, which neither side has seen: a ride with more than
180 s of gps samples in a row from a rider off the train must be refused. Every ride with a sample off
the train that passes is listed."""

from __future__ import annotations

import collections
import functools

from geometry_checks import full_track
from rpcdb import diff

from ingest_gen.recheck_cases import KINDS  # noqa: E402  rpcdb puts tools/ingest_ref on sys.path
from ingest_ref import checks  # noqa: E402
from ingest_ref.config import load_config  # noqa: E402
from ingest_ref.recheck_ends import EndLimits  # noqa: E402
from ingest_ref.recheck_track import Limits, RideTrack  # noqa: E402

CEILING = 0.02
OFF_TRAIN_S = 180
SLOW_S = 600

__all__ = ["KINDS", "RecheckReport"]


@functools.lru_cache(maxsize=None)
def _full(version):
    return full_track(version)


class RecheckReport:
    def __init__(self, kind):
        self.kind = kind
        self.n = collections.Counter()
        self.passed = []  # broken: the rides with samples off the train that pass

    def run(self, db, case) -> list:
        """The problems of one case."""
        problems, last = [], None
        for i, e in enumerate(case["events"]):
            last = got = db.apply(e)
            if got != e["expect"]:
                problems.append(f"event {i} {e['op']}: got {got} expected {e['expect']}")
                break
        view = db.rpc_view()
        if not problems:
            problems += diff(view, case["final"])
        body = last["body"]
        ride = view["rides"].get(case["events"][0]["body"]["ride_id"], {})
        have = [body.get("check"), ride.get("from_station"), ride.get("to_station")]
        accepted = body.get("status") in ("accepted", "quarantined")
        self._count(case, body)
        if problems and self._rounding(case, have):
            self.n["rounding"] += 1
            print(f"rounding {case['case_id']} {case['tags']}: {problems[0][:300]}")
            problems = []
        if self.kind == "honest":
            problems += self._honest(case["facts"], have, accepted)
        if self.kind == "broken":
            problems += self._broken(case, accepted)
        return problems

    def _count(self, case, body):
        self.n["rides"] += 1
        self.n["samples"] += sum(len(e["body"].get("samples", [])) for e in case["events"])
        self.n["close to a limit"] += bool(case["near"])
        self.n["answer", body.get("status"), body.get("check")] += 1
        self.n["refused by", case["refused_by"] or "none"] += 1
        for tag in case["tags"]:
            self.n["tag", tag, "passes" if not case["refused_by"] else "refused"] += 1

    @staticmethod
    def _rounding(case, have) -> bool:
        if have not in case["near"]:
            return False
        first, cfg = case["events"][0]["body"], load_config()
        samples = [s for e in case["events"] if e["op"] == "chunk" for s in e["body"]["samples"]]
        track = RideTrack.place(_full(first["ride"]["geom_version"]), samples, Limits.load(cfg))
        check, pair = checks.recheck(track, EndLimits.load(cfg))
        return [check, *(pair or (None, None))] == have

    def _honest(self, facts, have, accepted):
        if accepted:
            pair = [facts["from"], facts["to"]]  # of the filter, on merged stations
            return [] if have[1:] == pair else [f"stations {have[1:]}, the filter's are {pair}"]
        if have[0] == "C7" and facts["slow_s"] > SLOW_S >= facts["slow_without_fast_fix_s"]:
            self.n["ticket 0032"] += 1
            print(f"ticket 0032: slow stretch of {facts['slow_s']} s, {facts}")
            return []
        return [f"an honest ride is refused with {have[0]}: {facts}"]

    def _broken(self, case, accepted):
        f = case["facts"]
        bad = f["off_s"] > OFF_TRAIN_S
        self.n["switch", f["switch"], "made"] += 1
        self.n["switch", f["switch"], "refused"] += not accepted
        self.n["switch", f["switch"], "off the train above 180 s"] += bad
        if not accepted:
            return []
        self.n["switch", f["switch"], "passes, on the train only"] += not f["off_labels"]
        if f["off_labels"]:
            self.passed.append((f["switch"], case["case_id"], case["outcome"], f))
        return [f"{f['off_s']} s off the train pass: {f}"] if bad else []

    def close(self) -> int:
        """Prints the counts; the number of failures of the run as a whole."""
        n = self.n
        print(f"  {n['rides']} rides of {n['samples']} samples; rounding {n['rounding']}, close to a limit "
              f"{n['close to a limit']}, ticket 0032 {n['ticket 0032']}")
        for what in ("answer", "refused by", "tag", "switch"):
            found = sorted(((k[1:], v) for k, v in n.items() if k[0] == what), key=str)
            if found:
                print(f"  {what}: " + ", ".join(f"{' '.join(str(x) for x in k if x is not None)} {v}" for k, v in found))
        if self.kind == "broken":
            print(f"  passed with samples off the train: {len(self.passed)}")
            for switch, case_id, outcome, f in sorted(self.passed, key=lambda r: (r[0], -r[3]["off_s"])):
                print(f"    {case_id} {switch} {outcome}: {f['from']} > {f['to']}, {f['off_s']} s in a row off the train, "
                      f"{f['off_labels']}, {f['off_and_not_in_the_right_filters_rides']} of them not published by the right filter, {f['parts']}")
        above = n["close to a limit"] > CEILING * n["rides"]
        if above:
            print(f"  FAIL: above {CEILING:.0%} of the rides lie close to a limit")
        return int(above)
