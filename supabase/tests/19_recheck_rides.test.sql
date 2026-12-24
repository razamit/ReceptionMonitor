-- W0025 S8: rides for faults in the server re-check that tests 01 to 17 did not notice
-- (supabase/harness/run_mutants.py; docs/reports/W0025.md, S8-1). Test 18 has the pieces one by one.
-- Geometry 2026-12-20.3. Zones on coast: Binyamina's ends at 71175 m, Caesarea's is 73532 to 74378 m,
-- Hadera West's 81236 to 82072 m, Netanya's starts at 95025 m. On a1 the airport's ends at 11413 m, Navon's
-- starts at 53533 m, its track point is at 53899 m.
begin;
create extension if not exists pgtap with schema extensions;
select plan(82);

-- ---- making rides (as in tests 16 and 17) ------------------------------------------------------------
-- Rows {line, m, v, src, dt}: dt is the time to the next row. go: from m0 up to, not at, m1.
create function pg_temp.go(m0 double precision, m1 double precision, mps double precision default 30,
  v double precision default 30, src text default 'gps', dt int default 5, line text default 'coast') returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m0 + (m1 - m0) * k / n, 'v', v, 'src', src, 'dt', dt) order by k)
  from (select greatest(1, round(abs(m1 - m0) / (mps * dt)))::int as n) x, generate_series(0, x.n - 1) k $$;
create function pg_temp.at(m double precision, dt int default 5, v double precision default 30, src text default 'gps',
  line text default 'coast') returns jsonb language sql as $$
  select jsonb_build_array(jsonb_build_object('line', line, 'm', m, 'v', v, 'src', src, 'dt', dt)) $$;
create function pg_temp.stand(m double precision, seconds int, v double precision default 0) returns jsonb language sql as $$
  select jsonb_agg(pg_temp.at(m, 5, v)->0) from generate_series(1, seconds / 5) $$;
create function pg_temp.back(p jsonb) returns jsonb language sql as $$
  select jsonb_agg(e.v || jsonb_build_object('dt', (p->(e.o::int - 2))->'dt') order by e.o desc)
  from jsonb_array_elements(p) with ordinality e(v, o) $$;
create function pg_temp.timed(p jsonb) returns table (o bigint, t int, v jsonb) language sql as $$
  select e.o, (coalesce(sum((e.v->>'dt')::int) over (order by e.o rows between unbounded preceding and 1 preceding), 0))::int, e.v
  from jsonb_array_elements(p) with ordinality e(v, o) $$;
create function pg_temp.exact(p jsonb) returns app.ride_position[] language sql as $$
  select array_agg(row(x.t, x.v->>'src', (x.v->>'v')::double precision, array[x.v->>'line'],
                       array[(x.v->>'m')::double precision])::app.ride_position order by x.o) from pg_temp.timed(p) x $$;
create function pg_temp.wire(p jsonb) returns jsonb language sql as $$
  select jsonb_agg(jsonb_strip_nulls(jsonb_build_object('t_offset_s', x.t, 'loc_source', x.v->>'src', 'speed_mps', x.v->'v',
           'accuracy_m', case when x.v->>'src' = 'gps' then 8 end, 'lat', round(extensions.st_y(g.p)::numeric, 5),
           'lon', round(extensions.st_x(g.p)::numeric, 5))) order by x.o)
  from pg_temp.timed(p) x cross join lateral (select extensions.st_transform(extensions.st_setsrid(
    app.track_point('2026-12-20.3', x.v->>'line', (x.v->>'m')::double precision), 2039), 4326) as p) g $$;
create function pg_temp.pair(s app.ride_position[]) returns text language sql as $$
  select f.from_station || ' > ' || f.to_station from app.filter_recheck_ends('2026-12-20.3', s, '{}') f $$;
-- The rules along the ride that refuse it, both ways round.
create function pg_temp.legs(name text, rule text, p jsonb) returns setof text language plpgsql as $$
begin
  return next is(array_to_string((app.leg_recheck('2026-12-20.3', pg_temp.exact(p))).failed, ' '), rule, name);
  return next is(array_to_string((app.leg_recheck('2026-12-20.3', pg_temp.exact(pg_temp.back(p)))).failed, ' '), rule, name || ', backwards');
end $$;

-- ---- the gap rule at the ride's ends ------------------------------------------------------------------
select pg_temp.legs('gap: 15 s of slow interpolated samples at an end pass, the plan''s slow end', '',
  pg_temp.at(82200, 5, null, 'interpolated') || pg_temp.at(82216, 5, null, 'interpolated') || pg_temp.at(82232, 5, null, 'interpolated') || pg_temp.go(82248, 95020));
