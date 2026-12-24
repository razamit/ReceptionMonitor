-- W0025 S8: the pieces of the server re-check one by one (migrations 20261223300000 to 20261223300300).
-- Every test here is for a fault that tests 01 to 17 did not notice (supabase/harness/run_mutants.py;
-- docs/reports/W0025.md, S8-1). The rules on whole rides are in test 19.
-- Geometry 2026-12-20.3. Zones: on a1 the airport's is 10554 to 11413 m, Navon's starts at 53533 m and its
-- track point is at 53899 m; on coast Caesarea's is 73532 to 74378 m; on modiin Paatei Modiin's is 1443
-- to 2515 m, and the track point of Modiin Center is at 6913 m.
begin;
create extension if not exists pgtap with schema extensions;
select plan(84);

-- One position: a time, a source, a speed, and the kept lines as 'line:metres line:metres'.
create function pg_temp.p(t int, places text, v double precision default 30, src text default 'gps')
returns app.ride_position language sql as $$
  select row(t, src, v, array_agg(split_part(x.k, ':', 1) order by x.o),
             array_agg(split_part(x.k, ':', 2)::double precision order by x.o))::app.ride_position
  from string_to_table(places, ' ') with ordinality x(k, o) $$;

-- ---- the row test: 8 m/s, a slack of 6 m, slow above 8 m lacking ------------------------------------
create function pg_temp.slow(s int[], m double precision[], l text[], d int[]) returns boolean language sql as $$
  select app.steps_slow(s, m, l, d, 8, 6, 0) $$;
select is(app.steps_slow('{5}', '{500}', '{a}', '{1}', 8, null, 0), true, 'row: a missing slack refuses');
select is(pg_temp.slow('{5}', '{500}', '{a}', '{null}'), true, 'row: a step without a direction refuses');
select is(pg_temp.slow('{2,2}', '{6,6}', '{a,b}', '{1,1}'), false, 'row: 4 m lacking on each of two lines');
select is(pg_temp.slow('{2,2,2}', '{6,6,6}', '{a,b,a}', '{1,1,1}'), true, 'row: on three lines it adds up to 12 m');
select is(pg_temp.slow('{1,1,1}', '{2,0,3}', '{a,a,a}', '{1,0,1}'), true, 'row: a step without length joins the stretch along the chainage');
select is(pg_temp.slow('{2,2}', '{6,6}', '{a,a}', '{1,-1}'), false, 'row: 4 m lacking on each side of a turn back');
select is(pg_temp.slow('{2,2}', '{6,6}', '{a,a}', '{-1,1}'), false, 'row: and of a turn ahead');
select is(pg_temp.slow('{2,2,2}', '{6,6,6}', '{a,a,a}', '{1,-1,1}'), true, 'row: two turns, it adds up to 12 m');
select is(pg_temp.slow('{2,2,2}', '{6,6,6}', '{a,a,a}', '{-1,1,-1}'), true, 'row: the other way round');
select is(pg_temp.slow('{1,1}', '{0,1}', '{a,a}', '{0,1}'), true, 'row: a stand of 1 s and a slow step ahead are one stretch');
select is(pg_temp.slow('{1,1}', '{0,1}', '{a,a}', '{0,-1}'), true, 'row: and with a slow step back');

-- ---- the length of a step ----------------------------------------------------------------------------
create function pg_temp.step(a text, b text) returns text language sql as $$
  select concat_ws(' ', x.metres, coalesce(x.line_id, 'no line'), x.direction)
  from app.position_step('2026-12-20.3', pg_temp.p(0, a), pg_temp.p(5, b)) x $$;
select is(pg_temp.step('coast:85000', 'coast:85200'), '200 coast 1', 'step: along the chainage');
select is(pg_temp.step('coast:85200', 'coast:85000'), '200 coast -1', 'step: against it');
select is(pg_temp.step('coast:85000', 'coast:85000'), '0 coast 0', 'step: a stand');
select is(pg_temp.step('coast:85100 coast:85000', 'coast:85200'), '200 coast 1', 'step: the longest over the kept lines');
select is(pg_temp.step('coast:85000 coast:85400', 'coast:85200'), '200 coast 1', 'step: on a tie the pair nearest to the samples');
select is(pg_temp.step('coast:26360', 'emek:100'), '100 no line 0', 'step: over a junction it has no line');

