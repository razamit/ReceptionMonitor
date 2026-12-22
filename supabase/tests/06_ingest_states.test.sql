-- W06 S1: ride states and the hard checks of the ingest RPCs (plan section 5 "Ride
-- states on the server", section 4 "Server re-check"; tools/ingest_ref/ingest_ref/server.py).
-- Rides are built on the real track: coast line, Binyamina to Hadera West, 30 m/s,
-- one sample every 5 s, first sample 125 m past Binyamina's zone, last 136 m short of
-- Hadera West's. File 07 covers the soft checks, snapping, summaries, delete,
-- housekeeping and admission.
begin;
create extension if not exists pgtap with schema extensions;
select plan(44);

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

-- ---- a valid ride, chunk by chunk ----------------------------------------------------
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 0, 0, 30))), '200 stored', 'chunk 0 opens the ride');
select is((select status || ' ' || trust || ' ' || received_date from app.rides where ride_id = pg_temp.rid(1)::uuid),
  'open 1 2027-01-05', 'the ride is open, unattested, received on the Israel date');
select ok((select extract(epoch from open_until)::bigint % 3600 = 0
                  and open_until = timestamptz '2027-01-06 08:00+02' from app.rides where ride_id = pg_temp.rid(1)::uuid),
  'open_until is now plus 24 hours on the hour');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 0, 0, 30))), '200 duplicate', 'the same chunk again is a duplicate');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 0, 0, 29))), '409 conflict seq_content', 'other content under a stored seq is 409');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 2, 30, 31, null, pg_temp.sec('B')))), '403 wrong_secret',
  'a wrong secret is 403');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(9, 1, 30, 40))), '404 unknown_ride', 'seq above 0 without a ride is 404');
select is(pg_temp.st(pg_temp.fin(1, 2)), '409 conflict missing_chunk', 'finish with a missing chunk is 409');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 1, 30, 66))), '200 stored', 'chunk 1 is stored');
select is(pg_temp.st(pg_temp.fin(1, 2, 65)), '409 conflict count_mismatch', 'finish with a wrong count is 409');
select is((select status from app.rides where ride_id = pg_temp.rid(1)::uuid), 'open', 'the ride stays open after a 409');
select is(pg_temp.fin(1, 2), '{"http": 200, "body": {"status": "accepted", "release_not_before": "2027-01-18"}, "files": {"write": ["archive"]}}'::jsonb,
  'finish accepts the ride; release on the Monday after the next week; the function writes the archive');
select is(pg_temp.fin(1, 2), '{"http": 200, "body": {"status": "accepted", "release_not_before": "2027-01-18"}}'::jsonb,
  'a repeated finish gets the first answer');
select is((select status || ' ' || from_station || ' ' || to_station || ' ' || (open_until is null) || ' ' || chunk_count
           from app.rides where ride_id = pg_temp.rid(1)::uuid),
  'processed binyamina hadera-west true 2', 'processed, with its station pair, no open_until');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 1, 30, 66))), '200 duplicate', 'a stored chunk after finish is a duplicate');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 2, 30, 31))), '409 conflict ride_finished', 'a new chunk after finish is 409');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 1, 30, 65))), '409 conflict ride_finished', 'other content after finish is 409');
select is((select count(*)::int from app.samples where ride_id = pg_temp.rid(1)::uuid and idx is not null), 66,
  'every sample has its index in the ride');

-- ---- versions ------------------------------------------------------------------------
select is(pg_temp.st(pg_temp.ic(pg_temp.body(2, 0, 0, 66, pg_temp.hdr('{"filter_version": 99}')))), '426 upgrade_required',
  'a filter version not accepted is 426');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(2, 0, 0, 66, pg_temp.hdr('{"geom_version": "2025-01-01.1"}')))), '426 upgrade_required',
  'a geometry version not accepted is 426');
select ok(not exists (select 1 from app.ride_stubs where ride_id = pg_temp.rid(2)::uuid)
          and not exists (select 1 from app.rides where ride_id = pg_temp.rid(2)::uuid), '426 leaves no ride and no stub');

-- ---- hard checks: 422, a stub, nothing else kept --------------------------------------
-- C1: one point 40 m beside the track.
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(3, 0, 0, 66), '{samples,20,lon}',
  to_jsonb(round(((pg_temp.smp(20, 21)->0->>'lon')::numeric + 0.00042), 5))))), '422 invalid C1', 'a point 40 m beside the track is C1');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(3, 0, 0, 66))), '422 invalid C1', 'a retry gets the stub''s answer');
