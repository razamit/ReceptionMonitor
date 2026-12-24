"""Whole rides through the RPCs against the reference model: the kinds `honest`, `recheck` and
`broken` of run_model_cases.py (docs/plans/2026-12-23-server-recheck.md, sections 4 and 5; the
cases are made in tools/ingest_ref/ingest_gen/recheck_cases.py).

Compared for every ride: each answer in full, with the name of the check, and the state after it,
with the status, the trust and the two stations. Nothing is left out.

The model places the samples on the phone's simplified track, the database on the full one. So a
difference counts as rounding, and is printed, only when three things hold: the check and the
stations of the database's answer are ones that the model gives with its limits moved by what the
two tracks differ (`near` of the case); the model's re-check on the full track gives them; and the
model run on the full track, with the same calls, gives every answer in full and the whole state
after them (`differs_from_the_full_track`). Any other difference is a failure, so a wrong status,
http code, trust, chunk, counter or stub is one on these rides too. The plan's ceiling: at most 2 percent of the rides may lie so close to a limit that the
moved limits change the answer, whether the two sides agree on them or not. Rides with a tamper of
`AT_A_LIMIT` are put there on purpose. They are counted on a line of their own, and the ceiling is held
against the others; what counts as rounding is the same for all.

`honest` also asks what the model is not asked: the database must accept the ride with the
filter's own pair of stations. The one refusal allowed is ticket 0032's: C7, for a slow stretch of
more than 600 s that the filter does not see, because a fast speed field lies in it.

`broken` judges by the generator's labels, which neither side has seen. A ride that passes with more
than 180 s of samples in a row from a rider off the train is a failure, unless one of the two
reasons of the plan ("Limit of any server check") is shown for this very ride, from the uploaded
samples and the stations the database found (`why_it_passes`). The time is measured twice, from the
first sample of the row to the last: between gps samples in a row (`off_s`, the number quoted until
2026-12-24), and between samples of any source in a row (`off_any`), which also counts time without
a fix that the ride shows as interpolated samples. Either one above 180 s asks for a reason. The reasons:

- another recording: the unchanged filter publishes the same ride from the recording that
  ingest_gen/twin.py builds, so no check of the upload can refuse it;
- within the position slack: the model takes the ride, and refuses it when `position_tol_m` is 0.
  position_slack.py adds the smallest `position_tol_m` that is enough and the row of steps that needs
  it. That row need not lie in the time off the train: the reason is about the ride, not the stay.

`broken` does not guard rule H: its four switches make no ride that H alone refuses, so with half of
H taken out no answer changed (72 rides, docs/reviews/W0025-fix-review.md, G2-3). H rests on the mode
`ends` of run_privacy_fixtures.py and on pgTAP 16 (no sample in an end station) and 20 (the stations
where the ride stood).

Each such ride is printed with its reason, and the reasons are counted. Every ride that passes and
holds a sample the right filter does not publish is listed too, sorted by kind."""

from __future__ import annotations

import collections
import functools
import json
import random
from unittest import mock

from geometry_checks import full_track
from position_slack import slack_of
from rpcdb import diff

from ingest_gen.recheck_cases import KINDS, broken_ride, refused_by  # noqa: E402  rpcdb puts tools/ingest_ref on sys.path
from ingest_gen.recordings import upload_samples, world  # noqa: E402
from ingest_gen.switched_off import SWITCHES  # noqa: E402
from ingest_gen.twin import twin_of  # noqa: E402
from ingest_ref import checks  # noqa: E402
from ingest_ref.config import load_config  # noqa: E402
from ingest_ref.model import Model  # noqa: E402
from ingest_ref.recheck_ends import EndLimits  # noqa: E402
from ingest_ref.recheck_track import Limits, RideTrack  # noqa: E402

CEILING = 0.02
AT_A_LIMIT = {"edge_stand", "edge_stops", "moved"}  # tampers that place a sample within metres of a limit
OFF_TRAIN_S = 180
SLOW_S = 600
TWIN, SLACK = "another recording", "within the position slack"
BY_GPS, BY_ANY = "gps samples", "samples of any source"

__all__ = ["KINDS", "RecheckReport"]


@functools.lru_cache(maxsize=None)
def _full(version):
    return full_track(version)


def uploaded(case) -> list:
    return [s for e in case["events"] if e["op"] == "chunk" for s in e["body"]["samples"]]


