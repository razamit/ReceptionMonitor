-- W0025 S5: rules A, B, E and H of the server re-check (migrations 20261223300150 and
-- 20261223300200; docs/plans/2026-12-23-server-recheck.md, sections 1 and 5): the row test,
-- each limit from both sides on exact positions, the tampered rides, places with two stations,
-- and a line that cannot be reached. Geometry 2026-12-20.3. On a1: Tel Aviv HaHagana's zone
-- ends at 476 m, the airport's is 10554 to 11413 m, Navon's starts at 53533 m and its track
-- point is at 53899 m. Tunnel 3 starts at 32783 m.
begin;
create extension if not exists pgtap with schema extensions;
select plan(107);

-- ---- making rides --------------------------------------------------------------------------
-- Rows {line, m, v, src, dt}: dt is the time to the next row. go: from m0 up to, not at, m1.
create function pg_temp.go(line text, m0 double precision, m1 double precision, mps double precision,
  v double precision, src text default 'gps', dt int default 5) returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m0 + (m1 - m0) * k / n, 'v', v, 'src', src, 'dt', dt) order by k)
  from (select greatest(1, round(abs(m1 - m0) / (mps * dt)))::int as n) x, generate_series(0, x.n - 1) k $$;
create function pg_temp.stand(line text, m double precision, seconds int, v double precision,
  src text default 'gps', dt int default 5) returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m, 'v', v, 'src', src, 'dt', dt))
  from generate_series(1, seconds / dt) $$;
create function pg_temp.run(m0 double precision, m1 double precision default 53400, mps double precision default 30,
  dt int default 5, line text default 'a1') returns jsonb language sql as $$
  select pg_temp.go(line, m0, m1, mps, null, 'extrapolated', dt) $$;
create function pg_temp.back(p jsonb) returns jsonb language sql as $$
  select jsonb_agg(e.v || jsonb_build_object('dt', (p->(e.o::int - 2))->'dt') order by e.o desc)
  from jsonb_array_elements(p) with ordinality e(v, o) $$;

create function pg_temp.timed(p jsonb) returns table (o bigint, t int, v jsonb) language sql as $$
  select e.o, (coalesce(sum((e.v->>'dt')::int) over (order by e.o rows between unbounded preceding and 1 preceding), 0))::int, e.v
  from jsonb_array_elements(p) with ordinality e(v, o) $$;
-- Exact positions, one line each ...
create function pg_temp.exact(p jsonb) returns app.ride_position[] language sql as $$
  select array_agg(row(x.t, x.v->>'src', (x.v->>'v')::double precision, array[x.v->>'line'],
                       array[(x.v->>'m')::double precision])::app.ride_position order by x.o) from pg_temp.timed(p) x $$;
-- ... and samples as a phone uploads them.
create function pg_temp.wire(p jsonb) returns jsonb language sql as $$
  select jsonb_agg(jsonb_strip_nulls(jsonb_build_object('t_offset_s', x.t, 'loc_source', x.v->>'src',
           'speed_mps', x.v->'v',
           'accuracy_m', case when x.v->>'src' = 'gps' then 8 end, 'lat', round(extensions.st_y(g.p)::numeric, 5),
           'lon', round(extensions.st_x(g.p)::numeric, 5))) order by x.o)
  from pg_temp.timed(p) x cross join lateral (select extensions.st_transform(extensions.st_setsrid(
    app.track_point('2026-12-20.3', x.v->>'line', (x.v->>'m')::double precision), 2039), 4326) as p) g $$;

-- The names of every rule of the ends that refuses the ride, '' when it passes. For a run that
-- no station takes, the station with the fewest failures speaks.
create function pg_temp.refused(s app.ride_position[], gv text default '2026-12-20.3') returns text language plpgsql as $$
declare
  shape text := (select string_agg(left(x.source, 1), '') from unnest(s) x);
  names text[] := '{}';
  one text[];
  n int := cardinality(s);
  stood text[] := (app.leg_recheck(gv, s)).stood;