-- ---- samples and places ------------------------------------------------------------------------------
select is((select s.d from app.near_stations('2026-12-20.3', '{a1,a1}', '{11613,11513}', 306) s where s.station_id = 'ben-gurion-airport'),
  100::double precision, 'near: the nearest of two kept lines that are both near');
create function pg_temp.inside(places text, src text default 'gps', gps_only boolean default true) returns boolean language sql as $$
  select app.in_station_zone('2026-12-20.3', array[pg_temp.p(0, places, 30, src)], '{ben-gurion-airport,caesarea-pardes-hana}', 10, gps_only) $$;
select is(pg_temp.inside('a1:10563.9'), false, 'inside: 9.9 m from the zone''s start');
select is(pg_temp.inside('a1:10564.1'), true, 'inside: 10.1 m');
select is(pg_temp.inside('a1:11000', 'interpolated'), false, 'inside: an interpolated sample where only gps samples count');
select is(pg_temp.inside('a1:11000', 'interpolated', false), true, 'inside: where all samples count');
select is(pg_temp.inside('a1:11000 coast:73900'), false, 'inside: one kept line in each of two stations is in neither');
create function pg_temp.zones(places text) returns text language sql as $$
  select concat(case when x.touched is not null then 'touched ' end, case when x.held is not null then 'held' end)
  from app.position_places('2026-12-20.3', array[pg_temp.p(0, places)], 3) x $$;
select is(pg_temp.zones(x.places), x.zones, 'zones of ' || x.places) from (values
  ('coast:73528.9', ''), ('coast:73529.1', 'touched '), ('coast:73534.9', 'touched '), ('coast:73535.1', 'touched held'),
  ('coast:74374.9', 'touched held'), ('coast:74375.1', 'touched '), ('coast:74380.9', 'touched '), ('coast:74381.1', ''),
  ('coast:73900 coast:75000', 'touched '), ('coast:73900 coast:74000', 'touched held')) x(places, zones);

-- ---- F7 chain, counted from one end --------------------------------------------------------------------
-- The speeds are those of the samples from that end inward, one more than the steps.
create function pg_temp.chain(metres double precision[], speeds double precision[]) returns int language sql as $$
  select app.chain_length(array_fill(5, array[n]), metres, array_fill('a'::text, array[n]), array_fill(1, array[n]), speeds, 8, 6, 15)
  from cardinality(metres) n $$;
select is(pg_temp.chain('{150,150,150}', '{30,8,30,30}'), 3, 'chain: a fix at 8 m/s goes on');
select is(pg_temp.chain('{150,150,150}', '{30,7.9,30,30}'), 0, 'chain: 7.9 m/s end it before the step to that fix');
select is(pg_temp.chain('{150,150,150}', '{30,30,30,8}'), 3, 'chain: the last step has an inner fix at 8 m/s');
select is(pg_temp.chain('{150,150,150}', '{30,30,30,7.9}'), 2, 'chain: with 7.9 m/s it is not chain');
select is(pg_temp.chain('{150,150,150}', '{30,30,30,null}'), 3, 'chain: without a speed it is');
select is(pg_temp.chain('{150,40,40}', '{30,null,null,0}'), 2, 'chain: nor in a row without speeds');
select is(pg_temp.chain('{30}', '{null,30}'), 1, 'chain: 30 m in 5 s without a speed are not slow for certain');
select is(pg_temp.chain('{150,30,30,30,150}', '{30,null,null,null,30,30}'), 2, 'chain: it ends inside a row without speeds, before the step that makes it slow');
select is(pg_temp.chain('{150,150,150,30,30}', '{30,null,null,null,null,30}'), 4, 'chain: fast steps of the row before it count');

-- ---- E and A on the pairs of a run -----------------------------------------------------------------------
create function pg_temp.f7(place text, variadic s app.ride_position[]) returns text language sql as $$
  select array_to_string(app.filter_recheck_f7('2026-12-20.3', s, true, place), ' ') $$;
