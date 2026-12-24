"""S2 scan: every position a phone can upload (the lattice of 5 decimals) that keeps more than one line.
For each, per geometry version: the longest track distance between two of its kept positions (the length that a
stand there gets for every step) and how the station zones see it. The track is the same in all three versions,
so the kept lines are found once. Step 1: find them and write them to /tmp/rv-legs/cand.json. Temp tables only."""
import json, sys, time, psycopg
from geo import DSN
V3 = "2026-12-20.3"
t0 = time.time()
with psycopg.connect(DSN) as c:
    same = c.execute("""select count(*) from app.track a join app.track b on b.line_id = a.line_id and b.geom_version <> a.geom_version
                        where not extensions.st_equals(a.geom, b.geom)""").fetchone()[0]
    print("track lines that differ between versions:", same)
    c.execute("""create temp table reg as
      select (extensions.st_dump(extensions.st_union(extensions.st_intersection(
               extensions.st_buffer(extensions.st_intersection(a.geom, extensions.st_buffer(b.geom, 24.6)), 10.2),
               extensions.st_buffer(extensions.st_intersection(b.geom, extensions.st_buffer(a.geom, 24.6)), 14.2))))).geom as g
      from app.track a join app.track b on b.geom_version = a.geom_version and b.line_id <> a.line_id
        and extensions.st_dwithin(a.geom, b.geom, 24.6)
      where a.geom_version = %s""", (V3,))
    print("region: parts", c.execute("select count(*), round(sum(extensions.st_area(g))::numeric) from reg").fetchone(), round(time.time() - t0, 1))
    c.execute("""create temp table pts as
      select distinct (x::numeric / 100000)::float8 as lon, (y::numeric / 100000)::float8 as lat
      from (select extensions.st_subdivide(g, 64) as g from reg) r
      cross join lateral (select extensions.st_transform(extensions.st_expand(r.g, 2), 4326) as b) e
      cross join lateral generate_series(floor(extensions.st_xmin(e.b) * 100000)::int, ceil(extensions.st_xmax(e.b) * 100000)::int) x
      cross join lateral generate_series(floor(extensions.st_ymin(e.b) * 100000)::int, ceil(extensions.st_ymax(e.b) * 100000)::int) y
      where extensions.st_dwithin(r.g, app.point_2039((y::numeric / 100000)::float8, (x::numeric / 100000)::float8), 1.5)""")
    print("lattice points in the region:", c.execute("select count(*) from pts").fetchone()[0], round(time.time() - t0, 1))
    c.execute("""create temp table cand as
      select p.lat, p.lon, k.line_ids, k.ms, k.ds
      from pts p cross join lateral (
        select array_agg(q.line_id order by q.o) as line_ids, array_agg(q.m order by q.o) as ms, array_agg(q.d order by q.o) as ds
        from app.track_candidates(%s, p.lat, p.lon) with ordinality q(line_id, m, d, o)) k
      where cardinality(k.line_ids) >= 2""", (V3,))
    print("of them keep two lines or more:", c.execute("select count(*), max(cardinality(line_ids)) from cand").fetchone(), round(time.time() - t0, 1))
    rows = c.execute("select lat, lon, line_ids, ms, ds from cand order by lat, lon").fetchall()
    json.dump(rows, open("/tmp/rv-legs/cand.json", "w"))
    print("written", len(rows))
    c.rollback()
