-- W06 S2: delete and tombstones, housekeeping, admission refusals, snapping, events and
-- the summary cap (plan sections 2 and 5; tools/ingest_ref/INTERFACE.md). Rides and
-- helpers as in 06_ingest_states.test.sql: 66 samples on the coast line from Binyamina
-- to Hadera West, samples with i % 20 = 10 out of service.
begin;
create extension if not exists pgtap with schema extensions;
select plan(41);

-- Clock: one hour after the ride's started_hour (2027-01-05 07:00 Israel time).
insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint);

create function pg_temp.smp(i0 int, i1 int) returns jsonb language sql as $$
  select coalesce(jsonb_agg(jsonb_build_object(
    't_offset_s', case when i = 65 then 327 else i * 5 end,
    'lat', round(extensions.st_y(p)::numeric, 5), 'lon', round(extensions.st_x(p)::numeric, 5),
    'loc_source', 'gps', 'accuracy_m', 8, 'speed_mps', 30,
    'rat', case when i % 7 = 3 then 'NR' else 'LTE' end, 'in_service', i % 20 <> 10,
    'data_state', case when i % 20 = 10 then 'disconnected' else 'connected' end,
    'transport', 'cellular', 'rsrp', -90 - i % 15, 'pci', 100 + i / 10)
    || case when i % 4 = 0 then jsonb_build_object('probe_ok', true, 'latency_ms', 80 + i,
                                'conn_reused', true, 'asn_group', 'cellcom') else '{}' end
    order by i), '[]')
  from generate_series(i0, i1 - 1) i,
       lateral (select extensions.st_transform(extensions.st_setsrid(
                  app.track_point('2026-12-20.2', 'coast', case when i = 65 then 81100 else 71300 + 150 * i end), 2039), 4326) as p) g
$$;

create function pg_temp.hdr(extra jsonb default '{}') returns jsonb language sql as $$
  select jsonb_build_object('schema_version', 1, 'geom_version', '2026-12-20.2', 'platform', 'android',
    'app_version', '1.0.0', 'os_version', '16', 'filter_version', 1, 'budget_profile', 'light',
    'consent_version', 1, 'device_maker', 'samsung', 'device_model', 'SM-S921B',
    'operator_mccmnc', '42502', 'operator_source', 'api', 'sim_mccmnc', '42502', 'roaming', false,
    'multi_sim', false, 'started_hour', '2027-01-05T07:00:00+02:00', 'duration_s', 327,
    'sample_count', 66, 'test_bytes_down', 1000000, 'test_bytes_up', 200000) || extra
$$;

create function pg_temp.rid(n int) returns text language sql as $$
  select '00000000-0000-4000-8000-' || lpad(n::text, 12, '0') $$;
create function pg_temp.sec(c text default 'A') returns text language sql as $$
  select repeat(c, 42) || 'A' $$;

create function pg_temp.body(n int, seq int, i0 int, i1 int, h jsonb default null,
  secret text default null) returns jsonb language sql as $$
  select jsonb_build_object('ride_id', pg_temp.rid(n), 'ride_secret', coalesce(secret, pg_temp.sec()),
           'seq', seq, 'samples', pg_temp.smp(i0, i1))
         || case when seq = 0 then jsonb_build_object('ride', coalesce(h, pg_temp.hdr())) else '{}' end
$$;

create function pg_temp.ic(b jsonb) returns jsonb language sql as $$
  select rpc.ingest_chunk(b, pg_catalog.sha256('addr-a'::bytea), false, 1000) $$;
create function pg_temp.fin(n int, chunks int, samples int default 66, secret text default null)
returns jsonb language sql as $$
  select rpc.finish_ride(jsonb_build_object('ride_id', pg_temp.rid(n),
    'ride_secret', coalesce(secret, pg_temp.sec()), 'chunk_count', chunks, 'sample_count', samples)) $$;
create function pg_temp.del(n int, secret text default null) returns jsonb language sql as $$
  select rpc.delete_ride(jsonb_build_object('ride_id', pg_temp.rid(n),
    'ride_secret', coalesce(secret, pg_temp.sec()))) $$;
create function pg_temp.st(r jsonb) returns text language sql as $$
  select r->>'http' || ' ' || (r->'body'->>'status')
         || coalesce(' ' || coalesce(r->'body'->>'check', r->'body'->>'conflict'), '') $$;

create function pg_temp.ic2(b jsonb, k text) returns jsonb language sql as $$
  select rpc.ingest_chunk(b, pg_catalog.sha256(k::bytea), false, 1000) $$;
