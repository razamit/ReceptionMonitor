"""Honest rides with a stop or a crawl on open track (decision 24, ticket 0024, W04
re-check 2 N1), as hand-made cases on the real phone bundle.

Before the third fix round each of these lost a stretch or the whole ride: one slow
moment outside a station zone cut the leg. Each must now give the whole ride, with no
sample from a tick off the train, and pass the invariants and NI-4.

The train here starts from rest at the first station, may stop for a while or crawl
on open track, and stops at the last station; ticks every 5 s, no fix in tunnels.
`Driver` is also used by the walk grid of `gen/edge_track_walk.py`."""

from __future__ import annotations

import math

from privacy_ref.legs import station_at

from .edge_real import AIRPORT, NAVON
from .edge_recheck import BIN, COAST, HADERA_W, HOF, KH, NETANYA, Trace, expect
from .motion import Path

ATLIT = "atlit"
A1 = "a1"
CASES = []


def case(fn):
    CASES.append({"id": f"trackstop-{fn.__name__.replace('_', '-')}", "rule": "F5", "build": fn})
    return fn


def path_s(path, line, m):
    """Distance along the path of the first point (line, m) on it."""
    offset = 0.0
    for ln, a, b in path.pieces:
        lo, hi = min(a, b), max(a, b)
        if ln == line and lo <= m <= hi:
            return offset + abs(m - a)
        offset += hi - lo
    raise ValueError(f"{line} {m} not on the path")


class Driver:
    """A train on a path, second by second: accelerate at `accel`, cruise, brake at
    `brake` for every slower stretch ahead. Events: ("stop", s, seconds, wobble_m) stops
    the train at s for that long; ("crawl", s, speed, length) limits the speed from s on
    for that many metres. The stop's fixes wobble sideways by up to wobble_m (a phone at
    rest in a train) around `lateral`. v0, v_end: the speed at the start and at the end of
    the path, for a train that goes on over a curve the bundle lacks."""

    def __init__(self, tr, path, cruise=30.0, lateral=6.0, accel=0.6, brake=0.5, acc=8.0):
        self.tr, self.path, self.cruise, self.lateral = tr, path, cruise, lateral
        self.accel, self.brake, self.acc = accel, brake, acc

    def _fix(self, s, v, label="train", lateral=None):
        if self.path.tunnel_at(s, -150.0):
            self.tr.add(None, "tunnel")
            return
        line, m = self.path.pos(s)
        self.tr.at(line, m, self.lateral if lateral is None else lateral, label, 1, speed=v, acc=self.acc)

    def run(self, events=(), v0=0.0, v_end=0.0):
        stops = sorted((e[1], e[2], e[3]) for e in events if e[0] == "stop")
        crawls = [(e[1], e[2], e[3]) for e in events if e[0] == "crawl"]
        s, v = 0.0, v0
        while s < self.path.length - 0.01:
            targets = [(self.path.length, v_end)] + [(x, 0.0) for x, _, _ in stops if x > s]
            targets += [(c0, cv) for c0, cv, _ in crawls if c0 > s]
            allowed = min(math.sqrt(vt * vt + 2 * self.brake * max(0.0, x - s)) for x, vt in targets)
            limit = min([self.cruise] + [cv for c0, cv, ln in crawls if c0 <= s <= c0 + ln])
            v = max(0.5, min(v + self.accel, limit, allowed))
            if stops and s + v >= stops[0][0]:
                x, seconds, wobble = stops.pop(0)
                s, v = x, 0.0
                for k in range(int(seconds)):
                    w = wobble * math.sin(k * 0.37) if wobble else 0.0
                    self._fix(s, 0.0, lateral=self.lateral + w)
                continue
            s = min(self.path.length, s + v)
            self._fix(s, v)


def coast(m_from, m_to):
    return [(COAST, float(m_from), float(m_to))]


M = {HOF: 38821.0, ATLIT: 50138.0, BIN: 70688.0, HADERA_W: 81678.0, NETANYA: 95438.0}
A1_AIRPORT, A1_NAVON = 10942.0, 53899.0


def hof_navon(bundle):
    """Haifa Hof HaCarmel to Jerusalem Navon, the trigger ride (route haifa-jerusalem)."""
    return Path(bundle, coast(M[HOF], 120612.0) + [("ayalon", 13.0, 5760.0), (A1, 0.0, A1_NAVON)])


def ride(bundle, geom, pieces, events, cruise=30.0, back=None, acc=8.0):
    """Platform at the first station, the train, the arrival; `back` adds the return
    trip after a stay (events for it). Underground ends (the airport is not inside a
    tunnel range, Navon is) get no fix there."""
    tr = Trace(bundle)
    path = Path(bundle, pieces)
    first, last = path.pos(0.0), path.pos(path.length)
    tr.at(first[0], first[1], 8, "platform", 60)
    Driver(tr, path, cruise=cruise, acc=acc).run(events)
    _arrive(tr, path, last)
    if back is not None:
        rev = path.reversed()
        Driver(tr, rev, cruise=cruise, acc=acc).run(back)
        _arrive(tr, rev, rev.pos(rev.length))
    return tr.recording(geom)


