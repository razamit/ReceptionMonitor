-- W0025 S6: rules C, D, F and G of the server re-check (migration 20261223300300;
-- docs/plans/2026-12-23-server-recheck.md, sections 1 and 5): each limit from both sides on exact
-- positions, the tampered rides, each refused by its rule alone, and rides that must pass.
-- Geometry 2026-12-20.3. On coast: Binyamina's zone ends at 71175 m, Caesarea's is 73532 to
-- 74378 m, Hadera West's 81236 to 82072 m, Netanya's starts at 95025 m; Haifa's ends of
-- HaMifratz and Center are at 26391 and 30557 m.
begin;
create extension if not exists pgtap with schema extensions;
select plan(168);

-- ---- making rides (as in test 16) ------------------------------------------------------------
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

-- ---- C, train steps ----------------------------------------------------------------------------
-- A slow fix at the start of the ride is in the part before the first group: never a track stop.
-- The step from it is never chain (rule S of ticket 0050). From a fix without a speed it is chain towards the
-- ride's end, unless a gap of 16 s farther on ends the chain.
create function pg_temp.gap(m0 double precision, m1 double precision default 95020) returns jsonb language sql as $$
  select pg_temp.train(m0, 90000) || pg_temp.at(90000, 16) || pg_temp.train(90480, m1) $$;
select pg_temp.limits('a train', '', pg_temp.train(82200, 95020));
select pg_temp.limits('C: 106 m in 15 s', '', pg_temp.at(82200, 15, 5) || pg_temp.gap(82306));
select pg_temp.limits('C: 105.9 m in 15 s', 'C', pg_temp.at(82200, 15, 5) || pg_temp.gap(82305.9));
select pg_temp.limits('C: the same without the gap', 'C', pg_temp.at(82200, 15, 5) || pg_temp.train(82305.9, 95020));
select pg_temp.limits('C: from a fix without a speed, with the gap', 'C', pg_temp.at(82200, 15, null) || pg_temp.gap(82305.9));
select pg_temp.limits('C: from a fix without a speed, without the gap', '', pg_temp.at(82200, 15, null) || pg_temp.train(82305.9, 95020));
select pg_temp.limits('C: a gap of 16 s and 114 m between fast fixes', '', pg_temp.train(82200, 85200) || pg_temp.at(85200, 16) || pg_temp.train(85314, 95020));
select pg_temp.limits('C: 113.9 m', 'C', pg_temp.train(82200, 85200) || pg_temp.at(85200, 16) || pg_temp.train(85313.9, 95020));
select pg_temp.limits('C: the ride''s outer sample, 16 s and 114 m before the first fix', '', pg_temp.at(82200, 16, null, 'interpolated') || pg_temp.train(82314, 95020));
select pg_temp.limits('C: 113.9 m', 'C', pg_temp.at(82200, 16, null, 'interpolated') || pg_temp.train(82313.9, 95020));
select pg_temp.limits('C: a stand in a station, seen from 2.9 m before its zone', '', pg_temp.train(71300, 73400)
  || pg_temp.stand('coast', 73529.1, 100, 0) || pg_temp.train(73560, 81200));
select pg_temp.limits('C: a stand of 100 s in a station with 16 s between the fixes', 'C', pg_temp.train(71300, 73400)
  || pg_temp.stand('coast', 73900, 96, 0, 'gps', 16) || pg_temp.train(74400, 81200));
-- Two fast fixes 15 m apart behind a fix without a speed: chain, when the way to the end is.
create function pg_temp.tail(v double precision) returns jsonb language sql as $$
  select pg_temp.gap(82200, 94000) || pg_temp.at(94000, 5, null) || pg_temp.at(94150) || pg_temp.at(94165)
         || pg_temp.at(94180) || pg_temp.at(94330, 5, null) || pg_temp.at(94450, 5, v) || pg_temp.at(94600, 5, null)
         || pg_temp.at(94800, 5, null) $$;
select pg_temp.limits('C: a chain with speeds is not tested by position', '', pg_temp.tail(null));
select pg_temp.limits('C: a slow fix ends the chain', 'C', pg_temp.tail(7.9));
select pg_temp.limits('C: a chain without speeds is a row', 'C', pg_temp.train(82200, 94600) || pg_temp.go('coast', 94600, 94810, 7, null) || pg_temp.at(94810, 5, null));
select pg_temp.limits('C: the same at 9 m/s', '', pg_temp.train(82200, 94600) || pg_temp.go('coast', 94600, 94870, 9, null) || pg_temp.at(94870, 5, null));

