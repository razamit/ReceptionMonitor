-- W0025 review, ends half, S3: rides of the reviewer at the limits of rules A, B, E and H, at other
-- places than supabase/tests/16_recheck_ends.test.sql uses. Exact positions, no finish.
-- Run: psql -f ends_limits.sql (helpers.sql beside it). Everything is rolled back.
-- Geometry 2026-12-20.3. Coast: Binyamina's zone ends at 71175 m, Hadera West's starts at 81236 m.
-- Modiin line: Paatei Modiin's zone is 1443 to 2515 m, Modiin Center (underground, end of the line) has
-- its track point at 6913 m and its zone from 6542 m. a1: the airport (underground) has its track point
-- at 10942 m and its zone from 10554 to 11413 m, Navon's zone starts at 53533 m.
begin;
\ir helpers.sql
-- What each rule of the ends says: the pair, rule B at each end, and for each station within 306 m of
-- the last and the first sample its distance, rule H's "a sample 10 m inside" and the list of rule A.
create function pg_temp.why(p jsonb, backwards boolean default false) returns text language sql as $$
  with s as (select pg_temp.exact(case when backwards then pg_temp.back(p) else p end) as s),
  x as (select s.s, cardinality(s.s) as n, app.filter_recheck_ends('2026-12-20.3', s.s) as e from s)
  select coalesce((x.e).from_station || '>' || (x.e).to_station, 'REFUSED')
    || ' | B at the end ' || coalesce(app.filter_recheck_chain('2026-12-20.3', x.s, true)::text, 'null')
    || ', at the start ' || coalesce(app.filter_recheck_chain('2026-12-20.3', x.s, false)::text, 'null')
    || ' | end: ' || coalesce((select string_agg(format('%s d=%s inside=%s A=%s', k.station_id, round(k.d::numeric, 1),
          app.in_station_zone('2026-12-20.3', x.s, array[k.station_id], 10, false),
          app.filter_recheck_f7('2026-12-20.3', x.s, true, k.station_id)), '; ' order by k.station_id)
        from app.near_stations('2026-12-20.3', (x.s[x.n]).line_ids, (x.s[x.n]).ms, 306) k), 'no station')
    || ' | start: ' || coalesce((select string_agg(format('%s d=%s inside=%s A=%s', k.station_id, round(k.d::numeric, 1),
          app.in_station_zone('2026-12-20.3', x.s, array[k.station_id], 10, false),
          app.filter_recheck_f7('2026-12-20.3', x.s, false, k.station_id)), '; ' order by k.station_id)
        from app.near_stations('2026-12-20.3', (x.s[1]).line_ids, (x.s[1]).ms, 306) k), 'no station')
  from x $$;
create function pg_temp.g(m double precision, dt int default 5, v double precision default 25, line text default 'modiin') returns jsonb language sql as $$
  select pg_temp.at(m, dt, v, 'gps', line) $$;
create function pg_temp.x(m double precision, dt int default 5, line text default 'modiin') returns jsonb language sql as $$
  select pg_temp.at(m, dt, null, 'extrapolated', line) $$;
-- An extrapolated run from m0 up to, not at, m1.
create function pg_temp.run(m0 double precision, m1 double precision, mps double precision default 25, line text default 'modiin', dt int default 5) returns jsonb language sql as $$
  select pg_temp.go(line, m0, m1, mps, null, 'extrapolated', dt) $$;
create function pg_temp.lastdt(p jsonb, dt int) returns jsonb language sql as $$
  select jsonb_set(p, array[(jsonb_array_length(p) - 1)::text, 'dt'], to_jsonb(dt)) $$;
create function pg_temp.both(name text, p jsonb) returns table (ride text, answer text) language sql as $$
  select name, pg_temp.why(p) union all select name || ', backwards', pg_temp.why(p, true) $$;

\echo '--- H, gps samples only, coast line'
select * from pg_temp.both('first sample 306 m after the zone of Binyamina', pg_temp.go('coast', 71481, 81200, 30, 30));
select * from pg_temp.both('306.1 m', pg_temp.go('coast', 71481.1, 81200, 30, 30));
select * from pg_temp.both('last sample 306 m before the zone of Hadera West', pg_temp.go('coast', 71330, 80930, 30, 30) || pg_temp.at(80930));
select * from pg_temp.both('306.1 m', pg_temp.go('coast', 71329.9, 80929.9, 30, 30) || pg_temp.at(80929.9));
select * from pg_temp.both('last sample 9.9 m inside the zone of Hadera West', pg_temp.train(71300, 81200) || pg_temp.at(81245.9));
select * from pg_temp.both('10 m inside', pg_temp.train(71300, 81200) || pg_temp.at(81246));
select * from pg_temp.both('a sample in the middle of the ride 10 m inside the zone of Binyamina', pg_temp.at(71300) || pg_temp.at(71165) || pg_temp.train(71300, 81200));