begin
  shape := regexp_replace(regexp_replace(shape, '^e+(?=g)', ''), '(?<=g)e+$', '');
  if shape = '' or shape ~ 'e' then
    return case when (app.filter_recheck_ends(gv, s, stood)).from_station is null then 'A0' else 'A0 PASSED' end;
  end if;
  if not (app.filter_recheck_chain(gv, s, true) and app.filter_recheck_chain(gv, s, false)) then
    names := names || 'B'::text;
  end if;
  for k in 0..1 loop
    select f.x into one
    from app.near_stations(gv, (s[case k when 0 then 1 else n end]).line_ids, (s[case k when 0 then 1 else n end]).ms, 306) st
    cross join lateral (select app.filter_recheck_f7(gv, s, k = 1, st.station_id) as x) f
    where not app.in_station_zone(gv, s, array[st.station_id], 3, false) and st.station_id <> all(stood)
    order by cardinality(f.x) limit 1;
    names := names || coalesce(one, array['H']);
  end loop;
  if names = '{}' and (app.filter_recheck_ends(gv, s, stood)).from_station is null then
    names := array['H'];
  elsif names <> '{}' and (app.filter_recheck_ends(gv, s, stood)).from_station is not null then
    return 'PASSED ' || array_to_string(names, ' ');
  end if;
  return array_to_string(array(select distinct x from unnest(names) x order by 1), ' ');
end $$;

-- ---- the row test ----------------------------------------------------------------------------
create function pg_temp.slow(s int[], m double precision[], l text[], d int[], more double precision default 0)
returns boolean language sql as $$ select app.steps_slow(s, m, l, d, 8, 6, more) $$;
select is(pg_temp.slow('{15}', '{106}', '{a}', '{1}'), false, 'row: 106 + 6 m in 15 s are 8 m/s over 14 s');
select is(pg_temp.slow('{15}', '{105.9}', '{a}', '{1}'), true, 'row: 105.9 m are slow for certain');
select is(pg_temp.slow('{15}', '{25.9}', '{a}', '{1}', 10), true, 'row: with 10 s more, 25.9 m are slow');
select is(pg_temp.slow('{15}', '{26}', '{a}', '{1}', 10), false, 'row: and 26 m are not');
select is(pg_temp.slow('{5,5,5}', '{0,0,300}', '{a,a,a}', '{0,0,1}'), true, 'row: a fast step does not pay for a stand before it');
select is(pg_temp.slow('{5,5,5}', '{300,0,0}', '{a,a,a}', '{1,0,0}'), true, 'row: nor for one after it');
select is(pg_temp.slow('{1,1}', '{0,2}', '{a,a}', '{1,1}'), false, 'row: one stretch, one slack: 8 lacking is not above 8');
select is(pg_temp.slow('{2,2}', '{10,10}', '{a,a}', '{1,1}'), false, 'row: 20 + 6 m in 4 s');
select is(pg_temp.slow('{2,2,2}', '{10,10,10}', '{a,a,a}', '{1,1,1}'), true, 'row: 30 + 6 m in 6 s, one stretch');
select is(pg_temp.slow('{2,2,2}', '{10,10,10}', '{a,a,a}', '{1,-1,1}'), false, 'row: each turn is a stretch of its own');
select is(pg_temp.slow('{2,2,2}', '{10,10,10}', '{a,b,a}', '{1,1,1}'), false, 'row: and so is each line');
select is(pg_temp.slow('{2,2,2}', '{10,10,10}', array[null, null, null]::text[], '{0,0,0}'), false, 'row: and each step over a junction');
select is(pg_temp.slow('{1,1,1}', '{2,0,3}', '{a,a,a}', '{-1,0,-1}'), true, 'row: a step without length joins the stretch, against the chainage too');
select is(pg_temp.slow('{1,1,1}', '{2,0,3}', '{a,a,a}', '{-1,0,1}'), false, 'row: it does not join two directions');
select is(pg_temp.slow('{}', '{}', '{}', '{}'), false, 'row: no steps');
select is(pg_temp.slow('{5}', array[null]::double precision[], '{a}', '{1}'), true, 'row: a step without a path is slow');
select is(app.steps_slow('{5}', '{500}', '{a}', '{1}', null, 6, 0), true, 'row: a missing limit refuses');

