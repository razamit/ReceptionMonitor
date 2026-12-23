"""What an underground flag on a station inside a tunnel does to the filter: stays, walks
and drives near the station, and honest rides (docs/reports/W02.md, finding 8).

    flock /tmp/rm-heavy.lock tools/privacy_ref/.venv/bin/python docs/reports/W02-tests/flag_trial.py

Every trace runs twice on the same bundle, with the flag of Raanana South off and on. Two
things are counted per row: rides, and published samples of seconds in which the person was
not on a train ("off"), split into real fixes, points interpolated between fixes and points
F7 made up ("extrapolated"). `ends here` counts rides whose first or last station is
Raanana South.
"""
from __future__ import annotations

import itertools
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "docs" / "reviews" / "W04-round3-tests"))
sys.path.insert(0, str(REPO / "docs" / "reports" / "W02-tests"))

VERSION = sys.argv[1] if len(sys.argv) > 1 else "2026-12-20.3"
import with_geometry  # noqa: E402

with_geometry.use(VERSION)
import hr  # noqa: E402
import rt  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402

TARGET = "raanana-south"
RAW_JSON = json.loads((REPO / "schema" / "geometry" / VERSION / "phone_bundle.json").read_text())


def flagged():
    b = dict(RAW_JSON, stations=[dict(s, underground=s["underground"] or s["id"] == TARGET)
                                 for s in RAW_JSON["stations"]])
    return Bundle.from_json(b)


BUNDLES = {"flag off": rt.RAW, "flag on": flagged()}
M = 8088.0                               # platform point on sharon
WEST = [("coast", 120508.0, 112278.0), ("sharon", 0.0, M)]        # University to Raanana South
EAST = [("petah-tikva", 7857.0, 68.0), ("east", 42466.0, 39171.0), ("sharon", 13935.0, M)]
RW, HOD = 4446.0, 9590.0                 # Raanana West and Hod HaSharon on sharon
PHASES = range(5)


def train(tr, pieces, dark=(), dwell=60, cruise=28.0):
    """A ride over the path, stopping at every station; the last platform is the path's end.
    dark: (line, m from, m to) without a fix."""
    path = rt.Path(pieces)
    stops = [(s, dwell) for s, _ in path.station_stops() if 50 < s < path.length - 50]
    prof = rt.kinematics(path.length, cruise, stops=stops)
    ends = {ln: sorted((a, b)) for ln, a, b in pieces}
    hidden = [tuple(sorted(path.s_of(ln, min(max(x, ends[ln][0]), ends[ln][1])) for x in (a, b)))
              for ln, a, b in dark]
    tr.ride(path, prof, dark=hidden)


def drive(tr, m1, m2, speed, lateral, label, dark=()):
    """A car on the road beside the track, on the same line, m1 to m2."""
    path = rt.Path([("sharon", m1, m2)])
    for s, v in rt.kinematics(path.length, speed, accel=2.0, brake=2.0):
        m = path.pos(s)[1]
        hide = any(min(a, b) <= m <= max(a, b) for a, b in dark)
        tr.add(None if hide else ("sharon", m, lateral, v, 8.0), label)


def walk(tr, m1, l1, m2, l2, label="walk"):
    tr.walk_straight(("sharon", m1, l1), ("sharon", m2, l2), 1.4, label)


def mirrored(tr):
    """The same day the other way round in time: arrivals become departures."""
    tr.sec.reverse()
    tr.labels.reverse()
    tr.truth.reverse()
    tr.conds.reverse()


def gets_off(pieces, side_m, lateral, stay_s, dark_station, out_dark, rng_phase, mirror):
    """Train to Raanana South, dark platform, up to the street, walk to a place beside or
    above the track and stay there."""
    tr = hr.HTrace(phase=rng_phase)
    tr.add(hr.platform(rt.Path(pieces).pos(0.0)), "platform", 60)
    train(tr, pieces, dark=dark_station)
    tr.dark(out_dark, "platform")
    if lateral is not None:
        walk(tr, M, 20.0, M + side_m, lateral)
        tr.stay("sharon", M + side_m, lateral, stay_s, "home")
    else:
        tr.dark(stay_s, "home")
    if mirror:
        mirrored(tr)
    return tr