create function pg_temp.files(r jsonb) returns text language sql as $$
  select coalesce(r->'files'->>'remove', '-') $$;
create function pg_temp.now_at(t timestamptz) returns void language sql as $$
  update app.test_clock set now_epoch = extract(epoch from t)::bigint $$;

-- ---- snapping, summaries and events of a processed ride ----------------------------------
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 0, 0, 66))), '200 stored', 'ride 1 is stored');
select is(pg_temp.st(pg_temp.fin(1, 1)), '200 accepted', 'ride 1 is accepted');
select is((select status from app.rides where ride_id = pg_temp.rid(1)::uuid), 'processed', 'and processed');
select ok((select bool_and(line_id = 'coast' and segment_id = 'coast-' || floor(track_km)::int
                           and track_km between 71.29 and 81.11)
           from app.samples where ride_id = pg_temp.rid(1)::uuid),
  'every sample is snapped to the coast line, its 1 km segment and its chainage');
select is((select round(track_km::numeric, 2) from app.samples where ride_id = pg_temp.rid(1)::uuid and idx = 0),
  71.30, 'the first sample sits at km 71.30, where the test put it');
select is((select line_ids from app.rides where ride_id = pg_temp.rid(1)::uuid), '{coast}'::text[],
  'the ride''s line_ids is {coast}');
select is((select sum(sample_count)::int || ' ' || sum(seconds)::int || ' ' || sum(no_service_s)::int
           from app.ride_segments where ride_id = pg_temp.rid(1)::uuid),
  '66 327 15', 'segments count all 66 samples, 327 s, of them 15 s out of service');
select is((select count(distinct segment_id)::int from app.ride_segments where ride_id = pg_temp.rid(1)::uuid),
  (select count(distinct floor((71300 + 150 * i) / 1000.0))::int from generate_series(0, 64) i) + 1,
  'one segment row set per 1 km segment the ride touched');
select is((select string_agg(t_offset_s || ':' || duration_s, ',' order by idx)
           from app.ride_events where ride_id = pg_temp.rid(1)::uuid and kind = 'dropout'),
  '50:5,150:5,250:5', 'three dropouts of 5 s at offsets 50, 150 and 250');
select is((select count(*)::int from app.ride_events where ride_id = pg_temp.rid(1)::uuid and kind = 'rat_change'),
  (select count(*)::int from generate_series(1, 65) i
   where i % 20 <> 10 and (i - 1) % 20 <> 10 and (i % 7 = 3) <> ((i - 1) % 7 = 3)),
  'a rat_change for each in service pair with a different rat');
select is((select count(*)::int from app.ride_events where ride_id = pg_temp.rid(1)::uuid and kind = 'cell_change'),
  (select count(*)::int from generate_series(1, 65) i
   where i / 10 <> (i - 1) / 10 and (i % 7 = 3) = ((i - 1) % 7 = 3)),
  'a cell_change for each pci change on the same rat (no cell_id)');
select is((select bool_and(idx = rn - 1)
           from (select idx, row_number() over (order by t_offset_s, idx) as rn
                 from app.ride_events where ride_id = pg_temp.rid(1)::uuid) x),
  true, 'event idx runs 0, 1, 2 ... in offset order');

-- ---- summary cap -------------------------------------------------------------------------
update app.config set value = '{"ride_events": 1, "ride_segments": 1000}' where key = 'summary_cap';
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(2, 0, 0, 66), '{samples,1,t_offset_s}', '6'))),
  '200 stored', 'ride 2 (one offset moved, so not a replay) is stored');
select is(pg_temp.st(pg_temp.fin(2, 1)), '200 quarantined', 'over the summary cap the ride is quarantined');
select is((select status || ' ' || array_to_string(quarantine_reasons, ',') from app.rides where ride_id = pg_temp.rid(2)::uuid),
  'quarantined summary_cap', 'with the reason summary_cap');
select ok(not exists (select 1 from app.ride_segments where ride_id = pg_temp.rid(2)::uuid)
          and not exists (select 1 from app.ride_events where ride_id = pg_temp.rid(2)::uuid),
  'and no summary rows');
update app.config set value = '{"ride_events": 1000, "ride_segments": 1000}' where key = 'summary_cap';

-- ---- delete ---------------------------------------------------------------------------
select is(pg_temp.st(pg_temp.ic(pg_temp.body(3, 0, 0, 30))), '200 stored', 'ride 3 is open (chunk 0 of 2)');
select is(pg_temp.st(pg_temp.del(3, pg_temp.sec('B'))), '403 wrong_secret', 'a delete with a wrong secret is 403');
select is(pg_temp.del(3), '{"http": 200, "body": {"status": "deleted"}}'::jsonb,
  'deleting an open ride: 200, no files to remove');