-- ---- each limit, on exact positions ------------------------------------------------------------
-- A train from the airport to F, one interpolated sample at the start, 4 fixes, and a run.
create function pg_temp.fixes(f double precision) returns jsonb language sql as $$
  select jsonb_build_array(jsonb_build_object('line', 'a1', 'm', 11500, 'v', null, 'src', 'interpolated', 'dt', 985))
         || pg_temp.go('a1', f - 450, f + 150, 30, 30) $$;
create function pg_temp.at(m double precision, dt int, src text default 'extrapolated', v double precision default null,
  line text default 'a1') returns jsonb language sql as $$
  select jsonb_build_array(jsonb_build_object('line', line, 'm', m, 'v', v, 'src', src, 'dt', dt)) $$;
create function pg_temp.limits(name text, rule text, p jsonb) returns setof text language plpgsql as $$
begin
  return next is(pg_temp.refused(pg_temp.exact(p)), rule, name);
  return next is(pg_temp.refused(pg_temp.exact(pg_temp.back(p))), rule, name || ', backwards');
end $$;

select pg_temp.limits('H: the run ends 306 m before the zone', '', pg_temp.fixes(40000) || pg_temp.run(40150, 53227) || pg_temp.at(53227, 5));
select pg_temp.limits('H: 306.1 m', 'H', pg_temp.fixes(40000) || pg_temp.run(40150, 53226.9) || pg_temp.at(53226.9, 5));
select pg_temp.limits('H: a sample 2.9 m inside the zone', '', pg_temp.at(11410.1, 5, 'gps', 30) || pg_temp.fixes(40000) || pg_temp.run(40150));
select pg_temp.limits('H: 3 m inside', 'H', pg_temp.at(11410, 5, 'gps', 30) || pg_temp.fixes(40000) || pg_temp.run(40150));
select pg_temp.limits('A2: a path of 20,006 m', '', pg_temp.fixes(33893) || pg_temp.run(34043));
select pg_temp.limits('A2: 20,006.1 m', 'A2', pg_temp.fixes(33892.9) || pg_temp.run(34042.9));
-- Towards the airport from Tel Aviv: 3,006 m of open track end at 7,687 m, before Tunnel 2.
select is((select sum(p.open_m) from app.track_path('2026-12-20.3', 'a1', 7687, 'a1', 10942) p), 3194::double precision,
  'A2: the open track from km 7.687 to the airport');
select is(pg_temp.refused(pg_temp.exact(pg_temp.go('a1', 500, 7875, 30, 30) || pg_temp.at(7875, 5, 'gps', 30) || pg_temp.run(8025, 10450))), 'A2',
  'A2: 3,067 m of open track');
select is(pg_temp.refused(pg_temp.exact(pg_temp.go('a1', 500, 7936, 30, 30) || pg_temp.at(7936, 5, 'gps', 30) || pg_temp.run(8086, 10450))), '',
  'A2: 3,006 m of open track');
select is(pg_temp.refused(pg_temp.exact(pg_temp.go('a1', 500, 7935.9, 30, 30) || pg_temp.at(7935.9, 5, 'gps', 30) || pg_temp.run(8086, 10450))), 'A2',
  'A2: 3,006.1 m of open track');
select pg_temp.limits('A4: 6 m back on a short run', '', pg_temp.fixes(52999) || pg_temp.at(53149, 1) || pg_temp.run(53143));
select pg_temp.limits('A4: 6.1 m back', 'A4', pg_temp.fixes(52999) || pg_temp.at(53149, 1) || pg_temp.run(53142.9));
select pg_temp.limits('A5: a stand of 1 s', '', jsonb_set(pg_temp.fixes(40000), '{4,dt}', '1') || pg_temp.run(40000, 53500));
select pg_temp.limits('A5: a stand of 2 s', 'A5', jsonb_set(pg_temp.fixes(40000), '{4,dt}', '2') || pg_temp.run(40000, 53500));
select pg_temp.limits('A5: 906 m before the track point, a stand of 16 s', '',
  jsonb_set(pg_temp.fixes(52993), '{4,dt}', '16') || pg_temp.go('a1', 52993, 53443, 30, null, 'extrapolated') || pg_temp.at(53443, 5));
