"""Walks along the track after a train (decision 24, third W04 fix round): the track stop
rule must not join a walk beside the track to the train. A rider leaves a train only at
a station, so every walk here starts at a station S after a train from Haifa Hof
HaCarmel, at five places.

Kinds (walk at 1, 1.5 or 2 m/s for 120, 300, 440 or 600 s, 10 or 25 m beside the track):
- `on_stop`: platform, walk on out of the zone, then on beside the track, Stop.
- `on_car<v>`: the same, then a car at v m/s beside the track for 3 km, then parked away.
- `dark_on_car<v>`: no fix from 40 s before the arrival until the walk leaves the zone,
  then the walk outside it and the car.
- `dark_back_car<v>`: as `dark_on`, but the walk goes back along the track towards Hof
  HaCarmel (out of the zone on the arrival side), then the car goes on through S.
- `far_dark_back_car<v>`: as `dark_back`, but the fix is lost 5 km before the arrival (a
  phone in a bag): the step from the last train fix to the first walk fix, still before
  S's zone, then has the speed of a train.
- `between_trains`: walk on out of the zone and back, then the next train from S.
Every trace must give no sample from a walk, home or vehicle tick (a real fix inside S's
zone is allowed: there a rider looks like a train standing at S), no ride other than Hof
HaCarmel to S (and S to the next station after `between_trains`), and pass the
invariants and NI-4.

`measure()` counts the residual, which is not a pass or a fail: a car at 20 m/s beside
the track from inside S's zone, a walk (or 0 m/s: a home) on open track, the car on to
the next zones. A vehicle at train speed between two zones is published (plan section
4); with track stops its stop can be too, up to f5_track_stop_max_s. A train rider who
walked on open track between two trains would look the same."""

from __future__ import annotations

import itertools
import multiprocessing

from privacy_ref.geo import Bundle
from privacy_ref.legs import station_at
from privacy_ref.model import filter_recording
from privacy_ref.paths import WORKERS, bundle_path
from privacy_ref.properties import check_invariants, ni4

from .edge_recheck import BIN, COAST, HADERA_W, HOF, KH, NETANYA, OFF_TRAIN, Trace
from .edge_track_stop import ATLIT, M, Driver
from .motion import Path

M_KH = 21416.0
PLACES = {  # S: (m of S, direction of travel on the coast line from Hof HaCarmel, next station)
    KH: (M_KH, -1, "kiryat-motzkin"),
    ATLIT: (M[ATLIT], 1, BIN),
    BIN: (M[BIN], 1, "caesarea-pardes-hana"),
    HADERA_W: (M[HADERA_W], 1, NETANYA),
    NETANYA: (M[NETANYA], 1, "netanya-sapir"),
}
KINDS = ["on_stop", "on_car12", "on_car20", "dark_on_car12", "dark_on_car20", "dark_back_car12",
         "dark_back_car20", "far_dark_back_car12", "far_dark_back_car20", "between_trains"]
SPEEDS, SECONDS, LATERALS = (1.0, 1.5, 2.0), (120, 300, 440, 600), (10.0, 25.0)
RESIDUAL = list(itertools.product(sorted(PLACES), ["car_walk_car"], (0.0, 1.0, 2.0), (120, 300, 440, 480, 600),
                                  (10.0, 25.0, 35.0)))
STRIDE = 23  # not a divisor of the 24 speed, time and distance combinations of a kind
_W = {}


def points():
    return list(itertools.product(sorted(PLACES), KINDS, SPEEDS, SECONDS, LATERALS))


def name(i, pt):
    place, kind, v, sec, lat = pt
    speed = f"{v:g}".replace(".", "p")
    return f"trackwalk-{i:03d}-{place}-{kind.replace('_', '-')}-v{speed}-{sec}s-{lat:g}m"


def _zone(bundle, sid):
    st = next(s for s in bundle.stations if s.id == sid)
    return next(on["zone_m"] for on in st.on if on["line"] == COAST)


def _walk(tr, bundle, m_from, direction, speed, seconds, lateral, dark_until=None):
    """Walk along the coast line; no fix while dark_until(m) holds."""
    for k in range(int(seconds)):
        m = m_from + direction * speed * k
        if dark_until is not None and dark_until(m):
            tr.add(None, "walk")
        else:
            tr.at(COAST, m, lateral, "walk", 1, speed=speed)
    return m_from + direction * speed * seconds


def _car(tr, m_from, direction, speed, length):
    m_to = m_from + direction * length
    tr.move(Path(tr.bundle, [(COAST, m_from, m_to)]), speed, 20, "vehicle")
    tr.at(COAST, m_to, 300, "vehicle", 300)  # parked away from the line (off)


