-- Ticket 0050: a stand at the edge of a station zone (migrations 20261223300200 and 20261223300300;
-- docs/plans/2026-12-24-server-recheck-zone-edge.md). A sample from 3 m before the edge to 3 m inside it may be
-- in the station or not: a step that is slow for certain by itself, with both samples there, is a stand in it,
-- unless the whole part is a track stop.
-- Geometry 2026-12-20.3. Zones on coast: Akko's ends at 9352 m, Kiryat Motzkin's at 20808 m, Kiryat Haim's
-- starts at 21015 m;
-- Binyamina's ends at 71175 m, Caesarea's is 73532 to 74378 m, Hadera West's starts at 81236 m.
begin;
create extension if not exists pgtap with schema extensions;
select plan(145);

-- ---- making rides (as in test 17) ------------------------------------------------------------
-- Rows {line, m, v, src, dt}: dt is the time to the next row. go: from m0 up to, not at, m1.
create function pg_temp.go(line text, m0 double precision, m1 double precision, mps double precision,
  v double precision, src text default 'gps', dt int default 5) returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m0 + (m1 - m0) * k / n, 'v', v, 'src', src, 'dt', dt) order by k)
  from (select greatest(1, round(abs(m1 - m0) / (mps * dt)))::int as n) x, generate_series(0, x.n - 1) k $$;
create function pg_temp.stand(line text, m double precision, seconds int, v double precision,
  src text default 'gps', dt int default 5) returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m, 'v', v, 'src', src, 'dt', dt))
  from generate_series(1, seconds / dt) $$;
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

create function pg_temp.at(m double precision, dt int default 5, v double precision default 30, src text default 'gps',
  line text default 'coast') returns jsonb language sql as $$
  select jsonb_build_array(jsonb_build_object('line', line, 'm', m, 'v', v, 'src', src, 'dt', dt)) $$;
create function pg_temp.train(m0 double precision, m1 double precision) returns jsonb language sql as $$
  select pg_temp.go('coast', m0, m1, 30, 30) $$;

-- The rules that refuse a ride, '' when it passes: `ends` for those of test 16.
create function pg_temp.refused(s app.ride_position[]) returns text language sql as $$
  select array_to_string(case when (app.filter_recheck_ends('2026-12-20.3', s, l.stood)).from_station is null then '{ends}'::text[] else '{}' end
    || l.failed || case when app.slow_stretch_s('2026-12-20.3', s) <= 600 then '{}'::text[] else '{G}' end, ' ')
  from app.leg_recheck('2026-12-20.3', s) l $$;
create function pg_temp.limits(name text, rule text, p jsonb) returns setof text language plpgsql as $$
begin
  return next is(pg_temp.refused(pg_temp.exact(p)), rule, name);
  return next is(pg_temp.refused(pg_temp.exact(pg_temp.back(p))), rule, name || ', backwards');
end $$;


-- ---- D: the held time of a station on the way ------------------------------------------------------
-- A stand of the given seconds from its first fix to its last, the fixes moving to and fro by `noise`.
create function pg_temp.rest(m double precision, seconds int, v double precision default 0, noise double precision default 0) returns jsonb language sql as $$
  select jsonb_agg(pg_temp.at(m + case when k % 2 = 1 then noise else 0 end, case when k = seconds / 5 - 1 then 5 + seconds % 5 else 5 end, v)->0 order by k)
  from generate_series(0, seconds / 5) k $$;
create function pg_temp.stay(m double precision, seconds int, v double precision default 0, noise double precision default 0) returns jsonb language sql as $$
  select pg_temp.train(71300, 73400) || pg_temp.rest(m, seconds, v, noise) || pg_temp.train(74500, 81200) $$;
select pg_temp.limits('D: 180 s, ' || x.name, '', pg_temp.stay(x.m, 180, x.v, x.noise)) from (values
  ('1 m inside the edge', 73533, 0, 0), ('2 m before it', 73530, 0, 0), ('2 m before it without speeds', 73530, null, 0),
  ('to and fro by 3.4 m over it', 73530.5, 0, 3.4)) x(name, m, v, noise);