-- ---- C, track stops ----------------------------------------------------------------------------
-- The time runs from the last fast fix to the next: 5 s more than the stand.
create function pg_temp.stops(variadic s int[]) returns jsonb language sql as $$
  select jsonb_agg(x.v order by k.o, x.o)
  from unnest(s) with ordinality k(sec, o)
  cross join lateral jsonb_array_elements(pg_temp.train(83000 + 900 * (k.o - 1), 83900 + 900 * (k.o - 1))
    || case when k.sec > 0 then pg_temp.stand('coast', 83880 + 900 * (k.o - 1), k.sec / 5 * 5, 0)
                                || case when k.sec % 5 > 0 then pg_temp.at(83880 + 900 * (k.o - 1), k.sec % 5, 0) else '[]' end
            else '[]' end) with ordinality x(v, o) $$;
create function pg_temp.with_stops(variadic s int[]) returns jsonb language sql as $$
  select pg_temp.train(82200, 83000) || pg_temp.stops(variadic s) || pg_temp.train(83000 + 900 * cardinality(s), 95020) $$;
select pg_temp.limits('C: a track stop of 480 s', '', pg_temp.with_stops(475));
select pg_temp.limits('C: 481 s', 'C', pg_temp.with_stops(476));
select pg_temp.limits('C: two stops, 481 s', '', pg_temp.with_stops(235, 236));
select pg_temp.limits('C: two stops, 482 s', 'C', pg_temp.with_stops(235, 237));
select pg_temp.limits('C: three stops, 482 s', '', pg_temp.with_stops(155, 155, 157));
select pg_temp.limits('C: three stops, 483 s', 'C', pg_temp.with_stops(155, 155, 158));
create function pg_temp.past(edge double precision) returns jsonb language sql as $$
  select pg_temp.train(71300, 72500) || pg_temp.stand('coast', 72500, 300, 0) || pg_temp.train(72500, edge - 100) || pg_temp.at(edge)
         || pg_temp.train(74500, 76000) || pg_temp.stand('coast', 76000, 300, 0) || pg_temp.train(76000, 81200) $$;
select pg_temp.limits('C: a fix 2.9 m before a zone starts the sum again', '', pg_temp.past(73529.1));
select pg_temp.limits('C: 3.1 m before it does not', 'C', pg_temp.past(73528.9));
select pg_temp.limits('C: a stop whose stretch ends 2.9 m inside a zone', '', pg_temp.train(71300, 73500)
  || pg_temp.stand('coast', 73500, 100, 0) || pg_temp.at(73534.9) || pg_temp.train(73650, 81200));
select pg_temp.limits('C: 3 m inside', 'C', pg_temp.train(71300, 73500)
  || pg_temp.stand('coast', 73500, 100, 0) || pg_temp.at(73535) || pg_temp.train(73650, 81200));
select pg_temp.limits('C: a stop with 15 s between the fixes', '', pg_temp.train(82200, 85000) || pg_temp.stand('coast', 85000, 300, 0, 'gps', 15) || pg_temp.train(85000, 95020));
select pg_temp.limits('C: with 16 s', 'C', pg_temp.train(82200, 85000) || pg_temp.stand('coast', 85000, 304, 0, 'gps', 16) || pg_temp.train(85000, 95020));
-- Minutes without speeds at train speed are no stop and add nothing to the sum.
select pg_temp.limits('C: 330 s without speeds, then a stop of 480 s', '', pg_temp.train(82200, 83000) || pg_temp.go('coast', 83000, 91250, 25, null)
  || pg_temp.train(91250, 92150) || pg_temp.stand('coast', 92150, 475, 0) || pg_temp.train(92150, 95020));
-- A group between two stands: with one there are two stops of 240 s, without it one of 490 s.
create function pg_temp.pair(metres double precision, dt int, fixes int default 3) returns jsonb language sql as $$
  select pg_temp.train(82200, 85000) || pg_temp.stand('coast', 85000, 235, 0)
         || (select jsonb_agg(pg_temp.at(85100 + metres * k, case when k = fixes - 1 then 5 else dt end)->0 order by k) from generate_series(0, fixes - 1) k)
         || pg_temp.stand('coast', 85500, 235, 0) || pg_temp.train(85500, 95020) $$;