def build(pt, bundle, geom):
    place, kind, v, sec, lat = pt
    m_s, d, nxt = PLACES[place]
    lo, hi = _zone(bundle, place)
    if kind == "car_walk_car":
        return _car_walk_car(bundle, geom, place, v, sec, lat)
    tr = Trace(bundle)
    tr.at(COAST, M[HOF], 8, "platform", 60)
    train = Path(bundle, [(COAST, M[HOF], m_s)])
    journey = {sid for _, sid in train.stops}
    in_zone = lambda m: lo <= m <= hi  # noqa: E731
    Driver(tr, train, cruise=30.0).run()
    if "dark" in kind:
        dark_s = 40 if kind.startswith("dark") else 200  # 200 s: 5 km at 30 m/s and the braking
        for k in range(len(tr.sec) - dark_s, len(tr.sec)):
            tr.sec[k] = None
        tr.add(None, "platform", 30)
    else:
        tr.at(COAST, m_s, 8, "platform", 30)
    out_on = abs((hi if d > 0 else lo) - m_s) / v  # seconds to walk out of the zone onward
    out_back = abs((lo if d > 0 else hi) - m_s) / v
    car = int(kind[-2:]) if "car" in kind else 0
    if kind in ("on_stop", "on_car12", "on_car20"):
        end = _walk(tr, bundle, m_s, d, v, out_on + sec, lat)
    elif kind.startswith("dark_on"):
        end = _walk(tr, bundle, m_s, d, v, out_on + sec, lat, in_zone)
    elif "dark_back" in kind:
        end = _walk(tr, bundle, m_s, -d, v, out_back + sec, lat, in_zone)
    else:  # between_trains: out of the zone, back to the platform, the next train on
        far = _walk(tr, bundle, m_s, d, v, out_on + sec // 2, lat)
        _walk(tr, bundle, far, -d, v, out_on + sec // 2, lat)
        tr.at(COAST, m_s, 8, "platform", 60)
        nxt_m = float(next(on["m"] for s in bundle.stations if s.id == nxt for on in s.on if on["line"] == COAST))
        onward = Path(bundle, [(COAST, m_s, nxt_m)])
        Driver(tr, onward, cruise=25.0).run()
        tr.at(COAST, nxt_m, 8, "platform", 60)
        journey |= {sid for _, sid in onward.stops}
        end = None
    if car:
        _car(tr, end, d, float(car), 3000.0)
    rec, labels = tr.recording(geom)
    return rec, labels, journey


def _open_gap(bundle, place):
    """(m, m_to): the middle of the longest stretch without a station zone from S on (S's
    zone to 40 km), and the next zone after it plus 1 km."""
    m_s, d, _ = PLACES[place]
    zones = sorted(tuple(on["zone_m"]) for st in bundle.stations for on in st.on if on["line"] == COAST)
    gaps = [(b[0] - a[1], a[1], b[0]) for a, b in zip(zones, zones[1:])
            if (a[1] > m_s if d > 0 else b[0] < m_s) and abs(a[1] - m_s) < 40000]
    _, lo, hi = max(gaps)
    return (lo + hi) / 2, (hi + 1000.0 if d > 0 else lo - 1000.0)


def _car_walk_car(bundle, geom, place, v, sec, lat):
    m_s, d, _ = PLACES[place]
    m_walk, m_to = _open_gap(bundle, place)
    tr = Trace(bundle)
    tr.at(COAST, m_s, 20, "vehicle", 60)
    tr.move(Path(bundle, [(COAST, m_s, m_walk)]), 20.0, 20, "vehicle")
    end = _walk(tr, bundle, m_walk, d, v, sec, lat)
    _car(tr, end, d, 20.0, abs(m_to - end))
    rec, labels = tr.recording(geom)
    return rec, labels, {place}


def check(rec, labels, journey, res, bundle, params, debug):
    bad = []
    for r in res["rides"]:
        if not {r["from_station"], r["to_station"]} <= journey:
            bad.append(f"ride {r['from_station']}-{r['to_station']} not on the journey")
    off = [s["tick"] for r in res["rides"] for s in r["samples"]
           if labels[s["tick"]] in OFF_TRAIN
           and not (s["loc_source"] == "gps" and station_at(bundle, (s["line"], s["m"])) in journey)]
    if off:
        bad.append(f"{len(off)} off-train samples from tick {off[0]}")
    bad += check_invariants(rec, bundle, params, res)
    if res["rides"]:
        bad += ni4(rec, bundle, params, res, debug)
    return bad


def _init(geom, params):
    _W.update(bundle=Bundle.load(bundle_path(geom)), geom=geom, params=params)


def _one(job):
    j, pt = job
    bundle, geom, params = _W["bundle"], _W["geom"], _W["params"]
    rec, labels, journey = build(pt, bundle, geom)
    debug = []
    res = filter_recording(rec, bundle, params, None, debug)
    walk = [s["t_offset_s"] for r in res["rides"] for s in r["samples"] if labels[s["tick"]] == "walk"]
    seconds = walk[-1] - walk[0] + 5 if walk else 0
    bad = [] if pt[1] == "car_walk_car" else check(rec, labels, journey, res, bundle, params, debug)
    rides = tuple((r["from_station"], r["to_station"]) for r in res["rides"])
    return j, bad, rides, len(walk), seconds


def _pool(geom, params, pts, workers):
    with multiprocessing.get_context("fork").Pool(workers, _init, (geom, params)) as pool:
        yield from pool.imap_unordered(_one, list(enumerate(pts)), chunksize=8)


def check_all(geom, params, workers=WORKERS):
    """Run every point; returns (failures [(name, problems)], {kind: {ride pairs: count}})."""
    pts = points()
    fails, pairs = [], {}
    for j, bad, rides, _, _ in _pool(geom, params, pts, workers):
        if bad:
            fails.append((name(j, pts[j]), bad))
        per = pairs.setdefault(pts[j][1], {})
        per[rides] = per.get(rides, 0) + 1
    return sorted(fails), pairs


def measure(geom, params, workers=WORKERS):
    """The residual: [(point, ride pairs, published walk samples, their span in seconds)]."""
    return [(RESIDUAL[j], rides, walk, seconds) for j, _, rides, walk, seconds in
            sorted(_pool(geom, params, RESIDUAL, workers))]


def fixture_points(offset=0):
    pts = points()
    return [(j, pts[j]) for j in range(offset, len(pts), STRIDE)]