select pg_temp.limits('A5: a stand of 17 s', 'A5',
  jsonb_set(pg_temp.fixes(52993), '{4,dt}', '17') || pg_temp.go('a1', 52993, 53443, 30, null, 'extrapolated') || pg_temp.at(53443, 5));
create function pg_temp.span(s int) returns jsonb language sql as $$  -- 40 steps of 30 s and one of s
  select jsonb_set(pg_temp.fixes(34000), '{4,dt}', '30')
         || (select jsonb_agg(pg_temp.at(34000 + 475 * k, case when k = 40 then s else 30 end)->0 order by k) from generate_series(1, 41) k) $$;
select pg_temp.limits('the run spans 1,201 s', '', pg_temp.span(1));
select pg_temp.limits('the run spans 1,202 s', 'span', pg_temp.span(2));

-- B: rows (seconds before F, metres before F, speed), F at 40000 m, then the run.
create function pg_temp.chain(variadic r double precision[]) returns boolean language sql as $$
  select app.filter_recheck_chain('2026-12-20.3',
    array[row(0, 'interpolated', null, '{a1}', '{11500}')::app.ride_position]
    || (select array_agg(row(1000 - r[3 * k + 1]::int, 'gps', nullif(r[3 * k + 3], -1), '{a1}',
                             array[40000 - r[3 * k + 2]])::app.ride_position order by k)
        from generate_series(0, cardinality(r) / 3 - 1) k)
    || array[row(1005, 'extrapolated', null, '{a1}', '{40150}')::app.ride_position], true) $$;
select is(pg_temp.chain(35,1050,30, 30,900,30, 25,750,30, 15,450,-1, 0,0,-1), true, 'B: a group, then two fixes without a speed');
select is(pg_temp.chain(35,1050,30, 30,900,30, 25,750,30, 15,450,-1, 0,0,8), true, 'B: F at 8 m/s');
select is(pg_temp.chain(35,1050,30, 30,900,30, 25,750,30, 15,450,-1, 0,0,7.9), false, 'B: F at 7.9 m/s');
select is(pg_temp.chain(35,1050,30, 30,900,30, 25,750,30, 15,450,7.9, 0,0,30), false, 'B: a slow fix on the way');
select is(pg_temp.chain(35,1050,30, 30,900,30, 25,750,30, 16,450,-1, 0,0,-1), false, 'B: 16 s to the next gps sample');
select is(pg_temp.chain(30,900,30, 25,750,30, 15,450,-1, 0,0,-1), false, 'B: two fast fixes are no group');
select is(pg_temp.chain(10,54,9, 5,27,9, 0,0,9), true, 'B: a group over 54 + 6 m');
select is(pg_temp.chain(10,53.9,9, 5,27,9, 0,0,9), false, 'B: 53.9 + 6 m are no group');
select is(pg_temp.chain(60,0,0, 8,72,9, 6,54,9, 4,36,9, 2,18,9, 0,0,9), true,
  'B: fixes 2 s apart at 9 m/s, all of them are summed and not the last three');
select is(pg_temp.chain(60,900,0, 50,60,30, 45,55,30, 40,50,30, 30,40,30, 20,20,30, 0,0,30), false, 'B: a gap of 20 s behind F');
select is(pg_temp.chain(25,406,30, 20,256,30, 15,106,-1, 0,0,-1, -1,-1,30), false, 'B: rows out of order never pass');
select is(pg_temp.chain(35,706,30, 30,406,30, 25,256,30, 15,106,-1, 0,0,-1), true, 'B: 106 m in 15 s without a speed');
select is(pg_temp.chain(35,705.9,30, 30,405.9,30, 25,255.9,30, 15,105.9,-1, 0,0,-1), false, 'B: 105.9 m in 15 s without a speed');
select is(app.filter_recheck_chain('2026-12-20.3', array[row(0, 'interpolated', null, '{a1}', '{44000}'),
  row(15, 'gps', null, '{a1}', '{44300}'), row(20, 'gps', null, '{a1}', '{44450}'),
  row(25, 'extrapolated', null, '{a1}', '{44600}')]::app.ride_position[], true), true,
  'B: a group that F6 cut off, 15 s from the ride''s other end');