def road_from(near_m, pieces, dark_station, speed, lateral, end_m, stay_s, phase, mirror):
    """Train to the surface station before the tunnel, off the train there, then a car on
    Highway 531 along the track towards Raanana South, into a car park without a fix."""
    tr = hr.HTrace(phase=phase)
    tr.add(hr.platform(rt.Path(pieces).pos(0.0)), "platform", 60)
    train(tr, pieces, dark=dark_station)
    tr.dark(90, "platform")
    drive(tr, near_m, end_m, speed, lateral, "car", dark=dark_station_m(dark_station))
    tr.dark(stay_s, "car park")
    if mirror:
        mirrored(tr)
    return tr


def passes_west(vehicle, speed, lateral, end_m, stay_s, phase, mirror):
    """Raanana West is passed without a stop and without a fix in its zone. "train": the
    rider stays on to Raanana South and gets off. "taxi": the rider leaves the train at
    Herzliya and takes a taxi along the track to a car park at `end_m`."""
    tr = hr.HTrace(phase=phase)
    dark = (("sharon", 3850.0, 4950.0),)
    tr.add(hr.platform(("coast", 120508.0)), "platform", 60)
    if vehicle == "train":
        path = rt.Path(WEST)
        stops = [(s, 60) for s, sid in path.station_stops() if sid not in ("raanana-west", TARGET) and s > 50]
        tr.ride(path, rt.kinematics(path.length, speed, stops=stops),
                dark=[(path.s_of("sharon", 3850.0), path.s_of("sharon", 4950.0))])
    else:
        train(tr, [("coast", 120508.0, 113577.0)])
        tr.stay("coast", 113577.0, 15.0, 90, "platform")
        path = rt.Path([("coast", 113577.0, 112278.0), ("sharon", 0.0, end_m)])
        for s, v in rt.kinematics(path.length, speed, accel=2.0, brake=2.0):
            line, m = path.pos(s)
            hide = line == "sharon" and dark[0][1] <= m <= dark[0][2]
            tr.add(None if hide else (line, m, lateral, v, 8.0), "taxi")
    tr.dark(stay_s, "car park")
    if mirror:
        mirrored(tr)
    return tr


def dark_station_m(dark):
    return [(a, b) for ln, a, b in dark if ln == "sharon"]


def through(dwell, phase):
    """An honest ride through the station."""
    tr = hr.HTrace(phase=phase)
    pieces = WEST[:-1] + [("sharon", 0.0, 13935.0), ("east", 39171.0, 42466.0), ("petah-tikva", 68.0, 7857.0)]
    path = rt.Path(pieces)
    stops = [(s, dwell if sid == TARGET else 60) for s, sid in path.station_stops()
             if 50 < s < path.length - 50]
    tr.add(hr.platform(path.pos(0.0)), "platform", 60)
    tr.ride(path, rt.kinematics(path.length, 28.0, stops=stops))
    tr.add(hr.platform(path.pos(path.length)), "platform", 60)
    return tr