select pg_temp.limits('D: 181 s, ' || x.name, 'D', pg_temp.stay(x.m, 181, x.v, x.noise)) from (values
  ('1 m inside the edge', 73533, 0, 0), ('2 m before it', 73530, 0, 0), ('2 m before it without speeds', 73530, null, 0),
  ('to and fro by 3.4 m over it', 73530.5, 0, 3.4)) x(name, m, v, noise);
select pg_temp.limits('D: 1,150 s, 1 m inside', 'D', pg_temp.stay(73533, 1150));
select pg_temp.limits('D: 3.1 m before the edge a stand is not in the station', 'C', pg_temp.stay(73528.9, 100));
-- The time in a part goes on from the edge into the station and over fast steps, but not over a moving group.
create function pg_temp.edge_and_deeper(fixes int) returns jsonb language sql as $$
  select pg_temp.train(71300, 73400) || pg_temp.rest(73533, 100)
         || coalesce((select jsonb_agg(pg_temp.at(73600 + 60 * k)->0 order by k) from generate_series(1, fixes) k), '[]')
         || pg_temp.rest(73900, 100) || pg_temp.train(74500, 81200) $$;
select pg_temp.limits('D: 100 s at the edge and 100 s deeper in one part', 'D', pg_temp.edge_and_deeper(0));
select pg_temp.limits('D: with two fast fixes between them', 'D', pg_temp.edge_and_deeper(2));
select pg_temp.limits('D: with a moving group between them', '', pg_temp.edge_and_deeper(3));
-- Train steps over the edge have no limit in time: 44 m in 5 s, from 2 m inside to 42 m before it, for 600 s. One fix
-- of every step lies 39 m before the grown zone, so none is a stand step by its place. That a step which is not slow
-- for certain by itself adds nothing is asked by the row of steps below and by 'stood: 26.1 m'.
select pg_temp.limits('D: 600 s to and fro over the edge without speeds at 8.8 m/s', '', pg_temp.train(71300, 73400)
  || (select jsonb_agg(pg_temp.at(case when k % 2 = 0 then 73490 else 73534 end, 5, null)->0 order by k) from generate_series(0, 120) k)
  || pg_temp.train(74500, 81200));
-- 177 s surely in the station, then fixes a second apart at rest on the edge. No step of 1 s is slow for certain
-- by itself, only the row is: the filter may have seen a slow step outside the zone.
select pg_temp.limits('D: a row of steps that is slow only as a whole does not count', '', pg_temp.train(71300, 73400)
  || pg_temp.at(73533, 1, 0) || pg_temp.at(73533, 1, 0) || pg_temp.at(73533, 1, 0) || pg_temp.at(73533, 1, 0) || pg_temp.at(73533, 5, 0)
  || pg_temp.rest(73900, 177) || pg_temp.train(74500, 81200));

-- ---- a track stop at an edge ----------------------------------------------------------------------------
-- Between two fast fixes: at most 3 m inside the zone, so the filter may have placed all of it outside.
create function pg_temp.exit_stop(m double precision, seconds int) returns jsonb language sql as $$
  select pg_temp.train(71300, 74250) || pg_temp.at(m) || pg_temp.rest(m, seconds - 10) || pg_temp.at(m) || pg_temp.train(74500, 81200) $$;
