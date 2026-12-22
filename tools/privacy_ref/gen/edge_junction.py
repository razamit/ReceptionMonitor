"""Rides over the junctions of the real bundle (ticket 0028): a train that passes a
junction where two lines run side by side has not turned around, whatever the recording
holds before the ride (SPEC.md, "Progress P").

`clean_rides` gives every route of the bundle both ways, first to last station of the
route; the tests run all of them. CASES, stored as fixtures, holds the two that were
split at Tel Aviv HaHagana before the rule and the three seeds of the ticket."""

from __future__ import annotations

from privacy_ref.legs import station_at

from .edge_recheck import OFF_TRAIN, expect
from .edge_track_stop import ride
from .motion import Path, route_paths

CASES = []
# routes.json starts this route after Beer Sheva North and ends it before Dimona
DIMONA = [("south", 81148.0, 82859.0), ("dimona", 0.0, 34908.0)]


def clean_rides(bundle, geom):
    """[(route id, first station, last station, stretches)], every route both ways."""
    out = []
    for rid, path in route_paths(bundle, geom):
        path = path if len(path.stops) >= 2 else Path(bundle, DIMONA)
        for way in (path, path.reversed()):
            (s0, first), (s1, last) = way.stops[0], way.stops[-1]
            out.append((rid, first, last, way.sub(s0, s1).pieces))
    return out


def _clean(first, last):
    def fn(bundle, geom):
        pieces = next(p for _, a, b, p in clean_rides(bundle, geom) if (a, b) == (first, last))
        rec, labels = ride(bundle, geom, pieces, [])
        return rec, labels, expect(labels, [(first, last)])
    CASES.append({"id": f"junction-clean-{first}-{last}", "rule": "F5", "build": fn})


_clean("beer-sheva-north", "akko")
_clean("beer-sheva-north", "ahihud")


def _seed_case(seed, pairs):
    """A generated trace that failed NI-4 (ticket 0028), with the rides it must give. No
    sample may come from off the train outside a station zone."""
    def fn(bundle, geom):
        from .scenarios import World, build_trace
        truth = {}
        rec, _ = build_trace(World(bundle, geom), seed, truth=truth)
        labels = truth["labels"]

        def check(r):
            stray = [s for x in r["rides"] for s in x["samples"]
                     if labels[s["tick"]] in OFF_TRAIN and station_at(bundle, (s["line"], s["m"])) is None]
            return [(x["from_station"], x["to_station"]) for x in r["rides"]] == pairs and not stray
        return rec, labels, check
    CASES.append({"id": f"junction-seed-{seed}", "rule": "F5", "build": fn})


_seed_case(9217000, [("tel-aviv-savidor", "kfar-chabad"), ("kfar-chabad", "tel-aviv-savidor")])
_seed_case(77787000, [("yokneam", "hamifratz-central"), ("haifa-center", "haifa-hof-hacarmel"),
                      ("haifa-hof-hacarmel", "yokneam")])
_seed_case(65001000, [("tel-aviv-hahagana", "ben-gurion-airport")])
