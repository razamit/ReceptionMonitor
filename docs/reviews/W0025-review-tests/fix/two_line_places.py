"""Review of the zone edge fix (ticket 0050), point 2: phone positions (on the bundle line, 5 decimals)
that keep two lines on the server's track, and the
zones each kept line is in. About 5,000 points around the places where two lines run within 12 m.

    python two_line_places.py <repository root> <geometry version> <database url>
"""
import json, sys
sys.path.insert(0, sys.argv[1] + "/tools/ingest_ref"); sys.path.insert(0, sys.argv[1] + "/tools/privacy_ref")
import psycopg
from ingest_ref.paths import bundle_path
from privacy_ref.geo import Bundle
import ingest_ref
print("model from", ingest_ref.__file__)
V = sys.argv[2]
g = Bundle.load(bundle_path(V))
spans = [("a1", 300, 500), ("ayalon", 6090, 6290), ("a1", 6750, 6920), ("lod", 0, 110), ("ayalon", 54150, 54222),
         ("negev-west", 0, 70), ("coast", 76300, 76500), ("east", 0, 130), ("lod", 9380, 9443), ("south", 0, 60)]
rows = []
for line, m0, m1 in spans:
    m = m0
    while m <= m1:
        lat, lon = g.latlon((line, m))
        rows.append({"line": line, "m": m, "lat": round(lat, 5), "lon": round(lon, 5), "t_offset_s": len(rows), "loc_source": "gps"})
        m += 0.25
SQL = """
select x.o, x.line_ids, x.ms, p.touched, p.held, p0.touched, p0.held
from (select app.ride_positions(%(v)s, %(rows)s) as s) r
cross join lateral unnest(r.s) with ordinality x(t, source, speed, line_ids, ms, o)
join lateral app.position_places(%(v)s, r.s, 3) p on p.o = x.o
join lateral app.position_places(%(v)s, r.s, 0) p0 on p0.o = x.o
where cardinality(x.line_ids) > 1 order by x.o"""
with psycopg.connect(sys.argv[3]) as c:
    out = c.execute(SQL, {"v": V, "rows": json.dumps(rows)}).fetchall()
kinds = {}
for o, lines, ms, touched, held, t0, h0 in out:
    r = rows[o - 1]
    key = (r["line"], tuple(lines), tuple(touched or ()), tuple(held or ()), tuple(t0 or ()), tuple(h0 or ()))
    k = kinds.setdefault(key, [r["m"], r["m"], 0, 0.0])
    k[1] = r["m"]; k[2] += 1
    k[3] = max(k[3], abs(g.step((lines[0], ms[0]), (lines[1], ms[1]))[0]))
print(len(rows), "points,", len(out), "keep two lines")
for key, (a, b, n, far) in sorted(kinds.items(), key=lambda kv: (kv[0][0], kv[1][0])):
    print(f"{key[0]:11} {a:9.2f}..{b:9.2f} n={n:4} kept={key[1]} grown={key[2]} shrunk_all={key[3]} exact_any={key[4]} exact_all={key[5]} apart<={far:.1f}")