select is(app.filter_recheck_chain('2026-12-20.3', array[row(0, 'interpolated', null, '{a1}', '{44000}'),
  row(16, 'gps', null, '{a1}', '{44300}'), row(21, 'gps', null, '{a1}', '{44450}'),
  row(26, 'extrapolated', null, '{a1}', '{44600}')]::app.ride_position[], true), false, 'B: 16 s from it');

-- E: a gps sample in Paatei Modiin (to 2,515 m), F beyond the zone.
create function pg_temp.modiin(inside double precision) returns jsonb language sql as $$
  select pg_temp.go('a1', 11500, 24391, 25, 25) || pg_temp.at(2515 - inside, 5, 'gps', 25, 'modiin')
         || pg_temp.go('modiin', 2560, 2810, 25, 25) || pg_temp.run(2810, 6500, 25, 5, 'modiin') $$;
select pg_temp.limits('E: 2.9 m inside the zone of Paatei Modiin', '', pg_temp.modiin(2.9));
select pg_temp.limits('E: 3 m inside', 'E', pg_temp.modiin(3));
-- A3: F in front of that zone, no sample in it. The path meets it.
select ok('A3' = any(app.filter_recheck_f7('2026-12-20.3', pg_temp.exact(
  pg_temp.go('modiin', 900, 1430, 25, 25) || pg_temp.run(2600, 6500, 25, 5, 'modiin')), true, 'modiin-center')),
  'A3: a path through the zone of another station');
select ok(not 'A3' = any(app.filter_recheck_f7('2026-12-20.3', pg_temp.exact(
  pg_temp.go('modiin', 2512.1, 2640, 25, 25) || pg_temp.run(2700, 6500, 25, 5, 'modiin')), true, 'modiin-center')),
  'A3: a path that starts 2.9 m inside the zone does not meet it');
select ok('A3' = any(app.filter_recheck_f7('2026-12-20.3', array[row(0, 'gps', 25, '{modiin}', '{2512}'),
  row(5, 'extrapolated', null, '{modiin}', '{2640}')]::app.ride_position[], true, 'modiin-center')), 'A3: 3 m inside it does');

-- A sample that keeps two lines: a rule fails only when it fails on both.
select is(app.in_station_zone('2026-12-20.3', array[row(0, 'gps', 30, '{a1,a1}', '{11000,20000}')]::app.ride_position[],
  array['ben-gurion-airport'], 10, false), false, 'two kept lines, one of them outside the zone');
select is(app.in_station_zone('2026-12-20.3', array[row(0, 'gps', 30, '{a1,a1}', '{11000,11010}')]::app.ride_position[],
  array['ben-gurion-airport'], 10, false), true, 'both inside');
select is((select s.d from app.near_stations('2026-12-20.3', '{coast,a1}', '{100000,11513}', 306) s where s.station_id = 'ben-gurion-airport'),
  100::double precision, 'near: the nearest of the kept lines');

