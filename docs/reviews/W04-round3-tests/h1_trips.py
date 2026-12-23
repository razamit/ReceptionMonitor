"""W04 round 3 review, S2a part H1, second half: trips with two trains, whole routes and the
price of the 180 s station stop. Run through h1_honest_rides.py (it lists these parts too).

Parts:
  turn    there and back: the rider rides to a station, stays and rides back (also a terminus
          with no fix, Navon, and a train that turns round with the rider aboard)
  change  a change of train: same line, and onto the other line at the three junction stations
  routes  every route of routes.json, both ways, stopping everywhere or only at the route's
          own stops, clean, with good GPS and with poor GPS
  dwell   a long stop at a station on the way, f5_station_stop_split_s 180 against 600

For two trains a ride is `whole` when the filter gives exactly the two rides A to X and X to
B, and `merged` when it gives one ride A to B (a short change looks like a train standing).
"""
import copy
import json
import random

import hr
import rt
from hr import HTrace, Path, kinematics

HOF, ATLIT, BIN, NET = 38821.0, 50138.0, 70688.0, 95438.0
ROUTES = {r["id"]: r for r in json.loads((rt.REPO / "schema" / "geometry" / rt.GEOM / "routes.json").read_text())}
GPS = {"clean": (hr.CLEAN, 8.0), "good GPS": (hr.cond(lat=4, along=4, speed=0.3, drop=0.03, rho=0.8), 8.0),
       "poor GPS": (hr.cond(lat=10, along=10, speed=0.8, drop=0.15, rho=0.9), 20.0)}


def profile(path, dwell=60, cruise=36.0):
    st = path.station_stops()
    return kinematics(path.length, cruise, stops=[(s, dwell) for s, _ in st[1:-1]]), st[0][1], st[-1][1]


