"""Counts how often the generated rides reach the branches of the rules that changed in S3,
so that "none refused" says something. Wraps functions of the model in this process only.

usage: import cover before the rides are judged; cover.report() at the end."""
import collections

from kit import LIM  # first: sets the path

from ingest_ref import recheck_ends, recheck_legs  # noqa: E402
from ingest_ref.recheck_track import parts, stretches  # noqa: E402

SEEN = collections.Counter()


def _train_steps(ride, part, to_start, to_end, _f=recheck_legs._train_steps):
    ok = _f(ride, part, to_start, to_end)
    SEEN["C parts"] += 1
    SEEN["C parts that pass only as a track stop"] += not ok
    return ok


def _hold(path_m, _f=recheck_ends.hold_s):
    SEEN["A5 with hold above 0"] += _f(path_m) > 0
    return _f(path_m)


def _chain(ride, run, _f=recheck_ends._chain_to_a_group):
    fast, reached, bare = [], False, 0
    for i in run.inward:
        if ride.fast_field(i):
            fast.append(i)
            steps = [ride.step(min(a, b), max(a, b)) for a, b in zip(fast, fast[1:])]
            if len(fast) >= 3 and sum(s.metres for s in steps) + 6 * stretches(steps) >= 60:
                reached = True
                break
        else:
            fast, bare = [], bare + (ride.speed[i] is None)
    SEEN["B runs"] += 1
    SEEN["B ends at the ride's other end, no group"] += not reached
    SEEN["B chain with a sample without a speed"] += bare > 0
    SEEN["B group needs more than 3 samples"] += reached and len(fast) > 3
    return _f(ride, run)


def _rule_d(ride, _f=recheck_legs.rule_d):
    longest = 0
    for part in parts(ride):
        first = {}
        for i in part.samples:
            for station in ride.certain_stations(i):
                longest = max(longest, ride.t[i] - first.setdefault(station, ride.t[i]))
    SEEN["D rides with 150 to 180 s in a zone"] += 150 <= longest <= 180
    SEEN["rides with a sample on two lines"] += any(len(k) > 1 for k in ride.kept)
    SEEN["rides with a step under 3 s"] += any(b - a < 3 for a, b in zip(ride.t, ride.t[1:]))
    return _f(ride)


recheck_legs._train_steps = _train_steps
recheck_ends.hold_s = _hold
recheck_ends._chain_to_a_group = _chain
recheck_legs.rule_d = _rule_d
import ingest_ref.checks as _checks  # noqa: E402
_checks.rule_d = _rule_d


def report():
    print("   reached:", dict(sorted(SEEN.items())))