select pg_temp.limits('C: a group of three fixes and 54 + 6 m', '', pg_temp.pair(27, 5));
select pg_temp.limits('C: 53.8 + 6 m are no group', 'C', pg_temp.pair(26.9, 5));
select pg_temp.limits('C: two fixes are no group', 'C', pg_temp.pair(200, 5, 2));
select pg_temp.limits('C: a group with 15 s between the fixes', '', pg_temp.pair(130, 15));
select pg_temp.limits('C: 16 s are no group', 'C', pg_temp.pair(130, 16));
select pg_temp.limits('C: one fast fix at the ride''s end is a group, F6 may have cut the rest', '', pg_temp.at(82200) || pg_temp.stand('coast', 82350, 300, 0) || pg_temp.gap(82500));
select pg_temp.limits('C: a slow one is none', 'C', pg_temp.at(82200, 5, 7.9) || pg_temp.stand('coast', 82350, 300, 0) || pg_temp.gap(82500));
-- One line kept by all samples of the stop. Lines coast and emek part at HaMifratz.
create function pg_temp.two_lines(other_lines text[], other_ms double precision[]) returns text[] language sql as $$
  select (app.leg_recheck('2026-12-20.3', (select array_agg(case when x.o = 50 then row(x.t, x.source, x.speed, other_lines, other_ms)::app.ride_position
    else row(x.t, x.source, x.speed, x.line_ids, x.ms)::app.ride_position end order by x.o)
    from unnest(pg_temp.exact(pg_temp.train(82200, 95020 - 9000) || pg_temp.stand('coast', 86020, 300, 0) || pg_temp.train(86020, 95020)))
      with ordinality x(t, source, speed, line_ids, ms, o)))).failed $$;
select is(pg_temp.two_lines('{emek,coast}', '{5000,86020}'), '{}', 'C: a stop in which one fix may lie on another line too');
select is(pg_temp.two_lines('{emek}', '{5000}'), '{C}', 'C: a stop with a fix that keeps only another line');

-- ---- D ---------------------------------------------------------------------------------------------
create function pg_temp.stay(m double precision, seconds int, v double precision default 0) returns jsonb language sql as $$
  select pg_temp.train(71300, 73400) || pg_temp.stand('coast', m, seconds / 5 * 5, v)
         || pg_temp.at(m, seconds % 5, v) || pg_temp.at(m, 5, v) || pg_temp.train(74400, 81200) $$;
select pg_temp.limits('D: a stay of 180 s in a station', '', pg_temp.train(71300, 73400) || pg_temp.stand('coast', 73900, 180, 0) || pg_temp.at(73900, 5, 0) || pg_temp.train(74400, 81200));
select pg_temp.limits('D: 181 s', 'D', pg_temp.stay(73900, 181));
select pg_temp.limits('D: 300 s, 3 m inside the zone', 'D', pg_temp.stay(73535, 301));
select pg_temp.limits('D: 300 s, 2.9 m inside, by its stand steps (test 20)', 'D', pg_temp.stay(73534.9, 301));
select pg_temp.limits('D: two fast fixes do not end the stay', 'D', pg_temp.train(71300, 73400) || pg_temp.stand('coast', 73700, 100, 0)
  || pg_temp.at(73750) || pg_temp.at(73900) || pg_temp.stand('coast', 74000, 100, 0) || pg_temp.train(74400, 81200));
select pg_temp.limits('D: three do', '', pg_temp.train(71300, 73400) || pg_temp.stand('coast', 73700, 100, 0)
  || pg_temp.at(73750) || pg_temp.at(73850) || pg_temp.at(73950) || pg_temp.stand('coast', 74000, 100, 0) || pg_temp.train(74400, 81200));
-- 200 s to and fro in the zone at 35 m/s without speeds: chain when all the rest of the ride is.
create function pg_temp.fro(v double precision) returns jsonb language sql as $$
  select pg_temp.train(71300, 73400) || (select jsonb_agg(x.v order by k, x.o) from generate_series(1, 5) k,
           jsonb_array_elements(pg_temp.go('coast', 73600, 74300, 35, null) || pg_temp.go('coast', 74300, 73600, 35, null)) with ordinality x(v, o))
         || pg_temp.go('coast', 73600, 76000, 35, null) || pg_temp.at(76000, 5, v) || pg_temp.go('coast', 76100, 81200, 35, null) $$;