def differs_from_the_full_track(cfg, case, answers, view) -> list:
    """What the database gave for the calls of the case so far, its answers and its state, against
    the model on the server's full track after the same calls."""
    model, out = Model(cfg, case["start"]), []
    with mock.patch.object(checks, "bundle", _full):
        for i, (e, got) in enumerate(zip(case["events"], answers)):
            out += diff(got, model.apply(e), f"event {i} {e['op']}")
    return out + diff(view, model.snapshot("rpc"))


def why_it_passes(samples, pair) -> tuple:
    """(reason or None, the numbers behind it) for a ride the database took."""
    twin = twin_of(samples, pair)
    if twin.same:
        return TWIN, f"gps samples within {twin.gps_m:.2f} m, interpolated ones within {twin.other_m:.2f} m"
    g, cfg = world().bundle, load_config()
    with_slack, without = refused_by(g, samples, cfg), refused_by(g, samples, cfg, position_tol_m=0)
    if without and not with_slack:
        return SLACK, f"with position_tol_m 0 rule {without} refuses it; {slack_of(g, samples, cfg, refused_by)}; no twin: {twin.why}"
    return None, f"no twin: {twin.why}; the model's rules that refuse it: {with_slack or 'none'}, without the slack: {without or 'none'}"


def with_any_source(case) -> dict:
    """The facts of a `broken` case with `off_any`. A file kept before that field came is asked for
    the ride again, which its case_id makes; the samples and every other fact have to come out as kept."""
    facts = case["facts"]
    if "off_any" in facts:
        return facts
    switch = SWITCHES[int(case["case_id"].rsplit("/", 1)[1]) % len(SWITCHES)]
    rows, again = broken_ride(random.Random(case["case_id"]), switch)
    again = json.loads(json.dumps(again))
    if {k: v for k, v in again.items() if k != "off_any"} != facts or upload_samples(rows) != uploaded(case):
        raise SystemExit(f"{case['case_id']}: today's generator makes another ride, so the kept labels cannot be read")
    return again


def kind_of_pass(facts) -> str:
    """What a passing ride of a broken filter holds that the right filter does not publish."""
    new = {k.rsplit(" ", 1)[0] for k in facts["new"]} - {"train", "tunnel"}
    if not new:
        return "only samples on the train"
    if not facts["off_and_not_in_the_right_filters_rides"]:
        return f"a stay without a fix, interpolated, {'above' if facts['off_any']['s'] > OFF_TRAIN_S else 'up to'} {OFF_TRAIN_S} s"
    long = "above" if facts["off_s"] > OFF_TRAIN_S else "up to"
    if "home" in new:
        return f"a stand beside the open track, {long} {OFF_TRAIN_S} s"
    return f"{'a vehicle beside the track' if 'vehicle' in new else 'a walk or a stand'}, {long} {OFF_TRAIN_S} s"