\echo '--- A, a run into Modiin Center from a train that starts behind Paatei Modiin'
select * from pg_temp.both('a train and a run at 25 m/s', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.run(5000, 6540));
select * from pg_temp.both('the run ends 306 m before the zone (6236)', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.run(5000, 6236) || pg_temp.x(6236));
select * from pg_temp.both('306.1 m', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.run(5000, 6235.9) || pg_temp.x(6235.9));
select * from pg_temp.both('the run ends 9.9 m inside the zone', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.run(5000, 6551.9) || pg_temp.x(6551.9));
select * from pg_temp.both('10 m inside', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.run(5000, 6552) || pg_temp.x(6552));
select * from pg_temp.both('A4: the run steps back 6 m', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.x(5000, 1) || pg_temp.x(5030, 1) || pg_temp.x(5024, 1) || pg_temp.run(5060, 6540));
select * from pg_temp.both('A4: 6.1 m', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.x(5000, 1) || pg_temp.x(5030, 1) || pg_temp.x(5023.9, 1) || pg_temp.run(5060, 6540));
-- F 413 m before the track point: the hold of the plan is (sqrt(407 / 60) - sqrt(60))^2 = 26.4 s, and 1.75 s more pass.
select * from pg_temp.both('A5: the run stands 28 s at F, 413 m before the track point', pg_temp.go('modiin', 2600, 6500, 25, 25) || pg_temp.g(6500, 28) || pg_temp.x(6500, 5) || pg_temp.x(6540, 5));
select * from pg_temp.both('A5: 29 s', pg_temp.go('modiin', 2600, 6500, 25, 25) || pg_temp.g(6500, 29) || pg_temp.x(6500, 5) || pg_temp.x(6540, 5));
-- F 1,913 m before it: the hold is (sqrt(1907 / 60) - sqrt(60))^2 = 4.4 s.
select * from pg_temp.both('A5: the run stands 6 s at F, 1,913 m before the track point', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.g(5000, 6) || pg_temp.x(5000, 5) || pg_temp.run(5125, 6540));
select * from pg_temp.both('A5: 7 s', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.g(5000, 7) || pg_temp.x(5000, 5) || pg_temp.x(5125, 5) || pg_temp.run(5250, 6540));
select * from pg_temp.both('A5: a run at 8 m/s', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.run(5000, 6540, 8));
select * from pg_temp.both('A5: a run at 7.5 m/s', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.run(5000, 6540, 7.5));
select * from pg_temp.both('A1: the same run on the way to Paatei Modiin, not underground', pg_temp.go('modiin', 6500, 4000, 25, 25) || pg_temp.run(4000, 2530));

\echo '--- A2, the open track east of the airport: a train from Navon, the run from F to 11600 m'
select * from pg_temp.both('F 3,006 m of open track before the track point (13948)', pg_temp.go('a1', 53400, 13948, 30, 30) || pg_temp.g(13948, 5, 30, 'a1') || pg_temp.run(13798, 11600, 30, 'a1') || pg_temp.x(11600, 5, 'a1'));
select * from pg_temp.both('3,006.1 m', pg_temp.go('a1', 53400, 13948.1, 30, 30) || pg_temp.g(13948.1, 5, 30, 'a1') || pg_temp.run(13798, 11600, 30, 'a1') || pg_temp.x(11600, 5, 'a1'));

\echo '--- B, the gps samples behind the run into Modiin Center'
select * from pg_temp.both('F at 8 m/s', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.g(5000, 5, 8) || pg_temp.run(5125, 6540));
select * from pg_temp.both('F at 7.9 m/s', pg_temp.go('modiin', 2600, 5000, 25, 25) || pg_temp.g(5000, 5, 7.9) || pg_temp.run(5125, 6540));
select * from pg_temp.both('F without a speed, 15 s and 106 m after the fix before (at 4875)', pg_temp.lastdt(pg_temp.go('modiin', 2625, 5000, 25, 25), 15) || pg_temp.g(4875 + 106, 5, null) || pg_temp.run(5200, 6540));
select * from pg_temp.both('105.9 m', pg_temp.lastdt(pg_temp.go('modiin', 2625, 5000, 25, 25), 15) || pg_temp.g(4875 + 105.9, 5, null) || pg_temp.run(5200, 6540));
select * from pg_temp.both('16 s between F and the fix before', pg_temp.lastdt(pg_temp.go('modiin', 2600, 5000, 25, 25), 16) || pg_temp.g(5400, 5) || pg_temp.run(5525, 6540));
select * from pg_temp.both('a fix at rest, then three fixes at 9 m/s over 54 m, then the run', pg_temp.go('modiin', 2600, 4900, 25, 25) || pg_temp.g(4900, 5, 0)
   || pg_temp.g(4946, 5, 9) || pg_temp.g(4973, 5, 9) || pg_temp.g(5000, 5, 9) || pg_temp.run(5125, 6540));
select * from pg_temp.both('over 53.9 m', pg_temp.go('modiin', 2600, 4900, 25, 25) || pg_temp.g(4900, 5, 0)
   || pg_temp.g(4946.1, 5, 9) || pg_temp.g(4973, 5, 9) || pg_temp.g(5000, 5, 9) || pg_temp.run(5125, 6540));
select * from pg_temp.both('a fix at rest, then two fixes at 30 m/s, then the run', pg_temp.go('modiin', 2600, 4700, 25, 25) || pg_temp.g(4700, 5, 0)
   || pg_temp.g(4850, 5, 30) || pg_temp.g(5000, 5, 30) || pg_temp.run(5125, 6540));

\echo '--- E, a gps sample in Paatei Modiin and a run into Modiin Center'
select * from pg_temp.both('first gps sample 2.9 m inside the zone of Paatei Modiin', pg_temp.g(2512.1) || pg_temp.go('modiin', 2637, 5000, 25, 25) || pg_temp.run(5000, 6540));
select * from pg_temp.both('3 m inside', pg_temp.g(2512) || pg_temp.go('modiin', 2637, 5000, 25, 25) || pg_temp.run(5000, 6540));
select * from pg_temp.both('an interpolated sample 8 m inside, the first gps sample outside', pg_temp.at(2507, 5, null, 'interpolated', 'modiin') || pg_temp.go('modiin', 2632, 5000, 25, 25) || pg_temp.run(5000, 6540));
select t.target_id, array_agg(t.station_id order by t.station_id) as near from app.station_near t where t.geom_version = '2026-12-20.3' group by 1 order by 1;
rollback;