select pg_temp.legs('gap: an outer sample without a path to the first fix', 'C', pg_temp.at(5, 5, null, 'interpolated', 'nowhere') || pg_temp.go(82200, 95020));
-- F stands for 16 s and the run goes 200 m in 15 s: hold allows it, and only rule A looks at a run.
select pg_temp.legs('gap, F: a slow and uneven run is not theirs to ask', '', pg_temp.go(40000, 52993, 30, 30, 'gps', 5, 'a1')
  || pg_temp.at(52993, 16, 30, 'gps', 'a1') || pg_temp.at(52993, 15, null, 'extrapolated', 'a1') || pg_temp.at(53193, 5, null, 'extrapolated', 'a1'));

-- ---- the visible moving groups --------------------------------------------------------------------------
-- Two stands of 235 s and a group between them: with it two stops of 240 s, without it one of more than 480 s.
create function pg_temp.group_of(v double precision, variadic ms double precision[]) returns jsonb language sql as $$
  select pg_temp.go(82200, 85000) || pg_temp.stand(85000, 235) || (select jsonb_agg(pg_temp.at(85100 + m, 5, v)->0 order by o) from unnest(ms) with ordinality x(m, o))
         || pg_temp.stand(85200, 235) || pg_temp.go(85200, 95020) $$;
select pg_temp.legs('groups: at 8 m/s', '', pg_temp.group_of(8, 0, 30, 60));
select pg_temp.legs('groups: at 7.9 m/s it is none', 'C', pg_temp.group_of(7.9, 0, 30, 60));
select pg_temp.legs('groups: one that turns has 2e for each stretch, 48 + 12 m', '', pg_temp.group_of(30, 0, 24, 0));
select pg_temp.legs('groups: 47.8 + 12 m are none', 'C', pg_temp.group_of(30, 0, 23.9, 0));
select pg_temp.legs('groups: a stand between the two stretches', '', pg_temp.group_of(30, 0, 24, 24, 0));
select pg_temp.legs('parts: a ride without a fast fix is one part', 'D', pg_temp.go(71300, 73400, 30, null) || pg_temp.stand(73950, 300, null) || pg_temp.go(74400, 81200, 30, null));

