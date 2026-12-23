"""W04 round 3 review, geometry check G1: is every station zone also there on a line that
runs beside it?

The track stop rule (SPEC.md F5 step 3, "no station") and F6 look only at zones on the line a
fix is placed on. Where a second line runs within the corridor of a station zone and has no
zone of that station at the same place, a fix placed on the second line does not see the
station. This lists every such place: station, the zone's line, the other line, the stretch of
the other line that lies within `near_m` of the zone without a zone of the same station, and
the smallest distance between the two lines there.

Run: tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/geo_zone_gaps.py [near_m]
"""
import sys

from rt import BUNDLE


def main(near_m=100.0, step=10.0):
    rows = []
    for st in BUNDLE.stations:
        for on in st.on:
            line = BUNDLE.by_id[on["line"]]
            lo, hi = on["zone_m"]
            m = lo
            hit = {}
            while m <= hi:
                lat, lon = line.point_at(m)
                for other in BUNDLE.lines:
                    if other.id == line.id or other.lower_bound(lat, lon) > near_m:
                        continue
                    d, om = other.distance(lat, lon)
                    if d > near_m:
                        continue
                    covered = any(o2["line"] == other.id and o2["zone_m"][0] <= om <= o2["zone_m"][1]
                                  for o2 in st.on)
                    if not covered:
                        h = hit.setdefault(other.id, [om, om, d, m, m])
                        h[0], h[1], h[2] = min(h[0], om), max(h[1], om), min(h[2], d)
                        h[3], h[4] = min(h[3], m), max(h[4], m)
                m += step
            for oid, (o_lo, o_hi, dmin, z_lo, z_hi) in hit.items():
                rows.append((st.id, on["line"], round(z_lo), round(z_hi), oid, round(o_lo), round(o_hi), round(dmin, 1)))
    print(f"zone stretches with another line within {near_m:.0f} m that has no zone of the station there: {len(rows)}")
    for r in rows:
        print("  %-24s zone on %-12s m %6d-%6d | other line %-12s m %6d-%6d, lines %5.1f m apart at the nearest" % r)


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 100.0)
