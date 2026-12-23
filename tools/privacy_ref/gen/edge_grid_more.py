"""Grids around the other traces of the W04 re-check (docs/reviews/W04-review.md,
"Re-check (2026-12-22)"), on the real phone bundle. gen/edge_grid.py holds the finding 1
grid; these widen findings 2, R1 and R3 around the reviewer's single traces:

- walk_on (R1): off at Kiryat Haim and on along the track on foot, at a run or on a
  bike, past Kiryat Motzkin's zone or not, then away from the line, a stay or Stop.
  Speeds stay below f4_min_speed_mps (8): a bike at train speed along the track to the
  next station is the known limit of plan section 4 (docs/reports/W04.md).
- dark_then_fix (R1): off at Kiryat Haim or Savidor, minutes without a fix, then a fix
  beside the track somewhere along the line.
- break (R1): a break of journey at Binyamina, near or far, with or without fixes,
  then the next train to Hadera West.
- vehicle (R3): a bus or car after the train to Paatei Modiin, at 7.5 to 22 m/s, that
  drops the rider off, loses its fix at speed or parks.
- navon (finding 2): Ben Gurion Airport to Navon with 0, 20 or 40 percent of fixes
  without speed, 20 seeds each, then no fix or a walk above Tunnel 4.

Each trace must publish no sample from a tick labelled walk, home, indoors or vehicle,
end no ride at a station the rider never went to, pass the invariants and NI-4."""

from __future__ import annotations

import itertools
import multiprocessing
import random

from privacy_ref.geo import Bundle
from privacy_ref.legs import station_at
from privacy_ref.model import filter_recording
from privacy_ref.paths import WORKERS, bundle_path
from privacy_ref.properties import check_invariants, ni4

from .edge_real import AIRPORT, MC, NAVON, PM, _pm_route, _stop
from .edge_recheck import (AYALON, BIN, COAST, HADERA_W, HAHAGANA, HOF, KH, MODIIN, NETANYA,
                           OFF_TRAIN, SAVIDOR, Trace, coast_path, netanya_savidor)
from .motion import Path

STRIDE = 20
GRIDS = {}


def grid(name, *axes):
    def deco(fn):
        GRIDS[name] = (list(itertools.product(*axes)), fn)
        return fn
    return deco


@grid("walk_on", [1.4, 2.5, 3.5, 5.0, 6.0, 7.0, 7.9], [5, 10, 20, 40], [300, 916, 2000, 4000],
      ["away", "stay", "stop"])
def walk_on(bundle, geom, speed, lateral, dist, end):
    tr = Trace(bundle)
    tr.at(COAST, 38821, 8, "platform", 60)
    tr.train(coast_path(bundle, 38821, 21416))
    tr.at(COAST, 21416, 8, "platform", 20)
    m_end = 21416 - dist
    tr.move(coast_path(bundle, 21416, m_end), speed, lateral, "walk")
    if end == "away":
        tr.side(COAST, m_end, lateral, 400, "walk")
    elif end == "stay":
        tr.at(COAST, m_end, lateral, "home", 300)
    return tr.recording(geom), {HOF, KH}


@grid("dark_then_fix", ["kh", "savidor"], [60, 300, 600, 1200], [0, 1, 2, 3], [10, 40, 90], [30, 300])
def dark_then_fix(bundle, geom, origin, dark_s, place, lateral, stay_s):
    tr = Trace(bundle)
    if origin == "kh":
        tr.at(COAST, 38821, 8, "platform", 60)
        tr.train(coast_path(bundle, 38821, 21416))
        line, m, journey = COAST, [20910, 19500, 17000, 23000][place], {HOF, KH}
    else:
        tr.at(COAST, 95438, 8, "platform", 60)
        tr.train(netanya_savidor(bundle))
        line, m, journey = AYALON, [3600, 5000, 8800, 1000][place], {NETANYA, SAVIDOR}
    tr.add(None, "walk", dark_s)
    tr.at(line, m, lateral, "home", stay_s)
    return tr.recording(geom), journey


@grid("break", [0, 200, 500, 987], [60, 300, 540, 720, 1500], [(15, 8.0), (60, 8.0), (125, 30.0)],
      [True, False])
def break_of_journey(bundle, geom, walk_m, stay_s, place, walk_fix):
    lateral, acc = place
    tr = Trace(bundle)
    tr.at(COAST, 38821, 8, "platform", 60)
    tr.train(coast_path(bundle, 38821, 70688))
    tr.at(COAST, 70688, 8, "platform", 20)
    m_far = 70688 + walk_m
    if walk_m:
        if walk_fix:
            tr.move(coast_path(bundle, 70688, m_far), 1.4, 15, "walk")
        else:
            tr.add(None, "walk", int(walk_m / 1.4))
    if walk_fix:
        tr.side(COAST, m_far, 15, lateral, "walk", acc=acc)
        tr.at(COAST, m_far, lateral, "indoors" if acc > 8 else "home", stay_s, acc=acc)
        tr.side(COAST, m_far, lateral, 15, "walk", acc=acc)
    else:
        tr.add(None, "walk", int(lateral / 1.4))
        tr.add(None, "indoors", stay_s)
        tr.add(None, "walk", int(lateral / 1.4))
    if walk_m:
        if walk_fix:
            tr.move(coast_path(bundle, m_far, 70688), 1.4, 15, "walk")
        else:
            tr.add(None, "walk", int(walk_m / 1.4))
    tr.at(COAST, 70688, 8, "platform", 120)
    tr.train(coast_path(bundle, 70688, 81678))
    tr.at(COAST, 81678, 8, "platform", 60)
    return tr.recording(geom), {HOF, BIN, HADERA_W}