-- ---- C, train steps -----------------------------------------------------------------------------------------
-- 16 s and 114 m inside Caesarea, then 5 s out of it: neither step is slow alone, together they can be.
-- (A gap of 16 s farther on keeps the second step from being chain towards the ride's end.)
create function pg_temp.long_step(m double precision) returns jsonb language sql as $$
  select pg_temp.go(71300, 74250) || pg_temp.at(74250, 16) || pg_temp.at(74364, 5, 0) || pg_temp.go(74364 + m, 78000)
         || pg_temp.at(78000, 16) || pg_temp.go(78480, 81200) $$;
select pg_temp.legs('C: a step of 16 s inside a station is in the row, 40 m after it', '', pg_temp.long_step(40));
select pg_temp.legs('C: 30 m after it', 'C', pg_temp.long_step(30));
select pg_temp.legs('C: a stand in a station with 15 s between the fixes', '', pg_temp.go(71300, 73400) || pg_temp.at(73900, 15, 0) || pg_temp.at(73900, 15, 0)
  || pg_temp.at(73900, 15, 0) || pg_temp.at(73900, 5, 0) || pg_temp.go(74400, 81200));
-- The first fix has no speed, the second is slow, so neither step is chain (rule S of ticket 0050). 30 m in 5 s each.
create function pg_temp.first_steps(m double precision) returns jsonb language sql as $$
  select pg_temp.at(82200, 5, null) || pg_temp.at(82200 + m, 5, 7.9) || pg_temp.go(82200 + 2 * m, 90000) || pg_temp.at(90000, 16) || pg_temp.go(90480, 95020) $$;
select pg_temp.legs('C: a chain step without a speed is in the row, 30 m and 30 m', 'C', pg_temp.first_steps(30));
select pg_temp.legs('C: 40 m and 40 m', '', pg_temp.first_steps(40));
-- Two fixes without a speed, then a slow one: the first step is chain towards the start and stays in the row all the same.
create function pg_temp.first_chain_step(m double precision) returns jsonb language sql as $$
  select pg_temp.at(82200, 5, null) || pg_temp.at(82200 + m, 5, null) || pg_temp.at(82200 + 2 * m, 5, 7.9)
         || pg_temp.go(82300 + 2 * m, 90000) || pg_temp.at(90000, 16) || pg_temp.go(90480, 95020) $$;
select pg_temp.legs('C: a chain step between two fixes without a speed is in the row, 30 m and 30 m', 'C', pg_temp.first_chain_step(30));
select pg_temp.legs('C: such a step, 40 m and 40 m', '', pg_temp.first_chain_step(40));
select pg_temp.legs('C: steps inside a station part two rows that are slow only together', '', pg_temp.go(71325, 72325) || pg_temp.at(72325, 16) || pg_temp.go(72805, 73525)
  || pg_temp.at(73525) || pg_temp.at(73555, 5, 0) || pg_temp.at(73950, 5, 0) || pg_temp.at(74370, 5, 0) || pg_temp.go(74400, 78000) || pg_temp.at(78000, 16) || pg_temp.go(78480, 81200));

-- ---- C, track stops --------------------------------------------------------------------------------------------
select pg_temp.legs('stop: a step of 16 s and 114 m in it', 'C', pg_temp.go(82200, 85000) || pg_temp.stand(85000, 200) || pg_temp.at(85000, 16, 0)
  || pg_temp.stand(85114, 100) || pg_temp.go(85114, 95020));
select pg_temp.legs('stop: the same in 15 s', '', pg_temp.go(82200, 85000) || pg_temp.stand(85000, 200) || pg_temp.at(85000, 15, 0)
  || pg_temp.stand(85114, 100) || pg_temp.go(85114, 95020));
-- The slow row and the long step lie on two sides of a step at the edge of a station.
create function pg_temp.two_rows(dt int) returns jsonb language sql as $$
  select pg_temp.go(71300, 73300) || pg_temp.at(73300, dt) || pg_temp.at(73414, 5, 0) || pg_temp.at(73530, 5, 0) || pg_temp.at(73530, 5, 0)
         || pg_temp.stand(73400, 60) || pg_temp.at(73534) || pg_temp.go(73684, 81200) $$;
select pg_temp.legs('stop: a step of 16 s in another row than the slow one', 'C', pg_temp.two_rows(16));
select pg_temp.legs('stop: the same with 15 s', '', pg_temp.two_rows(15));
select pg_temp.legs('stop: a whole station between two of its fixes', 'C', pg_temp.go(71300, 73300) || pg_temp.stand(73300, 100) || pg_temp.at(73300, 15, 0)
  || pg_temp.at(74500, 5, 0) || pg_temp.go(74650, 81200));
-- Two stops of 300 s each; a fix at 73530 m is 2 m before a zone. It lies in one of the stops, and a stop's
-- own fixes do not start the sum again.
select pg_temp.legs('stop: the station is at the last fix of the first stop', 'C', pg_temp.go(71300, 73200) || pg_temp.stand(73200, 300) || pg_temp.at(73530, 15)
  || pg_temp.go(74400, 76000) || pg_temp.stand(76000, 300) || pg_temp.go(76000, 81200));
create function pg_temp.one_way(p jsonb) returns text language sql as $$
  select array_to_string((app.leg_recheck('2026-12-20.3', pg_temp.exact(p))).failed, ' ') $$;
select is(pg_temp.one_way(pg_temp.go(71300, 72500) || pg_temp.stand(72500, 300) || pg_temp.go(72500, 73250)
  || pg_temp.stand(73400, 150) || pg_temp.at(73530, 5, 0) || pg_temp.stand(73400, 145) || pg_temp.at(73520, 15) || pg_temp.go(74400, 81200)), 'C', 'stop: the station is inside the second stop');

-- ---- D ------------------------------------------------------------------------------------------------------------
select pg_temp.legs('D: two stations 200 s apart in one part', '', pg_temp.go(71300, 76000, 35, null) || pg_temp.at(76000, 5, 7.9) || pg_temp.go(76150, 95020, 35, null));
-- 181 s from the last fast fix before the stand to the first one after it, all in the station.
create function pg_temp.held(dt int) returns jsonb language sql as $$
  select pg_temp.go(71300, 73850) || pg_temp.at(73850) || pg_temp.stand(73900, 170) || pg_temp.at(73900, dt, 0) || pg_temp.go(73950, 81200) $$;
select pg_temp.legs('D: a part holds the fast fixes at both its ends, 181 s', 'D', pg_temp.held(6));
select pg_temp.legs('D: 180 s', '', pg_temp.held(5));
-- 200 s to and fro in Caesarea without speeds at 35 m/s: chain towards the ride's start, but not to its other end.
create function pg_temp.fro(v double precision, dt int default 5, next_m double precision default 76150) returns jsonb language sql as $$
  select pg_temp.go(71300, 73400, 35, null) || (select jsonb_agg(x.v order by k, x.o) from generate_series(1, 5) k,
           jsonb_array_elements(pg_temp.go(73600, 74300, 35, null) || pg_temp.go(74300, 73600, 35, null)) with ordinality x(v, o))
         || pg_temp.go(73600, 76000, 35, null) || pg_temp.at(76000, dt, v) || pg_temp.go(next_m, 79000) || pg_temp.at(79000, 5, 7.9) || pg_temp.go(79150, 81200) $$;
select pg_temp.legs('D: a part that is chain towards one end only is left out', '', pg_temp.fro(null));
select pg_temp.legs('D: a slow fix before its last step', 'D', pg_temp.fro(7.9));
-- With a slow fix two steps are no chain (rule S of ticket 0050); a last step of 16 s is the only one.
select pg_temp.legs('D: chain but for its last step', 'D', pg_temp.fro(null, 16, 76480));
-- A ride without speeds, 200 s to and fro and then two steps of 30 m, which are slow only together: each chain takes one
-- of the two, so all steps are chain, but neither chain has the whole part.
select pg_temp.legs('D: the two chains meet inside a part', 'D', pg_temp.go(71300, 73400, 35, null) || (select jsonb_agg(x.v order by k, x.o)
  from generate_series(1, 5) k, jsonb_array_elements(pg_temp.go(73600, 74300, 35, null) || pg_temp.go(74300, 73600, 35, null)) with ordinality x(v, o))
  || pg_temp.at(73600, 5, null) || pg_temp.at(73630, 5, null) || pg_temp.at(73660, 5, null) || pg_temp.go(73800, 81200, 35, null));

-- ---- F --------------------------------------------------------------------------------------------------------------
create function pg_temp.branch(line text, m double precision) returns text[] language sql as $$
  select (app.leg_recheck('2026-12-20.3', array[row(0, 'gps', 30, '{coast}', array[20000 + 2 * app.track_step('2026-12-20.3', 'coast', 20000, line, m)]),
    row(50, 'interpolated', null, array[line], array[m]), row(100, 'gps', 30, '{coast}', '{20000}')]::app.ride_position[])).failed $$;
select is(pg_temp.branch('emek', 3000), '{F}', 'F: at its time from y, on another line: far from x');
select is(pg_temp.branch('coast', 28000), '{}', 'F: on the line of both');

-- ---- A0 and H ----------------------------------------------------------------------------------------------------------
create function pg_temp.beside(src text) returns text language sql as $$
  select pg_temp.pair(pg_temp.exact(pg_temp.go(53400, 40150, 30, null, 'extrapolated', 5, 'a1')
    || pg_temp.at(40150, 5, case when src = 'gps' then 30 end, src, 'a1') || pg_temp.go(40000, 11500, 30, 30, 'gps', 5, 'a1'))) $$;
select is(pg_temp.beside('gps'), 'jerusalem-navon > ben-gurion-airport', 'A0: a run at the start beside a gps sample');
select is(pg_temp.beside('interpolated'), null, 'A0: beside an interpolated one');
create function pg_temp.no_offset(k int) returns text language sql as $$
  select pg_temp.pair((select array_agg(case when x.o = k then row(null, x.source, x.speed, x.line_ids, x.ms)::app.ride_position
                                             else row(x.t, x.source, x.speed, x.line_ids, x.ms)::app.ride_position end order by x.o)
                       from unnest(pg_temp.exact(pg_temp.go(74500, 81150))) with ordinality x(t, source, speed, line_ids, ms, o))) $$;
select is(pg_temp.no_offset(0), 'caesarea-pardes-hana > hadera-west', 'A0: every sample has an offset');
select is(pg_temp.no_offset(9), null, 'A0: one has none');
select is(pg_temp.pair(pg_temp.exact(pg_temp.at(74300, 5, null, 'interpolated') || pg_temp.go(74450, 81150))), null, 'H: an interpolated sample in the start station');
select is(pg_temp.pair(pg_temp.exact(pg_temp.go(74450, 81100) || pg_temp.at(81100) || pg_temp.at(81300, 5, null, 'interpolated'))), null, 'H: and in the end station');
-- Kiryat Motzkin and Kiryat Haim are both near 20,911.5 m, 103.5 m from each: 10 m to one side, that one wins.
create function pg_temp.near_two(m double precision, turned boolean) returns text language sql as $$
  select pg_temp.pair(pg_temp.exact(case when turned then pg_temp.back(p) else p end))
  from (select pg_temp.at(m, 1900) || pg_temp.go(76000, 81150) as p) x $$;
select is(pg_temp.near_two(20901.5, false), 'kiryat-motzkin > hadera-west', 'H: the nearer of two stations at the start, the higher id');
select is(pg_temp.near_two(20921.5, false), 'kiryat-haim > hadera-west', 'H: the other one');
select is(pg_temp.near_two(20901.5, true), 'hadera-west > kiryat-motzkin', 'H: the nearer of two at the end');
select is(pg_temp.near_two(20921.5, true), 'hadera-west > kiryat-haim', 'H: the other one');

-- ---- the finish: C2 and the limit of C7 on a stored ride ------------------------------------------------------------------
insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint);
create function pg_temp.id(n int) returns uuid language sql as $$ select ('00000000-0000-4000-8000-' || lpad(n::text, 12, '0'))::uuid $$;
-- Two chunks, the second from sample `cut` on. The answer to the last one.
create function pg_temp.store(n int, s jsonb, cut int, duration int default null) returns text language plpgsql as $$
declare
  body jsonb;
  r jsonb;
