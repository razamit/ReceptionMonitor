-- W06: the server re-check after the W04 fix round of the privacy filter (migration
-- 20261222100700_w06_filter_recheck_f7.sql). Rides on the coast line of geometry
-- 2026-12-20.2: Binyamina zone 70298 to 71175 m, Caesarea-Pardes Hana 73532 to 74378 m,
-- Hadera West 81236 to 82072 m. A ride starts 125 m past Binyamina's zone and its gps
-- part runs at 30 m/s (150 m per 5 s tick); F7 runs are extrapolated samples at its ends.
begin;
create extension if not exists pgtap with schema extensions;
select plan(36);

-- One sample at chainage m of the coast line.
create function pg_temp.pt(m double precision, t int, src text, speed double precision default 30)
returns jsonb language sql as $$
  select jsonb_build_object('t_offset_s', t,
    'lat', round(extensions.st_y(p)::numeric, 5), 'lon', round(extensions.st_x(p)::numeric, 5),
    'loc_source', src)
    || case when src = 'gps' then jsonb_build_object('accuracy_m', 8) else '{}' end
    || case when src = 'gps' and speed is not null then jsonb_build_object('speed_mps', speed) else '{}' end
  from (select extensions.st_transform(extensions.st_setsrid(
          app.track_point('2026-12-20.2', 'coast', m), 2039), 4326) as p) g
$$;

-- Samples from m0 in steps of 150 m, k of them, offsets from t0 in steps of 5 s.
create function pg_temp.run(m0 double precision, k int, t0 int, src text,
  speed double precision default 30) returns jsonb language sql as $$
  select coalesce(jsonb_agg(pg_temp.pt(m0 + 150 * i, t0 + 5 * i, src, speed) order by i), '[]')
  from generate_series(0, k - 1) i
$$;

create function pg_temp.ends(s jsonb) returns text language sql as $$
  select coalesce(e.from_station || ' > ' || e.to_station, 'C3')
  from app.filter_recheck_ends('2026-12-20.2', s) e
$$;

-- gps 71300 to 80600 m (63 samples, offsets 0 to 310).
create function pg_temp.core() returns jsonb language sql as $$
  select pg_temp.run(71300, 63, 0, 'gps') $$;
-- F at 80600 m, offset 310; trailing run 80750 to 81050 m (offsets 315 to 325).
create function pg_temp.trail() returns jsonb language sql as $$
  select pg_temp.run(80750, 3, 315, 'extrapolated') $$;
-- Core with F's speed replaced (null: the phone sent none).
create function pg_temp.core_f(speed double precision) returns jsonb language sql as $$
  select (pg_temp.core() - 62) || jsonb_build_array(pg_temp.pt(80600, 310, 'gps', speed)) $$;

-- ---- unchanged parts ---------------------------------------------------------------
select is(pg_temp.ends(pg_temp.run(71300, 66, 0, 'gps')), 'binyamina > hadera-west',
  'a gps only ride gives its station pair (C3 as before)');
select is(pg_temp.ends(pg_temp.run(71500, 63, 0, 'gps')), 'C3',
  'a first sample more than 300 m past every zone is still C3');
select is(pg_temp.ends(pg_temp.core() || pg_temp.trail()), 'binyamina > hadera-west',
  'F7 run: F moving at 30 m/s, run ends 186 m short of Hadera West: passes');
select is(pg_temp.ends(pg_temp.core() || pg_temp.run(80750, 5, 315, 'extrapolated')),
  'C3', 'a run that ends inside its own end station''s zone is C3 (F6 keeps no tick there)');

-- ---- F7 step 1: F still moving --------------------------------------------------------
select is(pg_temp.ends(pg_temp.core_f(1.4) || pg_temp.trail()), 'C3',
  'F with speed 1.4 m/s (rider walked off) is C3');
select is(pg_temp.ends(pg_temp.core_f(7.9) || pg_temp.trail()), 'C3',
  'F with speed 7.9 m/s is C3');
select is(pg_temp.ends(pg_temp.core_f(8) || pg_temp.trail()), 'binyamina > hadera-west',
  'F with speed exactly 8 m/s passes');
select is(pg_temp.ends(pg_temp.core_f(null) || pg_temp.trail()), 'binyamina > hadera-west',
  'F without a speed, 150 m from the previous gps sample in 5 s: derived speed passes');
select is(pg_temp.ends((pg_temp.core() - 62) || jsonb_build_array(pg_temp.pt(80455, 310, 'gps', null))
                       || pg_temp.trail()), 'C3',
  'F without a speed, 5 m from the previous gps sample in 5 s ((5 + 10) / 4 < 8): C3');
select is(pg_temp.ends((pg_temp.core() - 62) || jsonb_build_array(pg_temp.pt(80484, 310, 'gps', null))
                       || pg_temp.trail()), 'binyamina > hadera-west',
  'F without a speed, 34 m in 5 s: within the slack ((34 + 10) / 4 >= 8), passes');
select is(pg_temp.ends((pg_temp.core() - 62) || jsonb_build_array(pg_temp.pt(80455, 306, 'gps', null))
                       || pg_temp.trail()), 'binyamina > hadera-west',
  'F without a speed, 1 s after the previous gps sample: no derived speed, passes');
select is(pg_temp.ends((pg_temp.core() - 62)
                       || jsonb_build_array(pg_temp.pt(80500, 307, 'interpolated'),
                                            pg_temp.pt(80600, 310, 'gps', null))
                       || pg_temp.trail()), 'binyamina > hadera-west',
  'the derived speed skips interpolated samples back to the previous gps sample');
