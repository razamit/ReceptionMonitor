-- W05 S2: the imported geometry agrees with W02, and table constraints refuse values the
-- data contract forbids even if an RPC has a bug.
begin;
create extension if not exists pgtap with schema extensions;
select plan(41);

-- Geometry: every imported version matches its manifest and W02's chainage.
select is_empty($$
  select g.geom_version from app.geom_versions g
  where (g.counts->>'lines')::int <> (select count(*) from app.lines l where l.geom_version = g.geom_version)
     or (g.counts->>'segments')::int <> (select count(*) from app.segments s where s.geom_version = g.geom_version)
     or (g.counts->>'stations')::int <> (select count(*) from app.stations s where s.geom_version = g.geom_version)
     or (g.counts->>'tunnels')::int <> (select count(*) from app.tunnels t where t.geom_version = g.geom_version)
     or (g.counts->>'routes')::int <> (select count(*) from app.routes r where r.geom_version = g.geom_version)
$$, 'every geometry version has the counts of its manifest');

select is_empty($$
  select t.geom_version, t.line_id from app.track t join app.lines l using (geom_version, line_id)
  where abs(extensions.st_m(extensions.st_endpoint(t.geom)) - extensions.st_length(t.geom)) > 1
     or abs(extensions.st_m(extensions.st_endpoint(t.geom)) - l.length_km * 1000) > 1
$$, 'track chainage (M) equals the EPSG:2039 length and length_km within 1 m');

select is_empty($$
  select sl.geom_version, sl.station_id, sl.line_id
  from app.station_lines sl
  join app.stations s using (geom_version, station_id)
  join app.track t using (geom_version, line_id)
  where abs(extensions.st_interpolatepoint(t.geom, s.geom) / 1000 - sl.km) > 0.002
     or abs(extensions.st_distance(t.geom, s.geom) - sl.offset_m) > 0.5
$$, 'snapping each station in PostGIS gives the W02 km within 2 m and offset within 0.5 m');

select is_empty($$
  select l.geom_version, l.line_id from app.lines l
  where abs((select sum(s.length_m) from app.segments s
             where s.geom_version = l.geom_version and s.line_id = l.line_id) - l.length_km * 1000) > 2
$$, 'segments cover each line');

select is_empty($$
  select s.geom_version, s.segment_id from app.segments s
  where abs(extensions.st_length(s.geom) - s.length_m) > 0.5
$$, 'segment length in EPSG:2039 matches W02 within 0.5 m');

select is_empty($$
  select r.geom_version, r.route_id, stop from app.routes r, unnest(r.stops) stop
  where not exists (select 1 from app.stations s where s.geom_version = r.geom_version and s.station_id = stop)
$$, 'every route stop is a station of the same version');

select ok(extensions.st_dwithin(
  (select geom from app.track where geom_version = '2026-12-20.1' and line_id = 'coast'),
  extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(34.99, 32.80), 4326), 2039), 5000),
  'the coast line runs near Haifa');

select has_index('app', 'track', 'track_geom_gist', 'GiST index on app.track');
select has_index('app', 'segments', 'segments_geom_gist', 'GiST index on app.segments');
select has_index('app', 'segments', 'segments_line_km', 'segments index on (geom_version, line_id, km_start)');
select has_index('app', 'ride_segments', 'ride_segments_segment_rat', 'ride_segments index on (segment_id, rat_class)');
select has_index('app', 'rides', 'rides_status_batch', 'rides index on (status, publish_batch)');

select ok((select value from app.config where key = 'accepted_geom_versions') ? '2026-12-20.1',
          'config accepts geometry 2026-12-20.1');
select ok((select value from app.config where key = 'accepted_geom_versions') ? '2026-12-20.2',
          'config still accepts geometry 2026-12-20.2, which older apps hold');
