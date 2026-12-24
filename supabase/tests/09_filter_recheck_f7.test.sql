-- W06, rewritten for W0025 S5: C3 at the two ends of a ride, on uploaded samples with 5
-- decimals (migrations 20261223300150 and 20261223300200). The gps only rides lie on the coast
-- line of geometry 2026-12-20.2: Binyamina zone 70298 to 71175 m, Caesarea-Pardes Hana 73532 to
-- 74378 m, Hadera West 81236 to 82072 m. The rides with an F7 run lie on a1, from the airport
-- (zone 10554 to 11413 m) to Navon (zone from 53533 m), with F in front of Tunnel 3. Test 16
-- has each rule with its limits and the tampered rides.
begin;
create extension if not exists pgtap with schema extensions;
select plan(30);

-- One sample at chainage m of a line.
create function pg_temp.pt(m double precision, t int, src text, speed double precision default 30,
  line text default 'coast') returns jsonb language sql as $$
  select jsonb_build_object('t_offset_s', t,
    'lat', round(extensions.st_y(p)::numeric, 5), 'lon', round(extensions.st_x(p)::numeric, 5),
    'loc_source', src)
    || case when src = 'gps' then jsonb_build_object('accuracy_m', 8) else '{}' end
    || case when src = 'gps' and speed is not null then jsonb_build_object('speed_mps', speed) else '{}' end
  from (select extensions.st_transform(extensions.st_setsrid(
          app.track_point('2026-12-20.2', line, m), 2039), 4326) as p) g
$$;

-- Samples from m0 in steps of 150 m, k of them, offsets from t0 in steps of 5 s.
create function pg_temp.run(m0 double precision, k int, t0 int, src text,
  speed double precision default 30, line text default 'coast') returns jsonb language sql as $$
  select coalesce(jsonb_agg(pg_temp.pt(m0 + 150 * i, t0 + 5 * i, src, speed, line) order by i), '[]')
  from generate_series(0, k - 1) i
$$;

create function pg_temp.ends(s jsonb) returns text language sql as $$
  select coalesce(e.from_station || ' > ' || e.to_station, 'C3')
  from app.filter_recheck_ends('2026-12-20.2', app.ride_positions('2026-12-20.2', s), '{}') e
$$;

-- gps 11500 to 36400 m on a1 (167 samples, offsets 0 to 830); F is the last one.
create function pg_temp.core() returns jsonb language sql as $$
  select pg_temp.run(11500, 167, 0, 'gps', 30, 'a1') $$;
-- The run into Tunnel 3: 36550 to 53350 m, 183 m short of Navon's zone (offsets 835 to 1395).
create function pg_temp.trail() returns jsonb language sql as $$
  select pg_temp.run(36550, 113, 835, 'extrapolated', null, 'a1') $$;
-- Core with F's speed replaced (null: the phone sent none).
create function pg_temp.core_f(speed double precision) returns jsonb language sql as $$
  select (pg_temp.core() - 166) || jsonb_build_array(pg_temp.pt(36400, 830, 'gps', speed, 'a1')) $$;
-- The same ride backwards: from Navon, with the run at its start.
create function pg_temp.back(s jsonb) returns jsonb language sql as $$
  select jsonb_agg(e.v || jsonb_build_object('t_offset_s', (s->-1->>'t_offset_s')::int - (e.v->>'t_offset_s')::int)
                   order by e.o desc)
  from jsonb_array_elements(s) with ordinality e(v, o) $$;

-- ---- gps only rides: C3 and the F6 end zones ---------------------------------------------
select is(pg_temp.ends(pg_temp.run(71300, 66, 0, 'gps')), 'binyamina > hadera-west',
  'a gps only ride gives its station pair');
select is(pg_temp.ends(pg_temp.run(71500, 63, 0, 'gps')), 'C3',
  'a first sample more than 306 m past every zone is C3');
select is(pg_temp.ends(pg_temp.run(70800, 4, 0, 'gps', 0.1)
                       || (pg_temp.run(71350, 66, 500, 'gps'))), 'C3',
  'a ride whose first samples lie on Binyamina''s platform is C3');
