"""Honest recordings with stands at the edges of station zones and beside junctions
(ingest_gen/edge_rides.py): no ride that the filter publishes is refused, and the server finds the
filter's own stations."""

import collections
import random

from ingest_gen.edge_rides import edge_rides, switch_rides
from ingest_ref import checks
from ingest_ref.recheck_ends import EndLimits
from ingest_ref.recheck_track import Limits, RideTrack, parts

from recheck_rides import refusals


def edge_stand_s(track) -> int:
    """The longest time between two gps samples of one part within 3 m of a zone's edge."""
    def at_an_edge(i):
        return bool(track.allowed_stations(i) - track.certain_stations(i))
    longest = 0
    for part in parts(track):
        near = [track.t[i] for i in part.samples if at_an_edge(i)]
        longest = max(longest, near[-1] - near[0] if near else 0)
    return longest


def test_no_honest_stand_at_an_edge_is_refused(g, cfg):
    lim, ends = Limits.load(cfg), EndLimits.load(cfg)
    seen, refused = collections.Counter(), []
    for seed in range(200):
        for ride in edge_rides(random.Random(970100000 + seed)):
            track = RideTrack.place(g, ride["samples"], lim)
            answer = checks.recheck(track, ends)
            if answer != (None, (ride["from_station"], ride["to_station"])):
                refused.append((seed, answer, refusals(track, ends)))
            longest = edge_stand_s(track)
            seen.update(["rides", *(f"over {s} s" for s in (30, 180) if longest > s)])
    print(seen, refused)
    assert refused == []
    assert seen["rides"] >= 50 and seen["over 30 s"] >= 15 and seen["over 180 s"] >= 5, seen


def test_no_honest_stand_beside_a_junction_is_refused(g, cfg):
    """Rule J: where samples keep two lines, the filter's own pair is always among those that count."""
    lim, ends = Limits.load(cfg), EndLimits.load(cfg)
    seen, refused = collections.Counter(), []
    for seed in range(200):
        for ride in switch_rides(random.Random(970300000 + seed)):
            track = RideTrack.place(g, ride["samples"], lim)
            answer = checks.recheck(track, ends)
            if answer != (None, (ride["from_station"], ride["to_station"])):
                refused.append((seed, answer, refusals(track, ends)))
            stops = [p.samples for p in parts(track) if track.t[p.samples[-1]] - track.t[p.samples[0]] > 100]
            seen["rides"] += 1
            seen["a stop over 100 s"] += bool(stops)
            seen["of it on two lines"] += any(len(track.kept[i]) > 1 for s in stops for i in s)
    print(seen, refused)
    assert refused == []
    assert seen["rides"] >= 100 and seen["a stop over 100 s"] >= 50 and seen["of it on two lines"] >= 10, seen