def cases():
    """(row, trace builder, arguments)"""
    west_dark = (("sharon", 3900.0, 4900.0),)   # no fix in the zone of Raanana West
    east_dark = (("sharon", 9130.0, 10700.0),)  # none in the zones of Hod HaSharon, Kfar Sava
    for ph, mir in itertools.product(PHASES, (False, True)):
        way = "boards" if mir else "gets off"
        for name, pieces, dark in (("from the west", WEST, ()), ("from the east", EAST, ()),
                                   ("from the west, no fix at Raanana West", WEST, west_dark),
                                   ("from the east, no fix at Hod HaSharon and Kfar Sava", EAST, east_dark)):
            for side, lat in ((0, 30.0), (0, 60.0), (300, 40.0), (-300, 90.0), (400, 160.0), (900, 30.0),
                              (1150, 60.0), (-900, 30.0), (0, None)):
                for stay, out in ((300, 60), (1800, 60), (1800, 400)):
                    yield f"{way} at Raanana South, {name}; walk and stay", gets_off, \
                        (pieces, side, lat, stay, dark, out, ph, mir)
        off_w = WEST[:-1] + [("sharon", 0.0, RW)]
        off_e = EAST[:-1] + [("sharon", 13935.0, HOD)]
        for name, near, pieces, ends, dark in (
                ("Raanana West, fixes there", RW, off_w, (7250.0, 7400.0, 7600.0), ()),
                ("Raanana West, no fix there", RW, off_w, (7250.0, 7400.0, 7600.0), west_dark),
                ("Hod HaSharon, fixes there", HOD, off_e, (9200.0, 9100.0, 8900.0), ()),
                ("Hod HaSharon, no fix there", HOD, off_e, (9200.0, 9100.0, 8900.0), east_dark)):
            for speed, lat, end, stay in itertools.product((12.0, 22.0), (15.0, 40.0), ends, (120, 1800)):
                yield f"{way} at {name}; car on road 531 to a car park near Raanana South", road_from, \
                    (near, pieces, dark, speed, lat, end, stay, ph, mir)
        for speed, stay in itertools.product((25.0, 33.0), (120, 1800)):
            yield f"{way} at Raanana South; the train runs through Raanana West without a fix", passes_west, \
                ("train", speed, 0.0, 0.0, stay, ph, mir)
        for speed, lat, end, stay in itertools.product((14.0, 25.0), (15.0, 40.0), (7250.0, 7400.0), (120, 1800)):
            yield f"{way} at Herzliya; taxi along the track, no fix at Raanana West, car park by the tunnel", \
                passes_west, ("taxi", speed, lat, end, stay, ph, mir)
    for d, ph in itertools.product((30, 60, 90, 120, 180, 300), PHASES):
        yield f"honest ride University to Kiryat Arye, train stands {d:>3} s at Raanana South", through, (d, ph)


def run(case):
    row, build, args = case
    tr = build(*args)
    rec, labels, _ = tr.recording()
    out = {}
    for name, bundle in BUNDLES.items():
        res = rt.filter_recording(rec, bundle, rt.PARAMS)
        off = {"gps": 0, "interpolated": 0, "extrapolated": 0}
        on = 0
        for r in res["rides"]:
            for s in r["samples"]:
                if labels[s["tick"]] == "train":
                    on += 1
                else:
                    off[s["loc_source"]] += 1
        ends = sum(TARGET in pair for pair in rt.pairs(res))
        share = on / max(1, labels.count("train"))
        out[name] = (len(res["rides"]), ends, off, share, json.dumps(res["rides"], sort_keys=True))
    return row, out


def main():
    rows = {}
    for row, out in hr.pool_map(run, list(cases())):
        rows.setdefault(row, []).append(out)
    total = changed = 0
    for row, outs in rows.items():
        diff = sum(o["flag off"][4] != o["flag on"][4] for o in outs)
        total, changed = total + len(outs), changed + diff
        print(f"{row}: {len(outs)} traces, {diff} with another result")
        for name in BUNDLES:
            r = [o[name] for o in outs]
            off = {k: sum(x[2][k] for x in r) for k in r[0][2]}
            print(f"    {name:<8} rides {sum(x[0] for x in r):>4}, ends here {sum(x[1] for x in r):>4}, "
                  f"off samples gps {off['gps']}, interpolated {off['interpolated']}, "
                  f"extrapolated {off['extrapolated']} (most real fixes in one trace "
                  f"{max(x[2]['gps'] for x in r)}); train published {100 * sum(x[3] for x in r) / len(r):.1f} %")
    print(f"total {total} traces, {changed} with another result")


if __name__ == "__main__":
    main()
