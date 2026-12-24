"""The rides of three older privacy filters through the RPCs: the mode `prefix` of
run_privacy_fixtures.py (docs/plans/2026-12-23-server-recheck.md, section 5).

An app that still runs an older filter must not get a ride published that the rules of today
condemn. Each older filter runs on the stored recordings, with the params.json of its own commit.
A ride that today's expected rides do not hold is uploaded. older_predicates.py says from SPEC.md
which of these a rule condemns, looking at the recording, the true times and the ride.

- A condemned ride passes the judge when the database refuses it with a hard check.
- A condemned ride that the database takes is a failure, unless ALLOWED names it with the
  sentence of SPEC.md F5, "What is still published", or of the plan it falls under. The entry
  names the predicates too, so another fault in the same ride is a failure again.
- A ride whose only fault is a slow end of at most 15 s (ingest_gen/slow_end.py, from the uploaded
  samples) falls under the plan's limit of that name. It is printed, and passes (SLOW_ENDS_PASS).
- The other rides are listed, sorted by what today's filter does with the same ticks.

Guarded in part only: rule C on the open track. "slow into a zone" asks the recording for a fix in a
station zone, so a ride with a long slow stretch away from the stations is not condemned. When the
database takes one, it only moves from "C3" to "taken" in the list (docs/reviews/W0025-fix-review.md,
G2-4: 20 rides in each of the two older filters). Not guarded: rule H. With either half of it taken out
the rides of 2205a57^ gave no failure. Rule C on the open track rests on pgTAP 17, on the kinds `broken`
and `recheck` of run_model_cases.py and on the mode `legs` of run_privacy_fixtures.py; rule H on pgTAP 16
and 20 and on the mode `ends`."""

from __future__ import annotations

import collections
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from rpcdb import REPO

import older_predicates as rules

FILTERS = {"2205a57^": "before the first fix round", "f7648b7^1": "before the second",
           "f7648b7": "before the third"}
KEYS = ["tick", "t_offset_s", "lat", "lon", "loc_source", "line", "m", "accuracy_m", "speed_mps"]

# Condemned rides that the server cannot refuse: (predicates that condemn it, the limit it falls
# under). Shown one by one in docs/reports/W0025.md, section S7c.
_ZONE = ("slow into a zone",)
_TWIN = "plan, Limit of any server check: the right filter publishes the same ride from another recording"
_BOTH = {
    ("e-grid-walk-on-320", 0): (_ZONE, _TWIN),
    ("e-trackwalk-092-atlit-dark-on-car12-v2-440s-10m", 0): (_ZONE, _TWIN),
    ("e-trackwalk-115-atlit-dark-on-car20-v2-300s-25m", 0): (_ZONE, _TWIN),
    ("g0278", 0): (_ZONE, "plan, section 1, Slacks: 2e for two positions; without it rule C refuses the ride"),
}
# The conductor accepted the slow end on 2026-12-24, at each end of the ride by itself (e-trackwalk-575 and
# e-trackwalk-598). The judge is narrower: it takes a ride only when one slow end is its only fault, so a ride
# with one at both ends would be a failure here. No stored recording gives such a ride.
SLOW_ENDS_PASS = True
_SLOW_END = "plan, Limit of any server check: a slow end"
ALLOWED = {(rev, *key): why for rev in ("2205a57^", "f7648b7^1") for key, why in _BOTH.items()}

RUN = r"""
import glob, json, sys
sys.path.insert(0, sys.argv[1])
from gen.codec import decode_case
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
repo, keys = sys.argv[2], json.loads(sys.argv[3])
params = json.load(open(sys.argv[1] + '/../../schema/params.json'))
bundles, rides, n, errors = {}, [], 0, []
for f in sorted(glob.glob(repo + '/schema/fixtures/privacy/cases/*.json')):
    text = open(f).read(); raw = json.loads(text); g = raw['case']['geometry']
    try:
        b = bundles.setdefault(g, Bundle.load(repo + '/schema/geometry/' + g + '/phone_bundle.json'))
    except FileNotFoundError:
        continue
    new = [[x[:5] for x in r['samples']] for r in raw['expected']['rides']]
    out = filter_recording(decode_case(text)['recording'], b, params)
    name = f.split('/')[-1][:-5]
    if out['status'] != raw['expected']['status']:
        errors.append([name, out['status'], out.get('error')])
    for j, r in enumerate(out['rides']):
        n += 1
        arr = [[s.get(k) for k in keys] for s in r['samples']]
        if [x[:5] for x in arr] not in new:
            rides.append(dict({k: r[k] for k in ('started_hour', 'from_station', 'to_station')},
                              case=name, ride=j, geom=g, samples=arr))
print(json.dumps({'rides': rides, 'all': n, 'errors': errors}))
"""