select pg_temp.limits('stop: 480 s at the exit edge, 1 m inside', '', pg_temp.exit_stop(74377, 480));
select pg_temp.limits('stop: 481 s', 'D', pg_temp.exit_stop(74377, 481));
select pg_temp.limits('stop: 480 s, 1 m outside', '', pg_temp.exit_stop(74379, 480));
select pg_temp.limits('stop: 481 s, 1 m outside', 'D', pg_temp.exit_stop(74379, 481));
select pg_temp.limits('stop: 300 s, 3 m inside', 'D', pg_temp.exit_stop(74375, 300));
-- A stop starts no sum again by its own fixes, also when they touch the zone.
create function pg_temp.two_stops(seconds int, between_m double precision) returns jsonb language sql as $$
  select pg_temp.train(71300, 74250) || pg_temp.at(74379) || pg_temp.rest(74379, 460) || pg_temp.at(between_m) || pg_temp.train(74500, 76000)
         || pg_temp.rest(76000, seconds - 10) || pg_temp.train(76000, 81200) $$;
select is(pg_temp.refused(pg_temp.exact(pg_temp.two_stops(470, 74379))), 'C', 'stop: 470 s 1 m outside a zone and 470 s farther on');
select is(pg_temp.refused(pg_temp.exact(pg_temp.back(pg_temp.two_stops(470, 74379)))), 'D', 'stop: the other way round the second one is in a station');

-- ---- the stations in which the ride stood -----------------------------------------------------------------
-- Rows (seconds, metres on coast, speed, -1 for none).
create function pg_temp.stood(variadic r double precision[]) returns text language sql as $$
  select array_to_string((app.leg_recheck('2026-12-20.3', (select array_agg(row(r[3 * k + 1]::int, 'gps', nullif(r[3 * k + 3], -1), '{coast}',
    array[r[3 * k + 2]])::app.ride_position order by k) from generate_series(0, cardinality(r) / 3 - 1) k))).stood, ' ') $$;
select is(pg_temp.stood(0,73900,0, 5,73925.9,0), 'caesarea-pardes-hana', 'stood: 25.9 m in 5 s');
select is(pg_temp.stood(0,73900,0, 5,73926.1,0), '', 'stood: 26.1 m are not slow for certain');
select is(pg_temp.stood(0,73900,0, 15,73900,0), 'caesarea-pardes-hana', 'stood: a step of 15 s');
select is(pg_temp.stood(0,73900,0, 16,73900,0), '', 'stood: a step of 16 s is no stand step');
select is(pg_temp.stood(0,73529.1,0, 5,73529.1,0), 'caesarea-pardes-hana', 'stood: 2.9 m before the zone');
select is(pg_temp.stood(0,73528.9,0, 5,73528.9,0), '', 'stood: 3.1 m before it');
select is(pg_temp.stood(0,73528.9,0, 5,73529.1,0), '', 'stood: only the later fix of the two in reach of the zone');
select is(pg_temp.stood(0,73529.1,0, 5,73528.9,0), '', 'stood: only the earlier one');
select is(pg_temp.stood(0,73900,0, 5,73900,0, 10,74390,0, 15,81240,0, 20,81240,0), 'caesarea-pardes-hana hadera-west', 'stood: in two stations');
select is(pg_temp.stood(0,73900,9, 5,73900,9), '', 'stood: one moving group and no part');
select is(pg_temp.stood(0,73000,30, 5,73150,30, 10,73300,30, 15,73530,-1, 20,73530,9), '', 'stood: a chain step with a speed is no stand step');
select is(pg_temp.stood(0,73000,30, 5,73150,30, 10,73300,30, 15,73530,-1, 20,73530,-1), 'caesarea-pardes-hana', 'stood: one without a speed is');
select is(pg_temp.stood(0,73700,30, 5,73900,-1, 10,73900,9), '', 'stood: a chain step from a fix without a speed is none');
select is(pg_temp.stood(0,73700,30, 5,73900,0, 10,73900,9), 'caesarea-pardes-hana', 'stood: from a fix at rest it is one, rule S');
select is(pg_temp.stood(0,73900,9, 5,73900,0, 10,74100,30), 'caesarea-pardes-hana', 'stood: and to one');
-- Alone of at most 480 s: another stop before it does not matter here.
create function pg_temp.legs(p jsonb) returns text language sql as $$
  select array_to_string(l.failed, ' ') || '/' || array_to_string(l.stood, ' ') from app.leg_recheck('2026-12-20.3', pg_temp.exact(p)) l $$;