begin
  for q in 0..1 loop
    body := jsonb_build_object('ride_id', pg_temp.id(n), 'ride_secret', repeat('A', 43), 'seq', q, 'samples',
      (select jsonb_agg(e.v || '{"rat": "LTE", "in_service": true, "data_state": "connected", "transport": "cellular"}' order by e.o)
       from jsonb_array_elements(s) with ordinality e(v, o) where (e.o > cut) = (q = 1)));
    if q = 0 then
      body := body || jsonb_build_object('ride', jsonb_build_object('schema_version', 1, 'geom_version', '2026-12-20.3',
        'platform', 'android', 'app_version', '1.0.0', 'os_version', '16', 'filter_version', 1,
        'budget_profile', 'light', 'consent_version', 1, 'device_maker', 'samsung',
        'device_model', 'SM-S921B', 'operator_mccmnc', '42502', 'operator_source', 'api',
        'sim_mccmnc', '42502', 'roaming', false, 'multi_sim', false,
        'started_hour', '2027-01-05T06:00:00+02:00', 'duration_s', coalesce(duration, (s->-1->>'t_offset_s')::int),
        'sample_count', jsonb_array_length(s), 'test_bytes_down', 0, 'test_bytes_up', 0));
    end if;
    r := rpc.ingest_chunk(body, pg_catalog.sha256(('addr-' || n)::bytea), false, 1000);
  end loop;
  return concat_ws(' ', r->>'http', r->'body'->>'check');