def old_rides(rev: str, repo: Path = REPO) -> dict:
    """The filter of the commit on every stored recording of a real geometry: `rides`, those that
    today's expected ones do not hold, `all`, how many it makes, and `errors`, the recordings
    whose status is another one than today's."""
    with tempfile.TemporaryDirectory(prefix="older-filter-") as tmp:
        files = subprocess.run(["git", "-C", str(REPO), "archive", rev, "tools/privacy_ref", "schema/params.json"],
                               check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=files, check=True)
        res = subprocess.run([sys.executable, "-I", "-c", RUN, f"{tmp}/tools/privacy_ref", str(repo), json.dumps(KEYS)],
                             check=True, capture_output=True, text=True)
    return json.loads(res.stdout)


def judge(rev: str, ride: dict, condemned: dict, outcome: str, slow_end_s: int | None = None) -> str:
    """'refused', 'allowed' or 'FAIL' for a condemned ride."""
    if outcome == "hard":
        return "refused"
    if outcome == "accept" and slow_end_s is not None and SLOW_ENDS_PASS:
        return "allowed"
    known = ALLOWED.get((rev, ride["case"], ride["ride"]))
    return "allowed" if outcome == "accept" and known and set(known[0]) == set(condemned) else "FAIL"


def run_prefix(db, upload, revs=tuple(FILTERS), dump: Path | None = None) -> int:
    """upload(db, k, geom, started_hour, samples as arrays) -> (outcome, check)."""
    fails, kept = 0, []
    for rev in revs:
        old = old_rides(rev)
        n, kinds, by_rule = collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter()
        for k, ride in enumerate(old["rides"]):
            outcome, check = upload(db, k, ride["geom"], ride["started_hour"], ride["samples"])
            seen = rules.look(ride)
            condemned = seen["condemned"]
            answer = check if outcome == "hard" else "taken" if outcome == "accept" else outcome
            kept.append(dict({x: ride[x] for x in ("case", "ride", "geom", "from_station", "to_station")},
                             rev=rev, answer=answer, **seen))
            if not condemned:
                kinds[seen["kind"]][answer] += 1
                fails += outcome == "other"
                if outcome == "other":
                    print(f"FAIL prefix {rev} {ride['case']} ride {ride['ride']}: {check}")
                continue
            end = seen["slow_end_s"]
            verdict = judge(rev, ride, condemned, outcome, end)
            n["condemned"] += 1
            n[verdict] += 1
            n["slow end"] += outcome == "accept" and end is not None
            for name in condemned:
                by_rule[name, answer] += 1
            if verdict != "refused":
                fails += verdict == "FAIL"
                why = ALLOWED.get((rev, ride["case"], ride["ride"]), ("", _SLOW_END if verdict == "allowed" else ""))[1]
                why += f"; its only fault is a slow end of {end} s" if end is not None else ""
                print(f"{verdict} prefix {rev} {ride['case']} ride {ride['ride']}: {answer}, {condemned} {why}")
        print(f"prefix {rev}, {FILTERS.get(rev, 'by hand')}: {old['all']} rides, {len(old['rides'])} differ; "
              f"{n['condemned']} condemned, {n['refused']} refused, {n['allowed']} taken and explained, {n['FAIL']} FAIL; "
              f"taken, and a slow end of at most 15 s is the only fault: {n['slow end']}")
        if old["errors"]:
            print(f"  recordings with another status than today's: {len(old['errors'])} {old['errors'][:5]}")
        for (name, answer), count in sorted(by_rule.items()):
            print(f"  condemned, {name}: {answer} {count}")
        for kind, answers in sorted(kinds.items()):
            print(f"  not condemned, {kind}: " + ", ".join(f"{a} {c}" for a, c in sorted(answers.items(), key=str)))
        fails += not n["condemned"]  # a predicate that finds nothing tests nothing
    if dump:
        dump.write_text(json.dumps(kept, indent=1))
    return fails