def two_trains(args):
    """A rider takes a train over p1, is `stay` seconds at the station (label platform) and
    takes a train over p2. fix: fixes during the stay. When p2 starts at another platform the
    stay is half at each. aboard: the rider never leaves the train (it turns round)."""
    row, pieces1, pieces2, stay, fix, phase = args
    p1, p2 = Path(pieces1), Path(pieces2)
    prof1, a_id, x_id = profile(p1)
    prof2, _, b_id = profile(p2)
    tr = HTrace(phase=phase)
    a, b = p1.pos(0.0), p2.pos(p2.length)
    end, start = p1.pos(p1.length), p2.pos(0.0)
    tr.add(hr.platform(a), "platform0", 60, truth=a)
    tr.ride(p1, prof1)
    if fix:
        tr.add((end[0], end[1], 8.0, 0.0, 8.0), "platform", stay // 2)
        tr.add((start[0], start[1], 8.0, 0.0, 8.0), "platform", stay - stay // 2)
    else:
        tr.add(None, "platform", stay, truth=end)
    tr.ride(p2, prof2)
    tr.add(hr.platform(b), "platform9", 60, truth=b)
    rec, labels, truth = tr.recording()
    result = hr.run(rec)
    change = labels.index("platform")
    expected = sum(1 for k, (lab, pos) in enumerate(zip(labels, truth)) if lab == "train"
                   and hr.station_of(pos) not in ((a_id, x_id) if k < change else (x_id, b_id)))
    got, off = hr.counts(result, labels)
    pr = rt.pairs(result)
    if pr == [(a_id, x_id), (x_id, b_id)]:
        kind = "whole"
    elif pr == [(a_id, b_id)] and a_id != b_id:
        kind = "merged"
    else:
        kind = "shortened" if pr else "lost"
    return row, (kind, len(pr), min(1.0, got / expected), off, got, expected, tuple(pr))


def part_turn():
    out = []
    there = (("coast", HOF, BIN),)
    for stay in (60, 180, 600):
        out += [(two_trains, f"Hof HaCarmel to Binyamina, {stay:>4} s on the platform, back", there,
                 (("coast", BIN, HOF),), stay, True, ph) for ph in range(5)]
    for stay in (120, 600):
        out += [(two_trains, f"Kiryat Motzkin to Nahariya (end of the line), {stay:>4} s, back", (("coast", 20369.0, 69.0),),
                 (("coast", 69.0, 20369.0),), stay, True, ph) for ph in range(5)]
    for stay in (300, 600, 900):
        out += [(two_trains, f"HaHagana to Navon (underground, no fix), {stay:>4} s, back", (("a1", 10.0, 53899.0),),
                 (("a1", 53899.0, 10.0),), stay, False, ph) for ph in range(5)]
    for stay in (120, 300):
        out += [(two_trains, f"train turns round at Beer Sheva North, rider aboard, {stay} s: Center to Dimona",
                 (("south", 86728.0, 81148.0),), (("south", 81148.0, 82859.0), ("dimona", 0.0, 34908.0)), stay, True, ph)
                for ph in range(5)]
    return out


CHANGES = (
    ("Binyamina, same line on (Hof HaCarmel to Netanya)", (("coast", HOF, BIN),), (("coast", BIN, NET),)),
    ("HaHagana, Bat Yam side to Paatei Modiin", (("ayalon", 15133.0, 5796.0),), (("a1", 10.0, 24391.0), ("modiin", 0.0, 2098.0))),
    ("HaMifratz, Akko to Afula", (("coast", 8960.0, 25815.0),), (("emek", 206.0, 34001.0),)),
    ("HaMifratz, Hof HaCarmel to Afula", (("coast", HOF, 25815.0),), (("emek", 206.0, 34001.0),)),
    ("Tel Aviv University, Herzliya to Petah Tikva Segula", (("coast", 101892.0, 120508.0),),
     (("coast", 120508.0, 120156.0), ("petah-tikva", 13417.0, 4157.0))),
)


def part_change():
    out = []
    for name, p1, p2 in CHANGES:
        for stay in ((60, 120, 150, 180, 240, 300, 600, 1200) if name.startswith("Binyamina") else (120, 300, 600)):
            out += [(two_trains, f"change at {name}, {stay:>4} s", p1, p2, stay, True, ph) for ph in range(5)]
    return out


JUNCTIONS = json.loads((rt.REPO / "schema" / "geometry" / rt.GEOM / "phone_bundle.json").read_text())["junctions"]


def snap(pieces):
    """A route's parts overlap or leave a gap where two lines meet (Lod: 441 m), and its ends
    lie in a station zone but not at the platform point. Join the parts at the bundle's
    junction and move the ends to the platform."""
    pieces = [list(p) for p in pieces]
    for p, q in zip(pieces, pieces[1:]):
        best = None
        for j in JUNCTIONS:
            for (la, ma), (lb, mb) in (((j["a"], j["a_m"]), (j["b"], j["b_m"])), ((j["b"], j["b_m"]), (j["a"], j["a_m"]))):
                if la == p[0] and lb == q[0] and (best is None or abs(ma - p[2]) < abs(best[0] - p[2])):
                    best = (float(ma), float(mb))
        if best:
            p[2], q[1] = best
    for piece, k in ((pieces[0], 1), (pieces[-1], 2)):
        for st in hr.BUNDLE.stations:
            for on in st.on:
                if on["line"] == piece[0] and on["zone_m"][0] <= piece[k] <= on["zone_m"][1] and not on.get("carried"):
                    piece[k] = float(on["m"])
    return tuple(tuple(p) for p in pieces)


def route_ride(args):
    row, rid, back, express, gps_name, seed = args
    route = ROUTES[rid]
    path = Path(snap([(p["line_id"], p["km_from"] * 1000.0, p["km_to"] * 1000.0) for p in route["parts"]]))
    if back:
        path = path.reversed()
    rng = random.Random(seed * 7919 + len(rid))
    dwells = {sid: rng.randrange(40, 131, 5) for _, sid in path.station_stops()}
    gps, acc = GPS[gps_name]
    return row, hr.line_ride(path.pieces, dwells=dwells, only=set(route["stops"]) if express else None,
                             gps=gps, acc=acc, seed=seed, phase=seed % 5)


def part_routes():
    out = []
    for rid in ROUTES:
        for back in (False, True):
            for express in (False, True):
                for gps_name, seeds in (("clean", 2), ("good GPS", 3), ("poor GPS", 3)):
                    row = (f"{rid}, {'back' if back else 'there'} | all routes, {gps_name}, "
                           f"{'the route stops only' if express else 'every station'}")
                    out += [(route_ride, row, rid, back, express, gps_name, s) for s in range(seeds)]
    return out


def dwell_ride(args):
    row, pieces, sid, dwell, split, phase = args
    params = copy.deepcopy(hr.ACTIVE["params"])
    params["filter"]["f5_station_stop_split_s"] = split
    keep = hr.ACTIVE["params"]
    hr.ACTIVE["params"] = params
    try:
        return row, hr.line_ride(pieces, dwells={sid: dwell}, phase=phase)
    finally:
        hr.ACTIVE["params"] = keep


DWELLS = (
    ("Binyamina, Hof HaCarmel to Netanya", (("coast", HOF, NET),), "binyamina", (60, 120, 135, 140, 145, 150, 155, 160, 180, 240, 300, 420, 540, 570, 600)),
    ("Savidor, Herzliya to HaHagana (3.7 km left)", (("coast", 113577.0, 120612.0), ("ayalon", 0.0, 5796.0)), "tel-aviv-savidor", (120, 180, 300)),
    ("Savidor, University to Bat Yam (2.1 km before)", (("coast", 120508.0, 120612.0), ("ayalon", 0.0, 13663.0)), "tel-aviv-savidor", (120, 180, 300)),
    ("Atlit, Hof HaCarmel to Binyamina", (("coast", HOF, BIN),), "atlit", (120, 180, 300)),
)


def part_dwell():
    out = []
    for name, pieces, sid, dwells in DWELLS:
        for d in dwells:
            for split in (180, 600):
                out += [(dwell_ride, f"train stands {d:>3} s at {name}, split after {split} s", pieces, sid, d, split, ph)
                        for ph in range(5)]
    return out


PARTS = {"turn": part_turn, "change": part_change, "routes": part_routes, "dwell": part_dwell}