end $$;
create function pg_temp.checked(n int) returns text language sql as $$
  select coalesce(f.check_name, f.from_station || ' > ' || f.to_station) from app.finish_check(pg_temp.id(n)) f $$;
create temp table train as select pg_temp.wire(pg_temp.go(82200, 95020)) as s;
select is((select pg_temp.store(1, s, 40) from train), '200', 'a train ride in two chunks');
select is(pg_temp.checked(1), 'hadera-west > netanya', 'C2: it passes');
-- From the second chunk on every sample 5 s earlier: its first has the offset of the last one before it.
select is((select pg_temp.store(2, (select jsonb_agg(case when e.o > 40 then e.v || jsonb_build_object('t_offset_s', (e.v->>'t_offset_s')::int - 5) else e.v end order by e.o)
  from jsonb_array_elements(s) with ordinality e(v, o)), 40) from train), '200', 'the chunks alone are in order');
select is(pg_temp.checked(2), 'C2', 'C2: two samples at one offset');
select is((select pg_temp.store(3, s, 40, (s->-1->>'t_offset_s')::int + 1) from train), '200', 'a duration of one second more');
select is(pg_temp.checked(3), 'C2', 'C2: the last offset is not the duration');
create function pg_temp.crawl(more int) returns jsonb language sql as $$
  select pg_temp.wire(pg_temp.go(82200, 84000) || pg_temp.go(84000, 84600, 1, 9) || case when more > 0 then pg_temp.at(84600, more, 9) else '[]' end || pg_temp.go(84600, 95020)) $$;
select is(pg_temp.store(4, pg_temp.crawl(0), 40) || ' ' || pg_temp.checked(4), '200 hadera-west > netanya', 'C7: 600 s of a slow stretch pass the finish');
select is(pg_temp.store(5, pg_temp.crawl(1), 40) || ' ' || pg_temp.checked(5), '200 C7', 'C7: 601 s do not');
update app.config set value = value - 'c7_max_slow_stretch_s' where key = 'server_checks';
select is(pg_temp.checked(1), 'C7', 'C7: a missing limit refuses');

select * from finish();
rollback;