create function pg_temp.e(t int, places text) returns app.ride_position language sql as $$ select pg_temp.p(t, places, null, 'extrapolated') $$;
create function pg_temp.modiin(src text) returns text language sql as $$
  select pg_temp.f7(p.place_id, pg_temp.p(0, 'modiin:2000', 30, src), pg_temp.p(20, 'modiin:2560'),
                    pg_temp.e(60, 'modiin:3760'), pg_temp.e(150, 'modiin:6460'))
  from app.station_places('2026-12-20.3') p where p.station_id = 'modiin-center' $$;
select is(pg_temp.modiin('gps'), 'E', 'E: a gps sample in Paatei Modiin');
select is(pg_temp.modiin('interpolated'), '', 'E: an interpolated one does not count');
select ok(pg_temp.f7('ben-gurion-airport', pg_temp.p(0, 'a1:53535.9'), pg_temp.e(60, 'a1:51000')) !~ 'A3', 'A3: a path that starts 2.9 m behind the zone''s start does not meet it');
select ok(pg_temp.f7('ben-gurion-airport', pg_temp.p(0, 'a1:53536.1'), pg_temp.e(60, 'a1:51000')) ~ 'A3', 'A3: 3.1 m behind it does');
select is(pg_temp.f7('jerusalem-navon', pg_temp.p(0, 'a1:52999'), pg_temp.e(5, 'a1:53100'), pg_temp.e(10, 'a1:53200 a1:53000'), pg_temp.e(15, 'a1:53150')), '',
  'A4: a sample between with two kept lines, each step back is one on one of them only');
select is(pg_temp.f7('jerusalem-navon', pg_temp.p(0, 'a1:40000'), pg_temp.e(15, 'a1:40106'), pg_temp.e(30, 'a1:41000')), '', 'A5: 106 m in 15 s');
select is(pg_temp.f7('jerusalem-navon', pg_temp.p(0, 'a1:40000'), pg_temp.e(15, 'a1:40105.9'), pg_temp.e(30, 'a1:41000')), 'A5', 'A5: 105.9 m');
select is(pg_temp.f7('jerusalem-navon', pg_temp.p(0, 'a1:46893'), pg_temp.e(3, 'a1:46893'), pg_temp.e(30, 'a1:48000')), 'A5', 'A5: a run of 7 km has no hold');
select is(pg_temp.f7('jerusalem-navon', pg_temp.p(0, 'a1:52993'), pg_temp.e(17, 'a1:52995.1'), pg_temp.e(30, 'a1:53400')), '',
  'A5: hold is that of the path less 2e: 15 s at 906 m, so 17 s may bring 2.1 m');
select is(pg_temp.f7('jerusalem-navon', pg_temp.p(0, 'a1:52993'), pg_temp.e(17, 'a1:52994.9'), pg_temp.e(30, 'a1:53400')), 'A5', 'A5: 1.9 m');
select is(pg_temp.f7('jerusalem-navon', pg_temp.p(0, 'a1:53895'), pg_temp.e(5, 'a1:53898')), '', 'A5: F 4 m before the track point does not raise');

-- ---- B ---------------------------------------------------------------------------------------------------
-- Rows (seconds before F, metres before F, speed, -1 for none), F at 40000 m, then the run.
create function pg_temp.b(variadic r double precision[]) returns boolean language sql as $$
  select app.filter_recheck_chain('2026-12-20.3', array[pg_temp.p(0, 'a1:11500', null, 'interpolated')]
    || (select array_agg(pg_temp.p(1000 - r[3 * k + 1]::int, 'a1:' || 40000 - r[3 * k + 2], nullif(r[3 * k + 3], -1)) order by k)
        from generate_series(0, cardinality(r) / 3 - 1) k) || pg_temp.e(1005, 'a1:40150'), true) $$;
