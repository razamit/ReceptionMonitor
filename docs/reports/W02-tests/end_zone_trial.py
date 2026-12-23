"""Stays and walks at the line ends whose zone moved in 2026-12-20.3, on one version.

    flock /tmp/rm-heavy.lock tools/privacy_ref/.venv/bin/python docs/reports/W02-tests/end_zone_trial.py VERSION [station ...]

A rider comes by train, gets off, walks to a place at or past the end of the line, stays
there and then stays out of sight, takes the next train on (Rosh HaAyin North only) or
walks back and takes the train back. Counted: rides and published samples off the train.
"""
import itertools
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "reviews" / "W04-round3-tests")]
import with_geometry  # noqa: E402

with_geometry.use(sys.argv[1])
import hr  # noqa: E402
import rt  # noqa: E402

ENDS = {  # station: (line, where the ride starts, platform m)
    "rosh-haayin-north": ("east", 1000.0, 42456.0), "beit-shean": ("emek", 25000.0, 57164.0),
    "bet-shemesh": ("jerusalem-old", 500.0, 19813.0), "karmiel": ("karmiel", 500.0, 20852.0),
    "beer-sheva-center": ("south", 50000.0, 86700.0)}
ON = [("petah-tikva", 68.0, 7857.0)]


def beyond(line, along, lateral):
    """State place `along` metres past the end of a line, `lateral` metres beside it."""
    v = rt.RAW.by_id[line].verts
    a, b = v[-2], v[-1]
    kx, ky = rt.scales(b[1])
    x, y = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
    n = math.hypot(x, y)
    x, y = x / n, y / n
    return ("@", b[1] + (along * y + lateral * x) / ky, b[0] + (along * x - lateral * y) / kx)


def train(tr, pieces):
    path = rt.Path(pieces)
    stops = [(s, 60) for s, _ in path.station_stops() if 50 < s < path.length - 50]
    tr.ride(path, rt.kinematics(path.length, 28.0, stops=stops))


def run(case):
    sid, along, lateral, stay, speed, after, phase = case
    line, m0, m1 = ENDS[sid]
    # Bet Shemesh: the line starts between stations, so the ride starts in Lod.
    way = rt.route_path(("south", 0.0), (line, m1)).pieces if sid == "bet-shemesh" else [(line, m0, m1)]
    tr = hr.HTrace(phase=phase)
    train(tr, way)
    tr.stay(line, m1, 5.0, 20, "platform")
    place = beyond(line, along, lateral)
    tr.add(place + (speed, 8.0), "stay", stay)
    if after == "dark":
        tr.dark(600, "indoors")
    elif after == "on":
        train(tr, ON)
    else:
        train(tr, [(ln, b, a) for ln, a, b in reversed(way)])
    rec, labels, _ = tr.recording()
    res = rt.run_filter(rec)
    off = sum(labels[s["tick"]] != "train" for r in res["rides"] for s in r["samples"])
    return (sid, after), len(res["rides"]), off, 5 * off


def main():
    only = sys.argv[2:] or list(ENDS)
    cases = [c for c in itertools.product(only, (1.0, 10.0, 40.0, 80.0), (-40.0, 0.0, 15.0, 60.0),
                                          (60, 120, 170, 240, 600, 1800), (0.0, 1.2, -1.0),
                                          ("dark", "on", "back"), (0, 2, 4))
             if c[5] != "on" or c[0] == "rosh-haayin-north"]
    rows = {}
    for key, rides, off, sec in hr.pool_map(run, cases):
        rows.setdefault(key, []).append((rides, off, sec))
    print(f"geometry {sys.argv[1]}, {len(cases)} traces")
    for (sid, after), r in rows.items():
        print(f"  {sid:<18} then {after:<4} {len(r)} traces, rides {sum(x[0] for x in r):>4}, with off-train samples "
              f"{sum(x[1] > 0 for x in r):>3}, samples {sum(x[1] for x in r):>5}, longest {max(x[2] for x in r)} s")


main()