-- ---- the tampered rides of section 5 -------------------------------------------------------------
create temp table tampered (name text, rule text, p jsonb);
insert into tampered values
  ('300 s standing marked extrapolated', 'A0', pg_temp.go('coast', 71300, 74500, 30, 30)
     || pg_temp.stand('coast', 74500, 300, null, 'extrapolated') || pg_temp.go('coast', 74500, 80000, 30, null, 'extrapolated')
     || pg_temp.go('coast', 80000, 81100, 30, 30)),
  ('a run beside an interpolated sample', 'A0', pg_temp.go('a1', 11500, 36000, 30, 30)
     || pg_temp.go('a1', 36000, 36400, 30, null, 'interpolated') || pg_temp.run(36400)),
  ('a run to Hadera West', 'A1', pg_temp.go('coast', 71300, 80600, 30, 30) || pg_temp.run(80600, 81100, 30, 5, 'coast')),
  ('F 21 km before Navon', 'A2', pg_temp.go('a1', 11500, 32900, 30, 30) || pg_temp.run(32900)),
  ('3.5 km of open track before the airport', 'A2', pg_temp.run(10500, 7250) || pg_temp.go('a1', 7100, 500, 30, 30)),
  ('a run that turns back 100 m', 'A4 A5', pg_temp.go('a1', 11500, 36400, 30, 30) || pg_temp.run(36400, 45000) || pg_temp.run(44750)),
  ('a run of 1 km that turns back 60 m', 'A4', pg_temp.go('a1', 11500, 53033, 30, 30) || pg_temp.run(53033, 53333) || pg_temp.run(53120)),
  ('a walk of 490 s marked as a run', 'A5', pg_temp.go('a1', 11500, 52700, 30, 30) || pg_temp.run(52700, 53400, 1.4)),
  ('a run that jumps ahead and stands 400 s', 'A5', pg_temp.go('a1', 11500, 36400, 30, 30) || pg_temp.run(36400, 53000, 50)
     || pg_temp.stand('a1', 53000, 400, null, 'extrapolated') || pg_temp.run(53000)),
  ('a run that goes 5 m to and fro every second', 'A5', pg_temp.go('a1', 11500, 36480, 30, 30)
     || (select jsonb_agg(pg_temp.at(36600 + k % 2 * 5, 1)->0 order by k) from generate_series(0, 549) k) || pg_temp.run(36620)),
  ('600 s at 25 m/s without a fix before F', 'B', pg_temp.go('a1', 11500, 21400, 30, 30)
     || pg_temp.go('a1', 21400, 36480, 25, null, 'interpolated') || pg_temp.at(36480, 5, 'gps', 20) || pg_temp.run(36600)),
  ('one gps sample after 1,000 s without a fix', 'B', pg_temp.go('a1', 11500, 36480, 25, null, 'interpolated')
     || pg_temp.at(36480, 5, 'gps', 20) || pg_temp.run(36600, 53400, 25)),
  ('two gps samples', 'B', pg_temp.go('a1', 11500, 36360, 25, null, 'interpolated')
     || pg_temp.go('a1', 36360, 36600, 24, 24) || pg_temp.run(36600, 53400, 25)),
  ('three gps samples without speeds', 'B', pg_temp.go('a1', 11500, 36240, 25, null, 'interpolated')
     || pg_temp.go('a1', 36240, 36600, 24, null) || pg_temp.run(36600, 53400, 25)),
  ('130 s on the platform of the airport without speeds', 'B', pg_temp.go('a1', 500, 10950, 30, 30)
     || pg_temp.stand('a1', 10950, 130, null) || pg_temp.go('a1', 10950, 36480, 40, null) || pg_temp.run(36600)),
  ('the same with a sample every second', 'B', pg_temp.go('a1', 500, 10950, 30, 30)
     || pg_temp.stand('a1', 10950, 130, null, 'gps', 1) || pg_temp.go('a1', 10950, 36480, 40, null, 'gps', 1) || pg_temp.run(36600)),
  ('a stop of 300 s and one fast fix', 'B', pg_temp.go('a1', 11500, 36350, 30, 30) || pg_temp.stand('a1', 36350, 300, 0)
     || pg_temp.at(36480, 5, 'gps', 30) || pg_temp.run(36600)),
  ('a gps sample in Paatei Modiin and F beyond', 'E', pg_temp.go('a1', 11500, 24391, 25, 25)
     || pg_temp.go('modiin', 0, 2660, 25, 25) || pg_temp.run(2660, 6500, 25, 5, 'modiin')),
  ('HaMifratz to HaMifratz on the Emek line', 'H', pg_temp.at(26440, 25, 'gps', 30, 'coast')
     || pg_temp.go('emek', 720, 9000, 30, 30) || pg_temp.go('emek', 9000, 700, 30, 30));
select is(pg_temp.refused(app.ride_positions('2026-12-20.3', pg_temp.wire(t.p))), t.rule, t.rule || ' alone: ' || t.name)
from tampered t;