select pg_temp.limits('D: a part that is chain from end to end is left out', '', pg_temp.fro(null));
select pg_temp.limits('D: a slow fix farther on ends the chain', 'D', pg_temp.fro(7.9));

-- ---- F ---------------------------------------------------------------------------------------------
-- 3,000 m in 100 s: the slack is 3000 / 99 + 6 = 36.303 m, the middle at 86,500 m.
create function pg_temp.middle(m double precision, src text default 'gps') returns jsonb language sql as $$
  select case when src = 'gps' then pg_temp.train(82200, 85000) else '[]' end
         || pg_temp.at(85000, 50, case when src = 'gps' then 30 end, src) || pg_temp.at(m, 50, null, 'interpolated') || pg_temp.train(88000, 95020) $$;
select pg_temp.limits('F: 36.3 m ahead of its time', '', pg_temp.middle(86536.3));
select pg_temp.limits('F: 36.4 m ahead', 'F', pg_temp.middle(86536.4));
select pg_temp.limits('F: 36.3 m behind', '', pg_temp.middle(86463.7));
select pg_temp.limits('F: 36.4 m behind', 'F', pg_temp.middle(86463.6));
create function pg_temp.legs(p jsonb) returns text language sql as $$
  select array_to_string((app.leg_recheck('2026-12-20.3', pg_temp.exact(p))).failed, ' ') $$;
select is(pg_temp.legs(pg_temp.middle(86536.3, 'interpolated')), '', 'F: the ride''s first sample stands for a missing neighbour');
select is(pg_temp.legs(pg_temp.middle(86536.4, 'interpolated')), 'F', 'F: 36.4 m ahead');
select is(pg_temp.legs(pg_temp.back(pg_temp.middle(86536.3, 'interpolated'))), '', 'F: and its last sample');
select is(pg_temp.legs(pg_temp.back(pg_temp.middle(86536.4, 'interpolated'))), 'F', 'F: 36.4 m ahead');
-- x keeps two positions, 1,000 m apart; both samples between must fit the same one.
create function pg_temp.shares(m1 double precision, m2 double precision) returns text[] language sql as $$
  select (app.leg_recheck('2026-12-20.3', array[row(0, 'gps', 30, '{coast,coast}', '{85000,86000}'), row(25, 'interpolated', null, '{coast}', array[m1]),
    row(50, 'interpolated', null, '{coast}', array[m2]), row(100, 'gps', 30, '{coast}', '{89000}')]::app.ride_position[])).failed $$;
select is(pg_temp.shares(86000, 87000), '{}', 'F: both on the way from the first position');
select is(pg_temp.shares(86750, 87500), '{}', 'F: both on the way from the second');
select is(pg_temp.shares(86000, 87500), '{F}', 'F: one on each');
-- On the way by its distance from x, but on another line: far from y.
create function pg_temp.branch(line text, m double precision) returns text[] language sql as $$
  select (app.leg_recheck('2026-12-20.3', array[row(0, 'gps', 30, '{coast}', '{20000}'), row(50, 'interpolated', null, array[line], array[m]),
    row(100, 'gps', 30, '{coast}', array[20000 + 2 * app.track_step('2026-12-20.3', 'coast', 20000, line, m)])]::app.ride_position[])).failed $$;
select is(pg_temp.branch('emek', 3000), '{F}', 'F: at its time from x, on another line');
select is(pg_temp.branch('coast', 28000), '{}', 'F: on the line of both');

-- ---- G ---------------------------------------------------------------------------------------------
create function pg_temp.crawl(more int, step_m double precision default 5) returns jsonb language sql as $$
  select pg_temp.train(82200, 84000) || pg_temp.go('coast', 84000, 84000 + 120 * step_m, step_m / 5, 9)
         || case when more > 0 then pg_temp.at(84000 + 120 * step_m, more, 9) else '[]' end || pg_temp.train(84000 + 120 * step_m, 95020) $$;