create function pg_temp.edge_after_stop(seconds int) returns jsonb language sql as $$
  select pg_temp.train(71300, 72000) || pg_temp.rest(72000, 300) || pg_temp.train(72000, 73400) || pg_temp.at(73530) || pg_temp.rest(73530, seconds - 10)
         || pg_temp.at(73530) || pg_temp.train(73650, 81200) $$;
select is(pg_temp.legs(pg_temp.edge_after_stop(170)), '/', 'stood: a track stop of 170 s at an edge is no stand');
select is(pg_temp.legs(pg_temp.edge_after_stop(300)), 'D/', 'stood: nor one of 300 s that only the sum refuses');
select is(pg_temp.legs(pg_temp.edge_after_stop(480)), 'D/', 'stood: nor one of 480 s');
select is(pg_temp.legs(pg_temp.edge_after_stop(481)), 'D/caesarea-pardes-hana', 'stood: one of 481 s is');
select is(pg_temp.legs(pg_temp.train(71300, 72000) || pg_temp.rest(72000, 600) || pg_temp.train(72000, 73400) || pg_temp.rest(73900, 60) || pg_temp.train(74500, 81200)),
  'C/caesarea-pardes-hana', 'stood: also in a part after the one that fails');

-- ---- H: a stand at the ride's own ends --------------------------------------------------------------------
create function pg_temp.from_binyamina(m double precision, seconds int) returns jsonb language sql as $$
  select pg_temp.rest(m, seconds) || pg_temp.train(71350, 81200) $$;
select pg_temp.limits('H: 10 s at rest 1 m outside the zone of its own station', 'ends', pg_temp.from_binyamina(71176, 10));
select pg_temp.limits('H: 5 s', 'ends', pg_temp.from_binyamina(71176, 5));
select pg_temp.limits('H: 10 s, 2 m inside', 'ends', pg_temp.from_binyamina(71173, 10));
select pg_temp.limits('H: a fix 2 m inside without a stand', '', pg_temp.at(71173) || pg_temp.train(71350, 81200));
select pg_temp.limits('H: a track stop of 470 s, 1 m outside', '', pg_temp.at(71176) || pg_temp.rest(71176, 460) || pg_temp.at(71176) || pg_temp.train(71350, 81200));
select pg_temp.limits('H: 481 s', 'ends D', pg_temp.at(71176) || pg_temp.rest(71176, 471) || pg_temp.at(71176) || pg_temp.train(71350, 81200));
select pg_temp.limits('H: 1,150 s, 1 m inside', 'ends D', pg_temp.from_binyamina(71174, 1150));
-- Kiryat Motzkin and Kiryat Haim are 207 m apart: a stand in the nearer one leaves the other as the end.
create function pg_temp.to_motzkin(at_m double precision, seconds int) returns text language sql as $$
  select coalesce(e.from_station || ' > ' || e.to_station, 'none') || ' ' || array_to_string(l.failed, ' ')
  from (select pg_temp.exact(pg_temp.train(9452, 20700) || pg_temp.rest(at_m, seconds)) as s) r
  cross join lateral app.leg_recheck('2026-12-20.3', r.s) l cross join lateral app.filter_recheck_ends('2026-12-20.3', r.s, l.stood) e $$;
select is(pg_temp.to_motzkin(20807, 175), 'akko > kiryat-haim ', 'H: 175 s in Kiryat Motzkin at the end, 1 m inside');
select is(pg_temp.to_motzkin(20758, 175), 'akko > kiryat-haim ', 'H: 50 m inside');
select is(pg_temp.to_motzkin(20807, 185), 'akko > kiryat-haim D', 'H: 185 s are a stay on the way');