-- Through the RPCs, in chunks of 500.
insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint);
create function pg_temp.finish(n int, s jsonb) returns text language plpgsql as $$
declare
  rid text := '00000000-0000-4000-8000-' || lpad(n::text, 12, '0');
  sec text := repeat('A', 43);
  total int := jsonb_array_length(s);
  body jsonb;
  r jsonb;
begin
  for q in 0..(total - 1) / 500 loop
    body := jsonb_build_object('ride_id', rid, 'ride_secret', sec, 'seq', q, 'samples',
      (select jsonb_agg(e.v || '{"rat": "LTE", "in_service": true, "data_state": "connected", "transport": "cellular"}' order by e.o)
       from jsonb_array_elements(s) with ordinality e(v, o) where (e.o - 1) / 500 = q));
    if q = 0 then
      body := body || jsonb_build_object('ride', jsonb_build_object('schema_version', 1, 'geom_version', '2026-12-20.3',
        'platform', 'android', 'app_version', '1.0.0', 'os_version', '16', 'filter_version', 1,
        'budget_profile', 'light', 'consent_version', 1, 'device_maker', 'samsung',
        'device_model', 'SM-S921B', 'operator_mccmnc', '42502', 'operator_source', 'api',
        'sim_mccmnc', '42502', 'roaming', false, 'multi_sim', false,
        'started_hour', '2027-01-05T06:00:00+02:00', 'duration_s', (s->-1->>'t_offset_s')::int,
        'sample_count', total, 'test_bytes_down', 0, 'test_bytes_up', 0));
    end if;
    r := rpc.ingest_chunk(body, pg_catalog.sha256(('addr-' || n)::bytea), false, 1000);
    if (r->>'http')::int <> 200 then
      return 'chunk ' || q || ': ' || r::text;
    end if;
  end loop;
  r := rpc.finish_ride(jsonb_build_object('ride_id', rid, 'ride_secret', sec, 'chunk_count', (total - 1) / 500 + 1, 'sample_count', total));
  return concat_ws(' ', r->>'http', r->'body'->>'status', r->'body'->>'check');
end $$;
select is((select string_agg(x.name || ': ' || x.a, '; ') from (
    select t.name, pg_temp.finish((row_number() over (order by t.name))::int, pg_temp.wire(t.p)) as a from tampered t) x
  where x.a <> '422 invalid C3'), null, 'finish refuses every tampered ride with C3');
select is((select count(*) from app.ride_stubs where check_name = 'C3'), (select count(*) from tampered), 'each leaves a C3 stub');

-- ---- one place, two stations -----------------------------------------------------------------------
select is(pg_temp.finish(101, pg_temp.wire(pg_temp.go('emek', 720, 15600, 25, 25))), '200 accepted',
  'finish of a ride on the Emek line from HaMifratz to Yokneam');
select is((select from_station || ' > ' || to_station || ' ' || app.ride_route(from_station, to_station)
           from app.rides where ride_id = '00000000-0000-4000-8000-000000000101'),
  'hamifratz-central > yokneam beit-shean-atlit', 'it holds the id of the place, and its route is found');
select is(app.ride_route('hamifratz-central', 'nahariya'), 'nahariya-beer-sheva', 'a route with the station itself goes first');
select is(app.ride_route(null, 'navon'), null, 'no station, no route');
select is((select array_agg(p.station_id order by p.station_id) from app.station_places('2026-12-20.3') p
           where p.place_id = 'hamifratz-central'), '{hamifratz-central,hamifratz-central-emek}', 'the stations of the place');
update app.config set value = jsonb_set(value, '{f6_same_place}', '[["no-such-station", "hamifratz-central-emek", "hamifratz-central"]]')
where key = 'filter_recheck';
select is((select string_agg(distinct p.place_id, ' ') from app.station_places('2026-12-20.3') p where p.station_id like 'hamifratz%'),
  'hamifratz-central-emek', 'the place takes the first id that the version has');
update app.config set value = jsonb_set(value, '{f6_same_place}', '[]') where key = 'filter_recheck';
select is((select count(*) from app.station_places('2026-12-20.3') p where p.place_id <> p.station_id), 0::bigint, 'no groups');