class RecheckReport:
    def __init__(self, kind):
        self.kind = kind
        self.n = collections.Counter()
        self.passed = []  # broken: the rides that pass with samples the right filter does not publish
        self.reasons = []  # broken: (reason, case, the numbers, {measure: s}) of those above 180 s off the train

    def run(self, db, case) -> list:
        """The problems of one case."""
        problems, answers = [], []
        for i, e in enumerate(case["events"]):
            got = db.apply(e)
            answers.append(got)
            if got != e["expect"]:
                problems.append(f"event {i} {e['op']}: got {got} expected {e['expect']}")
                break
        view = db.rpc_view()
        if not problems:
            problems += diff(view, case["final"])
        body = answers[-1]["body"]
        ride = view["rides"].get(case["events"][0]["body"]["ride_id"], {})
        have = [body.get("check"), ride.get("from_station"), ride.get("to_station")]
        accepted = body.get("status") in ("accepted", "quarantined")
        self._count(case, body)
        if problems and self._rounding(case, have):
            others = differs_from_the_full_track(db.cfg, case, answers, view)
            if others:
                problems += [f"close to a limit, but not what the model on the full track gives: {x}" for x in others]
            else:
                self.n["rounding"] += 1
                print(f"rounding {case['case_id']} {case['tags']}: {problems[0][:300]}")
                problems = []
        if self.kind == "honest":
            problems += self._honest(case["facts"], have, accepted)
        if self.kind == "broken":
            problems += self._broken(case, have[1:], accepted)
        return problems

    def _count(self, case, body):
        self.n["rides"] += 1
        self.n["samples"] += sum(len(e["body"].get("samples", [])) for e in case["events"])
        placed = bool(AT_A_LIMIT & set(case["tags"]))
        self.n["placed at a limit"] += placed
        self.n["close to a limit", placed] += bool(case["near"])
        self.n["answer", body.get("status"), body.get("check")] += 1
        self.n["refused by", case["refused_by"] or "none"] += 1
        for tag in case["tags"]:
            self.n["tag", tag, "passes" if not case["refused_by"] else "refused"] += 1

    @staticmethod
    def _rounding(case, have) -> bool:
        if have not in case["near"]:
            return False
        first, cfg = case["events"][0]["body"], load_config()
        track = RideTrack.place(_full(first["ride"]["geom_version"]), uploaded(case), Limits.load(cfg))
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

    def _broken(self, case, pair, accepted):
        f = case["facts"]
        for what, n in (("made", 1), ("refused", not accepted), ("off the train above 180 s", f["off_s"] > OFF_TRAIN_S)):
            self.n["switch", f["switch"], what] += n
        for source, n in f["recordings"].items():
            self.n["recordings tried", f["switch"], source] += n
            self.n["of them the switch changes", f["switch"], source] += source == f["source"]
        if not accepted:
            return []
        f = with_any_source(case)
        if f["new"]:
            self.passed.append((kind_of_pass(f), f["switch"], case["case_id"], case["outcome"], f))
        off = {BY_GPS: f["off_s"], BY_ANY: f["off_any"]["s"]}
        if max(off.values()) <= OFF_TRAIN_S:
            return []
        reason, numbers = why_it_passes(uploaded(case), pair)
        time = f"{f['off_s']} s off the train by {BY_GPS}, {f['off_any']['s']} s by {BY_ANY} (from {f['off_any']['t'][0]} to {f['off_any']['t'][1]} s)"
        self.reasons.append((reason or "NO REASON", case["case_id"], f"{f['switch']}, {time}, {numbers}", off))
        return [] if reason else [f"{max(off.values())} s off the train pass, {kind_of_pass(f)}: {time}, {numbers}"]

    def close(self) -> int:
        """Prints the counts; the number of failures of the run as a whole."""
        n = self.n
        others, close = n["rides"] - n["placed at a limit"], n["close to a limit", False]
        print(f"  {n['rides']} rides of {n['samples']} samples; rounding {n['rounding']}, close to a limit "
              f"{close} of {others}, ticket 0032 {n['ticket 0032']}")
        if n["placed at a limit"]:
            print(f"  rides with {', '.join(sorted(AT_A_LIMIT))}, outside the ceiling: close to a limit "
                  f"{n['close to a limit', True]} of {n['placed at a limit']}")
        for what in ("answer", "refused by", "tag", "switch", "recordings tried", "of them the switch changes"):
            found = sorted(((k[1:], v) for k, v in n.items() if k[0] == what), key=str)
            if found:
                print(f"  {what}: " + ", ".join(f"{' '.join(str(x) for x in k if x is not None)} {v}" for k, v in found))
        if self.kind == "broken":
            for measure in (BY_GPS, BY_ANY):
                over = [r for r in self.reasons if r[3][measure] > OFF_TRAIN_S]
                why = ", ".join(f"{count} {reason}" for reason, count in collections.Counter(r[0] for r in over).most_common())
                most = max(over, key=lambda r: r[3][measure], default=None)
                print(f"  passed with more than {OFF_TRAIN_S} s off the train by {measure}: {len(over)}"
                      + (f" ({why}), the longest {most[3][measure]} s, {most[1]}" if over else ""))
            for reason, count in collections.Counter(r[0] for r in self.reasons).most_common():
                print(f"  {count} {reason}")
                for _, case_id, numbers, _ in (r for r in self.reasons if r[0] == reason):
                    print(f"    {case_id} {numbers}")
            print(f"  passed with samples the right filter does not publish: {len(self.passed)}")
            for kind, count in collections.Counter(r[0] for r in self.passed).most_common():
                print(f"  {count} {kind}")
                for _, switch, case_id, outcome, f in sorted((r for r in self.passed if r[0] == kind), key=lambda r: r[1:3]):
                    print(f"    {case_id} {switch} {outcome}: {f['from']} > {f['to']}, new {f['new']}, "
                          f"off the train {[(x['labels'], x['t'], x['mps'], x['new'], x['gps']) for x in f['off_spans']]}, {f['parts']}")
        above = close > CEILING * others
        if above:
            print(f"  FAIL: above {CEILING:.0%} of the rides lie close to a limit")
        return int(above)
