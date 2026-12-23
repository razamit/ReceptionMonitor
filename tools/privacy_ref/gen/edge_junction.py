"""Rides over the junctions of the real bundle (ticket 0028): a train that passes a
junction where two lines run side by side has not turned around, whatever the recording
holds before the ride (SPEC.md, "Progress P").

`clean_rides` gives every route of the bundle both ways, first to last station of the
route; the tests run all of them. `change_trains` is the opposite: a rider who gets off
at a station near a junction and takes a train back the way it came, on the same line or
on the line beside it. That turn-around must be seen when the phone has a fix at the
station. TWO_LINES and ONE_LINE list the journeys the tests run. Trains that turn off over
a curve the bundle lacks are in `gen/edge_turnoff.py`.

CASES, stored as fixtures: the two clean rides that were split at Tel Aviv HaHagana
before the rule, the three seeds of the ticket, changes of train and turn-offs."""

from __future__ import annotations

from privacy_ref.legs import station_at

from .edge_recheck import OFF_TRAIN, Trace, expect
from .edge_track_stop import Driver, ride
from .edge_turnoff import ride as turn_off_ride
from .edge_turnoff import turn_offs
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


# ---- a rider who turns back at a station near a junction ------------------------------
HAHAGANA, TAU, HAMIFRATZ = "tel-aviv-hahagana", "tel-aviv-university", "hamifratz-central"
AIRPORT, YAVNE_W = "ben-gurion-airport", "yavne-west"
# (from, change at, to): in on one line of the junction, out on the other
TWO_LINES = [
    (AIRPORT, HAHAGANA, YAVNE_W), (YAVNE_W, HAHAGANA, AIRPORT),
    ("ramla", HAHAGANA, YAVNE_W), (YAVNE_W, HAHAGANA, "kfar-chabad"),
    ("yokneam", HAMIFRATZ, "akko"), ("akko", HAMIFRATZ, "yokneam"),
    ("netanya", TAU, "rosh-haayin-north"), ("rosh-haayin-north", TAU, "netanya"),
]
# in and out on the same line
ONE_LINE = [
    (HAHAGANA, AIRPORT, HAHAGANA), (HAHAGANA, "ramla", HAHAGANA), (HAHAGANA, "lod", HAHAGANA),
    ("ashdod", "rehovot", "ashdod"), ("herzliya", "holon-junction", "herzliya"),
    ("haifa-hof-hacarmel", "kiryat-motzkin", "haifa-hof-hacarmel"),
    ("beit-yehoshua", "herzliya", "beit-yehoshua"), ("lehavim-rahat", "beer-sheva-north", "lehavim-rahat"),
    (HAHAGANA, "petah-tikva-segula", HAHAGANA), ("lehavim-rahat", "beer-sheva-center", "lehavim-rahat"),
]


def _way(bundle, a, b):
    """The shortest way between two stations. The two ids of HaMifratz are one place."""
    def entries(sid):
        return [(on["line"], float(on["m"])) for st in bundle.stations
                if st.id in (sid, f"{sid}-emek") for on in st.on]
    ways = [w for x in entries(a) for w in bundle.shortest(x, entries(b)).values() if w[1]]
    return Path(bundle, min(ways)[1])


class DarkDriver(Driver):
    """A train without a fix over the first or the last `dark` metres of its path."""

    def __init__(self, tr, path, dark, at_end):
        super().__init__(tr, path)
        self.dark, self.at_end = dark, at_end

    def _fix(self, s, v, label="train", lateral=None):
        if self.dark and (self.path.length - s if self.at_end else s) <= self.dark:
            self.tr.add(None, "tunnel")
        else:
            super()._fix(s, v, label, lateral)


def change_trains(bundle, geom, a, station, b, seconds=60, dark=0.0):
    """(recording, labels, tick in the middle of the change): platform at a, the train to
    `station`, `seconds` on the platforms there, a train to b. dark: no fix within so many
    metres of track of the station."""
    way_in, way_out = _way(bundle, a, station), _way(bundle, station, b)
    tr = Trace(bundle)

    def stand(pos, secs, hidden=False):
        if hidden or any(lo <= pos[1] <= hi for lo, hi in bundle.by_id[pos[0]].tunnels):
            tr.add(None, "platform", secs)
        else:
            tr.at(*pos, 8, "platform", secs)

    stand(way_in.pos(0.0), 60)
    DarkDriver(tr, way_in, dark, True).run()
    middle = (len(tr.sec) + seconds // 2) // 5
    stand(way_in.pos(way_in.length), seconds // 2, dark > 0)
    stand(way_out.pos(0.0), seconds - seconds // 2, dark > 0)
    DarkDriver(tr, way_out, dark, False).run()
    stand(way_out.pos(way_out.length), 120)
    rec, labels = tr.recording(geom)
    return rec, labels, middle


def _change(name, journey, pairs, **kw):
    def fn(bundle, geom):
        rec, labels, _ = change_trains(bundle, geom, *journey, **kw)
        return rec, labels, expect(labels, pairs)
    CASES.append({"id": f"junction-change-{name}", "rule": "F5", "build": fn})


_change("hahagana", (AIRPORT, HAHAGANA, YAVNE_W), [(AIRPORT, HAHAGANA), (HAHAGANA, YAVNE_W)])
_change("hamifratz", ("yokneam", HAMIFRATZ, "akko"), [("yokneam", HAMIFRATZ), (HAMIFRATZ, "akko")])
# the known gap: no fix for 1.5 km on both sides of the change, so it looks like a turn-off
_change("hahagana-no-fix", (AIRPORT, HAHAGANA, YAVNE_W), [(AIRPORT, YAVNE_W)], seconds=120, dark=1500.0)


def _turn_off(k_line, l_line, dark):
    def fn(bundle, geom):
        k, l = next(x for x in turn_offs(bundle) if (x[0][0], x[1][0]) == (k_line, l_line))
        rec, labels, first, last = turn_off_ride(bundle, geom, k, l, 300, dark)
        return rec, labels, expect(labels, [(first, last)])
    CASES.append({"id": f"junction-turnoff-{k_line}-{l_line}{'-no-fix' if dark else ''}", "rule": "F5", "build": fn})


_turn_off("harishonim", "rehovot", False)
_turn_off("karmiel", "coast", True)
_turn_off("modiin", "a1", True)  # ends underground: F7 takes its heading from the orientation