select pg_temp.limits('G: 600 s at 1 m/s with a speed of 9', '', pg_temp.crawl(0));
select pg_temp.limits('G: 601 s', 'G', pg_temp.crawl(1));
select pg_temp.limits('G: 625 s, each step 40 m in 5 s', '', pg_temp.crawl(5, 40));
select pg_temp.limits('G: 39.9 m', 'G', pg_temp.crawl(5, 39.9));
create function pg_temp.edge(m double precision) returns jsonb language sql as $$
  select pg_temp.train(71300, m - 400) || pg_temp.go('coast', m - 400, m, 1, 9) || pg_temp.go('coast', m, m - 400, 1, 9) || pg_temp.train(m - 400, 81200) $$;
select pg_temp.limits('G: a sample at the zone''s end stops the count', '', pg_temp.edge(73532));
select pg_temp.limits('G: 0.1 m before it does not', 'G', pg_temp.edge(73531.9));
select pg_temp.limits('G: the step into a zone does not count', '', pg_temp.train(71300, 72927) || pg_temp.go('coast', 72927, 73532, 1, 9) || pg_temp.train(73532, 81200));
select is(app.slow_stretch_s('2026-12-20.3', array[row(0, 'gps', 9, '{coast}', '{84000}'), row(10, 'interpolated', null, '{coast}', '{84010}'),
  row(20, 'extrapolated', null, '{coast}', '{84020}')]::app.ride_position[]), 20, 'G: samples of any source');
select is(app.slow_stretch_s('2026-12-20.3', array[row(0, 'gps', 9, '{coast}', '{84000}'), row(10, 'gps', 9, '{coast,coast}', '{84010,73600}'),
  row(20, 'gps', 9, '{coast}', '{84020}')]::app.ride_position[]), 0, 'G: a sample that may lie in a zone is not outside, nor its steps slow');

-- ---- no gps sample, no value, no path --------------------------------------------------------------
select pg_temp.limits('a ride without a gps sample', '', pg_temp.go('coast', 26450, 30540, 30, null, 'interpolated') || pg_temp.at(30540, 5, null, 'interpolated'));
select is((app.leg_recheck('2026-12-20.3', '{}')).failed, '{C,D,F}', 'no samples: refused');
select is((app.leg_recheck('2026-12-20.3', array[row(0, 'gps', 30, '{coast}', '{84000}'), row(5, 'gps', 30, '{nowhere}', '{84150}')]::app.ride_position[])).failed,
  '{C}', 'a fast step without a path: refused');
select is(app.slow_stretch_s('2026-12-20.3', array[row(0, 'gps', 30, '{coast}', '{84000}'), row(5, 'gps', 30, '{nowhere}', '{84150}')]::app.ride_position[]),
  null, 'and there is no slow stretch to tell');
select is((app.leg_recheck('2026-12-20.3', array[row(0, 'interpolated', null, '{coast}', '{84000}'), row(5, 'interpolated', null, '{nowhere}', '{84150}'),
  row(10, 'interpolated', null, '{coast}', '{84300}')]::app.ride_position[])).failed, '{F}', 'an interpolated sample without a path: refused');