def _arrive(tr, path, pos):
    if path.tunnel_at(path.length, -150.0):
        tr.add(None, "platform", 120)
    else:
        tr.at(pos[0], pos[1], 8, "platform", 120)


def stop_at(path, line, m, seconds, wobble=0.0):
    return ("stop", path_s(path, line, m), seconds, wobble)


def crawl_at(path, line, m, speed, length):
    return ("crawl", path_s(path, line, m), speed, length)


# ---- the four rides of re-check 2 N1 ------------------------------------------------
def _airport_navon(bundle, geom, ev, back_ev):
    pieces = [(A1, A1_AIRPORT, A1_NAVON)]
    p = Path(bundle, pieces)
    rec, labels = ride(bundle, geom, pieces, ev(p), cruise=44.0, back=back_ev(p.reversed()))
    return rec, labels, expect(labels, [(AIRPORT, NAVON), (NAVON, AIRPORT)])


@case
def airport_navon_and_back_signal_stop_60s(bundle, geom):
    """Re-check 2 N1: a 60 s stop on the open track at a1 km 16 each way (was one_station
    twice)."""
    return _airport_navon(bundle, geom, lambda p: [stop_at(p, A1, 16000.0, 60)],
                          lambda p: [stop_at(p, A1, 16000.0, 60)])


@case
def airport_navon_and_back_crawl_6mps_300m(bundle, geom):
    return _airport_navon(bundle, geom, lambda p: [crawl_at(p, A1, 16000.0, 6.0, 300.0)],
                          lambda p: [crawl_at(p, A1, 16000.0, 6.0, 300.0)])


def _netanya_hadera(bundle, geom, ev):
    pieces = coast(M[NETANYA], M[HADERA_W])
    rec, labels = ride(bundle, geom, pieces, ev(Path(bundle, pieces)))
    return rec, labels, expect(labels, [(NETANYA, HADERA_W)])


@case
def netanya_hadera_west_signal_stop_60s(bundle, geom):
    return _netanya_hadera(bundle, geom, lambda p: [stop_at(p, COAST, 88000.0, 60)])


@case
def netanya_hadera_west_crawl_6mps_300m(bundle, geom):
    return _netanya_hadera(bundle, geom, lambda p: [crawl_at(p, COAST, 88000.0, 6.0, 300.0)])


def _hof_hadera(bundle, geom, ev, cruise):
    pieces = coast(M[HOF], M[HADERA_W])
    rec, labels = ride(bundle, geom, pieces, ev(Path(bundle, pieces)), cruise=cruise)
    return rec, labels, expect(labels, [(HOF, HADERA_W)])


for _v in (30, 36):
    def _fn(bundle, geom, v=_v):
        return _hof_hadera(bundle, geom, lambda p: [stop_at(p, COAST, 60000.0, 20)], float(v))
    _fn.__name__ = f"hof_hadera_west_{_v}mps_signal_stop_20s"
    case(_fn)

    def _fn(bundle, geom, v=_v):
        return _hof_hadera(bundle, geom, lambda p: [crawl_at(p, COAST, 60000.0, 7.5, 300.0)], float(v))
    _fn.__name__ = f"hof_hadera_west_{_v}mps_crawl_7_5mps_300m"
    case(_fn)


def _hof_navon(bundle, geom, ev):
    p = hof_navon(bundle)
    rec, labels = ride(bundle, geom, p.pieces, ev(p), cruise=36.0)
    return rec, labels, expect(labels, [(HOF, NAVON)])


@case
def hof_navon_whole(bundle, geom):
    """The trigger ride with no stop on the way: Hof HaCarmel to Navon in one ride."""
    return _hof_navon(bundle, geom, lambda p: [])


@case
def hof_navon_crawl_6mps_300m_after_airport(bundle, geom):
    """Re-check 2 N1: 6 m/s for 300 m after the airport ended the ride at the airport."""
    return _hof_navon(bundle, geom, lambda p: [crawl_at(p, A1, 16000.0, 6.0, 300.0)])


@case
def hof_navon_three_signal_stops(bundle, geom):
    """Stops of 60 s between Atlit and Binyamina, 240 s before Netanya (wobble 12 m, a
    phone at rest), 90 s after the airport."""
    return _hof_navon(bundle, geom, lambda p: [stop_at(p, COAST, 60000.0, 60),
                                               stop_at(p, COAST, 92000.0, 240, 12.0),
                                               stop_at(p, A1, 16000.0, 90)])


@case
def hof_navon_signal_stop_475s(bundle, geom):
    """A stop just under f5_track_stop_max_s (the leg spans the stop from the last
    moving fix before it to the first after it, so the dwell itself is shorter)."""
    return _hof_navon(bundle, geom, lambda p: [stop_at(p, COAST, 60000.0, 440)])


