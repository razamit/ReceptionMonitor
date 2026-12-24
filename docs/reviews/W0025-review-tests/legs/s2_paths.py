"""S2: can a ride be accepted when a rule did not run? Empty and tiny rides at the rules, then faults planted in the
database (a rule that answers null, a rule that raises, a missing config value), each in a savepoint. All rolled back."""
import json, psycopg, s2_finish as f
from geo import DSN
V = "2026-12-20.1"
POS = """(select array_agg(row((e.v->>'t')::int, e.v->>'src', (e.v->>'v')::double precision, array[e.v->>'line'],
          array[(e.v->>'m')::double precision])::app.ride_position order by e.o) from jsonb_array_elements(%s::jsonb) with ordinality e(v, o))"""
def rules(c, rows):
    t, out = 0, []
    for r in rows:
        out.append(dict(t=t, src=r["src"], v=r["v"], line=r["line"], m=r["m"])); t += r["dt"]
    j = json.dumps(out)
    return c.execute(f"select (app.filter_recheck_ends(%s, {POS})).from_station, app.leg_recheck(%s, {POS}), app.slow_stretch_s(%s, {POS})",
                     (V, j, V, j, V, j)).fetchone()
def planted(c, name, sql, s, n):
    c.execute("savepoint p")
    try:
        rid, r = f.send(c, n, s, finish=False)
        c.execute(sql)
        c.execute("savepoint q")
        try:
            f.fin(c, rid, len(s), name)
        except psycopg.Error as e:
            print(f"  {name}: finish raises: {str(e).splitlines()[0]}")
            c.execute("rollback to savepoint q")
        f.state(c, rid)
    finally:
        c.execute("rollback to savepoint p")
with psycopg.connect(DSN) as c:
    c.execute("insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint)")
    f.V = V
    print("the rules on empty and tiny rides: (from station, leg_recheck, slow_stretch_s)")
    print("  null array:", c.execute("select (app.filter_recheck_ends(%s, null)).from_station, app.leg_recheck(%s, null), app.slow_stretch_s(%s, null)", (V, V, V)).fetchone())
    print("  empty array:", c.execute("select (app.filter_recheck_ends(%s, '{}')).from_station, app.leg_recheck(%s, '{}'), app.slow_stretch_s(%s, '{}')", (V, V, V)).fetchone())
    tr = f.train(82200, 95020)
    for k in (1, 2, 3):
        print(f"  the first {k} samples of a train ride:", rules(c, tr[:k]))
    print("  a version without relations:", c.execute("select app.ride_positions('nope', %s::jsonb)", (json.dumps(f.wire(c, tr[:2])),)).fetchone())
    s = f.wire(c, tr)
    print("finish_check of an unknown ride:", c.execute("select (app.finish_check('00000000-0000-4000-8000-00000000ffff')).*").fetchone())
    print("one and two samples through the RPCs")
    for n, k in ((51, 1), (52, 2)):
        s1 = f.wire(c, tr[:k]); rid, r = f.send(c, n, s1)
        if r is not None: f.state(c, rid)
    print("planted faults, a train ride that is accepted without them")
    planted(c, "no fault", "select 1", s, 60)
    planted(c, "leg_recheck answers null", "create or replace function app.leg_recheck(p_geom_version text, p_positions app.ride_position[]) returns text[] language sql as 'select null::text[]'", s, 61)
    planted(c, "leg_recheck answers an array with a null", "create or replace function app.leg_recheck(p_geom_version text, p_positions app.ride_position[]) returns text[] language sql as 'select array[null]::text[]'", s, 62)
    planted(c, "slow_stretch_s answers null", "create or replace function app.slow_stretch_s(p_geom_version text, p_positions app.ride_position[]) returns int language sql as 'select null::int'", s, 63)
    planted(c, "track_step raises", "create or replace function app.track_step(p_geom_version text, p_line_a text, p_m_a double precision, p_line_b text, p_m_b double precision) returns double precision language plpgsql as $$ begin raise exception 'planted'; end $$", s, 64)
    planted(c, "track_step answers null (no path)", "create or replace function app.track_step(p_geom_version text, p_line_a text, p_m_a double precision, p_line_b text, p_m_b double precision) returns double precision language sql as 'select null::double precision'", s, 65)
    planted(c, "config without c7_max_slow_stretch_s", "update app.config set value = value - 'c7_max_slow_stretch_s' where key = 'server_checks'", s, 66)
    planted(c, "config without position_tol_m", "update app.config set value = value - 'position_tol_m' where key = 'server_checks'", s, 67)
    planted(c, "config without f4_min_speed_mps", "update app.config set value = value - 'f4_min_speed_mps' where key = 'filter_recheck'", s, 68)
    planted(c, "ride_positions answers null", "create or replace function app.ride_positions(p_geom_version text, p_samples jsonb) returns app.ride_position[] language sql as 'select null::app.ride_position[]'", s, 69)
    planted(c, "ride_positions answers an empty array", "create or replace function app.ride_positions(p_geom_version text, p_samples jsonb) returns app.ride_position[] language sql as $$ select '{}'::app.ride_position[] $$", s, 70)
    planted(c, "no node distances for the version", "delete from app.track_node_dist where geom_version = '2026-12-20.1'", s, 71)
    planted(c, "no zones for the version", "delete from app.station_lines where geom_version = '2026-12-20.1'", s, 72)
    c.rollback()