-- ---- S: a last fix at rest is no F7 chain --------------------------------------------------------------------
-- The chain from the ride's start reaches its last gps sample. Then the interpolated samples that decision 36 accepts.
create function pg_temp.slow_end(seconds int, v double precision, tail_s int default 15) returns jsonb language sql as $$
  select pg_temp.train(71300, 81050) || pg_temp.at(81050, seconds) || pg_temp.at(81050, 5, v)
         || coalesce((select jsonb_agg(pg_temp.at(81050, 5, null, 'interpolated')->0) from generate_series(1, tail_s / 5)), '[]') $$;
select pg_temp.limits('S: a last fix at rest 15 s after a fast one, and 15 s interpolated', 'C', pg_temp.slow_end(15, 0));
select pg_temp.limits('S: 7.9 m/s', 'C', pg_temp.slow_end(15, 7.9));
select pg_temp.limits('S: 8 m/s', '', pg_temp.slow_end(15, 8));
select pg_temp.limits('S: 5 s', 'C', pg_temp.slow_end(5, 0));
select pg_temp.limits('S: a step of 1 s is not slow for certain', '', pg_temp.slow_end(1, 0));
select pg_temp.limits('S: without the interpolated samples', 'C', pg_temp.slow_end(15, 0, 0));
select pg_temp.limits('S: without a speed it passes, a stated limit', '', pg_temp.slow_end(15, null));
select pg_temp.limits('S: the same 16 s later does not', 'C', pg_temp.slow_end(16, null));
select pg_temp.limits('S: the interpolated samples alone, decision 36', '', pg_temp.train(71300, 81050) || pg_temp.at(81050) || (select jsonb_agg(pg_temp.at(81050, 5, null, 'interpolated')->0) from generate_series(1, 3)));

-- ---- J: a step between two gps samples keeps its line ------------------------------------------------------------
-- The switch of `east` from `coast` is at coast 76368 m. A place 21 m after it keeps both lines, 42 m apart by track.
create function pg_temp.pos(places text, src text, t int) returns app.ride_position language sql as $$
  select row(t, src, null, array_agg(split_part(x.k, ':', 1) order by x.o),
             array_agg(split_part(x.k, ':', 2)::double precision order by x.o))::app.ride_position
  from string_to_table(places, ' ') with ordinality x(k, o) $$;
create function pg_temp.step(a text, b text, a_src text default 'gps', b_src text default 'gps') returns text language sql as $$
  select concat_ws(' ', round(x.metres), coalesce(x.line_id, 'no line'), x.direction)
  from app.position_step('2026-12-20.3', pg_temp.pos(a, a_src, 0), pg_temp.pos(b, b_src, 5)) x $$;
select is(pg_temp.step('east:21 coast:76389', 'east:21 coast:76389'), '0 east 0', 'J: at rest beside a switch');
select is(pg_temp.step('east:21 coast:76389', 'east:21 coast:76389', x.a, x.b), '42 no line 0', 'J: not from ' || x.a || ' to ' || x.b)
from (values ('gps', 'interpolated'), ('interpolated', 'gps'), ('interpolated', 'interpolated'), ('gps', 'extrapolated'), ('extrapolated', 'gps')) x(a, b);
select is(pg_temp.step('east:25', 'east:21 coast:76389'), '4 east -1', 'J: the later sample keeps the one line of the earlier one');
select is(pg_temp.step('east:21 coast:76389', 'east:25'), '46 no line 0', 'J: it does not keep `coast`, and the earlier one may have been there');
select is(pg_temp.step('coast:76389', 'east:21'), '42 no line 0', 'J: no line in common');
select is(pg_temp.step('east:21 coast:76389', 'east:26 coast:76399'), '10 coast 1', 'J: the longest of the pairs that count');
-- Rule B walks from F inward and still names the earlier sample first: 4 m in 5 s without a speed are slow.
select is(app.filter_recheck_chain('2026-12-20.3', array[pg_temp.pos(x.p, 'gps', 0), pg_temp.pos('east:21 coast:76389', 'gps', 5),
  pg_temp.pos('east:200', 'extrapolated', 10)], true), x.answer, 'J, B: from ' || x.p) from (values ('east:25', false), ('east:60', true)) x(p, answer);
