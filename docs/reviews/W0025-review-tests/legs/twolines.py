"""S2 scan, step 2: for the positions of twolines_find.py and one geometry version, the longest track distance between
two kept positions of one sample (the length a stand there gets for every step) and how the station zones see it."""
import json, sys, time, psycopg
from geo import DSN
v = sys.argv[1]
t0 = time.time()
rows = json.load(open("/tmp/rv-legs/cand.json"))
with psycopg.connect(DSN) as c:
    c.execute("create temp table cand (o int, lat float8, lon float8, line_ids text[], ms float8[], ds float8[])")
    with c.cursor().copy("copy cand from stdin") as cp:
        for o, r in enumerate(rows, 1):
            cp.write_row((o, r[0], r[1], r[2], r[3], r[4]))
    c.execute("""create temp table res as
      with a as materialized (select array_agg(row(0, 'gps', 0, c.line_ids, c.ms)::app.ride_position order by c.o) as p from cand c),
      z as materialized (select x.* from a cross join lateral app.position_places(%(v)s, a.p, 3) x),
      z0 as materialized (select x.* from a cross join lateral app.position_places(%(v)s, a.p, 0) x)
      select c.lat, c.lon, c.line_ids, c.ms, c.ds[1] as dmin,
             (select max(app.track_step(%(v)s, c.line_ids[i], c.ms[i], c.line_ids[j], c.ms[j]))
              from generate_subscripts(c.line_ids, 1) i, generate_subscripts(c.line_ids, 1) j where i < j) as far,
             coalesce(z.touched, '{}') as touched, coalesce(z.held, '{}') as held, coalesce(z0.touched, '{}') as in0
      from cand c join z on z.o = c.o join z0 on z0.o = c.o""", dict(v=v))
    print("==", v, round(time.time() - t0, 1))
    for name, cond in (("any position within 10 m of a line", "dmin <= 10"), ("positions within 4.5 m of their nearest line", "dmin <= 4.5")):
        print(" ", name)
        r = c.execute(f"""select count(*), count(*) filter (where far is null), 
             count(*) filter (where touched = '{{}}'), round(max(far) filter (where touched = '{{}}')::numeric, 1),
             count(*) filter (where touched = '{{}}' and far >= 34), count(*) filter (where touched = '{{}}' and far >= 26),
             count(*) filter (where in0 = '{{}}'), round(max(far) filter (where in0 = '{{}}')::numeric, 1),
             count(*) filter (where in0 = '{{}}' and far >= 34),
             count(*) filter (where touched <> '{{}}' and held = '{{}}'), round(max(far) filter (where touched <> '{{}}')::numeric, 1)
             from res where {cond}""").fetchone()
        print(f"    positions {r[0]}, a pair of kept lines without a path {r[1]}")
        print(f"    outside every zone grown by 3 m (rule C sees no station): {r[2]}, farthest pair {r[3]} m, 34 m or more: {r[4]}, 26 m or more: {r[5]}")
        print(f"    outside every zone as it is (rule G counts): {r[6]}, farthest pair {r[7]} m, 34 m or more: {r[8]}")
        print(f"    touched by a zone but held by none: {r[9]}; farthest pair in a zone {r[10]} m")
        for row in c.execute(f"""select line_ids, count(*), round(min(ms[1])::numeric), round(max(ms[1])::numeric), round(max(far)::numeric, 1), round(min(dmin)::numeric,1)
             from res where {cond} and touched = '{{}}' and far >= 20 group by line_ids order by 5 desc limit 8"""):
            print("      outside zones, 20 m or more:", row)
        for row in c.execute(f"""select touched, line_ids, count(*), round(min(ms[1])::numeric), round(max(ms[1])::numeric), round(max(far)::numeric, 1)
             from res where {cond} and touched <> '{{}}' and held = '{{}}' group by touched, line_ids order by 3 desc limit 12"""):
            print("      touched, not held:", row)

    print("  outside every zone grown by 3 m, by the distance from the position to its nearest line")
    for lim in (0.75, 1.5, 2.5, 3.8, 4.5, 10.5):
        r = c.execute("""select count(*), round(max(far)::numeric, 1), count(*) filter (where far >= 34), count(*) filter (where far >= 114)
                         from res where touched = '{}' and dmin <= %s""", (lim,)).fetchone()
        print(f"    within {lim} m: positions {r[0]}, farthest pair {r[1]} m, 34 m or more {r[2]}, 114 m or more {r[3]}")
    for row in c.execute("""select least(line_ids[1], line_ids[2]), greatest(line_ids[1], line_ids[2]), count(*), round(max(far)::numeric, 1),
                 count(*) filter (where far >= 34)
                 from res where touched = '{}' and dmin <= 0.75 group by 1, 2 order by 4 desc"""):
        print("      within 0.75 m:", row)
    for row in c.execute("""select lat, lon, line_ids, ms, round(dmin::numeric, 2), round(far::numeric, 1) from res
                 where touched = '{}' and dmin <= 0.75 and far >= 34 order by far desc limit 3"""):
        print("      a position on the line:", row)
    json.dump(c.execute("select lat, lon, line_ids, ms, dmin, far, touched, held, in0 from res").fetchall(), open(f"/tmp/rv-legs/res.{v}.json", "w"))