select ok((select value from app.config where key = 'accepted_geom_versions') ? '2026-12-20.3'
          and (select value #>> '{}' from app.config where key = 'current_geom_version') = '2026-12-20.3',
          'config accepts geometry 2026-12-20.3 and makes it current');
-- Kilometres times 1000 is not exact in double precision, so "at the end" means within 1 mm.
select is_empty($$
  select sl.station_id, sl.line_id, sl.zone_km_end * 1000, extensions.st_m(extensions.st_endpoint(t.geom))
  from app.station_lines sl join app.track t using (geom_version, line_id)
  where sl.geom_version = '2026-12-20.3'
    and abs(sl.zone_km_end * 1000 - extensions.st_m(extensions.st_endpoint(t.geom))) between 0.001 and 1
$$, 'geometry 2026-12-20.3: a zone that runs to a line end stops at the end, not up to 1 m beside it');
select ok(app.zone_distance('2026-12-20.3', 'east', 42466.3, 'rosh-haayin-north') < 0.001
          and app.zone_distance('2026-12-20.2', 'east', 42466.3, 'rosh-haayin-north') between 0.29 and 0.31,
          'the end of the east line lies in the zone of Rosh HaAyin North, 0.3 m outside it before 2026-12-20.3');
select ok((select count(*) from app.junctions where geom_version = '2026-12-20.2')
          > (select count(*) from app.junctions where geom_version = '2026-12-20.1'),
          'geometry 2026-12-20.2 has the junction that 2026-12-20.1 missed');
select is((select count(*) from app.operators where network_group not in (select network_group from app.network_groups))::int, 0,
          'every operator maps to a known network group');

-- Constraints.
prepare ins_ride(text, timestamptz, bytea, timestamptz, text) as
insert into app.rides (ride_id, secret_hash, status, open_until, received_date, schema_version,
  geom_version, platform, app_version, os_version, filter_version, budget_profile,
  consent_version, device_maker, device_model, operator_mccmnc, operator_source,
  network_group, roaming, multi_sim, started_hour, duration_s, sample_count,
  test_bytes_down, test_bytes_up)
values (gen_random_uuid(), $3, $1, $2, current_date, 1, '2026-12-20.1', $5, '1.0.0', '16', 1,
  'light', 1, 'samsung', 'SM-S921B', '42502', case when $5 = 'ios' then 'user' else 'api' end,
  'cellcom', case when $5 = 'ios' then null else false end,
  case when $5 = 'ios' then null else false end, $4, 6120, 1, 0, 0);

select lives_ok($$ execute ins_ride('processed', null, sha256('a'::bytea), '2027-01-05T07:00:00+02:00', 'android') $$,
  'a valid finished Android ride is accepted');
select lives_ok($$ execute ins_ride('open', date_trunc('hour', now()) + interval '25 hours', sha256('b'::bytea), '2027-01-05T07:00:00+02:00', 'ios') $$,
  'a valid open iOS ride is accepted');
select throws_ok($$ execute ins_ride('open', now() + interval '24 hours 1 second', sha256('b2'::bytea), '2027-01-05T07:00:00+02:00', 'ios') $$,
  '23514', null, 'open_until is stored on the hour, not as the upload time');
select throws_ok($$ execute ins_ride('processed', now(), sha256('c'::bytea), '2027-01-05T07:00:00+02:00', 'android') $$,
  '23514', null, 'a finished ride cannot keep a time beside its ID (open_until)');
select throws_ok($$ execute ins_ride('open', null, sha256('d'::bytea), '2027-01-05T07:00:00+02:00', 'android') $$,
  '23514', null, 'an open ride needs open_until for housekeeping');
select throws_ok($$ execute ins_ride('processed', null, 'short'::bytea, '2027-01-05T07:00:00+02:00', 'android') $$,
  '23514', null, 'secret_hash must be a 32 byte SHA-256');
select throws_ok($$ execute ins_ride('processed', null, sha256('e'::bytea), '2027-01-05T07:30:00+02:00', 'android') $$,
  '23514', null, 'started_hour must be on the hour');
select throws_ok($$ execute ins_ride('processed', null, sha256('e2'::bytea), '2027-01-05T07:00:00.4+02:00', 'android') $$,
  '23514', null, 'started_hour must be on the hour to the microsecond');
select throws_ok($$ execute ins_ride('rejected', null, sha256('f'::bytea), '2027-01-05T07:00:00+02:00', 'android') $$,
  '23514', null, 'rejected rides are stubs, not ride rows');

select throws_ok($$
  insert into app.samples (ride_id, seq, pos, idx, t_offset_s, lat, lon, loc_source, rat, in_service, data_state, transport)
  select ride_id, 0, 0, 0, 0, 32.79412, 35.00231, 'gps', 'LTE', true, 'connected', 'cellular'
  from app.rides limit 1 $$,
  '23514', null, 'a gps sample needs accuracy_m');
select throws_ok($$
  insert into app.samples (ride_id, seq, pos, idx, t_offset_s, lat, lon, loc_source, rat, in_service, data_state, transport)
  select ride_id, 0, 0, 0, 0, 40.0, 35.00231, 'interpolated', 'LTE', true, 'connected', 'cellular'
  from app.rides limit 1 $$,
  '23514', null, 'a sample outside Israel is refused');
select throws_ok($$
  insert into app.rides (ride_id, secret_hash, status, received_date, schema_version, geom_version,
    platform, app_version, os_version, filter_version, budget_profile, consent_version, device_maker,
    device_model, operator_mccmnc, operator_source, network_group, started_hour, duration_s,
    sample_count, test_bytes_down, test_bytes_up)
  values (gen_random_uuid(), sha256('g'::bytea), 'processed', current_date, 1, '1999-01-01.1',
    'ios', '1.0.0', '17', 1, 'light', 1, 'Apple', 'iPhone15,2', '42502', 'user', 'cellcom',
    '2027-01-05T07:00:00+02:00', 60, 1, 0, 0) $$,
  '23503', null, 'a ride must name an imported geometry version');

-- Review findings 4, 5 and 8 (W05 fix round).
select throws_ok($$
  update app.rides set attestation_kind = 'play_integrity', attestation_token = repeat('t', 100)
  where ride_id = (select ride_id from app.rides where status = 'processed' and secret_hash = sha256('a'::bytea)) $$,
  '23514', null, 'a finished ride cannot keep its attestation token');
select lives_ok($$
  update app.rides set attestation_kind = 'play_integrity', attestation_token = repeat('t', 100)
  where secret_hash = sha256('b'::bytea) $$,
  'an open ride may hold its attestation token until finish');
select throws_ok($$
  update app.rides set attestation_kind = null where secret_hash = sha256('b'::bytea) $$,
  '23514', null, 'a token needs its kind');
select throws_ok($$
  insert into app.ride_stubs (ride_id, kind, check_name, expires_at) values (gen_random_uuid(), 'rejected', 'C1', now() + interval '24 hours 1 second') $$,
  '23514', null, 'a stub expiry is stored on the hour');
select throws_ok($$
  insert into app.samples (ride_id, seq, pos, idx, t_offset_s, lat, lon, loc_source, rat, in_service, data_state, transport)
  select ride_id, 0, 0, 0, 0, 32.794123456789, 35.00231, 'interpolated', 'LTE', true, 'connected', 'cellular'
  from app.rides where secret_hash = sha256('a'::bytea) $$,
  '23514', null, 'a sample position has at most 5 decimals');
select lives_ok($$
  insert into app.samples (ride_id, seq, pos, idx, t_offset_s, lat, lon, loc_source, rat, in_service, data_state, transport)
  select ride_id, 0, 0, 0, 0, 32.79412, 35.00231, 'interpolated', 'LTE', true, 'connected', 'cellular'
  from app.rides where secret_hash = sha256('a'::bytea) $$,
  'a sample position with 5 decimals is accepted');
select throws_ok($$
  insert into app.ride_events (ride_id, idx, kind, t_offset_s, from_value, to_value)
  select ride_id, 0, 'rat_change', 0, repeat('x', 100000), 'NR' from app.rides where secret_hash = sha256('a'::bytea) $$,
  '23514', null, 'an event value is short, never free text');
select throws_ok($$ insert into app.field_stats (field, value, ride_count) values ('device_model', 'SM-S921B', 5) $$,
  '23514', null, 'field_stats names a value only with at least 20 rides');
select throws_ok($$ insert into app.field_stats (field, value, ride_count) values ('device_model', 'SM-S921B', 21) $$,
  '23514', null, 'field_stats counts are multiples of 5');
select lives_ok($$ insert into app.field_stats (field, value, ride_count) values ('device_model', 'other', 5) $$,
  'field_stats folds small values into other');

select * from finish();
rollback;
