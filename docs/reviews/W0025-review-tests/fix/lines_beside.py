"""Review of the zone edge fix (ticket 0050), F2b, lead 2: stretches of the phone bundle where a second line runs
within 25 m and only one of the two lies more than 3 m inside a station zone. A line every 2 m, three versions.

    python lines_beside.py <repository root>
"""
import sys
R = sys.argv[1]
sys.path.insert(0, R+"/tools/ingest_ref"); sys.path.insert(0, R+"/tools/privacy_ref")
from ingest_ref.paths import bundle_path
from privacy_ref.geo import Bundle
for v in ("2026-12-20.1", "2026-12-20.2", "2026-12-20.3"):
    g = Bundle.load(bundle_path(v))
    def zone(line, m, grow):
        return sorted({st.id.replace("-emek", "") for st in g.stations for on in st.on if on["line"] == line and on["zone_m"][0] - grow <= m <= on["zone_m"][1] + grow})
    out = {}
    for A in g.lines:
        m = 0.0
        while m <= A.length_m:
            lat, lon = g.latlon((A.id, m))
            for B in g.lines:
                if B.id == A.id or B.lower_bound(lat, lon) > 25: continue
                d, mb = B.distance(lat, lon)
                if d <= 25:
                    deepA, deepB = zone(A.id, m, -3), zone(B.id, mb, -3)
                    if (deepA and not zone(B.id, mb, -3)) or (deepB and not zone(A.id, m, -3)):
                        k = (A.id, B.id, tuple(deepA), tuple(deepB))
                        o = out.setdefault(k, [m, m, d, d, mb, mb]); o[1] = m; o[2] = min(o[2], d); o[3] = max(o[3], d); o[5] = mb
            m += 2.0
    print(v)
    for k, o in sorted(out.items()): print("  ", k, [round(x, 1) for x in o])
