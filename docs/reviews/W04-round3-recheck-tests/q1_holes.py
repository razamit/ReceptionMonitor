"""Question 1, places: is a fix that lies in the zone of a station S always placed in S?

For every zone (after the same place merge) points are laid every 10 m along it, from 20 m
inside each end, and every 10 m to each side up to 100 m. A point is placed (F8a) on the
nearest line, or on another line that is less than 15 m farther when the fix before was
there. Counted: points whose placement is in no station (a hole: F5 treats a stay there as
open track, 480 s and not 180 s) or in another station (two stations for one place), and
points whose nearest line is inside a tunnel (F2 gives them no class, so rule A never sees
them).

Usage: q1_holes.py [geometry version]
"""
import collections
import sys

import rc
from rc import P, beside

geom = sys.argv[1] if len(sys.argv) > 1 else rc.GEOM
RAW, RAW_JSON = rc.load(geom)
ZONES = rc.my_zones(RAW_JSON)

holes = collections.defaultdict(list)
tunnel = collections.Counter()
total = 0
for sid, line, lo, hi, m_st in ZONES:
    m = lo + 20
    while m <= hi - 20:
        for lateral in range(-100, 101, 10):
            lat, lon = beside(RAW, line, m, float(lateral))
            ds = sorted((ln.distance(lat, lon) + (ln.id,) for ln in RAW.lines))
            d0, m0, l0 = ds[0]
            if d0 > P["f2_corridor_m"]:
                continue
            total += 1
            if RAW.by_id[l0].tunnel_interior(m0, P["f2_tunnel_portal_m"]):
                tunnel[sid] += 1
                continue
            for d, mm, ln in ds:
                if d - d0 >= P["f8_line_switch_m"]:
                    break
                st = rc.my_station(ln, mm, ZONES)
                if st != sid:
                    how = "nearest" if ln == l0 else "memory"
                    holes[(sid, line, ln, st, how)].append((m, lateral, round(mm, 1), round(d, 1)))
        m += 10
print(f"geometry {geom}: {total} points inside the corridor")
print("points whose nearest line is inside a tunnel, by station:", dict(tunnel))
for key in sorted(holes, key=lambda k: (k[0], k[4], k[2])):
    pts = holes[key]
    ms = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    mm = [p[2] for p in pts]
    near = sum(1 for p in pts if p[3] <= 40)
    print(f"{key[0]:28} zone on {key[1]:14} placed on {key[2]:14} -> {str(key[3]):24} by {key[4]:8} "
          f"{len(pts):4} points, m {min(ms):.0f} to {max(ms):.0f}, side {min(lats)} to {max(lats)}, "
          f"there m {min(mm)} to {max(mm)}, within 40 m of that line: {near}")