-- ---- a line that cannot be reached -----------------------------------------------------------------
-- Line b has no junction with line a. The model raises there; the server refuses the ride.
insert into app.geom_versions (geom_version, source_url, replication_timestamp, license, attribution, counts, params, file_sha256, notes)
select '2099-01-01.1', source_url, replication_timestamp, license, attribution, counts, params, file_sha256, notes
from app.geom_versions where geom_version = '2026-12-20.3';
insert into app.lines (geom_version, line_id, name_en, name_he, length_km)
select '2099-01-01.1', x, x, x, 30 from unnest(array['a', 'b']) x;
insert into app.track (geom_version, line_id, geom, geom_4326, bridges_km)
select '2099-01-01.1', x.l, x.g, extensions.st_transform(extensions.st_force2d(x.g), 4326), '[]'
from (select l, extensions.st_setsrid(extensions.st_makeline(extensions.st_makepointm(180000, y, 0),
             extensions.st_makepointm(210000, y, 30000)), 2039) as g
      from (values ('a', 650000), ('b', 650200)) v(l, y)) x;
insert into app.stations (geom_version, station_id, name_he, name_en, name_ar, osm, underground, geom_4326)
select '2099-01-01.1', s, s, s, s, z.osm, u, extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(x, 650000), 2039), 4326)
from (values ('p', 181000, false), ('u', 200000, true)) v(s, x, u),
     (select osm from app.stations where geom_version = '2026-12-20.3' limit 1) z;
insert into app.station_lines (geom_version, station_id, line_id, km, offset_m, platform_km_start, platform_km_end,
  platform_source, zone_km_start, zone_km_end, zone_clipped, osm_tunnel_at_station)
select '2099-01-01.1', v.s, 'a', v.km, 0, v.km - 0.1, v.km + 0.1, z.platform_source, v.km - 0.4, v.km + 0.4, false, false
from (values ('p', 1.0), ('u', 20.0)) v(s, km),
     (select platform_source from app.station_lines where geom_version = '2026-12-20.3' limit 1) z;
insert into app.tunnels (geom_version, tunnel_id, line_id, km_start, km_end, length_m, portals)
select '2099-01-01.1', 't', 'a', 5, 30, 25000, portals from app.tunnels where geom_version = '2026-12-20.3' limit 1;
select app.derive_geometry('2099-01-01.1');
create function pg_temp.island(l text, last_l text) returns text language sql as $$
  select pg_temp.refused(pg_temp.exact(pg_temp.go('a', 1450, 12000, 30, 30) || pg_temp.go(l, 12000, 12750, 30, null)
                                       || pg_temp.run(12750, 19450, 30, 5, l) || pg_temp.at(19500, 5, 'extrapolated', null, last_l)), '2099-01-01.1') $$;
select is(pg_temp.island('a', 'a'), '', 'a ride on the reached line passes');
select is(pg_temp.island('a', 'b'), 'H', 'a last sample on the other line is near no station');
select ok(pg_temp.island('b', 'a') ~ 'A2 A3 A4 A5 B', 'F and the run on the other line fail every rule that asks for a path');

-- ---- two pairs with the same sum ---------------------------------------------------------------
-- Halfway between the zones of Kiryat Motzkin and Kiryat Haim, 103.5 m to each: the lower id wins.
create function pg_temp.halfway() returns jsonb language sql as $$
  select pg_temp.at(20911.5, 1900, 'gps', 30, 'coast') || pg_temp.go('coast', 76000, 81150, 30, 30) $$;
select is((select f.from_station from app.filter_recheck_ends('2026-12-20.3', pg_temp.exact(pg_temp.halfway()), '{}') f),
  'kiryat-haim', 'H: equal sums, the lower id at the start');
select is((select f.to_station from app.filter_recheck_ends('2026-12-20.3', pg_temp.exact(pg_temp.back(pg_temp.halfway())), '{}') f),
  'kiryat-haim', 'H: equal sums, the lower id at the end');

select * from finish();
rollback;