select is(pg_temp.st(pg_temp.fin(3, 1)), '422 invalid C1', 'finish on a stub gets the stub''s answer');
select is(pg_temp.st(pg_temp.del(3)), '200 deleted', 'delete on a stub answers 200');
select ok((select extract(epoch from expires_at)::bigint % 3600 = 0 and check_name = 'C1'
           from app.ride_stubs where ride_id = pg_temp.rid(3)::uuid)
          and not exists (select 1 from app.samples where ride_id = pg_temp.rid(3)::uuid)
          and not exists (select 1 from app.ride_chunks where ride_id = pg_temp.rid(3)::uuid)
          and not exists (select 1 from app.deletions where ride_id = pg_temp.rid(3)::uuid),
  'the stub keeps the check and an expiry on the hour; no sample, chunk or tombstone');
-- C2.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(4, 0, 0, 66, pg_temp.hdr('{"started_hour": "2027-01-05T09:00:00+02:00"}')))),
  '422 invalid C2', 'a started_hour in the future is C2');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(5, 0, 0, 66, pg_temp.hdr('{"started_hour": "2027-01-05T07:00:00+03:00"}')))),
  '422 invalid C2', 'a summer offset in winter is C2');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(6, 0, 0, 66, pg_temp.hdr('{"started_hour": "2027-02-30T07:00:00+02:00"}')))),
  '422 invalid C2', 'an impossible date is C2');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(7, 0, 0, 66, pg_temp.hdr('{"started_hour": "2026-12-01T07:00:00+02:00"}')))),
  '422 invalid C2', 'a ride older than 30 days is C2');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(8, 0, 1, 66, pg_temp.hdr('{"sample_count": 65}')))),
  '422 invalid C2', 'a first offset other than 0 is C2');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(10, 0, 0, 66, pg_temp.hdr('{"duration_s": 300}')))),
  '422 invalid C2', 'an offset above duration_s is C2');
-- C3: the ride starts 2 km past Caesarea-Pardes Hana and 4.8 km before Hadera West.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(11, 0, 20, 66, pg_temp.hdr('{"sample_count": 46}')))),
  '422 invalid C2', 'a ride cut at the start without new offsets fails C2 first');
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(12, 0, 34, 66, pg_temp.hdr('{"sample_count": 32, "duration_s": 157}')),
  '{samples}', (select jsonb_agg(s || jsonb_build_object('t_offset_s', (s->>'t_offset_s')::int - 170) order by o)
                from jsonb_array_elements(pg_temp.smp(34, 66)) with ordinality x(s, o))))),
  '422 invalid C3', 'a ride that starts far from any station zone is C3');
-- C3 at finish: the ride ends 2.2 km past Caesarea-Pardes Hana, 4.7 km short of Hadera West.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(13, 0, 0, 36, pg_temp.hdr('{"sample_count": 36, "duration_s": 175}')))),
  '200 stored', 'a chunk 0 that starts at a station is stored');
select is(pg_temp.st(pg_temp.fin(13, 1, 36)), '422 invalid C3', 'a ride that ends between stations is C3 at finish');
select ok(not exists (select 1 from app.rides where ride_id = pg_temp.rid(13)::uuid)
          and exists (select 1 from app.ride_stubs where ride_id = pg_temp.rid(13)::uuid and check_name = 'C3'),
  'a hard failure at finish removes the ride and leaves a stub');
-- Schema and limits (ticket 0001).
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(14, 0, 0, 66), '{samples,3,imei}', '"x"'))),
  '422 invalid schema', 'an unknown sample field is a schema failure');
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(15, 0, 0, 66), '{samples,3,lon}',
  to_jsonb((pg_temp.smp(3, 4)->0->>'lon')::numeric + 0.000003)))), '422 invalid schema', 'a position with 6 decimals is a schema failure');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(16, 0, 0, 66, pg_temp.hdr('{"sample_count": 60}')))),
  '422 invalid limits', 'more samples than the header declares is limits');
select is(pg_temp.st(pg_temp.ic(jsonb_build_object('ride_id', 'X', 'ride_secret', pg_temp.sec(), 'seq', 0, 'samples', '[]'::jsonb))),
  '422 invalid schema', 'an unreadable envelope is 422 schema');
select ok(not exists (select 1 from app.ride_stubs where ride_id::text not like '00000000-0000-4000-8000-%'),
  'an unreadable envelope leaves no stub');
-- An iOS ride with an Android field in a later chunk.
select is(pg_temp.st(pg_temp.ic(jsonb_set(
  pg_temp.body(17, 0, 0, 30, pg_temp.hdr('{"platform": "ios", "operator_source": "user", "device_maker": "Apple",
    "device_model": "iPhone16,2", "os_version": "18"}'::jsonb) - 'sim_mccmnc' - 'roaming' - 'multi_sim'),
  '{samples}',
  (select jsonb_agg(s - 'rsrp' - 'pci' order by o) from jsonb_array_elements(pg_temp.smp(0, 30)) with ordinality x(s, o))))),
  '200 stored', 'chunk 0 of an iOS ride without Android fields is stored');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(17, 1, 30, 66))), '422 invalid schema',
  'Android fields in chunk 1 of an iOS ride are a schema failure, and the ride goes');

select * from finish();
rollback;