select is(pg_temp.ends(pg_temp.run(70050, 74, 0, 'gps')), 'C3',
  'a ride that starts 248 m before Binyamina''s zone and passes through it is C3');
select is(pg_temp.ends(jsonb_build_array(pg_temp.pt(71173, 0, 'gps')) || pg_temp.run(71300, 66, 5, 'gps')),
  'binyamina > hadera-west', 'a first sample 2 m inside the zone is within the tolerance');
select is(pg_temp.ends(jsonb_build_array(pg_temp.pt(71170, 0, 'gps')) || pg_temp.run(71300, 66, 5, 'gps')),
  'C3', 'a first sample 5 m inside the zone is C3');
select is(pg_temp.ends(jsonb_build_array(pg_temp.pt(71160, 0, 'gps')) || pg_temp.run(71300, 66, 5, 'gps')),
  'C3', 'a first sample 15 m inside the zone is C3');
select is(pg_temp.ends(pg_temp.run(71300, 65, 0, 'gps') || jsonb_build_array(pg_temp.pt(81300, 330, 'gps'))),
  'C3', 'a last sample 64 m inside Hadera West''s zone is C3');

-- ---- a run to an underground station -------------------------------------------------------
select is(pg_temp.ends(pg_temp.core() || pg_temp.trail()), 'ben-gurion-airport > jerusalem-navon',
  'F moving at 30 m/s, the run ends 183 m short of Navon: passes');
select is(pg_temp.ends(pg_temp.back(pg_temp.core() || pg_temp.trail())), 'jerusalem-navon > ben-gurion-airport',
  'the same ride backwards passes');
select is(pg_temp.ends(pg_temp.core() || pg_temp.trail()
                       || jsonb_build_array(pg_temp.pt(53600, 1400, 'extrapolated', null, 'a1'))), 'C3',
  'a run that ends 67 m inside the zone of its own station is C3 (F6 keeps no tick there)');
select is(pg_temp.ends(pg_temp.run(71300, 63, 0, 'gps') || pg_temp.run(80750, 3, 315, 'extrapolated')), 'C3',
  'a run to Hadera West, a station above ground, is C3 (it passed before W0025)');
select is(pg_temp.ends(pg_temp.core_f(1.4) || pg_temp.trail()), 'C3',
  'F with speed 1.4 m/s (the rider walked off) is C3');
select is(pg_temp.ends(pg_temp.back(pg_temp.core_f(1.4) || pg_temp.trail())), 'C3', 'and backwards');
select is(pg_temp.ends(pg_temp.core_f(7.9) || pg_temp.trail()), 'C3', 'F with speed 7.9 m/s is C3');
select is(pg_temp.ends(pg_temp.core_f(8) || pg_temp.trail()), 'ben-gurion-airport > jerusalem-navon',
  'F with speed exactly 8 m/s passes');
select is(pg_temp.ends(pg_temp.core_f(null) || pg_temp.trail()), 'ben-gurion-airport > jerusalem-navon',
  'F without a speed, 150 m from the gps sample before it in 5 s, passes');
select is(pg_temp.ends((pg_temp.core() - 166) || jsonb_build_array(pg_temp.pt(36255, 830, 'gps', null, 'a1'))
                       || pg_temp.trail()), 'C3', 'F without a speed, 5 m from the gps sample before it in 5 s, is C3');
select is(pg_temp.ends((pg_temp.core() - 166)
                       || jsonb_build_array(pg_temp.pt(36310, 827, 'interpolated', null, 'a1'),
                                            pg_temp.pt(36400, 830, 'gps', null, 'a1'))
                       || pg_temp.trail()), 'ben-gurion-airport > jerusalem-navon',
  'the chain skips interpolated samples');

-- ---- where runs may lie (A0) ---------------------------------------------------------------
select is(pg_temp.ends((pg_temp.core() - 166) || jsonb_build_array(pg_temp.pt(36400, 830, 'interpolated', null, 'a1'))
                       || pg_temp.trail()), 'C3', 'a run beside an interpolated sample is C3');