select is((select was_published || ' ' || archive_removed || ' ' || staged_removed
           from app.deletions where ride_id = pg_temp.rid(3)::uuid),
  'false true true', 'its tombstone: not published, no archive, nothing staged');
select ok(not exists (select 1 from app.rides where ride_id = pg_temp.rid(3)::uuid)
          and not exists (select 1 from app.samples where ride_id = pg_temp.rid(3)::uuid)
          and not exists (select 1 from app.ride_chunks where ride_id = pg_temp.rid(3)::uuid),
  'the ride, its chunks and its samples are gone');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(3, 1, 30, 66))), '410 gone', 'a chunk of a deleted ride is 410');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(3, 0, 0, 30))), '410 gone', 'chunk 0 of a deleted ride ID is 410');
select is(pg_temp.st(pg_temp.fin(3, 2)), '410 gone', 'finish of a deleted ride is 410');
select is(pg_temp.del(3), '{"http": 200, "body": {"status": "deleted"}}'::jsonb, 'deleting it again is 200');
select is(pg_temp.files(pg_temp.del(1)), '["archive", "staged"]', 'deleting a processed ride names the files to remove');
select ok(not exists (select 1 from app.ride_segments where ride_id = pg_temp.rid(1)::uuid)
          and not exists (select 1 from app.ride_events where ride_id = pg_temp.rid(1)::uuid)
          and exists (select 1 from app.deletions where ride_id = pg_temp.rid(1)::uuid and not archive_removed),
  'its summary rows go with it; the tombstone waits for the archive removal');
select is(pg_temp.files(pg_temp.del(2)), '["archive", "staged"]', 'deleting a quarantined ride names the files too');

-- ---- housekeeping ----------------------------------------------------------------------
select is(pg_temp.st(pg_temp.ic(pg_temp.body(4, 0, 0, 30))), '200 stored', 'ride 4 is open');
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(5, 0, 0, 66), '{samples,20,lon}',
  to_jsonb(round(((pg_temp.smp(20, 21)->0->>'lon')::numeric + 0.00042), 5))))), '422 invalid C1', 'ride 5 is refused (C1)');
select pg_temp.now_at(timestamptz '2027-01-06 07:59:59+02');
select is(app.housekeeping(), '{"stubs": 0, "open_rides": 0, "rides_day_windows": 1}'::jsonb,
  'a second before open_until and expires_at only the earlier day''s rides_day window goes');
select pg_temp.now_at(timestamptz '2027-01-06 08:00+02');
select is(app.housekeeping(), '{"stubs": 1, "open_rides": 1, "rides_day_windows": 0}'::jsonb,
  'at open_until and expires_at (08:00 the next day) the open ride and the stub go');
select ok(not exists (select 1 from app.rides where ride_id = pg_temp.rid(4)::uuid)
          and not exists (select 1 from app.deletions where ride_id = pg_temp.rid(4)::uuid),
  'an expired open ride leaves no tombstone');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(5, 0, 0, 66))), '200 stored', 'after its stub expired, the ride ID may start again');

-- ---- admission refusals --------------------------------------------------------------------
select ok((select bool_and((pg_temp.ic2(pg_temp.body(100 + k, 0, 0, 30), 'addr-z')->>'http')::int = 200)
           from generate_series(1, 6) k), 'six unattested rides from one address open');
select is(pg_temp.st(pg_temp.ic2(pg_temp.body(107, 0, 0, 30), 'addr-z')), '429 rate_limited',
  'the seventh is 429');
select is(app.counter_value(app.clock_now(), 'limit_refused', 'unattested'), 1::bigint,
  'and its refusal is counted (returned, not raised, so the counter stays)');
insert into app.size_measurements (id, measured_on, db_bytes, storage_bytes) values (true, '2027-01-06', 500000000, 0);
select is(app.breaker_level(), 'closed', 'a measured database over the closed line closes the breaker');
select is(pg_temp.st(pg_temp.ic2(pg_temp.body(108, 0, 0, 30), 'addr-y')), '503 unavailable',
  'with the breaker closed a new ride is 503');
select is(app.counter_value(app.clock_now(), 'breaker_refused', 'unattested'), 1::bigint,
  'and the refusal is counted');
select ok(not exists (select 1 from app.rides where ride_id in (pg_temp.rid(107)::uuid, pg_temp.rid(108)::uuid)),
  'refused rides leave no row');

select * from finish();
rollback;