select is((select array_agg(k.line_id || ' ' || round(k.m) order by k.o) from app.track_candidates('2026-12-20.3', 32.46576, 34.94413) with ordinality k(line_id, m, d, o)),
  '{east 21,coast 76389}', 'J: the place of the rides below, as a phone uploads it');
-- A stand of so many seconds there between two trains on `coast`, a gps sample every 5 s, as uploaded.
create function pg_temp.at_switch(seconds int, back boolean default false, lat1 double precision default 32.46576, lon1 double precision default 34.94413) returns jsonb language sql as $$
  with r as (select pg_temp.train(74400, 76260) as a, pg_temp.stand('coast', 76389, seconds, 0) as s, pg_temp.train(76540, 81200) as b)
  select jsonb_agg(case when e.v->>'speed_mps' = '0' then e.v || case when e.o % 2 = 0 then jsonb_build_object('lat', 32.46576, 'lon', 34.94413)
                                                                     else jsonb_build_object('lat', lat1, 'lon', lon1) end else e.v end order by e.o)
  from r, jsonb_array_elements(pg_temp.wire(case when back then pg_temp.back(r.a || r.s || r.b) else r.a || r.s || r.b end)) with ordinality e(v, o) $$;
create function pg_temp.uploaded(s jsonb) returns text language sql as $$ select pg_temp.refused(app.ride_positions('2026-12-20.3', s)) $$;
select is(pg_temp.uploaded(pg_temp.at_switch(x.s, x.back)), x.answer, 'J: a stand of ' || x.s || ' s beside the switch' || case when x.back then ', backwards' else '' end)
from (values (475, false, ''), (475, true, ''), (480, false, 'C'), (480, true, 'C'), (1150, false, 'C G'), (1150, true, 'C G')) x(s, back, answer);
select is(pg_temp.uploaded(pg_temp.at_switch(1150, false, 32.46579, 34.94415)), 'C G', 'J: to and fro by 3.8 m there');

-- ---- two stations at one place on the line ------------------------------------------------------------------
-- Binyamina's zone goes on to 73536 m, 4 m into Caesarea's: up to 73539 m both hold a fix.
update app.station_lines set zone_km_end = 73.536 where geom_version = '2026-12-20.3' and station_id = 'binyamina' and line_id = 'coast';
select is(pg_temp.stood(0,73538,0, 5,73538,0), '', 'stood: where two stations may hold both fixes, neither is named');
select is(pg_temp.stood(0,73540,0, 5,73538,0), 'caesarea-pardes-hana', 'stood: only one of them holds both');
update app.station_lines set zone_km_end = 71.175 where geom_version = '2026-12-20.3' and station_id = 'binyamina' and line_id = 'coast';

-- ---- a missing value, and rides that fail A0 -----------------------------------------------------------------
create function pg_temp.pair(stood text[]) returns text language sql as $$
  select f.from_station || ' > ' || f.to_station from app.filter_recheck_ends('2026-12-20.3', pg_temp.exact(pg_temp.train(71300, 81200)), stood) f $$;
select is(pg_temp.pair('{}'), 'binyamina > hadera-west', 'ends: no station in which it stood');
select is(pg_temp.pair('{binyamina}'), null, 'ends: it stood in the first');
select is(pg_temp.pair('{hadera-west}'), null, 'ends: it stood in the last');
select is(pg_temp.pair('{caesarea-pardes-hana}'), 'binyamina > hadera-west', 'ends: it stood in one on the way');
select is(pg_temp.pair(null), null, 'ends: no answer of the legs refuses');
select is(pg_temp.pair(array[null]::text[]), null, 'ends: nor does a null in it pass');
create function pg_temp.answer(s app.ride_position[]) returns text language sql as $$
  select coalesce(array_to_string(l.failed, ' '), 'null') || '/' || coalesce(array_to_string(l.stood, ' '), 'null') from app.leg_recheck('2026-12-20.3', s) l $$;
