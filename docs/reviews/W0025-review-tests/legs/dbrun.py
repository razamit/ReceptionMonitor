import json, psycopg
from geo import DSN
SQL = """
with p as (
  select array_agg(row((e.v->>'t')::int, e.v->>'src', (e.v->>'v')::double precision,
           array(select jsonb_array_elements_text(e.v->'lines')),
           array(select (x#>>'{}')::double precision from jsonb_array_elements(e.v->'ms') x))::app.ride_position order by e.o) as a
  from jsonb_array_elements(%s::jsonb) with ordinality e(v, o))
select app.leg_recheck(%s, p.a), app.slow_stretch_s(%s, p.a) from p
"""
def run(conn, version, ride):
    r = conn.execute(SQL, (json.dumps(ride), version, version)).fetchone()
    return list(r[0]), r[1]
ENDS = SQL.replace("select app.leg_recheck(%s, p.a), app.slow_stretch_s(%s, p.a) from p",
                   "select (app.filter_recheck_ends(%s, p.a)).* from p")
def ends(conn, version, ride):
    return conn.execute(ENDS, (json.dumps(ride), version)).fetchone()