select is(pg_temp.ends((pg_temp.core() - 62) || jsonb_build_array(pg_temp.pt(80600, 310, 'interpolated'))
                       || pg_temp.trail()), 'C3',
  'a run next to an interpolated sample (no F) is C3');

-- ---- F7 step 2: reach, not through another station's zone ------------------------------
select is(pg_temp.ends(pg_temp.run(71300, 14, 0, 'gps') || pg_temp.run(73400, 52, 70, 'extrapolated')),
  'C3', 'a run through Caesarea-Pardes Hana''s zone to Hadera West is C3');
select is(pg_temp.ends(pg_temp.run(71300, 19, 0, 'gps') || pg_temp.run(74150, 47, 95, 'extrapolated')),
  'C3', 'F inside Caesarea-Pardes Hana''s zone is C3');
select is(app.in_other_zone('2026-12-20.2', jsonb_build_array(pg_temp.pt(73537, 0, 'gps')), 'hadera-west', 10),
  false, 'a point 5 m inside another zone is within the tolerance');
select is(app.in_other_zone('2026-12-20.2', jsonb_build_array(pg_temp.pt(73550, 0, 'gps')), 'hadera-west', 10),
  true, 'a point 18 m inside another zone counts');
select is(app.in_other_zone('2026-12-20.2', jsonb_build_array(pg_temp.pt(73550, 0, 'gps')),
                            'caesarea-pardes-hana', 10),
  false, 'a point inside the target station''s own zone does not count');

-- ---- F7 extension cap and where runs may lie -----------------------------------------
select is(pg_temp.ends(pg_temp.core() || pg_temp.run(80750, 2, 315, 'extrapolated')
                       || jsonb_build_array(pg_temp.pt(81050, 1511, 'extrapolated'))), 'binyamina > hadera-west',
  'a run 1201 s after F passes (floored offsets)');
select is(pg_temp.ends(pg_temp.core() || pg_temp.run(80750, 2, 315, 'extrapolated')
                       || jsonb_build_array(pg_temp.pt(81050, 1512, 'extrapolated'))), 'C3',
  'a run 1202 s after F is C3');
select is(pg_temp.ends(pg_temp.run(71300, 30, 0, 'gps')
                       || jsonb_build_array(pg_temp.pt(75800, 150, 'extrapolated'))
                       || pg_temp.run(75950, 35, 155, 'gps')), 'C3',
  'an extrapolated sample inside the ride is C3');
select is(pg_temp.ends(pg_temp.run(71300, 66, 0, 'extrapolated')), 'C3',
  'a ride of extrapolated samples only is C3');

-- ---- departure (leading run) --------------------------------------------------------------
select is(pg_temp.ends(pg_temp.run(71200, 3, 0, 'extrapolated') || pg_temp.run(71650, 63, 15, 'gps')),
  'binyamina > hadera-west', 'a leading run from just past Binyamina''s zone with F moving passes');
select is(pg_temp.ends(pg_temp.run(71200, 3, 0, 'extrapolated')
                       || jsonb_build_array(pg_temp.pt(71650, 15, 'gps', 2))
                       || (pg_temp.run(71650, 63, 15, 'gps') - 0)), 'C3',
  'a leading run with F at 2 m/s is C3');
select is(pg_temp.ends(pg_temp.run(71200, 3, 0, 'extrapolated') || pg_temp.run(71650, 59, 15, 'gps')
                       || pg_temp.run(80500, 5, 310, 'extrapolated')), 'binyamina > hadera-west',
  'runs at both ends, both moving: passes');
select is(pg_temp.ends(pg_temp.run(70900, 3, 0, 'extrapolated') || pg_temp.run(71350, 66, 15, 'gps')),
  'C3', 'a leading run that starts inside Binyamina''s zone is C3 (F6 keeps no tick there)');

-- ---- C3 and the F6 end zones (fix round, review finding 2) ----------------------------
select is(pg_temp.ends(pg_temp.run(70800, 4, 0, 'gps', 0.1)
                       || (pg_temp.run(71350, 66, 500, 'gps'))), 'C3',
  'a ride whose first samples lie on Binyamina''s platform is C3');
select is(pg_temp.ends(pg_temp.run(70050, 74, 0, 'gps')), 'C3',
  'a ride that starts 248 m before Binyamina''s zone and passes through it is C3');
select is(pg_temp.ends(jsonb_build_array(pg_temp.pt(71170, 0, 'gps')) || pg_temp.run(71300, 66, 5, 'gps')),
  'binyamina > hadera-west', 'a first sample 5 m inside the zone is within the tolerance');
select is(pg_temp.ends(jsonb_build_array(pg_temp.pt(71160, 0, 'gps')) || pg_temp.run(71300, 66, 5, 'gps')),
  'C3', 'a first sample 15 m inside the zone is C3');
select is(pg_temp.ends(pg_temp.run(71300, 65, 0, 'gps') || jsonb_build_array(pg_temp.pt(81300, 330, 'gps'))),
  'C3', 'a last sample 64 m inside Hadera West''s zone is C3');
select is(app.in_station_zone('2026-12-20.2', pg_temp.run(71300, 66, 0, 'gps'), 'caesarea-pardes-hana', 10),
  true, 'in_station_zone sees the samples the ride has inside a station it passes');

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