-- ---- the tampered rides of section 5 -------------------------------------------------------------
create temp table tampered (name text, rule text, p jsonb);
insert into tampered values
  ('600 s at 1 m/s between two stations, then the train', 'C', pg_temp.train(82200, 83000) || pg_temp.go('coast', 83000, 83595, 1, 1) || pg_temp.train(83600, 95020)),
  ('490 s slow', 'C', pg_temp.train(82200, 83000) || pg_temp.go('coast', 83000, 83485, 1, 1) || pg_temp.train(83490, 95020)),
  ('two of 300 s', 'C', pg_temp.train(82200, 83000) || pg_temp.go('coast', 83000, 83300, 1, 1) || pg_temp.train(83300, 87000)
     || pg_temp.go('coast', 87000, 87300, 1, 1) || pg_temp.train(87300, 95020)),
  ('a bike at 5 m/s into a zone', 'C', pg_temp.train(71300, 72500) || pg_temp.go('coast', 72500, 73600, 5, 5) || pg_temp.train(73600, 81200)),
  ('a taxi, 600 s without a fix', 'C', pg_temp.train(82200, 85000) || pg_temp.at(85000, 600) || pg_temp.train(88000, 95020)),
  ('an e-bike at 6.9 m/s without speeds', 'C', pg_temp.train(82200, 83000) || pg_temp.go('coast', 83000, 86795, 6.9, null) || pg_temp.train(86795, 95020)),
  ('200 s of it with 50 m/s after it', 'C', pg_temp.go('coast', 82200, 83580, 6.9, null) || pg_temp.go('coast', 83580, 87000, 50, null) || pg_temp.train(87000, 95020)),
  ('60 s of slow interpolated samples before the first fix', 'C', pg_temp.go('coast', 82200, 82500, 5, null, 'interpolated') || pg_temp.train(82500, 95020)),
  ('570 s at 7 m/s without a gps sample', 'C', pg_temp.go('coast', 26450, 30440, 7, null, 'interpolated') || pg_temp.at(30440, 5, null, 'interpolated')),
  ('300 s on the platform of a station on the way', 'D', pg_temp.stay(73950, 301)),
  ('2,400 s in a zone without speeds', 'D', pg_temp.stay(73950, 2401, null)),
  ('the same with a sample every second', 'D', pg_temp.train(71300, 73400) || pg_temp.stand('coast', 73950, 2400, null, 'gps', 1) || pg_temp.train(74400, 81200)),
  ('300 s standing marked interpolated, then fast', 'F', pg_temp.train(82200, 85000) || pg_temp.stand('coast', 85000, 300, null, 'interpolated')
     || pg_temp.go('coast', 85000, 90000, 30, null, 'interpolated') || pg_temp.train(90000, 95020)),
  ('11 minutes at 1 m/s with a speed field of 9', 'G', pg_temp.train(82200, 83000) || pg_temp.go('coast', 83000, 83660, 1, 9) || pg_temp.train(83660, 95020));
select is(pg_temp.refused(app.ride_positions('2026-12-20.3', pg_temp.wire(t.p))), t.rule, t.rule || ' alone: ' || t.name) from tampered t;
select is(pg_temp.refused(app.ride_positions('2026-12-20.3', pg_temp.wire(pg_temp.back(t.p)))), t.rule, t.rule || ' alone: ' || t.name || ', backwards') from tampered t;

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
    select t.name, t.rule, pg_temp.finish((row_number() over (order by t.name))::int, pg_temp.wire(t.p)) as a from tampered t) x
  where x.a <> '422 invalid ' || case x.rule when 'G' then 'C7' else 'C3' end), null, 'finish refuses every tampered ride, G with C7 and the others with C3');
select is((select string_agg(s.check_name || ' ' || s.n, ', ' order by s.check_name) from (select check_name, count(*) as n from app.ride_stubs group by 1) s),
  'C3 13, C7 1', 'each leaves its stub');
select is(pg_temp.finish(101, pg_temp.wire(pg_temp.train(82200, 95020))), '200 accepted', 'finish of a train ride');
select is(pg_temp.finish(102, pg_temp.wire(pg_temp.with_stops(460))), '200 accepted', 'with a track stop of 465 s');
select is(pg_temp.finish(103, pg_temp.wire(pg_temp.train(82200, 83000) || pg_temp.go('coast', 83000, 83590, 1, 9) || pg_temp.train(83590, 95020))),
  '200 accepted', 'with 590 s at 1 m/s and a speed field of 9');
select is(pg_temp.finish(104, pg_temp.wire(pg_temp.go('coast', 82230, 95020, 30, null))), '200 accepted', 'without a speed');
-- S6b: the place in the ride is counted from the sizes of the chunks before.
select is(pg_temp.finish(105, pg_temp.wire(pg_temp.go('coast', 82230, 95020, 24, 24, 'gps', 1))), '200 accepted', 'a sample every second');
select is((select max(chunk_count)::int from app.rides), 2, 'in two chunks');
select is_empty($$ select * from (select idx, row_number() over (partition by ride_id order by seq, pos) - 1 as place from app.samples) x
  where idx is distinct from place $$, 'the samples of a finished ride are numbered from 0 in upload order');
update app.config set value = value - 'f5_station_stop_split_s' where key = 'filter_recheck';
select is((app.leg_recheck('2026-12-20.3', pg_temp.exact(pg_temp.train(82200, 95020)))).failed, '{C,D,F}', 'a missing limit refuses');
update app.config set value = value - 'f4_min_speed_mps' where key = 'filter_recheck';
select is(app.slow_stretch_s('2026-12-20.3', pg_temp.exact(pg_temp.train(82200, 95020))), null, 'and gives no slow stretch');

select * from finish();
rollback;
