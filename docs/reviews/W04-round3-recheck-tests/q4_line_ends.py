"""Question 4: the zone end rule at both ends of every line of 2026-12-20.3.

For each line end: the junctions there, the zone that reaches it (or the nearest zone end
on that line), and where the model places fixes 1 to 150 m past the end, straight on along
the last segment and 30 m to each side (acc 8 m). A terminus must give its station for every
such fix that is an on fix; an end at a junction is listed with what the fix is placed on.

  <python> q4_line_ends.py [geometry]
"""
from __future__ import annotations

import math
import sys

import rc
from privacy_ref.classify import classify, make_runs
from privacy_ref.geo import scales
from privacy_ref.legs import station_at

GEOM = sys.argv[1] if len(sys.argv) > 1 else rc.GEOM
RAW, RAW_JSON = rc.load(GEOM)
B = RAW.same_place(rc.P["f6_same_place"])
ZONES = rc.my_zones(RAW_JSON)


def past(line, at_end, along_m, side_m):
    v = line.verts
    a, b = (v[-2], v[-1]) if at_end else (v[1], v[0])
    kx, ky = scales((a[1] + b[1]) / 2)
    ux, uy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
    n = math.hypot(ux, uy)
    ux, uy = ux / n, uy / n
    x, y = ux * along_m - uy * side_m, uy * along_m + ux * side_m
    return b[1] + y / ky, b[0] + x / kx


bad = 0
for line in RAW.lines:
    for at_end in (False, True):
        end_m = line.verts[-1][2] if at_end else line.verts[0][2]
        js = [(a, am, b, bm) for a, am, b, bm in RAW.junctions
              if (a == line.id and abs(am - end_m) < 5) or (b == line.id and abs(bm - end_m) < 5)]
        zs = [(sid, lo, hi) for sid, ln, lo, hi, _ in ZONES if ln == line.id]
        reach = [(sid, lo, hi) for sid, lo, hi in zs if lo <= end_m <= hi]
        nearest = min(zs, key=lambda z: min(abs(z[1] - end_m), abs(z[2] - end_m))) if zs else None
        seen = {}
        for along_m in (1, 5, 20, 50, 80, 99, 150):
            for side_m in (-30, 0, 30):
                lat, lon = past(line, at_end, along_m, side_m)
                rec = {"filter_version": 1, "geom_version": GEOM, "wall_ms_at_t0": rc.T0_WALL_MS,
                       "ticks": [{"t_ms": 0, "fix": {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": 0, "mock": False}}]}
                infos = classify(rec, B, rc.P, set())
                make_runs(infos, B, rc.P, set())
                i = infos[0]
                key = (i.cls, i.pos[0] if i.pos else None, station_at(B, i.pos) if i.pos else None,
                       "at the end" if i.pos and i.pos == (line.id, end_m) else "")
                seen[key] = seen.get(key, 0) + 1
        kind = "junction" if js else "terminus"
        print(f"{line.id:14s} {'end  ' if at_end else 'start'} m {end_m:9.1f} {kind:8s}",
              f"zone to the end: {reach[0][0]} {reach[0][1]}..{reach[0][2]}" if reach else
              f"no zone at the end (nearest {nearest[0]} {nearest[1]}..{nearest[2]})" if nearest else "no zone on the line")
        for a, am, b, bm in js:
            print(f"      junction {a} {am} = {b} {bm}; station of each side: {station_at(B, (a, am))}, {station_at(B, (b, bm))}")
        for key, n in sorted(seen.items(), key=str):
            print(f"      {n:2d} fixes past the end: class {key[0]}, placed on {key[1]} {key[3]}, station {key[2]}")
            if not js and reach and key[0] == "on" and key[2] != reach[0][0]:
                bad += 1
print("terminus with a zone to the end where an on fix past the end is in another or no station:", bad)