@case
def hof_navon_signal_stop_noisy_acc_30(bundle, geom):
    """A 120 s stop with accuracy 30 m and the fixes 6 to 36 m beside the track."""
    p = hof_navon(bundle)
    tr = Trace(bundle)
    tr.at(COAST, M[HOF], 8, "platform", 60)
    s0 = path_s(p, COAST, 60000.0)
    Driver(tr, p.sub(0.0, s0), cruise=36.0).run()
    for k in range(120):
        tr.at(COAST, 60000.0, 21.0 + 15.0 * math.sin(k * 0.37), "train", 1, acc=30.0)
    Driver(tr, p.sub(s0, p.length), cruise=36.0).run()
    _arrive(tr, p, p.pos(p.length))
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(HOF, NAVON)])


# ---- controls: a stop the rule must still cut ----------------------------------------
@case
def hof_navon_signal_stop_600s_splits(bundle, geom):
    """Over f5_track_stop_max_s: cut, as before the round. The stretch between Atlit and
    Binyamina is lost and the rest gives Hof HaCarmel to Atlit (too short: no ride) and
    Binyamina to Navon."""
    rec, labels, _ = _hof_navon(bundle, geom, lambda p: [stop_at(p, COAST, 60000.0, 600)])
    return rec, labels, expect(labels, [(BIN, NAVON)])


@case
def netivot_beer_sheva_crawl_over_junction_splits(bundle, geom):
    """An honest crawl (6 m/s for 600 m) over the junction of negev-west (its km 60.9) and
    south (its km 74.6): a track stop is on one line, so it is cut. No zone of negev-west
    lies between the two m values, so only the one-line condition sees it. The price is
    the ride after Ofakim: the rest, Beer Sheva North to Center, is too short alone."""
    pieces = [("negev-west", 32161.0, 60948.0), ("south", 74605.0, 86728.0)]
    crawl = ("crawl", 60948.0 - 32161.0 - 300.0, 6.0, 600.0)
    rec, labels = ride(bundle, geom, pieces, [crawl])
    return rec, labels, expect(labels, [("netivot", "ofakim")])


@case
def kiryat_haim_home_in_zone_240s_then_car(bundle, geom):
    """Re-check 2 N2: off at Kiryat Haim, 240 s at a home inside its zone (m 21100, 60 m
    from the track), then a car at 12 m/s through Kiryat Motzkin's zone. The stop splits
    the leg after 180 s, so nothing from the home is published (it was 48 samples)."""
    tr = Trace(bundle)
    tr.at(COAST, M[HOF], 8, "platform", 60)
    Driver(tr, Path(bundle, coast(M[HOF], 21416.0))).run()
    tr.at(COAST, 21100.0, 60, "home", 240)
    tr.move(Path(bundle, coast(21100.0, 17500.0)), 12.0, 20, "vehicle")
    tr.at(COAST, 17500.0, 300, "vehicle", 300)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(HOF, KH)])


# ---- older defects of ticket 0024 -----------------------------------------------------
def _seed_case(seed, pairs):
    """A generated trace of the re-check (N4), by its seed. The last two go on by car
    from the station through the next zone (plan section 4), so walk samples are allowed,
    but only inside a station zone."""
    def fn(bundle, geom):
        from .scenarios import World, build_trace
        truth = {}
        rec, _ = build_trace(World(bundle, geom), seed, truth=truth)
        labels = truth["labels"]

        def check(r):
            stray = [s for x in r["rides"] for s in x["samples"]
                     if labels[s["tick"]] in ("walk", "home", "indoors")
                     and station_at(bundle, (s["line"], s["m"])) is None]
            return [(x["from_station"], x["to_station"]) for x in r["rides"]] == pairs and not stray
        return rec, labels, check
    fn.__name__ = f"recheck2_seed_{seed}"
    case(fn)


HAMIFRATZ = "hamifratz-central"
_seed_case(14488000, [("ahihud", "kiryat-haim"), ("hutzot-hamifratz", "ahihud"),
                      ("hutzot-hamifratz", "haifa-bat-galim")])
_seed_case(64808000, [("ashdod", "beer-yaakov"), ("beer-yaakov", "ashdod")])
_seed_case(21720000, [("yokneam", "haifa-center")])
_seed_case(31676000, [("haifa-bat-galim", "migdal-haemek")])


@case
def hamifratz_two_ids_platform_then_car(bundle, geom):
    """Yokneam to HaMifratz Central on the Emek line, 150 s on foot on the platform, a car
    at 14 m/s beside the coast line towards Hof HaCarmel that parks before the next
    station. HaMifratz has an id per line; as two stations the ride ended at the second
    one and held the platform. It is one place: the ride ends there (params
    `f6_same_place`)."""
    yok = next(float(on["m"]) for st in bundle.stations if st.id == "yokneam" for on in st.on if on["line"] == "emek")
    tr = Trace(bundle)
    tr.at("emek", yok, 8, "platform", 60)
    Driver(tr, Path(bundle, [("emek", yok, 206.0)])).run()
    tr.at("emek", 206.0, 12, "walk", 150, speed=0.5)
    tr.move(Path(bundle, [(COAST, 26100.0, 27200.0)]), 14.0, 12, "vehicle")
    tr.at(COAST, 27200.0, 300, "vehicle", 300)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [("yokneam", HAMIFRATZ)])


def build(c, bundle, geom):
    return c["build"](bundle, geom)