select is(pg_temp.answer('{}'), 'C D F/null', 'legs: no samples');
select is(pg_temp.answer(array[row(0, 'gps', 30, '{coast}', '{84000}'), row(null, 'gps', 30, '{coast}', '{84150}')]::app.ride_position[]), 'C D F/null', 'legs: a sample without an offset');
select ok(pg_temp.answer(array[row(0, 'gps', 30, '{coast}', '{84000}'), row(5, 'gps', 30, null, null)]::app.ride_position[]) ~ 'C', 'legs: a gps sample without a line');
select ok(pg_temp.answer(pg_temp.exact(x.p)) is not null, 'legs: ' || x.name || ' gets an answer') from (values
  ('a run in the middle', pg_temp.train(71300, 74500) || pg_temp.go('coast', 74500, 80000, 30, null, 'extrapolated') || pg_temp.train(80000, 81200)),
  ('a run beside an interpolated sample', pg_temp.train(71300, 74500) || pg_temp.go('coast', 74500, 75000, 30, null, 'interpolated') || pg_temp.go('coast', 75000, 81200, 30, null, 'extrapolated')),
  ('extrapolated samples only', pg_temp.go('coast', 71300, 81200, 30, null, 'extrapolated')),
  ('one sample', pg_temp.at(71300)), ('one extrapolated sample', pg_temp.at(71300, 5, null, 'extrapolated'))) x(name, p);

-- ---- through the finish ------------------------------------------------------------------------------------------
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
select is(pg_temp.finish(1, pg_temp.wire(pg_temp.train(71300, 73400) || pg_temp.rest(73533, 170) || pg_temp.train(73650, 81200))), '200 accepted', 'finish: 175 s on the way, from 1 m inside the edge');
select is(pg_temp.finish(2, pg_temp.wire(pg_temp.stay(73533, 1150))), '422 invalid C3', 'finish: 1,150 s');
select is(pg_temp.finish(3, pg_temp.wire(pg_temp.from_binyamina(71176, 10))), '422 invalid C3', 'finish: 10 s at rest at the ride''s start');
select is(pg_temp.finish(4, pg_temp.wire(pg_temp.back(pg_temp.from_binyamina(71176, 10)))), '422 invalid C3', 'finish: and at its end');
select is(pg_temp.finish(5, pg_temp.wire(pg_temp.from_binyamina(71174, 1150))), '422 invalid C3', 'finish: 1,150 s there');
select is(pg_temp.finish(6, pg_temp.wire(pg_temp.at(71176) || pg_temp.rest(71176, 460) || pg_temp.at(71176) || pg_temp.train(71350, 81200))), '200 accepted', 'finish: a track stop of 470 s there');
select is(pg_temp.finish(8, pg_temp.wire(pg_temp.slow_end(15, 0))), '422 invalid C3', 'finish: a last fix at rest and 15 s interpolated');
select is(pg_temp.finish(9, pg_temp.wire(pg_temp.back(pg_temp.slow_end(15, 0)))), '422 invalid C3', 'finish: the same at the ride''s start');
select is(pg_temp.finish(10, pg_temp.wire(pg_temp.slow_end(15, null))), '200 accepted', 'finish: without a speed');
select is(pg_temp.finish(11, pg_temp.at_switch(1150)), '422 invalid C3', 'finish: 1,150 s beside the switch');
select is(pg_temp.finish(12, pg_temp.at_switch(300)), '200 accepted', 'finish: a track stop of 305 s there');
select is(pg_temp.finish(7, pg_temp.wire(pg_temp.train(71300, 74500) || pg_temp.go('coast', 74500, 80000, 30, null, 'extrapolated') || pg_temp.train(80000, 81200))),
  '422 invalid C3', 'finish: a run in the middle of the ride is refused and does not raise');

select * from finish();
rollback;