select is(pg_temp.b(25,510,30, 20,360,30, 15,210,30, 10,180,-1, 5,30,30, 0,0,-1), true, 'B: a fast fix ends the row without speeds');
select is(pg_temp.b(10,0,9, 5,24,9, 0,0,9), true, 'B: a group that turns has 2e for each stretch: 48 + 12 m');
select is(pg_temp.b(10,0,9, 5,23.9,9, 0,0,9), false, 'B: 47.8 + 12 m are no group');
select is(pg_temp.b(15,0,9, 10,24,9, 5,24,9, 0,0,9), true, 'B: a stand between the two stretches of a group');
select is(pg_temp.b(10,160,30, 5,10,30, 0,0,30), true, 'B: a step from a fix with a speed is not tested by position');
create function pg_temp.cut_group(m double precision) returns boolean language sql as $$
  select app.filter_recheck_chain('2026-12-20.3', array[pg_temp.p(0, 'a1:43900', null, 'interpolated'), pg_temp.p(5, 'a1:44000', null),
    pg_temp.p(20, 'a1:' || 44000 + m, null), pg_temp.e(25, 'a1:44250')], true) $$;
select is(pg_temp.cut_group(106), true, 'B: a group that F6 cut off, 106 m in 15 s without a speed');
select is(pg_temp.cut_group(105.9), false, 'B: the last row is tested as well: 105.9 m');

-- ---- G -----------------------------------------------------------------------------------------------------
select is(app.slow_stretch_s('2026-12-20.3', array[pg_temp.p(0, 'coast:84000'), pg_temp.p(700, 'coast:84700'), pg_temp.p(710, 'coast:85000'),
  pg_temp.p(760, 'coast:85050')]), 700, 'G: the longest stretch, not the last one');

-- ---- a missing value ------------------------------------------------------------------------------------------
create function pg_temp.without(k text, f text, question text) returns text language plpgsql as $$
declare
  before jsonb := (select value from app.config where key = k);
  answer text;
begin
  update app.config set value = value - f where key = k;
  execute question into answer;
  update app.config set value = before where key = k;
  return answer;
end $$;
select is(pg_temp.cut_group(300), true, 'with every value the chain passes');
select is(pg_temp.without(x.k, x.f, 'select pg_temp.cut_group(300)'), 'false', 'B: no ' || x.f || ', refused')
from (values ('server_checks', 'position_tol_m'), ('filter_recheck', 'f4_min_speed_mps'), ('filter_recheck', 'f4_max_fix_gap_s'),
             ('filter_recheck', 'f4_min_fixes'), ('filter_recheck', 'f4_min_advance_m')) x(k, f);
select is(pg_temp.without(x.k, x.f, $$ select (app.leg_recheck('2026-12-20.3', array[pg_temp.p(0, 'coast:84000'), pg_temp.p(5, 'coast:84150')])).failed $$),
  '{C,D,F}', 'C, D, F: no ' || x.f || ', refused')
from (values ('server_checks', 'position_tol_m'), ('filter_recheck', 'f4_min_speed_mps'), ('filter_recheck', 'f4_max_fix_gap_s'),
             ('filter_recheck', 'f4_min_fixes'), ('filter_recheck', 'f4_min_advance_m'), ('filter_recheck', 'f5_track_stop_max_s')) x(k, f);
create function pg_temp.run() returns text language sql as $$
  select pg_temp.f7('jerusalem-navon', pg_temp.p(0, 'a1:52000'), pg_temp.e(40, 'a1:53200')) $$;
select is(pg_temp.run(), '', 'with every value the run passes');
select is(pg_temp.without('server_checks', 'position_tol_m', 'select pg_temp.run()'), 'A1', 'A: no position_tol_m, refused');
select is(pg_temp.without('filter_recheck', 'f7_max_extension_s', 'select pg_temp.run()'), 'span', 'span: no f7_max_extension_s, refused');

-- ---- a place with two stations, one of them underground ----------------------------------------------------------
update app.config set value = jsonb_set(value, '{f6_same_place}', '[["paatei-modiin", "modiin-center"]]') where key = 'filter_recheck';
select is((select array_agg(distinct z.underground) from app.place_lines('2026-12-20.3') z where z.place_id = 'paatei-modiin'), '{t}',
  'a place is underground when one of its stations is');
select is(pg_temp.modiin('gps'), '', 'A: one track point of the place passes, and its own stations are not near it');