@grid("vehicle", [20, 80, 200], [7.5, 9.0, 12.0, 16.0, 22.0],
      [("bus", 3000), ("bus", 5600), ("lost", 3000), ("lost", 4000), ("lost", 4500), ("lost", 5600),
       ("parks_far", 4000), ("parks_near", 4000)])
def vehicle(bundle, geom, dwell_s, speed, what):
    kind, m_to = what
    path = _pm_route(bundle, geom)
    d_pm = _stop(path, PM)
    tr = Trace(bundle)
    tr.at(*path.pos(_stop(path, HAHAGANA)), 8, "platform", 60)
    tr.train(path.sub(_stop(path, HAHAGANA), d_pm))
    tr.at(MODIIN, 2098, 8, "platform", dwell_s)
    tr.move(Path(bundle, [(MODIIN, 2098.0, float(m_to))]), speed, 20, "vehicle")
    if kind == "bus":
        tr.side(MODIIN, m_to, 20, 600, "walk")
    elif kind == "lost":
        tr.add(None, "vehicle", 900)
    elif kind == "parks_far":
        tr.side(MODIIN, m_to, 20, 126, "vehicle", speed=speed, acc=30.0)
        tr.at(MODIIN, m_to, 126, "vehicle", 600, acc=30.0)
        tr.add(None, "home", 900)
    else:
        tr.at(MODIIN, m_to, 20, "vehicle", 20)
        tr.add(None, "home", 900)
    return tr.recording(geom), {HAHAGANA, PM}


@grid("navon", [0.0, 0.2, 0.4], range(20), ["dark", "walk_above"])
def navon(bundle, geom, missing, seed, after):
    tr = Trace(bundle)
    tr.at("a1", 10942, 8, "platform", 60)
    tr.train(Path(bundle, [("a1", 10942.0, 53899.0)]), cruise=44.0)
    tr.add(None, "platform", 180)
    if after == "walk_above":
        tr.move(Path(bundle, [("a1", 53700.0, 51700.0)]), 1.4, 30, "walk")
    rec, labels = tr.recording(geom)
    rng = random.Random(seed)
    for t in rec["ticks"]:
        if "fix" in t and rng.random() < missing:
            t["fix"]["speed_mps"] = -1
    return (rec, labels), {AIRPORT, NAVON}


def points():
    """[(grid, index, params)] over every grid."""
    return [(g, i, pt) for g, (pts, _) in GRIDS.items() for i, pt in enumerate(pts)]


def name(g, i, pt):
    return f"grid-{g.replace('_', '-')}-{i:03d}"


def build(g, pt, bundle, geom):
    (rec, labels), journey = GRIDS[g][1](bundle, geom, *pt)
    return rec, labels, journey


def check(rec, labels, journey, res, bundle, params, debug):
    bad = []
    for r in res["rides"]:
        if not {r["from_station"], r["to_station"]} <= journey:
            bad.append(f"ride {r['from_station']}-{r['to_station']} not on the journey")
    if MC in journey:
        bad.append("modiin-center in a journey")
    off = [s["tick"] for r in res["rides"] for s in r["samples"]
           if labels[s["tick"]] in OFF_TRAIN and not _in_journey_zone(bundle, s, journey)]
    if off:
        bad.append(f"{len(off)} off-train samples from tick {off[0]}")
    bad += check_invariants(rec, bundle, params, res)
    if res["rides"]:
        bad += ni4(rec, bundle, params, res, debug)
    return bad


def _in_journey_zone(bundle, s, journey):
    """A real fix inside the zone of a station of the journey shows only that station:
    a rider there looks like a train standing at it (SPEC.md F5)."""
    return s["loc_source"] == "gps" and station_at(bundle, (s["line"], s["m"])) in journey


_W = {}


def _init(geom, params):
    _W.update(bundle=Bundle.load(bundle_path(geom)), geom=geom, params=params)


def _one(j):
    g, i, pt = points()[j]
    bundle, geom, params = _W["bundle"], _W["geom"], _W["params"]
    rec, labels, journey = build(g, pt, bundle, geom)
    debug = []
    res = filter_recording(rec, bundle, params, None, debug)
    rides = tuple((r["from_station"], r["to_station"]) for r in res["rides"])
    return j, check(rec, labels, journey, res, bundle, params, debug), rides


def check_all(geom, params, workers=WORKERS):
    """Run every point; returns (failures [(name, problems)], {grid: {ride pairs: count}})."""
    pts = points()
    fails, pairs = [], {}
    with multiprocessing.get_context("fork").Pool(workers, _init, (geom, params)) as pool:
        for j, bad, rides in pool.imap_unordered(_one, range(len(pts)), chunksize=10):
            g, i, pt = pts[j]
            if bad:
                fails.append((name(g, i, pt), bad))
            per = pairs.setdefault(g, {})
            per[rides] = per.get(rides, 0) + 1
    return sorted(fails), pairs


def fixture_points(offset=0):
    pts = points()
    return [pts[j] for j in range(offset, len(pts), STRIDE)]