select is(pg_temp.ends(pg_temp.run(71300, 30, 0, 'gps')
                       || jsonb_build_array(pg_temp.pt(75800, 150, 'extrapolated'))
                       || pg_temp.run(75950, 35, 155, 'gps')), 'C3',
  'an extrapolated sample inside the ride is C3');
select is(pg_temp.ends(pg_temp.run(33950, 130, 0, 'extrapolated', null, 'a1')), 'C3',
  'a ride of extrapolated samples only is C3');
select is(pg_temp.ends('[]'), 'C3', 'no samples at all are C3 and raise nothing');

-- ---- chunk 0 -------------------------------------------------------------------------------
select is(app.filter_recheck_points('2026-12-20.2', jsonb_build_array(pg_temp.pt(71175 + 303, 0, 'gps')), true), null,
  'chunk 0: a first sample 303 m past the zone is within the limit of 306 m');
select is(app.filter_recheck_points('2026-12-20.2', jsonb_build_array(pg_temp.pt(71175 + 309, 0, 'gps')), true), 'C3',
  'chunk 0: 309 m past the zone is C3');
select is(app.filter_recheck_points('2026-12-20.2', jsonb_build_array(pg_temp.pt(71175 + 309, 0, 'gps')), false), null,
  'a later chunk may start anywhere');

-- ---- through the RPCs -----------------------------------------------------------------
insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint);

create function pg_temp.ride(n int, s jsonb) returns jsonb language plpgsql as $$
declare
  rid text := '00000000-0000-4000-8000-' || lpad(n::text, 12, '0');
  sec text := repeat('A', 43);
  r jsonb;
begin
  r := rpc.ingest_chunk(jsonb_build_object('ride_id', rid, 'ride_secret', sec, 'seq', 0,
         'samples', (select jsonb_agg(e.v || jsonb_build_object('rat', 'LTE', 'in_service', true,
                       'data_state', 'connected', 'transport', 'cellular'))
                     from jsonb_array_elements(s) e(v)),
         'ride', jsonb_build_object('schema_version', 1, 'geom_version', '2026-12-20.2',
           'platform', 'android', 'app_version', '1.0.0', 'os_version', '16', 'filter_version', 1,
           'budget_profile', 'light', 'consent_version', 1, 'device_maker', 'samsung',
           'device_model', 'SM-S921B', 'operator_mccmnc', '42502', 'operator_source', 'api',
           'sim_mccmnc', '42502', 'roaming', false, 'multi_sim', false,
           'started_hour', '2027-01-05T07:00:00+02:00', 'duration_s', (s->-1->>'t_offset_s')::int,
           'sample_count', jsonb_array_length(s), 'test_bytes_down', 0, 'test_bytes_up', 0)),
         pg_catalog.sha256(('addr-' || n)::bytea), false, 1000);
  if (r->>'http')::int <> 200 then
    return r;
  end if;
  return rpc.finish_ride(jsonb_build_object('ride_id', rid, 'ride_secret', sec, 'chunk_count', 1,
           'sample_count', jsonb_array_length(s)));
end;
$$;

select is((select r->>'http' || ' ' || (r->'body'->>'status')
           from (select pg_temp.ride(1, pg_temp.core() || pg_temp.trail()) as r) x),
  '200 accepted', 'finish of a ride with a moving F7 run: accepted');
select is((select status from app.rides where ride_id = '00000000-0000-4000-8000-000000000001'),
  'processed', 'and processed (not quarantined)');
select is((select r->>'http' || ' ' || (r->'body'->>'status') || ' ' || (r->'body'->>'check')
           from (select pg_temp.ride(2, pg_temp.core_f(1.4) || pg_temp.trail()) as r) x),
  '422 invalid C3', 'finish of a ride whose F7 run starts at walking speed: 422 C3');
select is((select check_name from app.ride_stubs where ride_id = '00000000-0000-4000-8000-000000000002'),
  'C3', 'the refused ride leaves a C3 stub and no samples');

select * from finish();
rollback;