-- ---- lines and zones beside each other: a geometry made for this ---------------------------------------------------
-- Line b runs 3 m beside line a, line c lies on a. Zones: u 19600 to 20400 m, q 19990 to 20010, w 20450 to 20900.
insert into app.geom_versions (geom_version, source_url, replication_timestamp, license, attribution, counts, params, file_sha256, notes)
select '2099-01-01.2', source_url, replication_timestamp, license, attribution, counts, params, file_sha256, notes
from app.geom_versions where geom_version = '2026-12-20.3';
insert into app.lines (geom_version, line_id, name_en, name_he, length_km) select '2099-01-01.2', x, x, x, 30 from unnest(array['a', 'b', 'c']) x;
insert into app.track (geom_version, line_id, geom, geom_4326, bridges_km)
select '2099-01-01.2', x.l, x.g, extensions.st_transform(extensions.st_force2d(x.g), 4326), '[]'
from (select l, extensions.st_setsrid(extensions.st_makeline(extensions.st_makepointm(180000, y, 0),
             extensions.st_makepointm(210000, y, 30000)), 2039) as g
      from (values ('a', 650000), ('b', 650003), ('c', 650000)) v(l, y)) x;
insert into app.stations (geom_version, station_id, name_he, name_en, name_ar, osm, underground, geom_4326)
select '2099-01-01.2', s, s, s, s, z.osm, s = 'u', extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(180000 + m, 650000), 2039), 4326)
from (values ('u', 20000), ('q', 20000), ('w', 20600)) v(s, m), (select osm from app.stations where geom_version = '2026-12-20.3' limit 1) z;
insert into app.station_lines (geom_version, station_id, line_id, km, offset_m, platform_km_start, platform_km_end,
  platform_source, zone_km_start, zone_km_end, zone_clipped, osm_tunnel_at_station)
select '2099-01-01.2', v.s, 'a', v.km, 0, v.lo, v.hi, z.platform_source, v.lo, v.hi, false, false
from (values ('u', 20.0, 19.6, 20.4), ('q', 20.0, 19.99, 20.01), ('w', 20.6, 20.45, 20.9)) v(s, km, lo, hi),
     (select platform_source from app.station_lines where geom_version = '2026-12-20.3' limit 1) z;
create function pg_temp.kept(north double precision) returns text language sql as $$
  select string_agg(c.line_id, ' ' order by c.o) from (select extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(190000, 650000 + north), 2039), 4326) as p) g,
    app.track_candidates('2099-01-01.2', extensions.st_y(g.p), extensions.st_x(g.p)) with ordinality c(line_id, m, d, o) $$;
select is(pg_temp.kept(2), 'b a c', 'samples: every line within 4 m of the nearest, the nearest first');
select is(pg_temp.kept(-9), 'a c b', 'samples: also one that is farther than 10 m itself');
select is((select n.line_id from (select extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(190000, 649998), 2039), 4326) as p) g,
  app.track_nearest('2099-01-01.2', extensions.st_y(g.p), extensions.st_x(g.p)) n), 'a', 'nearest: of two lines in one place the first by its id');
select ok('A3' = any(app.filter_recheck_f7('2099-01-01.2', array[pg_temp.p(0, 'a:20000'), pg_temp.e(5, 'a:20000')], true, 'u')),
  'A3: F at the track point itself has no path, its own place is asked all the same');
create function pg_temp.between_zones(m0 double precision, m1 double precision) returns text[] language sql as $$
  select (app.leg_recheck('2099-01-01.2', array[pg_temp.p(0, 'a:19000'), pg_temp.p(5, 'a:19150'), pg_temp.p(10, 'a:19300'),
    pg_temp.p(15, 'a:' || m0, 0), pg_temp.p(30, 'a:' || m1, 0), pg_temp.p(35, 'a:21000'), pg_temp.p(40, 'a:21150'), pg_temp.p(45, 'a:21300')])).failed $$;
select is(pg_temp.between_zones(20320, 20390), '{}', 'C: 70 m in 15 s inside one station');
select is(pg_temp.between_zones(20390, 20460), '{C}', 'C: from one station into the next is not inside a station');

select * from finish();
rollback;
